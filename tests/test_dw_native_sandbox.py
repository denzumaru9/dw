"""Tests for fail-closed isolated execution and experiment evidence."""
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from dw_engine.native_sandbox import (
    SandboxError, SandboxLimits, SandboxResult, SandboxUnavailable,
    run_isolated_python,
)
from dw_engine.native_experiments import run_debug_experiment


class NativeSandboxTests(unittest.TestCase):
    def test_shell_commands_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(SandboxError):
                run_isolated_python(["sh", "-c", "echo unsafe"], Path(directory))

    def test_missing_all_isolation_backends_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("dw_engine.native_sandbox.shutil.which", side_effect=lambda name: "/usr/bin/python3" if name == "python3" else None):
                with self.assertRaises(SandboxUnavailable):
                    run_isolated_python(["python3", "-I", "-c", "print(1)"], Path(directory))

    def test_docker_fallback_is_hardened_and_never_uses_host_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            def fake_run(args, **kwargs):
                kwargs['stdout'].write(b'docker-ok')
                kwargs['stderr'].write(b'')
                return SimpleNamespace(returncode=0)

            def which(name):
                return {'python3': '/usr/bin/python3', 'docker': '/usr/bin/docker'}.get(name)

            with patch('dw_engine.native_sandbox.shutil.which', side_effect=which), patch(
                'dw_engine.native_sandbox.subprocess.run', side_effect=fake_run
            ) as run_mock:
                result = run_isolated_python(['python3', '-I', '-c', "print('docker-ok')"], Path(directory))
            self.assertEqual(result.status, 'passed')
            self.assertEqual(result.backend, 'docker_seccomp_network_none_readonly_nonroot')
            args = run_mock.call_args.args[0]
            for required in ('--network=none', '--read-only', '--cap-drop=ALL',
                             '--security-opt=no-new-privileges:true', '--pids-limit',
                             '--memory', '--memory-swap', '--user=65534:65534',
                             '--mount', '--pull=never'):
                self.assertIn(required, args)
            self.assertIn('python:3.12.16-slim', args)
            self.assertFalse(run_mock.call_args.kwargs.get('preexec_fn'))

    def test_bubblewrap_namespace_denial_falls_back_to_docker(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            def fake_run(args, **kwargs):
                calls.append(args)
                if args[0].endswith('bwrap'):
                    kwargs['stdout'].write(b'')
                    kwargs['stderr'].write(b'bwrap: Creating new namespace failed: Operation not permitted')
                    return SimpleNamespace(returncode=1)
                kwargs['stdout'].write(b'fallback-ok')
                kwargs['stderr'].write(b'')
                return SimpleNamespace(returncode=0)
            def which(name):
                return {'python3': '/usr/bin/python3', 'bwrap': '/usr/bin/bwrap', 'docker': '/usr/bin/docker'}.get(name)
            with patch('dw_engine.native_sandbox.shutil.which', side_effect=which), patch(
                'dw_engine.native_sandbox.subprocess.run', side_effect=fake_run
            ):
                result = run_isolated_python(['python3', '-I', '-c', "print('fallback-ok')"], Path(directory))
            self.assertEqual(result.status, 'passed')
            self.assertEqual(result.stdout, 'fallback-ok')
            self.assertEqual(result.backend, 'docker_seccomp_network_none_readonly_nonroot')
            self.assertEqual(len(calls), 2)
    def test_execution_uses_isolated_namespaces_and_bounded_output(self):
        with tempfile.TemporaryDirectory() as directory:
            def fake_run(args, **kwargs):
                kwargs["stdout"].write(b"ok")
                kwargs["stderr"].write(b"")
                return SimpleNamespace(returncode=0)
            fake_run_mock = Mock(side_effect=fake_run)

            def which(name):
                return "/usr/bin/python3" if name == "python3" else ("/usr/bin/bwrap" if name == "bwrap" else None)

            with patch("dw_engine.native_sandbox.shutil.which", side_effect=which), patch(
                "dw_engine.native_sandbox.subprocess.run", fake_run_mock
            ):
                result = run_isolated_python(
                    ["python3", "-I", "-c", "print('ok')"], Path(directory),
                    limits=SandboxLimits(timeout_seconds=5, output_bytes=1024),
                )
            self.assertEqual(result.status, "passed")
            self.assertEqual(result.stdout, "ok")
            invocation = fake_run_mock.call_args
            self.assertNotIn("--unshare-all", invocation.args[0])
            for namespace in ("--unshare-user", "--unshare-pid", "--unshare-net", "--unshare-ipc", "--unshare-uts"):
                self.assertIn(namespace, invocation.args[0])
            self.assertIn("--cap-drop", invocation.args[0])
            self.assertEqual(invocation.kwargs["stdin"], subprocess.DEVNULL)
            self.assertTrue(invocation.kwargs["close_fds"])
            self.assertNotIn("DW_INFERWAY_API_KEY", invocation.kwargs["env"])

    @unittest.skipUnless(shutil.which("bwrap"), "bubblewrap is not installed")
    def test_real_bubblewrap_backend_runs_without_host_home_or_etc(self):
        # Use the real sandbox invocation itself as the capability probe. A
        # separate probe can pass while a subsequent namespace allocation is
        # denied by transient runner limits. Skip only the explicit namespace
        # denial; every other sandbox failure remains a test failure.
        with tempfile.TemporaryDirectory() as directory:
            Path(directory).chmod(0o755)
            (Path(directory) / "solution.py").write_text("VALUE = 42\n", encoding="utf-8")
            script = (
                "import os, sys; from pathlib import Path; "
                "assert os.getuid() != 0; "
                "assert Path('/workspace').is_dir(); "
                "assert 'solution.py' in __import__('os').listdir('/workspace'); "
                "sys.path.insert(0, '/workspace'); import solution; "
                "assert solution.VALUE == 42; print('sandbox-ok')"
            )
            try:
                result = run_isolated_python(
                    ["python3", "-I", "-c", script], Path(directory),
                )
            except SandboxUnavailable as exc:
                # The dedicated native-engineering workflow preloads the image
                # and must exercise this path. Other repository workflows may
                # install bubblewrap but intentionally do not provision Docker.
                if "No such image" in str(exc):
                    self.skipTest("Docker sandbox image is not provisioned in this workflow")
                raise
            stderr = result.stderr.decode("utf-8", errors="replace") if isinstance(result.stderr, bytes) else str(result.stderr)
            namespace_denied = (
                "Creating new namespace failed: Resource temporarily unavailable" in stderr
                or "Creating new namespace failed: Operation not permitted" in stderr
            )
            if result.status != "passed" and namespace_denied and not shutil.which("docker"):
                self.skipTest("runner denies bubblewrap and has no Docker sandbox runtime")
            self.assertEqual(result.status, "passed", stderr)
            self.assertIn("sandbox-ok", result.stdout)

    def test_symlink_workspace_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            actual = root / "actual"
            actual.mkdir()
            link = root / "link"
            link.symlink_to(actual, target_is_directory=True)
            with self.assertRaises(SandboxError):
                run_isolated_python(["python3", "-I", "-c", "pass"], link)


class NativeExperimentTests(unittest.TestCase):
    def test_experiment_persists_hash_bound_logs_without_applying_patch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / "workspace"
            evidence = root / "evidence"
            workspace.mkdir()
            fake = SandboxResult(
                "failed", 1, False, "assertion failed", "traceback",
                0.125, "bubblewrap_test_backend", SandboxLimits().to_dict() if hasattr(SandboxLimits(), "to_dict") else {
                    "timeout_seconds": 20, "memory_bytes": 536870912, "output_bytes": 1000000,
                    "file_bytes": 8000000, "process_count": 16,
                },
            )
            with patch("dw_engine.native_experiments.run_isolated_python", return_value=fake):
                result = run_debug_experiment(
                    "debug-1", "a" * 40, ["python3", "-I", "-m", "unittest"],
                    workspace, evidence,
                )
            path = Path(result["evidence_path"])
            payload = json.loads(path.read_text())
            self.assertEqual(payload["record"]["status"], "failed")
            self.assertEqual(payload["record"]["stdout_sha256"], hashlib.sha256(b"assertion failed").hexdigest())
            self.assertFalse(payload["patch_applied"])
            self.assertEqual(payload["evidence_trust"], "local_sandbox_observation_not_external_attestation")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
