"""Two-job acceptance for authenticated D1 task-ledger snapshot continuity.

Job one writes a synthetic, non-production task snapshot through the normal
MemorySyncClient. Job two runs on a fresh GitHub-hosted runner, fetches that
snapshot through a separate HTTPS request, and restores it into a new SQLite
ledger. Only a dedicated acceptance installation may be configured here.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

# Executing a file under scripts/ puts that directory, not the repository
# root, at sys.path[0]. Add the checkout root so dw_engine imports work in CI.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from dw_engine.memory_sync_client import MemorySyncClient, SyncHTTPError
from dw_engine.task_ledger import TaskLedger


def configuration() -> MemorySyncClient:
    endpoint = os.environ.get("DW_ACCEPTANCE_GATEWAY_URL", "")
    installation_id = os.environ.get("DW_ACCEPTANCE_INSTALLATION_ID", "")
    token = os.environ.get("DW_ACCEPTANCE_INSTALLATION_TOKEN", "")
    if not endpoint or not installation_id or not token:
        raise SystemExit("Dedicated cross-job acceptance credentials are not configured.")
    if installation_id == "dw-owner":
        raise SystemExit("Cross-job acceptance refuses the production owner installation; configure a dedicated acceptance installation.")
    return MemorySyncClient(endpoint, token, installation_id=installation_id, timeout=15, max_attempts=2)


def identity() -> tuple[str, str]:
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    if not re.fullmatch(r"[0-9]{1,20}", run_id) or not re.fullmatch(r"[0-9]{1,4}", attempt):
        raise SystemExit("GitHub run identity is invalid.")
    marker = f"{run_id}-{attempt}"
    return f"dw-ci-{marker}", f"dw-ci-idem-{marker}"


def write_snapshot() -> None:
    client = configuration()
    task_id, idempotency_key = identity()
    # Reuse the dedicated acceptance installation safely across workflow runs.
    # The workflow concurrency group serializes writers; compare-and-swap against
    # the latest stored version instead of assuming the installation is empty.
    current = client.load_task_ledger_snapshot()
    expected_version = current["snapshot_version"] if current else 0

    with tempfile.TemporaryDirectory(prefix="dw-cross-job-write-") as directory:
        ledger = TaskLedger(Path(directory) / "task-ledger.sqlite3")
        ledger.register(task_id, idempotency_key, risk="low", max_attempts=1)
        started = ledger.start(task_id)
        if started["status"] != "running":
            raise SystemExit("Synthetic acceptance task did not enter running state.")
        evidence = f"cross-job-acceptance:{task_id}"
        completed = ledger.complete(task_id, evidence)
        if completed["status"] != "completed":
            raise SystemExit("Synthetic acceptance task did not complete.")
        acknowledgement = client.save_task_ledger_snapshot(
            ledger.export_snapshot(), expected_version=expected_version
        )

    output = os.environ.get("GITHUB_OUTPUT")
    if not output:
        raise SystemExit("GitHub output channel is unavailable.")
    with open(output, "a", encoding="utf-8") as stream:
        stream.write(f"snapshot_version={acknowledgement['snapshot_version']}\n")
        stream.write(f"task_id={task_id}\n")
        stream.write(f"evidence_ref={evidence}\n")
    print("PASS: synthetic task snapshot persisted to the dedicated D1 acceptance installation.")
    print(f"snapshot_version={acknowledgement['snapshot_version']}")


def restore_snapshot(expected_version: int) -> None:
    client = configuration()
    task_id, _ = identity()
    saved = client.load_task_ledger_snapshot()
    if not saved:
        raise SystemExit("No D1 task-ledger snapshot was found by the second job.")
    if saved["snapshot_version"] != expected_version:
        raise SystemExit("D1 snapshot version does not match the first job output.")

    matching = [
        item for item in saved["payload"].get("tasks", [])
        if isinstance(item, dict) and item.get("task_id") == task_id
    ]
    if len(matching) != 1:
        raise SystemExit("The first job's synthetic task is missing or duplicated.")
    source = matching[0]
    if source.get("status") != "completed" or source.get("evidence_ref") != f"cross-job-acceptance:{task_id}":
        raise SystemExit("Persisted task status or evidence does not match the first job.")

    with tempfile.TemporaryDirectory(prefix="dw-cross-job-restore-") as directory:
        fresh = TaskLedger(Path(directory) / "fresh-task-ledger.sqlite3")
        result = fresh.restore_snapshot(saved["payload"])
        restored = fresh.get(task_id)
        if result["restored"] < 1 or result["interrupted"] != 0:
            raise SystemExit("Fresh runner did not restore the expected task ledger cleanly.")
        if not restored or restored["status"] != "completed":
            raise SystemExit("Restored task status is not completed.")
        if restored["evidence_ref"] != f"cross-job-acceptance:{task_id}":
            raise SystemExit("Restored completion evidence does not match.")
        if restored["attempts"] != 1:
            raise SystemExit("Restored retry/attempt count does not match.")

    print("PASS: separate GitHub Actions job fetched D1 snapshot and restored it into a fresh SQLite ledger.")
    print(f"snapshot_version={saved['snapshot_version']}")
    print("task_status=completed")
    print("evidence_preserved=true")
    print("attempts_preserved=true")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("write", "restore"))
    parser.add_argument("--expected-version", type=int)
    args = parser.parse_args()
    if args.mode == "write":
        write_snapshot()
    else:
        if args.expected_version is None or args.expected_version < 1:
            parser.error("restore mode requires --expected-version >= 1")
        restore_snapshot(args.expected_version)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SyncHTTPError as exc:
        # Only allowlisted error codes and a validated request ID are exposed.
        # Response bodies, authorization headers, and arbitrary metadata stay private.
        details = [f"HTTP {exc.status_code}"]
        if exc.error_code:
            details.append(f"code={exc.error_code}")
        if exc.request_method and exc.request_path:
            details.append(f"request={exc.request_method} {exc.request_path}")
        if exc.request_id:
            details.append(f"request_id={exc.request_id}")
        if exc.edge_ray:
            details.append(f"cf_ray={exc.edge_ray}")
        if exc.server:
            details.append(f"server={exc.server}")
        if exc.content_type:
            details.append(f"content_type={exc.content_type}")
        if exc.cf_mitigated:
            details.append("cf_mitigated=challenge")
        print("FAIL: memory gateway returned " + " ".join(details) + ".", file=sys.stderr)
        raise SystemExit(1)
    except Exception as exc:
        # Never print exception text: transport and configuration failures must
        # not leak credential-bearing URLs, headers, or response content.
        print(f"FAIL: cross-job snapshot acceptance ({type(exc).__name__}).", file=sys.stderr)
        raise SystemExit(1)
