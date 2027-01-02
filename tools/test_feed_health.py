"""Offline feed size, API scope, rollback, and handoff regressions."""
import contextlib
import gzip
import hashlib
import io
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import build_dlc_names as names
import feed_health as health
import hourly_relay as relay


class HealthTests(unittest.TestCase):
    def test_thresholds_and_client_limit(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for point in (79, 80, 89, 90, 100):
                health.usage("fixture", point, 100)
        self.assertEqual(out.getvalue().count("::warning"), 4)
        self.assertEqual(out.getvalue().count("capacity 90%"), 2)
        for point in (0, 101):
            with self.assertRaises(ValueError):
                health.usage("fixture", point, 100)

    def test_digest_and_bounded_decode(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "feed.gz"
            path.write_bytes(gzip.compress(b"x" * 6000))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(health.measure(path, digest, 100, 9000)[1], 6000)
            for args in [(digest, 10, 9000), (digest, 100, 5000), ("wrong", 100, 9000)]:
                with self.assertRaises(ValueError):
                    health.measure(path, *args)

    def test_failure_keeps_success_and_recovers(self):
        cwd = os.getcwd()
        with TemporaryDirectory() as d:
            try:
                os.chdir(d)
                Path("data").mkdir()
                feed = Path("data/shop-metrics.json.gz")
                feed.write_bytes(gzip.compress(b"fixture"))
                status = Path("data/shop-metrics-status.json")
                old = {"metrics_sha256": hashlib.sha256(feed.read_bytes()).hexdigest(),
                       "last_success_hour_utc": "2026-11-25T03Z"}
                with patch.object(health, "previous", side_effect=lambda p: json.loads(p.read_bytes())), \
                     contextlib.redirect_stdout(io.StringIO()) as out:
                    status.write_text(json.dumps(old))
                    for _ in range(2):
                        health.inspect("metrics", "failure", [])
                    self.assertIn("::error", out.getvalue())
                    self.assertEqual(json.loads(status.read_bytes())["metrics_sha256"], old["metrics_sha256"])
                    health.inspect("metrics", "success", [])
                    self.assertNotIn("consecutive_failures", json.loads(status.read_bytes()))
                    self.assertEqual(gzip.decompress(feed.read_bytes()), b"fixture")
            finally:
                os.chdir(cwd)

    def test_api_scope_reset_and_shared_cache(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, {"FEED_API_TOKEN": "dummy", "FEED_REF_CACHE": d}), \
             patch.object(names.urllib.request, "build_opener") as build, patch.object(names.time, "time") as clock, \
             patch.object(names.time, "sleep") as wait:
            clock.return_value = 100
            wait.side_effect = lambda delay: setattr(clock, "return_value", 100 + delay)
            opener = build.return_value.open
            opener.side_effect = [HTTPError("url", 403, "limit", {"X-RateLimit-Reset": "110"}, None),
                                  io.BytesIO(json.dumps({"object":{"sha":"a"*40}}).encode())]
            for _ in range(2):
                self.assertEqual(names.get_revision(names.SOURCE, "master"), "a"*40)
            self.assertEqual(opener.call_count, 2)
            wait.assert_called_once_with(11)
            self.assertEqual(opener.call_args.args[0].get_header("Authorization"), "Bearer dummy")
            self.assertIsInstance(build.call_args.args[0], names.NoRedirect)
            with self.assertRaises(ValueError):
                names.get_revision("other/source", "main")
            with patch.object(names.urllib.request, "urlopen", return_value=io.BytesIO(b"data")) as raw:
                names.request("https://raw.githubusercontent.com/example", 10)
                self.assertIsNone(raw.call_args.args[0].get_header("Authorization"))

    def test_long_wait_defers_without_repeating_api_requests(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, {"FEED_REF_CACHE": d}), \
             patch.object(names.urllib.request, "build_opener") as build:
            opener = build.return_value.open
            opener.side_effect = HTTPError("url", 429, "limit", {"Retry-After":"3600"}, None)
            with self.assertRaises(HTTPError):
                names.get_revision(names.SOURCE, "master")
            with self.assertRaises(RuntimeError):
                names.get_revision(names.SOURCE, "master")
            self.assertEqual(opener.call_count, 1)

    def test_retry_only_failed_workflow_and_continue_relay(self):
        now = [datetime(2026, 12, 1, 4, 3, tzinfo=timezone.utc)]
        calls = []
        def request(path, payload=None):
            if payload:
                calls.append(path.split("/")[0])
                return
            failed = path.startswith(relay.METRICS) and calls.count(relay.METRICS) == 1
            return {"workflow_runs": [{"created_at":"2026-12-01T04:03:01Z", "status":"completed",
                                       "conclusion":"failure" if failed else "success"}]}
        def advance(delay):
            now[0] += timedelta(seconds=delay)
        with patch.dict(os.environ, {}, clear=True):
            relay.relay(request=request, clock=lambda: now[0], sleeper=advance)
        self.assertEqual(calls, [relay.REFRESH, relay.METRICS, relay.METRICS, relay.RELAY])


if __name__ == "__main__":
    unittest.main()
