import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows"))
import worker
import release
import common
from test_offline import synthetic


class Response(io.BytesIO):
    def __init__(self, payload, start=0, full=False):
        super().__init__(payload if full else payload[start:])
        self.status = 200 if full else 206
        self.headers = {
            "Content-Length": str(len(self.getvalue())),
            "Content-Range": f"bytes {start}-{len(payload)-1}/{len(payload)}",
        }

    def geturl(self):
        return "https://example.invalid/file"


class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.name = "caihong-demo.img"
        self.partial = self.base / (self.name + ".partial")
        self.final = self.base / self.name
        self.data = b"0123456789"

    def transfer(self, opener):
        release.transfer(self.base, self.name, 10, hashlib.sha256(self.data).hexdigest(),
                         lambda n: None, opener, lambda n: None)

    def test_resume_and_reuse(self):
        self.partial.write_bytes(self.data[:5])
        def fetch(request, timeout):
            self.assertEqual(request.get_header("Range"), "bytes=5-9")
            return Response(self.data, 5)
        self.transfer(fetch)
        self.assertFalse(self.partial.exists())
        self.transfer(lambda *a, **k: self.fail("unexpected download"))
        self.assertEqual(self.final.read_bytes(), self.data)

    def test_full_fallback(self):
        self.partial.write_bytes(b"garbage")
        self.transfer(lambda *a, **k: Response(self.data, full=True))
        self.assertEqual(self.final.read_bytes(), self.data)

    def test_misaligned_range(self):
        self.partial.write_bytes(b"0123")
        with self.assertRaises(ValueError):
            self.transfer(lambda *a, **k: Response(self.data, 2))
        self.assertEqual(self.partial.read_bytes(), b"0123")
        self.assertFalse(self.final.exists())

    def test_bad_data_and_existing_file(self):
        with self.assertRaises(ValueError):
            self.transfer(lambda *a, **k: Response(b"x"*10))
        self.assertFalse(self.final.exists())
        self.final.write_bytes(b"x"*10)
        with self.assertRaises(ValueError):
            self.transfer(lambda *a, **k: self.fail("no overwrite"))
        self.assertEqual(self.final.read_bytes(), b"x"*10)

    def test_partial_preserved_on_disconnect(self):
        self.partial.write_bytes(b"0123")
        def lost(*a, **k):
            raise ConnectionError()
        self.assertRaises(ValueError, self.transfer, lost)
        self.assertEqual(self.partial.read_bytes(), b"0123")

    def test_local_profile(self):
        for name in common.RELEASE:
            (self.base / name).touch()
        self.assertEqual(worker.locate(self.base), self.base)
        (self.base / next(iter(common.SOURCES))).touch()
        self.assertRaises(ValueError, worker.locate, self.base)
        self.assertRaises(ValueError, release.download, self.base, exact=True)

    def test_download_only(self):
        with patch.object(worker.device, "Device", side_effect=AssertionError), \
             patch.object(worker.device, "dialog"), patch.object(worker, "send"), \
             patch.object(worker.portable, "prepare", side_effect=AssertionError), \
             patch.object(release, "download", return_value=self.base) as get:
            worker.main(dict(mode="download", items=[], work=str(self.base), source=""))
            get.assert_called_once_with(self.base)

    def test_automatic_requires_consent(self):
        pair = worker.gpt.prepare(synthetic(), "65766572-7974-4869-8e67-697366696e65")
        (self.base / "downloads").mkdir()
        (self.base / "downloads/adb.zip").touch()
        with patch.object(worker.device, "Device") as factory, patch.object(worker.device, "dialog"), \
             patch.object(worker.portable, "prepare"), patch.object(worker, "send"), \
             patch.object(worker.shutil, "disk_usage", return_value=type("D", (), {"free": 110 << 30})), \
             patch.object(worker, "ask", return_value=False) as ask, \
             patch.object(worker.flash, "execute") as execute, \
             patch.object(release, "download", return_value=self.base) as get:
            factory.return_value.probe.return_value = pair
            factory.return_value.bootsum.return_value = common.STOCK
            cfg = dict(mode="auto", items=[], work=str(self.base), source="")
            self.assertRaises(ValueError, worker.main, cfg)
            self.assertEqual(ask.call_args.args[1], "EXPERIMENTAL 73")
            get.assert_not_called()
            execute.assert_not_called()
            ask.return_value = True
            worker.main(cfg)
            get.assert_called_once_with(self.base, install_gib=64)
            self.assertEqual(execute.call_args.kwargs["approved_source"], common.RELEASE)
            self.assertEqual(execute.call_args.args[0].source, self.base)
