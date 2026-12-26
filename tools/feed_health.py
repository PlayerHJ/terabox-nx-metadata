"""Bounded compatibility checks, growth reporting and failed-hour diagnostics."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

MIB = 1024 * 1024
FEEDS = {
    "names": ("refresh-status", [
        ("dlc-names.json.gz", "index_sha256", MIB, 4*MIB),
        ("game-metadata.json.gz", "metadata_sha256", MIB, 4*MIB)]),
    "catalog": ("shop-refresh-status", [
        ("shop-catalog.jsonl.gz", "catalog_sha256", 12*MIB, 48*MIB)]),
    "metrics": ("shop-metrics-status", [
        ("shop-metrics.json.gz", "metrics_sha256", 384*1024, MIB)]),
}


def usage(label, size, limit):
    if size > limit or size <= 0:
        raise ValueError(f"{label} outside client limits")
    ratio = 100 * size / limit
    if ratio >= 80:
        threshold = 90 if ratio >= 90 else 80
        print(f"::warning title=Feed capacity {threshold}%::{label} at {ratio:.1f}% ({size}/{limit})")
    return f"{ratio:.1f}%"


def measure(path, expected, wire_limit, raw_limit):
    size = path.stat().st_size
    wire = usage(path.name + " compressed", size, wire_limit)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    total = 0
    with gzip.open(path, "rb") as stream:
        while chunk := stream.read(65536):
            total += len(chunk)
            if total > raw_limit:
                raise ValueError(f"{path.name} exceeds client memory limit")
    raw = usage(path.name + " decoded", total, raw_limit)
    return size, total, wire, raw


def previous(path):
    result = subprocess.run(["git", "show", "HEAD:" + path.as_posix()], capture_output=True)
    return json.loads(result.stdout) if result.returncode == 0 else {}


def inspect(kind, outcome, lines):
    name, feeds = FEEDS[kind]
    path = Path("data") / (name + ".json")
    old = previous(path)
    if outcome != "success":
        failures = int(old.get("consecutive_failures", 0)) + 1
        level = "error" if failures >= 2 else "warning"
        print(f"::{level} title=Refresh failed::{kind} failed {failures} consecutive attempts. Retaining previous data.")
        # Failure records must never claim a new successful check.
        record = dict(old, consecutive_failures=failures, result="failure")
        if kind != "metrics" and path.is_file():
            current = json.loads(path.read_bytes())
            record.pop("missing_window", None)
            for key in ("last_attempt_utc", "run_url", "attempts", "error", "missing_window"):
                if current.get("result") == "failure" and key in current:
                    record[key] = current[key]
        lines.append(f"- {kind} failed {failures} consecutive attempts")
    else:
        record = json.loads(path.read_bytes())
        record.pop("consecutive_failures", None)
        if kind == "metrics":
            record.pop("result", None)
        elif record.get("result") != "success":
            raise ValueError(f"Missing success proof for {kind}")
        sizes = {}
        for filename, key, wire_limit, raw_limit in feeds:
            data = path.parent / filename
            size, total, wire, raw = measure(data, record[key], wire_limit, raw_limit)
            prior = old.get("feed_bytes", {}).get(filename, [None])[0]
            change = f"{size-prior:+d} B" if prior is not None else "baseline"
            lines.append(f"- {filename} {wire} compressed, {raw} decoded, {change}")
            sizes[filename] = [size, total]
        record["feed_bytes"] = sizes
    if kind == "names":
        value = os.getenv("REPO_KIB", "")
        if value.isdecimal():
            current = int(value)
            prior = old.get("repository_kib")
            lines.append(f"- Repository {current} KiB")
            if prior is not None:
                lines.append(f"- Repository change {current-prior:+d} KiB")
                if current - prior >= 512 * 1024:
                    print("::warning::Repository growth reached 512 MiB in one interval")
            record["repository_kib"] = current
    if record != old:
        path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf8")


def main():
    lines = ["## Feed health", ""]
    for item in sys.argv[1:]:
        kind, outcome = item.split("=")
        if outcome in ("failure", "success"):
            inspect(kind, outcome, lines)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as writer:
            writer.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
