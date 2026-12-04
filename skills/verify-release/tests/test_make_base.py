"""Deterministic regressions for skills/verify-release/scripts/make_base.py."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "make_base.py"


def run_base(*args, timeout=120):
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True, timeout=timeout)


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def make_repo(root, files, with_lock=False):
    repo = Path(root) / "repo"
    repo.mkdir()
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    if with_lock:
        (repo / "package-lock.json").write_text('{"lockfileVersion": 3, "packages": {}}\n')
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "init")
    return repo


class MakeBaseTest(unittest.TestCase):
    def setUp(self):
        if not shutil.which("git"):
            self.skipTest("git unavailable")
        self._tmp = tempfile.TemporaryDirectory(prefix="vr-make-base-test-")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def summary(self, proc):
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_layout_and_summary(self):
        make_repo(self.tmp, {"README.md": "readme\n", "src/app.js": "console.log(1)"})
        proc = run_base("--repo", str(self.tmp / "repo"))
        info = self.summary(proc)
        base = Path(info["base"])
        self.assertIsNone(info["install"])
        self.assertEqual(info["files"], 2)
        self.assertEqual((base / "checkout" / "src" / "app.js").read_text(), "console.log(1)")
        self.assertTrue((base / "run").is_file() and os.access(base / "run", os.X_OK))
        self.assertTrue((base / "env.json").is_file())
        manifest = json.loads((base / "baseline.json").read_text())
        self.assertEqual(manifest["count"], 2)
        self.assertEqual(len(manifest["files"]), 2)
        self.assertTrue((base / "logs").is_dir() and (base / "hosts").is_dir())

    def test_uncommitted_changes_are_included(self):
        make_repo(self.tmp, {"README.md": "before\n"})
        (self.tmp / "repo" / "README.md").write_text("after\n")
        proc = run_base("--repo", str(self.tmp / "repo"))
        info = self.summary(proc)
        self.assertEqual((Path(info["checkout"]) / "README.md").read_text(), "after\n")

    def test_unstaged_deletions_are_excluded(self):
        repo = make_repo(self.tmp, {"README.md": "kept\n", "src/old.js": "old"})
        (repo / "src" / "old.js").unlink()
        proc = run_base("--repo", str(repo))
        info = self.summary(proc)
        self.assertEqual(info["files"], 1)
        checkout = Path(info["checkout"])
        self.assertTrue((checkout / "README.md").exists())
        self.assertFalse((checkout / "src" / "old.js").exists())
        manifest = json.loads((Path(info["base"]) / "baseline.json").read_text())["files"]
        self.assertEqual(set(manifest), {"README.md"})

    def test_tracked_dangling_symlink_is_preserved(self):
        repo = make_repo(self.tmp, {"README.md": "kept\n"})
        (repo / "link").symlink_to("missing-target")
        git(repo, "add", "link")
        git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
            "commit", "-qm", "link")
        proc = run_base("--repo", str(repo))
        info = self.summary(proc)
        self.assertEqual(info["files"], 1)
        self.assertTrue((Path(info["checkout"]) / "link").is_symlink())
        manifest = json.loads((Path(info["base"]) / "baseline.json").read_text())["files"]
        self.assertEqual(set(manifest), {"README.md"})

    def test_untracked_files_default_and_flag(self):
        repo = make_repo(self.tmp, {"README.md": "tracked\n"})
        (repo / "untracked.txt").write_text("untracked\n")
        proc = run_base("--repo", str(repo))
        info = self.summary(proc)
        self.assertFalse((Path(info["checkout"]) / "untracked.txt").exists())
        proc = run_base("--repo", str(repo), "--include-untracked",
                        "--base", str(self.tmp / "base2"))
        info = self.summary(proc)
        self.assertEqual((Path(info["checkout"]) / "untracked.txt").read_text(), "untracked\n")

    def test_baseline_stability_and_drift(self):
        make_repo(self.tmp, {"README.md": "one\n"})
        first = json.loads(run_base("--repo", str(self.tmp / "repo")).stdout)["base"]
        manifest1 = json.loads((Path(first) / "baseline.json").read_text())["files"]
        (self.tmp / "repo" / "README.md").write_text("two\n")
        second = json.loads(run_base("--repo", str(self.tmp / "repo")).stdout)["base"]
        manifest2 = json.loads((Path(second) / "baseline.json").read_text())["files"]
        self.assertNotEqual(manifest1, manifest2)
        self.assertEqual(set(manifest1), set(manifest2))

    def test_env_runner_isolation(self):
        make_repo(self.tmp, {"README.md": "r\n"})
        os.environ["VR_TEST_ENV"] = "parent"
        try:
            proc = run_base("--repo", str(self.tmp / "repo"),
                            "--env", "VR_TEST_ENV=isolated")
            info = self.summary(proc)
            runner = Path(info["base"]) / "run"
            out = subprocess.run([str(runner), "sh", "-c", "printf '%s' \"$VR_TEST_ENV\""],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(out.stdout, "isolated")
            self.assertEqual(os.environ["VR_TEST_ENV"], "parent")
        finally:
            del os.environ["VR_TEST_ENV"]

    def test_non_git_dir_fails(self):
        proc = run_base("--repo", str(self.tmp))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not a Git working tree", proc.stderr)

    def test_install_failure_recorded(self):
        make_repo(self.tmp, {"README.md": "r\n"})
        base = str(self.tmp / "base")
        proc = run_base("--repo", str(self.tmp / "repo"), "--base", base,
                        "--install-cmd", "sh", "-c", "exit 3")
        self.assertEqual(proc.returncode, 1)
        info = json.loads(proc.stdout)
        self.assertEqual(info["install"]["exit"], 3)
        self.assertEqual(Path(info["install"]["exit_file"]).read_text().strip(), "3")
        self.assertTrue(Path(info["install"]["log"]).is_file())

    def test_install_success_marker(self):
        make_repo(self.tmp, {"README.md": "r\n"})
        base = self.tmp / "base"
        proc = run_base("--repo", str(self.tmp / "repo"), "--base", str(base),
                        "--install-cmd", "sh", "-c", f"echo ok > {base / 'checkout' / 'marker'}")
        info = self.summary(proc)
        self.assertEqual(info["install"]["exit"], 0)
        self.assertEqual((base / "checkout" / "marker").read_text(), "ok\n")

    def test_install_flag_without_args_skips_install(self):
        make_repo(self.tmp, {"README.md": "r\n"}, with_lock=True)
        proc = run_base("--repo", str(self.tmp / "repo"), "--install-cmd")
        info = self.summary(proc)
        self.assertIsNone(info["install"])

    def test_install_detection_of_npm_ci(self):
        make_repo(self.tmp, {"README.md": "r\n"}, with_lock=True)
        proc = run_base("--repo", str(self.tmp / "repo"))
        if shutil.which("npm"):
            info = json.loads(proc.stdout)
            self.assertEqual(info["install"]["command"], ["npm", "ci"])
            self.assertEqual(proc.returncode, 1)
        else:
            self.assertEqual(proc.returncode, 2)

    def test_repeat_run_same_base(self):
        make_repo(self.tmp, {"README.md": "r\n"})
        base = str(self.tmp / "base")
        self.assertEqual(run_base("--repo", str(self.tmp / "repo"), "--base", base).returncode, 0)
        proc = run_base("--repo", str(self.tmp / "repo"), "--base", base)
        info = self.summary(proc)
        self.assertEqual(info["files"], 1)

    def test_clean_removes_base(self):
        make_repo(self.tmp, {"README.md": "r\n"})
        proc = run_base("--repo", str(self.tmp / "repo"), "--clean")
        info = self.summary(proc)
        self.assertFalse(Path(info["base"]).exists())

    def test_help(self):
        proc = run_base("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("usage:", proc.stdout.lower())
        self.assertIn("Example:", proc.stdout)


if __name__ == "__main__":
    unittest.main()
