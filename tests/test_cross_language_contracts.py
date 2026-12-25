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
    migrations = sorted(migrations_dir.glob("[0-9][0-9][0-9]_*.sql"))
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

    def test_latest_d1_event_constraint_covers_every_contract_event(self):
        sql_types = _sql_event_types(ROOT / "services/dw-memory-gateway/migrations")
        self.assertEqual(set(LOCAL_FIELDS), sql_types)


if __name__ == "__main__":
    unittest.main()
