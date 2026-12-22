from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "services" / "dw-memory-gateway" / "scripts" / "create_installation.py"


class OwnerEnrollmentSeedTests(unittest.TestCase):
    def run_generator(self, output_dir: Path, *args: str) -> None:
        subprocess.run(
            [sys.executable, str(SCRIPT), "--owner-id", "dw-owner", "--installation-id", "dw-owner",
             "--output-dir", str(output_dir), *args],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_rotation_seed_updates_only_the_named_owner_and_never_contains_raw_token(self):
        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory)
            self.run_generator(output_dir, "--replace-existing")
            token = (output_dir / "dw-owner.token").read_text(encoding="utf-8").strip()
            sql = (output_dir / "dw-owner.sql").read_text(encoding="utf-8")
            digest = hashlib.sha256(token.encode("utf-8")).hexdigest()

            self.assertGreaterEqual(len(token.encode("utf-8")), 32)
            self.assertIn("UPDATE dw_installations", sql)
            self.assertIn(f"token_sha256 = '{digest}'", sql)
            self.assertIn("WHERE installation_id = 'dw-owner' AND owner_id = 'dw-owner'", sql)
            self.assertIn("status = 'active', revoked_at = NULL", sql)
            self.assertNotIn(token, sql)
            self.assertEqual(stat.S_IMODE((output_dir / "dw-owner.token").stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((output_dir / "dw-owner.env").stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((output_dir / "dw-owner.sql").stat().st_mode), 0o600)

    def test_default_seed_keeps_new_installation_insert_behavior(self):
        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory)
            self.run_generator(output_dir)
            sql = (output_dir / "dw-owner.sql").read_text(encoding="utf-8")
            self.assertIn("INSERT INTO dw_installations", sql)
            self.assertNotIn("UPDATE dw_installations", sql)


if __name__ == "__main__":
    unittest.main()
