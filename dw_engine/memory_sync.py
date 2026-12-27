"""Owner-invoked upload/download orchestration for DW memory synchronization.

This module performs no work at construction time. Network activity begins
only when an operator explicitly calls run_once().
"""
from __future__ import annotations

import re
from typing import Any

from .memory_outbox import MemorySyncOutbox
from .memory_sync_client import MemorySyncClient, SyncClientError
from .memory_merge import MemoryEventMerger


class MemorySync:
    MAX_DOWNLOAD_PAGES = 50
    MAX_DOWNLOAD_PAGE_SIZE = 50

    def __init__(
        self,
        outbox: MemorySyncOutbox,
        client: MemorySyncClient,
        *,
        installation_id: str,
        batch_size: int = 100,
        page_size: int = 50,
        max_download_pages: int = 10,
    ):
        if not isinstance(outbox, MemorySyncOutbox):
            raise TypeError("MemorySync requires a MemorySyncOutbox instance.")
        if not isinstance(installation_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", installation_id):
            raise ValueError("Installation ID is invalid.")
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 100:
            raise ValueError("Upload batch size must be between 1 and 100.")
        if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= self.MAX_DOWNLOAD_PAGE_SIZE:
            raise ValueError("Download page size must be between 1 and 50.")
        if (
            isinstance(max_download_pages, bool)
            or not isinstance(max_download_pages, int)
            or not 1 <= max_download_pages <= self.MAX_DOWNLOAD_PAGES
        ):
            raise ValueError("Download page bound is invalid.")
        if not callable(getattr(client, "sync_state", None)) or not callable(getattr(client, "upload_batch", None)) or not callable(getattr(client, "fetch_events", None)):
            raise TypeError("Sync client does not implement the required operations.")
        if isinstance(client, MemorySyncClient):
            client.set_installation_id(installation_id)
        self.outbox = outbox
        self.merger = MemoryEventMerger(outbox.memory)
        self.client = client
        self.installation_id = installation_id
        self.batch_size = batch_size
        self.page_size = page_size
        self.max_download_pages = max_download_pages

    @staticmethod
    def _validate_upload_acknowledgement(
        acknowledgement: Any,
        submitted_events: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Validate the complete acknowledgement before mutating local outbox state."""
        if not isinstance(acknowledgement, dict) or set(acknowledgement) != {"accepted", "rejected"}:
            raise SyncClientError("Upload acknowledgement has an invalid shape.")
        accepted = acknowledgement["accepted"]
        rejected = acknowledgement["rejected"]
        if not isinstance(accepted, list) or not isinstance(rejected, list):
            raise SyncClientError("Upload acknowledgement lists are invalid.")

        if not isinstance(submitted_events, list) or not submitted_events:
            raise SyncClientError("Submitted upload batch is invalid.")
        submitted_ids: set[str] = set()
        for item in submitted_events:
            if not isinstance(item, dict):
                raise SyncClientError("Submitted upload batch contains an invalid event.")
            event_id = item.get("event_id")
            if (
                not isinstance(event_id, str)
                or not event_id
                or event_id in submitted_ids
            ):
                raise SyncClientError("Submitted upload batch contains invalid event identities.")
            submitted_ids.add(event_id)

        accepted_ids: set[str] = set()
        accepted_sequences: set[int] = set()
        normalized_accepted = []
        for item in accepted:
            if not isinstance(item, dict) or set(item) != {"event_id", "server_sequence"}:
                raise SyncClientError("Upload acknowledgement is malformed.")
            event_id = item["event_id"]
            sequence = item["server_sequence"]
            if (
                not isinstance(event_id, str)
                or event_id not in submitted_ids
                or event_id in accepted_ids
                or isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or sequence < 1
                or sequence in accepted_sequences
            ):
                raise SyncClientError("Upload acknowledgement does not match the submitted batch.")
            accepted_ids.add(event_id)
            accepted_sequences.add(sequence)
            normalized_accepted.append({"event_id": event_id, "server_sequence": sequence})

        rejected_ids: set[str] = set()
        normalized_rejected = []
        for item in rejected:
            if not isinstance(item, dict) or set(item) != {"event_id", "code"}:
                raise SyncClientError("Upload rejection is malformed.")
            event_id, code = item["event_id"], item["code"]
            if (
                not isinstance(event_id, str)
                or event_id not in submitted_ids
                or event_id in accepted_ids
                or event_id in rejected_ids
                or not isinstance(code, str)
                or not code
                or len(code) > 64
            ):
                raise SyncClientError("Upload rejection does not match the submitted batch.")
            rejected_ids.add(event_id)
            normalized_rejected.append({"event_id": event_id, "code": code})

        if accepted_ids | rejected_ids != submitted_ids:
            raise SyncClientError("Upload acknowledgement omitted one or more submitted events.")
        return normalized_accepted, normalized_rejected

    def run_once(self) -> dict[str, Any]:
        """Perform one bounded explicit sync pass; failures leave local data intact."""
        state = self.client.sync_state()
        cursor = self.outbox.download_cursor(self.installation_id)
        tombstone_cutoff = state["tombstone_through_server_sequence"]
        reconciled_cutoff = self.outbox.reconciled_tombstone_cutoff(self.installation_id)
        if tombstone_cutoff < reconciled_cutoff:
            raise SyncClientError("Hosted tombstone cutoff regressed below the locally confirmed cutoff.")
        if tombstone_cutoff > reconciled_cutoff:
            return {
                "schema_version": state["schema_version"],
                "uploaded": 0,
                "rejected": 0,
                "downloaded": 0,
                "download_cursor": cursor,
                "more_downloads_available": False,
                "quarantined": 0,
                "conflicts": [],
                "tombstone_through_server_sequence": tombstone_cutoff,
                "tombstone_reconciliation_required": True,
            }
        pending = self.outbox.pending(limit=self.batch_size)
        uploaded = 0
        rejected = 0
        if pending:
            acknowledgement = self.client.upload_batch(pending)
            accepted, rejected_items = self._validate_upload_acknowledgement(
                acknowledgement, pending
            )
            self.outbox.mark_uploaded_batch(accepted)
            uploaded = len(accepted)
            rejected = len(rejected_items)

        cursor = self.outbox.download_cursor(self.installation_id)
        downloaded = 0
        more_downloads_available = False
        quarantined = 0
        conflicts = []
        for page_number in range(self.max_download_pages):
            previous_cursor = cursor
            page = self.client.fetch_events(after=cursor, limit=self.page_size)
            page_tombstone_cutoff = page["tombstone_through_server_sequence"]
            if (
                isinstance(page_tombstone_cutoff, bool)
                or not isinstance(page_tombstone_cutoff, int)
                or page_tombstone_cutoff < 0
            ):
                raise SyncClientError("Download page has an invalid tombstone cutoff.")
            if page_tombstone_cutoff < reconciled_cutoff:
                raise SyncClientError("Download page tombstone cutoff regressed.")
            if page_tombstone_cutoff > reconciled_cutoff:
                return {
                    "schema_version": state["schema_version"],
                    "uploaded": uploaded,
                    "rejected": rejected,
                    "downloaded": downloaded,
                    "download_cursor": self.outbox.download_cursor(self.installation_id),
                    "more_downloads_available": False,
                    "quarantined": quarantined,
                    "conflicts": conflicts,
                    "tombstone_through_server_sequence": page_tombstone_cutoff,
                    "tombstone_reconciliation_required": True,
                }
            events = page["events"]
            next_cursor = page["next_cursor"]
            has_more = page["has_more"]
            if events:
                merge_result = self.merger.merge_events(events)
                quarantine_items = merge_result["quarantined"]
                quarantined += len(quarantine_items)
                conflicts.extend(merge_result["conflicts"])
                if quarantine_items:
                    quarantine_sequences = [
                        item["server_sequence"]
                        for item in quarantine_items
                        if item["server_sequence"] is not None
                    ]
                    if not quarantine_sequences:
                        more_downloads_available = True
                        break
                    first_quarantined_sequence = min(quarantine_sequences)
                    valid_prefix = [
                        item for item in events
                        if item["server_sequence"] < first_quarantined_sequence
                    ]
                    if valid_prefix:
                        prefix_cursor = valid_prefix[-1]["server_sequence"]
                        applied = self.outbox.apply_download_batch(
                            self.installation_id,
                            valid_prefix,
                            expected_cursor=cursor,
                            new_cursor=prefix_cursor,
                        )
                        if applied:
                            downloaded += len(valid_prefix)
                        cursor = prefix_cursor
                    more_downloads_available = True
                    break
                applied = self.outbox.apply_download_batch(
                    self.installation_id,
                    events,
                    expected_cursor=cursor,
                    new_cursor=next_cursor,
                )
                if applied:
                    downloaded += len(events)
                cursor = next_cursor
            if not has_more:
                break
            if not events or next_cursor <= previous_cursor:
                raise SyncClientError("Gateway pagination did not advance the download cursor.")
            if page_number + 1 >= self.max_download_pages:
                more_downloads_available = True

        return {
            "schema_version": state["schema_version"],
            "uploaded": uploaded,
            "rejected": rejected,
            "downloaded": downloaded,
            "download_cursor": cursor,
            "more_downloads_available": more_downloads_available,
            "quarantined": quarantined,
            "conflicts": conflicts,
            "tombstone_through_server_sequence": tombstone_cutoff,
            "tombstone_reconciliation_required": False,
        }
