"""Simulate both running slots, including same-hash A/B and mid-install changes."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from test_offline import synthetic
from test_live_boot import IDENT
import actions, boot, device, flash, gpt
from device import Slot


class SlotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.pair = gpt.prepare(synthetic(), IDENT)

    def test_no_default_and_no_cross_slot_boot(self):
        for suffix in ("", "a", "_x", "_b\n_a", None):
            self.assertRaises(ValueError, Slot.detect, suffix)
        for slot, other in ((Slot.A, Slot.B), (Slot.B, Slot.A)):
            self.assertIs(Slot.detect(slot.suffix), slot)
            self.assertIn(slot.boot, slot.partitions)
            self.assertNotIn(other.boot, slot.partitions)
            self.assertIn("init_boot"+slot.suffix, slot.partitions)
            self.assertNotIn("vendor_boot"+other.suffix, slot.partitions)
            dev = object.__new__(device.Device)
            dev.slot = slot
            dev.shell = Mock(side_effect=[slot.suffix, other.node])
            self.assertRaises(ValueError, dev.bootsum)
            dev.shell = Mock(side_effect=[slot.suffix, slot.node, device.STOCK+"  "+slot.node])
            self.assertEqual(dev.bootsum(), device.STOCK)

    def test_same_boot_digest_does_not_allow_slot_change_during_download(self):
        dev = Mock(slot=Slot.B, serial="serial")
        dev.probe.return_value = self.pair
        dev.bootsum.return_value = device.STOCK
        (self.work / next(iter(flash.SOURCES))).touch()
        args = SimpleNamespace(mode="install", work=self.work, source=self.work)
        expected = (dev.serial, self.pair, device.STOCK, dev.hardware, Slot.A)
        with patch.object(flash, "Device", return_value=dev), patch.object(flash, "verify_sources"):
            with self.assertRaisesRegex(ValueError, "槽位"):
                flash.execute(args, expected_device=expected)
        dev.backup.assert_not_called()
        dev.fastboot.assert_not_called()

    def test_snapshot_uses_running_slot_and_records_it(self):
        data = b"x"*512
        digest = boot.digest(data)
        for slot in Slot:
            work = self.work / slot.name
            work.mkdir()
            dev = object.__new__(device.Device)
            dev.slot = slot
            dev.bootsum = Mock(return_value=digest)
            dev.sectors = Mock(return_value=self.pair)
            dev.probe = Mock()
            def reply(cmd, *args):
                if cmd.startswith("readlink"):
                    return slot.node if cmd.endswith("/"+slot.boot) else "/dev/block/sda2"
                if cmd.startswith("cat /sys/"):
                    return "1"
                if cmd.startswith("sha256sum"):
                    return digest
                raise AssertionError(cmd)
            def read(*args, stdout, timeout):
                self.assertEqual(args[0],"exec-out")
                self.assertIn("cat /dev/block/",args[1])
                stdout.write(data)
                return Mock(stderr=b"")
            dev.shell, dev.adb = Mock(side_effect=reply), Mock(side_effect=read)
            with patch.object(device,"BOOT_BYTES",512):
                result = flash.capture_boot(dev, work, self.pair, digest)
            dev.probe.assert_called_once_with(self.pair, digest)
            self.assertEqual(result.name, slot.filename)
            self.assertEqual(json.loads((result.parent/"slot.json").read_text()),slot.record(digest))
            self.assertIn(slot.node, dev.adb.call_args_list[0].args[1])
            other = Slot.A if slot is Slot.B else Slot.B
            self.assertFalse((result.parent/other.filename).exists())
            self.assertRaises(ValueError, flash.verified_backup, work, other)

    def test_fastboot_uses_b_and_checks_current_before_flash(self):
        dev = object.__new__(device.Device)
        dev.serial, dev.fastpath, dev.slot = "serial", "mock", Slot.B
        dev.adb = Mock()
        values = {"product":"pineapple", "current-slot":"b", "unlocked":"yes","is-userspace":"no",
                  "slot-successful:b":"yes","slot-unbootable:b":"no","snapshot-update-status":"none",
                  "partition-size:boot_b":hex(device.BOOT_BYTES), "partition-size:linux":hex(64*device.GIB),
                  "partition-size:userdata":hex(gpt.layout(self.pair).userdata*gpt.B)}
        dev.fb = lambda cmd,name: f"{name}: {values[name]}\nFinished."
        with patch.object(device,"run",return_value=Mock(stdout=b"serial fastboot")),patch.object(device.time,"sleep"):
            dev.fastboot(self.pair)
            dev.verify_fastboot_slot()
            values["current-slot"]="a"
            self.assertRaises(ValueError, dev.fastboot, self.pair)
            self.assertRaises(ValueError, dev.verify_fastboot_slot)
            values["current-slot"]="b\ncurrent-slot: a"
            self.assertRaises(ValueError, dev.verify_fastboot_slot)

    def run_menu(self, slot, *, changed=False):
        folder = self.work / slot.name
        (folder / "backup").mkdir(parents=True)
        (folder / "backup" / slot.filename).write_bytes(b"factory")
        (folder / "temporary.img").write_bytes(b"temp")
        (folder / "boot.img").write_bytes(b"new")
        old = boot.digest(b"factory")
        flash.save(folder/"backup/slot.json",slot.record(old))
        meta = dict(partuuid=IDENT, slot=slot.value, retained=False, live_boot_sha256=old,
                    image_sha256=boot.digest(b"temp"),signed=boot.digest(b"new"))
        dev = Mock(slot=slot)
        if changed:
            dev.verify_fastboot_slot.side_effect = [None, None, ValueError("changed")]
        dev.fb.side_effect = ["Booting OKAY OKAY"]*2 + [f"Writing '{slot.boot}' OKAY", ""]
        with patch.object(actions, "STOCK",old), patch.object(actions, "confirm") as confirm:
            if changed:
                self.assertRaises(ValueError,actions.menu,dev,folder,self.pair,old,meta)
                self.assertFalse((folder/"boot-started.json").exists())
            else:
                actions.menu(dev,folder,self.pair,old,meta)
                self.assertEqual(confirm.call_args.args[1],"FLASH "+slot.boot.upper())
                self.assertEqual(dev.fb.call_args_list[2].args,("flash",slot.boot,folder/"boot.img"))
                self.assertEqual(json.loads((folder/"boot-ok.json").read_text())["slot"],slot.value)
        self.assertEqual([x.args[0] for x in dev.fb.call_args_list],
                         ["boot","boot"] + ([] if changed else ["flash","reboot"]))

    def test_two_temporary_boots_then_only_current_slot(self):
        for slot in Slot:
            self.run_menu(slot)

    def test_fastboot_changed_after_consent(self):
        self.run_menu(Slot.B,changed=True)
