"""No Android devices. Test the same wire protocol and bounds as the Windows installer."""
from pathlib import Path
import io
import struct
import sys
import tempfile
import unittest
import uuid
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"windows"))
import worker
from test_offline import synthetic, LAST
from common import GIB, STOCK
import gpt, flash, device, actions

BIG = 123000320
ID = str(uuid.uuid4())


def filesystem(blocks, main, users):
    a = bytearray(3072)
    segments = (blocks-main)//512
    for off, n in [(0,0xf2f52010), (16,12), (20,9), (24,1), (44,segments),
                   (68,segments), (72,512), (76,512), (92,main)]:
        struct.pack_into("<I",a,off,n)
    struct.pack_into("<Q",a,36,blocks)
    sb = (bytes(1024)+a)*2
    cps = [bytearray(4096),bytearray(4096)]
    struct.pack_into("<QQQ",cps[1],0,8,users,1000)
    return sb, cps


class Sizes(unittest.TestCase):
    def test_same_device_range(self):
        for ram, gb, blocks in [(8,128,30277632), (12,256,LAST+1), (12,512,BIG), (16,512,BIG+1024)]:
            old = synthetic(blocks-1)
            geom = gpt.layout(old)
            self.assertEqual(device.ram_tier((ram-1)*1024**2),ram)
            self.assertEqual(gpt.storage_gb(geom.blocks),gb)
            for size in (24,25,64,geom.userdata//gpt.PER_GIB-16):
                new = gpt.prepare(old,ID,size)
                target = gpt.layout(new)
                self.assertEqual(target.start,blocks-5-size*gpt.PER_GIB)
                self.assertEqual(target.userdata,geom.userdata-size*gpt.PER_GIB)
                self.assertEqual(target.ident,ID)
                self.assertEqual(target.gib,size)
                for a,b,allowed in zip(old,new,({1,2},{0,4})):
                    self.assertEqual({i//4096 for i,(x,y) in enumerate(zip(a,b)) if x!=y},allowed)
                self.assertEqual(new[1][:13*128+40],old[1][:13*128+40])
                self.assertRaises(ValueError,flash.supported,new,"install",size+1)
                self.assertRaises(ValueError,gpt.prepare,new,ID,size)

    @patch("device.single",return_value="test-device")
    def test_probe_variants_without_usb(self, single):
        for ram,blocks,dm,linux,slot in [(12,LAST+1,46,64,device.Slot.A),
                                        (12,BIG,72,0,device.Slot.B),(16,BIG,70,129,device.Slot.B)]:
            pair = synthetic(blocks-1)
            if linux:
                pair = gpt.prepare(pair,ID,linux)
            geom = gpt.layout(pair)
            dev = object.__new__(device.Device)
            dev.serial="test-device"
            dev.sectors=Mock(return_value=pair)
            values = [
                f"OPD2404_17.0.0.101(CN01)\n{slot.suffix}\n1","0",
                f'androidboot.vbmeta.device_state = "unlocked"\nandroidboot.slot_suffix = "{slot.suffix}"\n'
                'androidboot.boot_devices = "soc/1d84000.ufshc"',
                f"MemTotal: {(ram-1)*1024**2} kB","91","UFS_TEST\nA010",slot.node,
                *[f"Parcel(00000000 {v:08x})" for v in (slot.index,slot.index,2,0,1,1)],"0",
                f"/dev/block/dm-{dm} /data f2fs rw,seclabel 0 0","/dev/block/sda14",
                f"8:0 {gpt.DATA*8} {geom.userdata*8} {geom.userdata*8} userdata","sda14",
            ]
            if linux:
                values.extend(["/dev/block/sda15",f"{geom.start*8} {linux*2097152} 8:15","",""])
            else:
                values.append("")
            dev.shell=Mock(side_effect=values)
            self.assertEqual(dev.probe(),pair)
            self.assertIs(dev.slot,slot)
            self.assertIn("by-name/"+slot.boot,dev.shell.call_args_list[6].args[0])
            for index in (11,12):
                self.assertTrue(dev.shell.call_args_list[index].args[0].endswith(f" i32 {slot.index}"))
            self.assertEqual(dev.hardware.ram,ram)
            self.assertEqual(dev.hardware.storage,256 if blocks==LAST+1 else 512)
            self.assertEqual(dev.dm,f"dm-{dm}")
            self.assertIn(f"/sys/block/dm-{dm}/slaves",dev.shell.call_args_list[17].args[0])
            dev.shell=Mock(side_effect=[*values[:5],"WRONG A010",*values[6:]])
            self.assertRaises(ValueError,dev.probe)
            other = device.Slot.A if slot is device.Slot.B else device.Slot.B
            for index, change in [
                (0,values[0].replace(slot.suffix,other.suffix)),
                (2,values[2].replace(slot.suffix,other.suffix)),
                (2,values[2]+'\nandroidboot.slot_suffix = "_a"'),
                (6,other.node),(7,f"Parcel(00000000 {other.index:08x})"),
                (8,f"Parcel(00000000 {other.index:08x})"),(9,"Parcel(00000000 00000001)"),
                (10,"Parcel(00000000 00000003)"),(11,"Parcel(00000000 00000000)"),
                (12,"Parcel(00000000 00000000)"),(13,"1")]:
                changed=values.copy()
                changed[index]=change
                dev.shell=Mock(side_effect=changed)
                self.assertRaises(ValueError,dev.probe)
                self.assertIs(dev.slot,slot)

    def test_unknown_and_impossible_sizes(self):
        for blocks in (0,10,80000000,1<<40):
            self.assertRaises(ValueError,gpt.storage_gb,blocks)
        geom = gpt.layout(synthetic())
        self.assertEqual(geom.limit(91*GIB+GIB-1),75)
        self.assertEqual(geom.limit(5*GIB),0)
        for free in (-1,999*GIB,40.5*GIB):
            self.assertRaises(ValueError,geom.limit,free)
        for gib in (-1,23,True,24.5,76,512):
            self.assertRaises(ValueError,geom.require_space,gib,91*GIB)
        self.assertEqual(geom.require_space(24,40*GIB),24)
        self.assertRaises(ValueError,geom.require_space,24,40*GIB-1)

    def test_real_disk_must_match_both_gpt_headers(self):
        import base64
        dev = object.__new__(device.Device)
        old = synthetic()
        dev.shell = Mock(side_effect=[f"{BIG*8} 4096", *(base64.b64encode(b).decode() for b in old)])
        self.assertRaises(ValueError,dev.sectors,"sda")

    def test_android_df(self):
        df = "/dev/block/dm-72 1000000 420000 510000 49% /data"
        self.assertEqual(device.free_bytes(df,"dm-72"),510000*1024)
        for bad in ("",df.replace("510000","710000"),df.replace("72","46"),df+"x"):
            self.assertRaises(ValueError,device.free_bytes,bad,"dm-72")

    def test_f2fs_checks(self):
        for count, main, users in [(57536783,175616,57185792),(40759567,175616,40408576),
                                   (119231247,350208,118000000)]:
            sb,cps = filesystem(count,main,users)
            self.assertEqual(device.filesystem(sb,cps,count),(main,users))
            self.assertRaises(ValueError,device.filesystem,sb,cps,count+512)
            self.assertRaises(ValueError,device.filesystem,sb[:-1]+b"x",cps,count)
            struct.pack_into("<I",cps[1],132,0x4000)
            self.assertRaises(ValueError,device.filesystem,sb,cps,count)

    def test_windows_size_dialog(self):
        def choose(text, free, remaining, pc):
            dev=Mock()
            dev.free.side_effect=[free*GIB,remaining*GIB]
            dev.hardware=device.Hardware(16,512,"TEST","01")
            with patch.object(worker.shutil,"disk_usage",return_value=Mock(free=pc*GIB)), \
                 patch.object(worker,"send") as send, patch.object(sys,"stdin",io.StringIO(text)):
                selected=worker.capacity(dev,synthetic(BIG-1),Path("dummy"),True)
                return selected,send.call_args.args[5]
        self.assertEqual(choose("64",91,91,150),(64,75))
        self.assertEqual(choose("100",300,300,132),(100,100))
        for args in [("",91,91,150), ("76",91,91,150), ("25.5",91,91,150),
                     ("64",91,79,150), ("101",300,300,132), ("24",39,39,132), ("24",90,90,55)]:
            self.assertRaises(ValueError,choose,*args)

    def test_worker_passes_only_approved_size(self):
        old=synthetic(BIG-1)
        with tempfile.TemporaryDirectory() as d, patch.object(worker.device,"dialog"), \
             patch.object(worker,"ask",return_value=True), patch.object(worker,"send"), \
             patch.object(worker.device,"Device") as make, patch.object(worker.portable,"prepare"), \
             patch.object(worker.release,"download",return_value=Path(d)) as download, \
             patch.object(worker.flash,"execute") as execute, \
             patch.object(worker.shutil,"disk_usage",return_value=Mock(free=200*GIB)):
            dev=make.return_value
            dev.hardware=device.Hardware(16,512,"TEST","01")
            dev.slot=device.Slot.B
            dev.probe.return_value=old
            dev.bootsum.return_value=STOCK
            dev.free.return_value=160*GIB
            cfg=dict(mode="auto",items=[],work=d,source="")
            with patch.object(sys,"stdin",io.StringIO("")):
                self.assertRaises(ValueError,worker.main,cfg)
            execute.assert_not_called()
            download.assert_not_called()
            with patch.object(sys,"stdin",io.StringIO("129")):
                worker.main(cfg)
            download.assert_called_once_with(Path(d).resolve(),install_gib=129)
            request=execute.call_args.args[0]
            self.assertEqual((request.mode,request.size_gib),("partition",129))
            self.assertIs(execute.call_args.kwargs["expected_device"][-1],device.Slot.B)
            dev.backup.assert_not_called()

    def test_space_loss_after_final_consent(self):
        old = synthetic()
        new = gpt.prepare(old,ID,77)
        dev = Mock()
        dev.free.side_effect = [100*GIB,100*GIB,100*GIB,93*GIB-1]
        files = {"shrink.arm64":"","layout.arm64":""}
        with tempfile.TemporaryDirectory() as t, patch.object(actions,"stage"), \
             patch.object(actions,"confirm") as consent:
            self.assertRaises(ValueError,actions.partition,dev,Path(t),"unused",old,new,STOCK,files,7*GIB)
            self.assertEqual(consent.call_args.args[1],"COMMIT GPT")
            dev.shell.assert_not_called()
            self.assertFalse((Path(t)/"partition-started.json").exists())

    def test_different_image_cannot_be_staged(self):
        dev = Mock()
        new=gpt.prepare(synthetic(),ID,81)
        with patch.object(actions,"stage") as stage:
            self.assertRaises(ValueError,actions.install_root,dev,None,None,new,STOCK,{"gib":64},{},ID)
            stage.assert_not_called()

    def test_fastboot_sizes(self):
        pair=gpt.prepare(synthetic(BIG-1),ID,129)
        layout=gpt.layout(pair)
        dev=object.__new__(device.Device)
        dev.serial,dev.fastpath="ABC","fake"
        dev.slot=device.Slot.A
        dev.adb=Mock()
        values={"product":"pineapple","current-slot":"a","unlocked":"yes","is-userspace":"no",
                "slot-successful:a":"yes","slot-unbootable:a":"no","snapshot-update-status":"none",
                "partition-size:boot_a":hex(device.BOOT_BYTES),"partition-size:linux":hex(129*GIB),
                "partition-size:userdata":hex(layout.userdata*gpt.B)}
        dev.fb=lambda cmd,name:f"{name}: {values[name]}"
        with patch.object(device,"run",return_value=Mock(stdout=b"ABC fastboot")),patch.object(device.time,"sleep"):
            dev.fastboot(pair)
            values["partition-size:linux"]=hex(64*GIB)
            self.assertRaises(ValueError,dev.fastboot,pair)
