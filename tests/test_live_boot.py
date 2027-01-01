"""Synthetic boot images and USB mocks only. No local device files or tools."""
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_offline import synthetic
import actions, boot, device, flash, gpt


IDENT = "65766572-7974-4869-8e67-697366696e65"


class LiveBootTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.file = self.work / "backup/boot_a.img"
        self.file.parent.mkdir()

    def test_install_rejects_external_boot_before_device_access(self):
        with patch.object(flash, "Device", side_effect=AssertionError):
            for mode in ("install", "partition"):
                args = SimpleNamespace(mode=mode, stock=Path("old.img"))
                with self.assertRaisesRegex(ValueError, "仅供离线"):
                    flash.execute(args)

    def test_snapshot_must_match_initial_read_and_current_device(self):
        self.file.write_bytes(b"snapshot")
        expected = flash.sha(self.file)
        record = self.file.parent / "slot.json"
        flash.save(record, device.Slot.A.record(expected))
        flash.save(self.file.parent / "checksums.json", {self.file.name: expected, record.name:flash.sha(record)})
        dev, pair = Mock(), synthetic()
        dev.slot = device.Slot.A
        dev.backup.return_value = expected
        self.assertRaises(ValueError, flash.capture_boot, dev, self.work, pair, "stale")
        dev.probe.assert_not_called()
        self.assertEqual(flash.capture_boot(dev, self.work, pair, expected), self.file)
        dev.slot = device.Slot.B
        self.assertRaises(ValueError, flash.capture_boot, dev, self.work, pair, expected)

    def test_reinstall_only_uses_this_run_and_skips_menu_flash(self):
        pair = gpt.prepare(synthetic(), IDENT)
        source = self.work / "inputs"
        source.mkdir()
        (source / next(iter(flash.SOURCES))).touch()
        # Keep a tempting old boot next to the downloaded ARM files.
        (source / "boot_a.img").write_bytes(b"old")
        dev = Mock()
        dev.slot = device.Slot.A
        dev.hardware = device.Hardware(12, 256, "HN8T15DEHKX075", "A003")
        dev.probe.return_value = pair
        dev.bootsum.return_value = boot.digest(b"live")
        def backup(work, actual):
            self.assertEqual(actual, pair)
            f = work / "backup/boot_a.img"
            f.parent.mkdir()
            f.write_bytes(b"live")
            record = f.parent / "slot.json"
            flash.save(record, dev.slot.record(flash.sha(f)))
            flash.save(f.parent / "checksums.json", {f.name: flash.sha(f), record.name:flash.sha(record)})
            return flash.sha(f)
        dev.backup.side_effect = backup
        args = SimpleNamespace(mode="install", work=self.work, source=source, public_key=None)
        meta = dict(live_boot_sha256=dev.bootsum.return_value, partuuid=IDENT, retained=True, slot="a")
        with patch.object(flash, "Device", return_value=dev), patch.object(flash, "verify_sources"), \
                patch.object(flash, "require_pc"), patch.object(flash, "build_image", return_value=({}, meta)) as build, \
                patch.object(actions, "helpers", return_value={}), patch.object(actions, "install_root") as root, \
                patch.object(actions, "menu", side_effect=AssertionError):
            flash.execute(args, items_selected=[])
            work = dev.backup.call_args.args[0]
            self.assertEqual(build.call_args.args[3], work / "backup/boot_a.img")
            self.assertEqual(build.call_args.kwargs["live_sha"], dev.bootsum.return_value)
            root.assert_called_once()
            dev.fastboot.assert_not_called()
            dev.fb.assert_not_called()

    def test_boot_change_during_confirmation_blocks_final_flash(self):
        dev, pair = Mock(), gpt.prepare(synthetic(), IDENT)
        dev.slot = device.Slot.A
        dev.fb.return_value = "Booting OKAY OKAY"
        self.file.write_bytes(b"stock")
        (self.work / "temporary.img").write_bytes(b"temporary")
        (self.work / "boot.img").write_bytes(b"signed")
        previous = boot.digest(b"stock")
        flash.save(self.file.parent / "slot.json", dev.slot.record(previous))
        meta = dict(live_boot_sha256=previous, partuuid=IDENT, retained=False, slot="a",
                    image_sha256=boot.digest(b"temporary"), signed=boot.digest(b"signed"))
        def answer(message, token):
            if token == "FLASH BOOT_A":
                dev.probe.side_effect = ValueError("slot or boot changed")
        with patch.object(actions, "STOCK", previous), patch.object(actions, "confirm", side_effect=answer):
            with self.assertRaisesRegex(ValueError, "slot or boot changed"):
                actions.menu(dev, self.work, pair, previous, meta)
        self.assertEqual([call.args[0] for call in dev.fb.call_args_list], ["boot", "boot"])
        self.assertFalse((self.work / "boot-started.json").exists())

    def test_wrong_slot_or_changed_mapping(self):
        dev = object.__new__(device.Device)
        dev.slot = device.Slot.A
        for answers in [["_b"], ["_a", "/dev/block/sde14"], ["_a", "/dev/block/sde13", ""]]:
            dev.shell = Mock(side_effect=answers)
            self.assertRaises(ValueError, dev.bootsum)
        dev.shell = Mock(side_effect=["_a", "/dev/block/sde13", device.STOCK+"  /dev/block/sde13"])
        self.assertEqual(dev.bootsum(), device.STOCK)

    def test_reject_offline_and_retained_before_fastboot(self):
        pair, dev = gpt.prepare(synthetic(), IDENT), Mock()
        dev.slot = device.Slot.A
        for live, retained in [(None, False), (device.STOCK, True), ("stale", False)]:
            meta = dict(partuuid=IDENT, live_boot_sha256=live, retained=retained, slot="a")
            self.assertRaises(ValueError, actions.menu, dev, self.work, pair, device.STOCK, meta)
        dev.fastboot.assert_not_called()
        dev.fb.assert_not_called()

    def test_install_cannot_substitute_an_identical_external_file(self):
        external = self.work / "other.img"
        external.write_bytes(b"external")
        with patch.object(boot, "tool"), patch.object(boot, "compile_shim", side_effect=AssertionError):
            for f in (external, self.file):
                self.file.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "本次从平板"):
                    boot.build(self.work, None, None, f, IDENT, live_sha=boot.sha(external), slot=device.Slot.A)


