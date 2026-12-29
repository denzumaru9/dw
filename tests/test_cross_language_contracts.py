"""Cross-language contract checks for the DW hosted-memory boundary."""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

from dw_engine.memory_sync_contracts import _EVENT_FIELDS as LOCAL_FIELDS, CURRENT_SCHEMA_VERSION as LOCAL_VERSION

ROOT = Path(__file__).resolve().parents[1]


def _python_fields(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "_EVENT_FIELDS"
            for target in node.targets
        ):
            return {key: set(value) for key, value in ast.literal_eval(node.value).items()}
    raise AssertionError(f"_EVENT_FIELDS not found in {path}")


def _typescript_fields(path: Path):
    source = path.read_text(encoding="utf-8")
    union = re.search(r"export type EventType\s*=([\s\S]*?);", source)
    if not union:
        raise AssertionError("TypeScript EventType union is missing")
    event_types = set(re.findall(r'"([a-z_]+)"', union.group(1)))
    mapping = re.search(r"const allowedFields:[\s\S]*?=\s*\{([\s\S]*?)\n\};", source)
    if not mapping:
        raise AssertionError("TypeScript allowedFields map is missing")
    fields = {}
    for event_type, raw in re.findall(r'([a-z_]+)\s*:\s*new Set\(\[([\s\S]*?)\]\)', mapping.group(1)):
        fields[event_type] = set(re.findall(r'"([a-z_]+)"', raw))
    if set(fields) != event_types:
        raise AssertionError(f"TypeScript event union/map mismatch: {event_types ^ set(fields)}")
    return fields


def _sql_event_types(migrations_dir: Path):
    migrations = sorted(migrations_dir.glob("*.sql"))
    if not migrations:
        raise AssertionError("No hosted memory SQL migrations found")
    checks = []
    for migration in migrations:
        source = migration.read_text(encoding="utf-8")
        checks.extend(re.findall(
            r"CHECK\s*\(\s*event_type\s+IN\s*\(([^)]*)\)\s*\)",
            source, re.IGNORECASE | re.DOTALL,
        ))
    if not checks:
        raise AssertionError("No SQL event_type CHECK constraint found")
    return set(re.findall(r"'([a-z_]+)'", checks[-1]))


