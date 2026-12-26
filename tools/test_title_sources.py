"""Offline checks for both upstream formats and permanent vs transient failures."""
import hashlib
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock

import build_dlc_names as src
import refresh_dlc_names as refresh


class Formats(unittest.TestCase):
    name = "KR.ko.json"
    raw = b'{"ok":1}'

    @classmethod
    def setUpClass(cls):
        cls.zst = subprocess.check_output(["zstd", "-q", "-c"], input=cls.raw)

    def source(self, files, fetch=None):
        rows = [dict(type="blob", path=k, size=len(v),
                     sha=hashlib.sha1(f"blob {len(v)}\0".encode()+v).hexdigest())
                for k, v in files.items()]
        return src.TitleSources("a"*40, tree={"tree":rows},
                                fetch=fetch or (lambda url,limit:files[url.split("/")[-1]]))

    def test_mixed_tree(self):
        files = {self.name:self.raw, "US.en.json.zst":self.zst, "JP.ja.json.zst":self.zst}
        s = self.source(files)
        for name in ("KR.ko.json","US.en.json","JP.ja.json"):
            self.assertEqual(self.raw,s.read(name,1024))
        with self.assertRaises(src.MissingSource):
            s.read("GB.en.json",1024)
        with self.assertRaises(ValueError):
            s.read("../KR.ko.json",1024)

    def test_bad_compression_and_mismatch_never_downgrade(self):
        for bad in (b"oops",self.zst[:-1]):
            s = self.source({self.name:self.raw, self.name+".zst":bad})
            with self.assertRaises(ValueError):
                s.read(self.name,1024)
        with self.assertRaises(ValueError):
            src.unpack(self.zst,3)
        with self.assertRaises(ValueError):
            self.source({self.name:self.raw},lambda *a:b"x"*len(self.raw)).read(self.name,1024)

    def test_transient(self):
        exc = urllib.error.HTTPError("source",503,"offline",{},None)
        req = Mock(side_effect=exc)
        with self.assertRaises(urllib.error.HTTPError):
            self.source({self.name:self.raw},req).read(self.name,1024)

    def test_missing_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            status = Path(tmp)/"refresh-status.json"
            data = Path(tmp)/"data"
            data.write_bytes(b"old")
            now = refresh.utc_now()
            runner = Mock(return_value=Mock(returncode=44))
            with self.assertRaises(RuntimeError):
                refresh.refresh(data,status,"schedule",runner=runner,clock=lambda:now)
            self.assertEqual(data.read_bytes(),b"old")
            self.assertEqual(runner.call_count,1)
            state = refresh.read_status(status)
            self.assertFalse(refresh.due(state,now,"schedule"))
            self.assertTrue(refresh.due(state,now,"workflow_dispatch"))
            from datetime import timedelta
            self.assertTrue(refresh.due(state,now+timedelta(hours=1),"schedule"))


if __name__ == "__main__":
    unittest.main()