class ExistingMenuTests(unittest.TestCase):
    def setUp(self):
        # Exercise the real R4 layout without Android binaries, Pillow or a compiler.
        header = bytearray(4096)
        header[:8] = b"ANDROID!"
        struct.pack_into("<I", header, 8, 128)
        struct.pack_into("<I", header, 40, 4)
        kernel = bytearray(range(128))
        struct.pack_into("<I", kernel, 4, 5 << 26)
        struct.pack_into("<Q", kernel, 16, 65536)
        self.android = bytes(header), bytes(kernel)
        self.raw = b"menu-" + IDENT.encode()
        self.enterContext(patch.object(boot, "ANDROID_PAYLOAD", boot.digest(header + kernel)))
        self.enterContext(patch.object(boot, "profile", return_value=boot.SOURCES))
        self.enterContext(patch.object(boot, "payloads", return_value=(bytes(kernel), b"dtb")))
        self.blob = boot.make(self.android, None, self.raw)

    def test_recover_android_and_reject_damaged_menu(self):
        self.assertEqual(boot.restore_android(self.blob), self.android)
        mo = 4096 + boot.u64(self.blob, 4096 + 32)
        for pos in [0, 44, 4096+32, 4096+92, mo, mo+20, mo+68]:
            bad = bytearray(self.blob)
            bad[pos] ^= 1
            self.assertRaises(ValueError, boot.restore_android, bad)
        self.assertRaises(ValueError, boot.restore_android, self.blob[:4096])

    def test_retain_only_exact_menu_and_do_not_generate_flashable_image(self):
        n = len(self.blob)
        full = bytearray(self.blob + bytes(4096))
        struct.pack_into(">4sIIQQQ", full, len(full)-64, b"AVBf", 1, 0, n, n, 256)
        with tempfile.TemporaryDirectory() as tmp, patch.object(boot, "BOOT_BYTES", len(full)), \
                patch.object(boot, "compile_shim", return_value=self.raw) as compile_shim, \
                patch.object(boot, "tool"), patch.object(boot, "details"), patch.object(boot, "avb") as avb:
            work = Path(tmp).resolve()
            f = work / "backup/boot_a.img"
            f.parent.mkdir()
            f.write_bytes(full)
            def build():
                return boot.build(work, None, None, f, IDENT, live_sha=boot.sha(f), slot=device.Slot.A)
            compile_shim.return_value = b"different"
            with self.assertRaisesRegex(ValueError, "本机菜单"):
                build()
            avb.assert_not_called()
            compile_shim.return_value = self.raw
            avb.side_effect = ValueError("invalid footer")
            self.assertRaises(ValueError, build)
            self.assertFalse((work / "menu.json").exists())
            avb.side_effect = None
            meta = build()
            self.assertTrue(meta["retained"])
            self.assertEqual(meta["live_boot_sha256"], boot.digest(full))
            self.assertEqual(avb.call_args.args[0], "verify_image")
            self.assertEqual({f.name for f in work.iterdir()}, {"backup", "menu.json"})
            self.assertEqual(f.read_bytes(), full)
