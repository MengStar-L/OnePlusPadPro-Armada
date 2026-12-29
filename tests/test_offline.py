"""Synthetic data and mocks only. Never discover or connect to real tablets."""

from pathlib import Path
import uuid, struct, zlib, sys, unittest, tempfile
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import flash, device, actions, gpt
from common import SOURCES, NEW, profile
from catalog import choose, ITEMS
from install import config, pub
from gpt import B, DATA, USER, FMT

LAST = 61305855
END = LAST - 5


def synthetic(last=LAST):
    end = last - 5
    e = bytearray(B)
    for i in range(14):
        a, b = (i + 6, i + 6) if i < 12 else ((18, DATA - 1) if i == 12 else (DATA, end))
        name = "userdata" if i == 13 else gpt.PREFIX[i]
        struct.pack_into(
            FMT, e, i * 128, USER.bytes_le, uuid.uuid4().bytes_le, a, b, 0, name.encode("utf-16le")
        )
    disk = uuid.uuid4().bytes_le

    def header(a, b):
        h = bytearray(B)
        struct.pack_into(
            "<8s4I4Q16sQ3I",
            h,
            0,
            b"EFI PART",
            65536,
            92,
            0,
            0,
            a,
            last + 1 - a,
            6,
            end,
            disk,
            b,
            32,
            128,
            zlib.crc32(e),
        )
        struct.pack_into("<I", h, 16, zlib.crc32(h[:92]))
        return h

    m = bytearray(B)
    m[510:512] = b"\x55\xaa"
    m[450] = 238
    return bytes(m + header(1, 2) + e + bytes(3 * B)), bytes(e + bytes(3 * B) + header(last, last - 4))


class Offline(unittest.TestCase):
    def setUp(self):
        self.old = synthetic()
        self.id = str(uuid.uuid4())
        self.new = gpt.prepare(self.old, self.id)

    def test_exact_boundaries(self):
        self.assertIsNone(gpt.inspect(self.old))
        self.assertEqual(gpt.inspect(self.new), self.id)
        self.assertEqual(flash.supported(self.new, "install"), (self.id, self.new))
        for a, b, expected in zip(self.old, self.new, ({1, 2}, {0, 4})):
            self.assertEqual({i // B for i, (x, y) in enumerate(zip(a, b)) if x != y}, expected)
        self.assertEqual((END + 1 - gpt.layout(self.new).start) * B, 64 << 30)

    def test_no_automatic_partitioning(self):
        self.assertRaises(ValueError, flash.supported, self.old, "install")
        self.assertRaises(ValueError, flash.supported, self.new, "partition")
        self.assertRaises(ValueError, gpt.prepare, self.new, self.id)

    def test_header_and_table_damage(self):
        for index in (510, B + 16, 2 * B + 800):
            p = bytearray(self.old[0])
            p[index] ^= 1
            self.assertRaises(ValueError, gpt.inspect, (bytes(p), self.old[1]))
        self.assertRaises(ValueError, gpt.inspect, (self.old[0], self.new[1]))
        self.assertRaises(ValueError, gpt.inspect, (self.old[0], synthetic()[1]))

    def test_prevent_invalid_uuid(self):
        for bad in ("a", "00000000-0000-0000-0000-000000000000", self.id + "; echo unsafe"):
            self.assertRaises(ValueError, gpt.prepare, self.old, bad)

    def test_backup_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            work = Path(t)
            d = work / "backup"
            d.mkdir()
            f = d / "boot_a.img"
            f.write_bytes(b"old")
            flash.save(d / "checksums.json", {f.name: flash.sha(f)})
            flash.verified_backup(work)
            f.write_bytes(b"changed")
            self.assertRaises(ValueError, flash.verified_backup, work)

    def test_mixed_versions(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            self.assertRaises(ValueError, profile, p)
            (p / next(iter(NEW))).touch()
            self.assertEqual(profile(p), NEW)
            (p / next(iter(SOURCES))).touch()
            self.assertRaises(ValueError, profile, p)

    @patch("device.tool", return_value="mock")
    @patch("device.run")
    def test_reject_device(self, run, tool):
        row = b"ABC device model:OPD2404 device:OP5D77L1\n"
        for case in [
            b"",
            row * 2,
            row.replace(b"2404", b"0000"),
            row.replace(b" device ", b" offline "),
        ]:
            run.return_value.stdout = b"List of devices attached\n" + case
            self.assertRaises(ValueError, device.single)
        run.return_value.stdout = b"List of devices attached\n" + row
        self.assertEqual(device.single(), "ABC")

    def test_partition_consent(self):
        dev = Mock()
        dev.free.return_value = 91 << 30
        with patch("builtins.input", return_value=""):
            self.assertRaises(
                ValueError, actions.partition, dev, None, None, self.old, self.new, None, {}
            )
        dev.fastboot.assert_not_called()
        dev.adb.assert_not_called()
        dev.shell.assert_not_called()

    def test_option_defaults(self):
        self.assertEqual(choose(lambda _: ""), ["game-touch", "keyboard", "gesture"])
        self.assertEqual(choose(lambda _: "y"), list(ITEMS))
        self.assertEqual(choose(lambda _: "n"), [])
        self.assertRaises(ValueError, pub, b"ssh-ed25519 bad\nssh-ed25519 bad")

    def test_preserve_settings(self):
        old = b"[TouchEdges]\nRight=Overview\n"
        self.assertRaises(ValueError, config, "kwinrc", old, ["gesture"])
        updated = config("kwinrc", old, ["keyboard"])
        self.assertIn(old, updated)
        self.assertEqual(config("kwinrc", updated, ["keyboard"]), updated)


if __name__ == "__main__":
    unittest.main()
