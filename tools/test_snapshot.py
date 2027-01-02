"""Exercise competing Git writers with local disposable repositories only."""
import contextlib
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import publish_snapshot as snap


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        env = patch.dict(os.environ, {
            "GIT_AUTHOR_NAME": "Fixture", "GIT_COMMITTER_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        })
        env.start()
        self.addCleanup(env.stop)
        snap.git("init", "-q", "--bare", "-b", "main", "server")
        snap.git("init", "-q", "-b", "main", "first")
        os.chdir(self.root / "first")
        snap.git("remote", "add", "origin", (self.root / "server").as_posix())
        Path("data").mkdir()
        Path("README.md").write_text("keep", encoding="utf8")
        for group in snap.FEEDS:
            self.change(group, "baseline")
        snap.git("add", ".")
        snap.git("commit", "-qm", "old")
        snap.git("commit", "--allow-empty", "-qm", "old too")
        snap.git("push", "-q", "origin", "main")
        snap.git("clone", "-q", "--no-local", "--depth=1", (self.root / "server").as_posix(),
                 (self.root / "second").as_posix())

    def change(self, group, label):
        name, feeds = snap.FEEDS[group]
        record = {"label":label}
        for filename, key, *_ in feeds:
            wire = gzip.compress(label.encode(), mtime=0)
            Path("data", filename).write_bytes(wire)
            record[key] = hashlib.sha256(wire).hexdigest()
        Path("data", name + ".json").write_text(json.dumps(record))

    def remote(self, *args):
        return snap.git("--git-dir=" + (self.root / "server").as_posix(), *args)

    def test_history_reset_unchanged_and_failure(self):
        old = self.remote("log", "-1", "--format=%T", "main")
        os.chdir(self.root / "second")
        snap.publish(["catalog=success"])
        self.assertEqual(old, self.remote("log", "-1", "--format=%T", "main"))
        self.assertEqual(self.remote("rev-list", "--count", "main"), "1")
        head = self.remote("rev-parse", "main")
        with patch.object(snap, "git", wraps=snap.git) as calls:
            snap.publish(["catalog=success"])
            self.assertFalse(any(call.args[0] == "push" for call in calls.call_args_list))
        self.assertEqual(head, self.remote("rev-parse", "main"))
        kind = Path("data/refresh-status.json")
        record = json.loads(kind.read_bytes())
        kind.write_text(json.dumps(dict(record, result="failure")))
        Path("data/game-metadata.json.gz").write_bytes(b"damaged")
        snap.publish(["names=failure"])
        self.assertEqual(self.remote("rev-parse", "main:data/game-metadata.json.gz"),
                         self.remote("rev-parse", head + ":data/game-metadata.json.gz"))
        self.assertEqual(self.remote("rev-list", "--count", "main"), "1")

    def test_independent_updates_and_untracked_files(self):
        self.change("names", "new names")
        snap.publish(["names=success"])
        os.chdir(self.root / "second")
        self.change("metrics", "new metrics")
        Path("README.md").write_text("local edits")
        Path("extra").write_text("never publish")
        snap.git("add", ".")
        snap.publish(["metrics=success"])
        for path, label in [("refresh-status", "new names"), ("shop-metrics-status", "new metrics")]:
            self.assertEqual(json.loads(self.remote("show", "main:data/" + path + ".json"))["label"], label)
        self.assertEqual(self.remote("show", "main:README.md"), "keep")
        self.assertNotIn("extra", self.remote("ls-tree", "--name-only", "main"))
        self.assertEqual(self.remote("rev-list", "--count", "main"), "1")

    def test_same_feed_conflict_and_bad_digest(self):
        self.change("catalog", "updated")
        snap.publish(["catalog=success"])
        head = self.remote("rev-parse", "main")
        os.chdir(self.root / "second")
        self.change("catalog", "stale")
        with self.assertRaises(RuntimeError):
            snap.publish(["catalog=success"])
        Path("data/shop-metrics.json.gz").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            snap.publish(["metrics=success"])
        self.assertEqual(self.remote("rev-parse", "main"), head)

    def test_lease_race_cannot_lose_other_feed(self):
        original = snap.git
        attempts = []
        def race(*args, **kwargs):
            if args[0] == "push":
                attempts.append(args)
                if len(attempts) == 1:
                    with contextlib.chdir(self.root / "second"), patch.object(snap, "git", original):
                        self.change("metrics", "concurrent")
                        snap.publish(["metrics=success"])
            return original(*args, **kwargs)
        self.change("catalog", "store")
        with patch.object(snap, "git", race), patch.object(snap.time, "sleep"):
            snap.publish(["catalog=success"])
        self.assertEqual(len(attempts), 2)
        self.assertIn("concurrent", self.remote("show", "main:data/shop-metrics-status.json"))
        self.assertIn("store", self.remote("show", "main:data/shop-refresh-status.json"))
        self.assertEqual(self.remote("rev-list", "--count", "main"), "1")


if __name__ == "__main__":
    unittest.main()
