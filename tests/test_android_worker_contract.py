"""Cross-check the Android Terminal client against the checked-in Worker API contract.

The Worker runtime's Vitest suite performs signed request/response integration tests;
these checks prevent Android from drifting away from the deployed route/signature contract.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / "android/app/src/main/java/id/dw/terminal/TerminalApi.kt"
WORKER = ROOT / "services/dw-memory-gateway/src/worker.ts"
SIGNING = ROOT / "services/dw-memory-gateway/src/signing.ts"
MAIN_ACTIVITY = ROOT / "android/app/src/main/java/id/dw/terminal/MainActivity.kt"
WORKSPACE_GRANTS = ROOT / "android/app/src/main/java/id/dw/terminal/core/workspace/OwnerWorkspaceGrantManager.kt"
CAPABILITY_POLICY = ROOT / "android/app/src/main/java/id/dw/terminal/core/policy/CapabilityPolicy.kt"


class AndroidWorkerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.android = ANDROID.read_text(encoding="utf-8")
        cls.worker = WORKER.read_text(encoding="utf-8")
        cls.signing = SIGNING.read_text(encoding="utf-8")
        cls.main_activity = MAIN_ACTIVITY.read_text(encoding="utf-8")
        cls.workspace_grants = WORKSPACE_GRANTS.read_text(encoding="utf-8")
        cls.capability_policy = CAPABILITY_POLICY.read_text(encoding="utf-8")

    def test_every_android_terminal_route_is_present_in_worker(self):
        routes = {
            "/v1/installations/enroll",
            "/v1/installations",
            "/v1/installations/revoke",
            "/v1/memory/sync-state",
            "/v1/memory/events:batch",
            "/v1/memory/events",
            "/v1/research/search",
            "/v1/terminal/messages",
            "/v1/terminal/history",
            "/v1/terminal/runner/claim",
            "/v1/terminal/runner/reply",
            "/v1/terminal/stream",
        }
        for route in sorted(routes):
            with self.subTest(route=route):
                self.assertIn(route, self.android)
                self.assertIn(route, self.worker)

    def test_android_and_worker_use_the_same_hmac_canonical_field_order(self):
        android_canonical = re.search(
            r'listOf\(method\.uppercase\(\),\s*path,\s*timestamp,\s*nonce,\s*digest,\s*signingInstallationId,\s*keyId\)\.joinToString\("\\n"\)',
            self.android,
        )
        worker_canonical = re.search(
            r'input\.method\.toUpperCase\(\),\s*input\.pathAndQuery,\s*input\.timestamp,\s*input\.nonce,\s*input\.bodyDigest,\s*input\.installationId,\s*input\.keyId',
            self.signing,
        )
        self.assertIsNotNone(android_canonical, "Android HMAC canonical fields/order changed.")
        self.assertIsNotNone(worker_canonical, "Worker HMAC canonical fields/order changed.")
        self.assertIn('private val keyId = "installation-v1"', self.android)
        self.assertIn('const KEY_ID = "installation-v1"', self.worker)

    def test_android_client_targets_the_owner_dw_worker_over_https(self):
        self.assertIn(
            'DW_TERMINAL_ORIGIN = "https://dw-memory-worker.denzumaru.workers.dev"',
            self.android,
        )
        self.assertIn('require(parsed.scheme == "https")', self.android)



    def test_owner_logout_revokes_workspace_grants_before_clearing_session(self):
        logout = self.main_activity.index('Text("Keluar")')
        revoke = self.main_activity.index("workspaceGrantManager?.revokeAll()", logout)
        clear_session = self.main_activity.index("TokenVault.clear(context)", logout)
        self.assertLess(revoke, clear_session)

    def test_workspace_grant_intent_is_durable_before_os_permission_is_taken(self):
        start = self.workspace_grants.index("fun addExactReadGrant")
        end = self.workspace_grants.index("\n    }", start) + len("\n    }")
        grant = self.workspace_grants[start:end]
        self.assertLess(grant.index("saveUris(grants)"), grant.index("resolver.takePersistableUriPermission"))
        self.assertIn("exactGrantedUris()", grant)
        self.assertIn("saveUris(previousGrants)", grant)
        self.assertIn("fun revokeAll()", self.workspace_grants)


    def test_repository_tree_grant_is_owner_scoped_encrypted_and_recoverable(self):
        self.assertIn("DocumentsContract.isTreeUri(uri)", self.workspace_grants)
        self.assertIn('PhoneCoreGovernance.requireAllowed("workspace.owner", "grant_repository_root")', self.workspace_grants)
        start = self.workspace_grants.index("fun setRepositoryRootGrant")
        end = self.workspace_grants.index("\n    }", start) + len("\n    }")
        grant = self.workspace_grants[start:end]
        self.assertLess(grant.index("saveRootUri(uri.toString())"), grant.index("resolver.takePersistableUriPermission"))
        self.assertIn("fun repositoryRootUri()", self.workspace_grants)
        self.assertIn("rootRecovered", self.workspace_grants)
        self.assertIn("FLAG_GRANT_WRITE_URI_PERMISSION", self.workspace_grants)
        self.assertIn("requestedFlags = grantedFlags", self.workspace_grants)
        self.assertIn("requestedFlags and readFlag != 0", self.workspace_grants)
        self.assertIn("rootWritable", self.workspace_grants)
        self.assertIn("saveRootUri(null)", self.workspace_grants)
        self.assertIn('"grant_repository_root"', self.capability_policy)
        self.assertIn("OwnerWorkspaceTreeContract()", self.main_activity)
        self.assertIn("Pilih root repository workspace", self.main_activity)

    def test_client_bug_diagnostics_never_persist_raw_exception_messages(self):
        start = self.main_activity.index("    fun recordBug(")
        end = self.main_activity.index("\n    }", start) + len("\n    }")
        recorder = self.main_activity[start:end]
        self.assertIn("safeArea", recorder)
        self.assertIn("safeType", recorder)
        self.assertNotIn("error.message", recorder)
        self.assertNotIn("error.toString()", recorder)

    def test_android_validates_server_cursors_and_event_acknowledgements(self):
        for marker in (
            "Memory sync acknowledgement does not match submitted events.",
            "Memory sync acknowledgement omitted submitted events.",
            "DW Terminal returned an invalid history cursor.",
            "DW Terminal returned unordered history messages.",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.android)


if __name__ == "__main__":
    unittest.main()