class HostedMemoryContractParityTests(unittest.TestCase):
    def test_python_service_and_worker_event_fields_are_identical(self):
        service_fields = _python_fields(
            ROOT / "services/dw-memory-service/dw_memory_service/contracts.py"
        )
        worker_fields = _typescript_fields(
            ROOT / "services/dw-memory-gateway/src/contracts.ts"
        )
        self.assertEqual(LOCAL_FIELDS, service_fields)
        self.assertEqual(LOCAL_FIELDS, worker_fields)

    def test_schema_versions_are_identical(self):
        service_source = (ROOT / "services/dw-memory-service/dw_memory_service/contracts.py").read_text(encoding="utf-8")
        worker_source = (ROOT / "services/dw-memory-gateway/src/contracts.ts").read_text(encoding="utf-8")
        service_version = int(re.search(r"CURRENT_SCHEMA_VERSION\s*=\s*(\d+)", service_source).group(1))
        worker_version = int(re.search(r"CURRENT_SCHEMA_VERSION\s*=\s*(\d+)", worker_source).group(1))
        self.assertEqual(LOCAL_VERSION, service_version)
        self.assertEqual(LOCAL_VERSION, worker_version)

    def test_latest_postgres_event_constraint_covers_every_contract_event(self):
        sql_types = _sql_event_types(ROOT / "services/dw-memory-service/migrations")
        self.assertEqual(set(LOCAL_FIELDS), sql_types)


    def test_android_and_runner_routes_match_gateway_routes(self):
        worker = (ROOT / "services/dw-memory-gateway/src/worker.ts").read_text(encoding="utf-8")
        android = (ROOT / "android/app/src/main/java/id/dw/terminal/TerminalApi.kt").read_text(encoding="utf-8")
        runner = (ROOT / "dw_engine/terminal_runner.py").read_text(encoding="utf-8")
        worker_paths = set(re.findall(r'"(/v1/terminal/[^"]+)"', worker))
        android_paths = {
            path.split("?", 1)[0]
            for path in re.findall(r'"(/v1/terminal/[^"]+)"', android)
        }
        runner_paths = {path.split("?", 1)[0] for path in re.findall(r'"(/v1/terminal/[^"]+)"', runner)}
        self.assertTrue(android_paths)
        self.assertTrue(runner_paths)
        self.assertLessEqual(android_paths, worker_paths)
        self.assertLessEqual(runner_paths, worker_paths)

    def test_android_memory_sync_routes_match_gateway_and_python_client(self):
        android = (ROOT / "android/app/src/main/java/id/dw/terminal/TerminalApi.kt").read_text(encoding="utf-8")
        worker = (ROOT / "services/dw-memory-gateway/src/worker.ts").read_text(encoding="utf-8")
        client = (ROOT / "dw_engine/memory_sync_client.py").read_text(encoding="utf-8")
        for route in ("/v1/memory/sync-state", "/v1/memory/events:batch", "/v1/memory/events"):
            self.assertIn(route, android)
            self.assertIn(route, worker)
            self.assertIn(route, client)
    def test_terminal_hmac_canonical_fields_and_owner_identity_match(self):
        android = (ROOT / "android/app/src/main/java/id/dw/terminal/TerminalApi.kt").read_text(encoding="utf-8")
        runner = (ROOT / "dw_engine/terminal_runner.py").read_text(encoding="utf-8")
        signing = (ROOT / "services/dw-memory-gateway/src/signing.ts").read_text(encoding="utf-8")
        owner_doc = (ROOT / "docs/DW_TERMINAL_OWNER_LOGIN.md").read_text(encoding="utf-8")
        self.assertIn("method.upper(), path, timestamp, nonce, digest, installation_id, key_id", runner)
        self.assertIn("method.uppercase(), path, timestamp, nonce, digest, installationId, keyId", android)
        start = signing.index("export function canonicalGatewayRequest")
        end = signing.index("async function importSigningKey", start)
        canonical_body = signing[start:end]
        ordered = ["input.method.toUpperCase()", "input.pathAndQuery", "input.timestamp", "input.nonce", "input.bodyDigest", "input.installationId", "input.keyId"]
        positions = [canonical_body.index(item) for item in ordered]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('installationId = "dw-owner"', android)
        self.assertIn("exact existing `dw-owner` row", owner_doc)

    def test_terminal_workflow_secrets_and_activation_are_documented(self):
        workflow = (ROOT / ".github/workflows/dw-terminal-runner.yml").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        runner = (ROOT / "dw_engine/terminal_runner.py").read_text(encoding="utf-8")
        self.assertIn("repository_dispatch:", workflow)
        self.assertIn("dw-terminal-mailbox-message", workflow)
        self.assertNotIn("workflow_dispatch:", workflow)
        self.assertNotIn("schedule:", workflow)
        self.assertNotIn("if: false", workflow)
        self.assertIn("Event-driven only", workflow)
        self.assertIn("repository_dispatch", workflow)
        self.assertIn("Terminal Runner remains active and event-driven", readme)
        self.assertIn("no schedule or unattended polling", readme)
        for name in (
            "DW_TERMINAL_GATEWAY_URL",
            "DW_TERMINAL_INSTALLATION_ID",
            "DW_TERMINAL_INSTALLATION_TOKEN",
        ):
            self.assertIn("secrets." + name, workflow)
            self.assertIn('os.environ.get("' + name + '"', runner)

    def test_latest_d1_event_constraint_covers_every_contract_event(self):
        sql_types = _sql_event_types(ROOT / "services/dw-memory-gateway/migrations")
        self.assertEqual(set(LOCAL_FIELDS), sql_types)


if __name__ == "__main__":
    unittest.main()
