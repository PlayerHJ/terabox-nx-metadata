"""Publish one complete, parentless metadata tree with an exact main-branch lease."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from feed_health import FEEDS

REPO = "PlayerHJ/terabox-nx-metadata"
BRANCH = "refs/heads/main"
REMOTE = "https://github.com/" + REPO


def git(*args, index=None, binary=False):
    env = os.environ.copy()
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    result = subprocess.check_output(["git", *args], env=env, timeout=120)
    return result if binary else result.decode("utf8").strip()


def allowed_paths(outcomes):
    paths = set()
    for item in outcomes:
        kind, result = item.split("=")
        status, entries = FEEDS[kind]
        if result in ("skipped", "cancelled"):
            continue
        if result not in ("success", "failure"):
            raise ValueError("Unexpected job outcome")
        paths.add(f"data/{status}.json")
        if result == "success":
            paths.update("data/" + entry[0] for entry in entries)
    return sorted(paths)


def validate_tree(tree):
    for status, entries in FEEDS.values():
        state = json.loads(git("show", f"{tree}:data/{status}.json", binary=True))
        for filename, key, limit, _ in entries:
            obj = f"{tree}:data/{filename}"
            if not 0 < int(git("cat-file", "-s", obj)) <= limit:
                raise ValueError("File outside feed budget")
            if hashlib.sha256(git("show", obj, binary=True)).hexdigest() != state[key]:
                raise ValueError("Refusing a snapshot with mismatched feed and status")


def publish(outcomes):
    paths = allowed_paths(outcomes)
    if not paths:
        return
    base = git("rev-parse", "HEAD")
    with tempfile.TemporaryDirectory() as temp:
        index = Path(temp).resolve() / "snapshot.index"
        for delay in (0, 2, 4, 8):
            if delay:
                time.sleep(delay)
            git("fetch", "-q", "--no-tags", "--depth=1", "origin", BRANCH)
            latest = git("rev-parse", "FETCH_HEAD")
            if latest != base:
                changes = set(git("diff", "--no-renames", "--name-only", base, latest).splitlines())
                if changes.intersection(paths) or any(not p.startswith("data/") for p in changes):
                    raise RuntimeError("Publisher or same feed changed. Restart with current main.")
            git("read-tree", latest, index=index)
            git("add", "--", *paths, index=index)
            tree = git("write-tree", index=index)
            if tree == git("log", "-1", "--format=%T", latest):
                # A shallow checkout hides parent links in git log. Read the actual object.
                if not any(line.startswith("parent ") for line in git("cat-file", "-p", latest).split("\n\n", 1)[0].splitlines()):
                    print("No feed changes. Current snapshot retained.")
                    return
            validate_tree(tree)
            commit = git("commit-tree", tree, "-m", "Latest verified metadata and check status")
            try:
                git("push", "--quiet", f"--force-with-lease={BRANCH}:{latest}",
                    "origin", f"{commit}:{BRANCH}")
            except subprocess.CalledProcessError:
                if git("ls-remote", "origin", BRANCH).split()[0] == latest:
                    raise
                continue
            print("Published one verified snapshot", commit[:12])
            return
    raise RuntimeError("Concurrent publications prevented a safe main update")


if __name__ == "__main__":
    if (os.getenv("GITHUB_REPOSITORY") != REPO or os.getenv("GITHUB_REF") != BRANCH or
            git("remote", "get-url", "--push", "origin") not in {REMOTE, REMOTE + ".git"}):
        raise SystemExit("Snapshot publication is restricted to the metadata main branch")
    publish(sys.argv[1:])
