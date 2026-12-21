"""Exercise the actual installer, helper and Git hook in disposable repositories."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]


class KnowYourDiffTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name).resolve() / "the developer's repo"
        self.repo.mkdir()
        self.hooks = self.repo / ".git/hooks"
        self.marker = self.repo / ".git/kyd.pass"
        self.code = self.repo / "price.py"
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="Quiz Test", GIT_AUTHOR_EMAIL="quiz@example.invalid",
                        GIT_COMMITTER_NAME="Quiz Test", GIT_COMMITTER_EMAIL="quiz@example.invalid")
        self.run_cmd("git", "init", "--quiet", "--template=", "-b", "main")

    def run_cmd(self, *args, fail=False):
        result = subprocess.run(args, cwd=self.repo, env=self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode != 0, fail, f"{args}: {result.stdout}")
        return result.stdout

    def setup_quiz(self, *args, **kwargs):
        return self.run_cmd(sys.executable, "-I", SOURCE / "install.py", self.repo, *args, **kwargs)

    def quiz(self, *args, **kwargs):
        return self.run_cmd(sys.executable, "-I", self.hooks / "kyd.py", *args, **kwargs)

    def stage(self, text):
        self.code.write_text(text)
        self.run_cmd("git", "add", "--", self.code)

    def commit(self, *args, **kwargs):
        return self.run_cmd("git", "commit", "-qm", "test fixture", *args, **kwargs)

    def review_id(self):
        return self.quiz("review").splitlines()[0].split()[-1]

    def test_initial_commit_and_partial_staging(self):
        self.setup_quiz()
        self.stage("price = 7\n")
        self.code.write_text("price = 17\n")
        blocked = self.commit(fail=True)
        self.assertIn("Know Your Diff blocked", blocked)
        self.assertIn("$kyd in Codex or /kyd in Claude Code", blocked)
        review = self.quiz("review")
        self.assertIn("+price = 7", review)
        self.assertNotIn("price = 17", review)
        self.quiz("pass", review.splitlines()[0].split()[-1])
        self.assertIn("Know Your Diff blocked", self.commit("-a", fail=True))
        self.commit()
        self.assertEqual(self.run_cmd("git", "show", "HEAD:price.py"), "price = 7\n")
        self.assertEqual(self.code.read_text(), "price = 17\n")
        self.assertIn("No staged changes", self.quiz("review"))

    def test_changed_during_and_after_quiz(self):
        self.stage("base\n")
        self.commit()
        self.setup_quiz()
        self.stage("first\n")
        first = self.review_id()
        self.stage("second\n")
        self.assertIn("changed", self.quiz("pass", first, fail=True))
        self.assertFalse(self.marker.exists())
        self.quiz("pass", self.review_id())
        self.assertEqual(self.marker.stat().st_mode & 0o077, 0)
        self.stage("third\n")
        self.assertIn("Know Your Diff blocked", self.commit(fail=True))
        self.quiz("pass", self.review_id())
        self.commit()

    def test_same_proposed_tree_different_parent(self):
        self.stage("base\n")
        self.commit()
        self.setup_quiz()
        self.stage("new\n")
        old = self.review_id()
        self.quiz("pass", old)
        self.run_cmd("git", "restore", "--staged", "--", self.code)
        self.commit("--allow-empty")
        self.run_cmd("git", "add", "--", self.code)
        self.assertNotEqual(old, self.review_id())
        self.assertIn("Know Your Diff blocked", self.commit(fail=True))

    def test_install_is_local_repeatable_and_reversible(self):
        settings = self.repo / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text('{"permissions":{"allow":[]}}\n')
        config = self.repo / ".git/config"
        before = config.read_bytes(), settings.read_bytes()
        status = self.run_cmd("git", "status", "--porcelain", "--untracked-files=all")
        self.setup_quiz("--agent", "both")
        self.setup_quiz("--agent", "both")
        self.assertEqual(status, self.run_cmd("git", "status", "--porcelain", "--untracked-files=all"))
        skills = [self.repo / d / "skills/kyd/SKILL.md" for d in (".claude", ".agents")]
        self.assertTrue(all(path.is_file() for path in skills))
        self.stage("new\n")
        self.quiz("pass", self.review_id())
        self.setup_quiz("--uninstall")
        self.setup_quiz("--uninstall")
        self.assertFalse(any(path.exists() for path in [*skills, self.marker, self.hooks / "pre-commit"]))
        self.assertEqual(before, (config.read_bytes(), settings.read_bytes()))
        self.commit()

    def test_existing_hook_or_custom_location(self):
        self.hooks.mkdir(exist_ok=True)
        hook = self.hooks / "pre-commit"
        hook.write_text("existing team hook\n")
        self.setup_quiz(fail=True)
        self.assertEqual(hook.read_text(), "existing team hook\n")
        self.assertFalse((self.repo / ".agents").exists())
        self.run_cmd("git", "config", "core.hooksPath", "team-hooks")
        self.assertIn("core.hooksPath", self.setup_quiz(fail=True))
        self.assertFalse((self.repo / "team-hooks").exists())

    def test_refuse_redirected_paths(self):
        outside = self.repo.parent / "outside"
        outside.mkdir()
        link = self.repo / ".agents"
        link.symlink_to(outside, target_is_directory=True)
        self.setup_quiz(fail=True)
        self.assertEqual(list(outside.iterdir()), [])
        link.unlink()
        self.setup_quiz()
        self.stage("hello\n")
        target = outside / "keep"
        target.write_text("safe")
        self.marker.symlink_to(target)
        self.quiz("pass", self.review_id(), fail=True)
        self.commit(fail=True)
        self.assertEqual(target.read_text(), "safe")

    def test_preserve_modified_installation(self):
        self.setup_quiz()
        skill = self.repo / ".agents/skills/kyd/SKILL.md"
        skill.write_text("my edits")
        self.setup_quiz(fail=True)
        self.setup_quiz("--uninstall", fail=True)
        self.assertEqual(skill.read_text(), "my edits")
        self.assertTrue((self.hooks / "pre-commit").is_file())


if __name__ == "__main__":
    unittest.main()
