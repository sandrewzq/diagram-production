#!/usr/bin/env python3
"""Exercise update checks against simulated GitHub responses, without network access."""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_update

LOCAL = "a" * 40
REMOTE = "b" * 40
NEXT = "c" * 40


class UpdateCheckTests(unittest.TestCase):
    def setUp(self):
        resources = contextlib.ExitStack()
        self.addCleanup(resources.close)
        directory = resources.enter_context(tempfile.TemporaryDirectory(prefix="diagram-update-"))
        self.where = Path(directory).resolve() / "skill with spaces"
        self.where.mkdir()
        self.revision = self.where / "REVISION"
        self.revision.write_text(LOCAL + "\n", encoding="utf-8")
        resources.enter_context(patch.dict(os.environ, {
            "DIAGRAM_PRODUCTION_DIR": str(self.where),
            "DIAGRAM_PRODUCTION_REPO": "",
            "DIAGRAM_PRODUCTION_NO_UPDATE_CHECK": "",
        }))
        resources.enter_context(patch.object(check_update, "CACHE_DIR", Path(directory) / "cache"))
        self.fetch = resources.enter_context(patch.object(check_update, "fetch_json"))
        self.git = resources.enter_context(patch.object(check_update.subprocess, "run"))

    def run_check(self, *argv: str) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(check_update.main(list(argv)), 0)
        return out.getvalue()

    def test_git_worktree_uses_head_and_pins_update_links(self):
        (self.where / ".git").write_text("gitdir: /unused\n", encoding="utf-8")
        self.revision.write_text(NEXT, encoding="utf-8")
        self.git.return_value = subprocess.CompletedProcess([], 0, LOCAL + "\n", "")
        self.fetch.side_effect = [[{"sha": REMOTE}], {"status": "ahead"}]
        output = self.run_check()

        api = f"https://api.github.com/repos/{check_update.DEFAULT_REPO}"
        self.assertEqual([call.args[0] for call in self.fetch.call_args_list], [
            f"{api}/commits?per_page=1",
            f"{api}/compare/{LOCAL}...{REMOTE}?per_page=1&page=2",
        ])
        self.assertEqual(self.git.call_args.args[0], [
            "git", "-C", str(self.where), "rev-parse", "--verify", "HEAD^{commit}",
        ])
        self.assertIn(f"/compare/{LOCAL}...{REMOTE}", output)
        self.assertIn(f"/archive/{REMOTE}.zip", output)
        self.assertIn("git pull --ff-only", output)

    def test_zip_hint_and_notification_cache(self):
        self.fetch.side_effect = [[{"sha": REMOTE}], {"status": "ahead"}]
        self.assertEqual(self.run_check("--quiet"), "")
        output = self.run_check()
        self.assertIn(f"/archive/{REMOTE}.zip", output)
        self.assertNotIn("git pull", output)
        self.assertEqual(self.run_check(), "")
        self.assertEqual(self.run_check("--always"), output)
        self.assertEqual(self.fetch.call_count, 2)
        self.git.assert_not_called()

    def test_current_commit_needs_no_comparison(self):
        self.fetch.return_value = [{"sha": LOCAL}]
        self.assertEqual(self.run_check("--repo=owner/fork"), "")
        self.fetch.assert_called_once_with("https://api.github.com/repos/owner/fork/commits?per_page=1")

    def test_diverged_or_ahead_local_copy_is_not_prompted(self):
        for status in ("diverged", "behind", "identical"):
            with self.subTest(status=status):
                self.fetch.side_effect = [[{"sha": REMOTE}], {"status": status}]
                self.assertEqual(self.run_check("--ttl=0"), "")

    def test_expired_cache_and_network_failure_do_not_repeat_old_update(self):
        self.fetch.side_effect = [[{"sha": REMOTE}], {"status": "ahead"}, None]
        self.assertTrue(self.run_check())
        self.assertEqual(self.run_check("--ttl=0", "--always"), "")
        self.assertEqual(self.fetch.call_count, 3)

    def test_comparison_failure_recovers_when_available(self):
        self.fetch.side_effect = [[{"sha": REMOTE}], None, [{"sha": REMOTE}], {"status": "ahead"}]
        self.assertEqual(self.run_check(), "")
        self.assertIn(f"/archive/{REMOTE}.zip", self.run_check())

    def test_upgraded_copy_rechecks_with_its_new_commit(self):
        self.fetch.side_effect = [[{"sha": REMOTE}], {"status": "ahead"}, [{"sha": REMOTE}]]
        self.assertTrue(self.run_check())
        self.revision.write_text(REMOTE, encoding="utf-8")
        self.assertEqual(self.run_check("--always"), "")
        self.assertEqual(self.fetch.call_count, 3)

    def test_raw_directory_copy_and_opt_out_stay_offline(self):
        self.revision.write_text("$Format:%H$", encoding="utf-8")
        self.assertEqual(self.run_check(), "")
        self.revision.write_text(LOCAL, encoding="utf-8")
        with patch.dict(os.environ, {"DIAGRAM_PRODUCTION_NO_UPDATE_CHECK": "1"}):
            self.assertEqual(self.run_check("--always"), "")
        self.fetch.assert_not_called()
        self.git.assert_not_called()


if __name__ == "__main__":
    unittest.main()
