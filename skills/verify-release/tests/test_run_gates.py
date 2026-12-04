"""Deterministic regressions for skills/verify-release/scripts/run_gates.py."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "run_gates.py"


def run_gates(*args, timeout=120):
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True, timeout=timeout)


def make_base(root, env=None):
    base = Path(root) / "base"
    checkout = base / "checkout"
    (checkout / "logs").mkdir(parents=True)
    (base / "hosts").mkdir()
    (checkout / "cwd.txt").write_text("x\n")
    if env is not None:
        (base / "env.json").write_text(json.dumps({"env": env}))
    return base


class RunGatesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="vr-run-gates-test-")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def summary(self, proc):
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_all_pass_and_artifacts(self):
        base = make_base(self.tmp)
        proc = run_gates("--base", str(base),
                         "--gate", "g1=true",
                         "--gate", f"marker=sh -c 'echo hi > {base / 'checkout' / 'marker'}'")
        info = self.summary(proc)
        self.assertEqual(info["status"], "pass")
        self.assertEqual(info["gates"]["g1"]["exit"], 0)
        for name in ("g1", "marker"):
            self.assertTrue((base / "logs" / f"{name}.log").is_file())
            self.assertEqual((base / "logs" / f"{name}.exit").read_text().strip(), "0")
        self.assertEqual((base / "checkout" / "marker").read_text(), "hi\n")

    def test_failure_reported(self):
        base = make_base(self.tmp)
        proc = run_gates("--base", str(base), "--gate", "bad=sh -c 'echo oops >&2; exit 3'")
        self.assertEqual(proc.returncode, 1)
        info = json.loads(proc.stdout)
        self.assertEqual(info["status"], "fail")
        self.assertEqual(info["gates"]["bad"]["exit"], 3)
        self.assertIn("oops", (base / "logs" / "bad.log").read_text())

    def test_timeout_kills_and_marks(self):
        base = make_base(self.tmp)
        started = time.monotonic()
        proc = run_gates("--base", str(base), "--timeout", "1",
                         "--gate", "slow=sh -c 'sleep 30'")
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 10)
        info = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(info["gates"]["slow"]["timed_out"])
        self.assertEqual(info["gates"]["slow"]["exit"], 124)

    def test_missing_binary_recorded(self):
        base = make_base(self.tmp)
        proc = run_gates("--base", str(base), "--gate", "ghost=vr-ghost-binary-that-does-not-exist")
        info = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(info["gates"]["ghost"]["exit"], 127)

    def test_base_env_applied(self):
        base = make_base(self.tmp, env={"GATE_ENV": "hello-from-base"})
        proc = run_gates("--base", str(base),
                         "--gate", "probe=sh -c 'printf %s \"$GATE_ENV\"'")
        info = self.summary(proc)
        self.assertIn("hello-from-base", (base / "logs" / "probe.log").read_text())

    def test_cwd_is_checkout(self):
        base = make_base(self.tmp)
        proc = run_gates("--base", str(base), "--gate", "pwd=sh -c 'basename \"$PWD\"'")
        self.summary(proc)
        self.assertEqual((base / "logs" / "pwd.log").read_text().strip(), "checkout")

    def test_jobs_namespace_and_spec(self):
        base = make_base(self.tmp)
        spec = self.tmp / "spec.json"
        spec.write_text(json.dumps({
            "gates": [{"name": "g1", "command": "true"}],
            "jobs": [{"name": "j1", "command": ["sh", "-c", "true"], "timeout": 60}],
        }))
        proc = run_gates("--base", str(base), "--spec", str(spec))
        info = self.summary(proc)
        self.assertEqual(info["status"], "pass")
        self.assertIn("g1", info["gates"])
        self.assertIn("j1", info["jobs"])
        self.assertEqual(info["jobs"]["j1"]["exit"], 0)

    def test_only_and_skip_filters(self):
        base = make_base(self.tmp)
        common = ["--gate", "a=true", "--gate", "b=true", "--gate", "c=true"]
        proc = run_gates("--base", str(base), *common, "--only", "a")
        info = self.summary(proc)
        self.assertEqual(list(info["gates"]), ["a"])
        proc = run_gates("--base", str(base), *common, "--skip", "a", "--skip", "b")
        info = self.summary(proc)
        self.assertEqual(list(info["gates"]), ["c"])
        proc = run_gates("--base", str(base), *common, "--only", "nope")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--only name not found: nope", proc.stderr)

    def test_duplicate_names_rejected(self):
        base = make_base(self.tmp)
        proc = run_gates("--base", str(base), "--gate", "x=true", "--gate", "x=false")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("duplicate entry name: x", proc.stderr)

    def test_bad_name_rejected(self):
        base = make_base(self.tmp)
        proc = run_gates("--base", str(base), "--gate", "bad/name=true")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("must match", proc.stderr)

    def test_missing_base_rejected(self):
        proc = run_gates("--base", str(self.tmp / "nope"), "--gate", "a=true")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("base directory not found", proc.stderr)

    def test_no_entries_rejected(self):
        base = make_base(self.tmp)
        proc = run_gates("--base", str(base))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("no gates or jobs specified", proc.stderr)

    def test_parallel_speedup(self):
        base = make_base(self.tmp)
        started = time.monotonic()
        proc = run_gates("--base", str(base), "--parallel", "4",
                         "--gate", "s1=sh -c 'sleep 1'",
                         "--gate", "s2=sh -c 'sleep 1'",
                         "--gate", "s3=sh -c 'sleep 1'",
                         "--gate", "s4=sh -c 'sleep 1'")
        elapsed = time.monotonic() - started
        info = self.summary(proc)
        self.assertEqual(info["status"], "pass")
        self.assertLess(elapsed, 3.0, "4x sleep 1 with --parallel 4 should beat serial 4s")

    def test_help(self):
        proc = run_gates("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("usage:", proc.stdout.lower())
        self.assertIn("Example:", proc.stdout)


if __name__ == "__main__":
    unittest.main()
