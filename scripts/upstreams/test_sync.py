import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import sync


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        for repo in ("upstream", "downstream"):
            sync.git("init", "-q", repo)
            sync.git("-C", repo, "config", "user.name", "test")
            sync.git("-C", repo, "config", "user.email", "test@example.invalid")
        self.upstream = Path("upstream").resolve()
        url = patch.object(sync, "url", return_value=str(self.upstream))
        url.start()
        self.addCleanup(url.stop)
        os.chdir("upstream")
        Path("feature").write_text("before\n")
        sync.PROPS.write_text("mcVersion = 26.3\n")
        self.old = self.commit()
        Path("feature").write_text("after\n")
        self.new = self.commit()
        os.chdir("../downstream")
        sync.PROPS.write_text("mcVersion=26.3\npaperCommit=" + self.old + "\n")
        Path("feature").write_text("before\n")
        sync.LOCK.parent.mkdir(parents=True)
        self.sources = {name: {"repo": name, "revision": self.old}
                        for name in ("leaf", "paper", "purpur")}
        sync.LOCK.write_text(json.dumps(self.sources))
        self.commit()

    def commit(self):
        sync.git("add", ".")
        sync.git("commit", "-qm", "fixture")
        return sync.git("rev-parse", "HEAD").decode().strip()

    def test_leaf(self):
        self.assertEqual(sync.latest(self.sources["leaf"]), self.new)
        sync.prepare("leaf", self.new, self.sources)
        self.assertEqual(Path("feature").read_text(), "after\n")
        self.assertEqual(self.sources["leaf"]["revision"], self.new)

    def test_shared_rename_and_new_upstream_change(self):
        # Both ports independently renamed the same file and kept identical contents.
        for repo in (self.upstream, Path.cwd()):
            (repo / "feature").rename(repo / "renamed")
            (repo / "renamed").write_text("after\n")
            sync.git("-C", str(repo), "add", "--all")
            sync.git("-C", str(repo), "commit", "-qm", "shared rename")
        (self.upstream / "addition").write_text("upstream\n")
        sync.git("-C", str(self.upstream), "add", "addition")
        sync.git("-C", str(self.upstream), "commit", "-qm", "addition")
        revision = sync.latest(self.sources["leaf"])
        sync.prepare("leaf", revision, self.sources)
        self.assertEqual(Path("renamed").read_text(), "after\n")
        self.assertFalse(Path("feature").exists())
        self.assertEqual(Path("addition").read_text(), "upstream\n")
        self.assertEqual(self.sources["leaf"]["revision"], revision)

    def test_upstream_deletion_conflicts_with_local_edit(self):
        Path("feature").write_text("local\n")
        self.commit()
        sync.git("-C", str(self.upstream), "rm", "-q", "feature")
        sync.git("-C", str(self.upstream), "commit", "-qm", "delete")
        with self.assertRaises(subprocess.CalledProcessError):
            sync.prepare("leaf", sync.latest(self.sources["leaf"]), self.sources)
        self.assertEqual(self.sources["leaf"]["revision"], self.old)
        self.assertIn("local", Path("feature").read_text())

    def test_conflict_keeps_old_pin(self):
        Path("feature").write_text("independent\n")
        self.commit()
        with self.assertRaises(subprocess.CalledProcessError):
            sync.prepare("leaf", self.new, self.sources)
        self.assertTrue(sync.git("ls-files", "-u"))
        self.assertEqual(json.loads(sync.LOCK.read_text())["leaf"]["revision"], self.old)

    def test_paper(self):
        sync.prepare("paper", self.new, self.sources)
        self.assertEqual(sync.revision("paper", {}), self.new)
        self.assertEqual(sync.git("diff", "--cached", "--name-only"), b"gradle.properties\n")

    def test_donor_needs_review(self):
        sync.prepare("purpur", self.new, self.sources)
        self.assertEqual(self.sources["purpur"]["candidate"], self.new)
        self.assertEqual(sync.revision("purpur", self.sources["purpur"]), self.old)
        self.assertEqual(Path("feature").read_text(), "before\n")
        with patch("sys.argv", ["sync.py", "check"]), self.assertRaises(ValueError):
            sync.main()

    def test_incompatible(self):
        sync.PROPS.write_text("mcVersion=26.4.1\n")
        self.commit()
        with self.assertRaisesRegex(ValueError, "incompatible"):
            sync.prepare("leaf", self.new, self.sources)
        self.assertFalse(sync.git("status", "--porcelain"))

    def test_duplicate(self):
        path = Path(sync.LAYERS[0]) / "features" / "local.patch"
        path.parent.mkdir(parents=True)
        path.write_bytes(sync.git("-C", str(self.upstream), "diff", self.old, self.new))
        self.commit()
        (self.upstream / "donor.patch").write_bytes(path.read_bytes())
        sync.git("-C", str(self.upstream), "add", "donor.patch")
        sync.git("-C", str(self.upstream), "commit", "-qm", "shared")
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            sync.prepare("purpur", sync.latest(self.sources["purpur"]), self.sources)
        self.assertIn("Matching patch ID", stdout.getvalue())
