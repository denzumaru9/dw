"""Tests for the idempotent Unified Brain objective lifecycle facade."""
from __future__ import annotations

import hashlib
import json
import unittest

from dw_engine.brain.contracts import EvidenceRecord, Objective
from dw_engine.brain.lifecycle import ObjectiveLifecycle
from dw_engine.brain.objectives import ObjectiveEngine


class MemoryFixture:
    def __init__(self):
        self.events = []
        self.seq = 0

    def append(self, kind, payload):
        self.seq += 1
        self.events.append({"seq": self.seq, "kind": kind, "payload": payload})
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def verify(self):
        return len(self.events)

    def events_page(self, *, after_seq=0, limit=1000):
        return [event for event in self.events if event["seq"] > after_seq][:limit]


def objective(key="goal", depends=(), risk="normal"):
    return Objective(id=key, title=f"Objective {key}", acceptance=("tests",),
                     depends_on=tuple(depends), risk=risk)


def evidence():
    return EvidenceRecord(criterion="tests", source="ci://run/123",
                          sha256="a" * 64, verifier="test-verifier", passed=True)


class ObjectiveLifecycleTests(unittest.TestCase):
    def make_lifecycle(self, memory=None, *, authorize=None):
        memory = memory or MemoryFixture()
        engine = ObjectiveEngine(evidence_verifier=lambda item: True)
        return ObjectiveLifecycle(memory, engine=engine, authorize=authorize), memory

    def test_registration_is_idempotent_and_checkpoints(self):
        brain, memory = self.make_lifecycle()
        first = brain.register(objective(), operation_id="reg-1")
        second = brain.register(objective(), operation_id="reg-1")
        self.assertEqual(first, second)
        self.assertEqual(first["state"], "pending")
        self.assertEqual([e["kind"] for e in memory.events].count("objective_lifecycle_checkpoint"), 1)

    def test_idempotency_key_conflict_rejected(self):
        brain, _ = self.make_lifecycle()
        brain.register(objective(), operation_id="same")
        with self.assertRaisesRegex(ValueError, "different request content"):
            brain.register(objective("other"), operation_id="same")

    def test_dependency_order_and_automatic_lifecycle_checkpoints(self):
        brain, memory = self.make_lifecycle()
        brain.register(objective("base"), operation_id="reg-base")
        brain.register(objective("next", ("base",)), operation_id="reg-next")
        with self.assertRaisesRegex(ValueError, "dependencies are not accepted"):
            brain.activate("next", operation_id="act-next")
        brain.activate("base", operation_id="act-base")
        brain.accept("base", (evidence(),), operation_id="accept-base")
        brain.activate("next", operation_id="act-next")
        self.assertEqual(brain.status()["active"], ["next"])
        self.assertEqual([e["kind"] for e in memory.events].count("objective_lifecycle_checkpoint"), 5)

    def test_authorization_fails_closed_for_high_risk(self):
        brain, _ = self.make_lifecycle()
        brain.register(objective(risk="high"), operation_id="reg-high")
        with self.assertRaises(PermissionError):
            brain.activate("goal", operation_id="activate-high")

    def test_acceptance_requires_verifier_and_evidence(self):
        memory = MemoryFixture()
        brain = ObjectiveLifecycle(memory, engine=ObjectiveEngine(), authorize=lambda op, risk: True)
        brain.register(objective(), operation_id="reg")
        brain.activate("goal", operation_id="act")
        with self.assertRaisesRegex(ValueError, "No trusted evidence verifier"):
            brain.accept("goal", (evidence(),), operation_id="accept")

    def test_restart_restores_state_and_idempotency_ledger(self):
        brain, memory = self.make_lifecycle()
        brain.register(objective(), operation_id="reg")
        brain.activate("goal", operation_id="act")
        restarted = ObjectiveLifecycle(memory, engine=ObjectiveEngine(evidence_verifier=lambda item: True))
        self.assertEqual(restarted.status()["active"], ["goal"])
        self.assertEqual(restarted.activate("goal", operation_id="act"), {
            "objective_id": "goal", "state": "active",
        })
        self.assertEqual(restarted.status()["operation_count"], 2)


    def test_adapter_uses_the_existing_engine_instance(self):
        memory = MemoryFixture()
        engine = ObjectiveEngine(evidence_verifier=lambda item: True)
        lifecycle = ObjectiveLifecycle(memory, engine=engine)
        self.assertIs(lifecycle.engine, engine)

    def test_checkpoint_recovers_operation_if_marker_append_was_interrupted(self):
        lifecycle, memory = self.make_lifecycle()
        expected = lifecycle.register(objective(), operation_id="reg-crash-window")
        # Simulate interruption after the snapshot checkpoint, before the
        # corresponding operation marker is appended.
        memory.events = [
            event for event in memory.events
            if event["kind"] != "objective_lifecycle_operation"
        ]
        restarted = ObjectiveLifecycle(
            memory, engine=ObjectiveEngine(evidence_verifier=lambda item: True),
        )
        self.assertEqual(restarted.register(objective(), operation_id="reg-crash-window"), expected)
        self.assertEqual(restarted.status()["operation_count"], 1)

    def test_conflicting_replay_in_journal_fails_closed(self):
        memory = MemoryFixture()
        brain, _ = self.make_lifecycle(memory)
        brain.register(objective(), operation_id="same")
        # Inject a malformed duplicate operation key into the append-only journal.
        memory.append("objective_lifecycle_operation", {
            "schema": 1, "operation_id": "same", "fingerprint": "different",
            "result": {"objective_id": "goal", "state": "pending"},
        })
        with self.assertRaisesRegex(ValueError, "conflicting content"):
            ObjectiveLifecycle(memory, engine=ObjectiveEngine(evidence_verifier=lambda item: True))


if __name__ == "__main__":
    unittest.main()
