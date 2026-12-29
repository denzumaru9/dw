"""Acceptance test for Owner-priority work through the DW Brain orchestration boundary."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.brain.contracts import CapabilityDescriptor
from dw_engine.brain.governance import AuthorityPolicy
from dw_engine.brain.orchestration import CapabilityOrchestrator
from dw_engine.brain.registry import CapabilityRegistry
from dw_engine.runtime import Runtime, RuntimeConfig


class OwnerOrchestrationAcceptanceTests(unittest.TestCase):
    def test_owner_research_request_runs_only_through_bound_capability_and_zero_cost_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "workspace"
            root.mkdir()
            (root / "README.md").write_text("# isolated acceptance fixture\n", encoding="utf-8")
            runtime = Runtime(RuntimeConfig(root, Path(directory) / "memory.sqlite3"))
            registry = CapabilityRegistry()
            registry.register(CapabilityDescriptor(
                "internet_research", "research", ("search_public_information",),
            ))
            orchestrator = CapabilityOrchestrator(registry, AuthorityPolicy("fixture/target"))
            orchestrator.bind(
                "internet_research", "search_public_information",
                lambda query, limit=5: {
                    "query": query,
                    "results": [{"title": "Official docs fixture", "url": "https://example.invalid/docs"}][:limit],
                    "source": "bound-test-adapter",
                },
            )

            unauthenticated = orchestrator.invoke_owner_request(
                "internet_research", "search_public_information",
                owner_authenticated=False, query="compatible learning module",
            )
            self.assertFalse(unauthenticated.success)

            result = orchestrator.invoke_owner_request(
                "internet_research", "search_public_information",
                owner_authenticated=True, query="compatible learning module", limit=1,
            )
            self.assertTrue(result.success, result.reason)
            self.assertEqual(result.priority, 100)
            self.assertEqual(result.output["source"], "bound-test-adapter")
            self.assertEqual(len(result.output["results"]), 1)

            paid = orchestrator.invoke_owner_request(
                "internet_research", "search_public_information",
                owner_authenticated=True, estimated_cost=0.01,
                query="must remain blocked",
            )
            self.assertFalse(paid.success)
            self.assertEqual(paid.priority, 0)
            self.assertGreater(runtime.memory.verify(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
