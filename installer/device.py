"""Single OPD2404 on USB. Identify again at each destructive boundary."""

from common import *
import base64, re, time
import gpt

BOOT_BYTES = 192 << 20
PARTITIONS = "boot_a init_boot_a vendor_boot_a dtbo_a vbmeta_a vbmeta_system_a vbmeta_vendor_a abl_a abl_b persist nonmodemst1 nonmodemst2 modem_a modem_b".split()


# The GUI supplies a blocking dialog. Command line sessions keep typed confirmation.
dialog = None

def confirm(message, token):
    if dialog is not None:
        need(dialog(message,token), "已取消后续操作")
        return
    print("\n" + message, flush=True)
    need(input("确认请输入 " + token + "，其他输入停止：").strip() == token, "已取消后续操作")


def single():
    rows = (
        run(tool("adb"), "devices", "-l", capture_output=True, timeout=15).stdout.decode().splitlines()
    )
    rows = [line.split() for line in rows[1:] if line.strip()]
    need(
        len(rows) == 1
        and len(rows[0]) > 2
        and rows[0][1] == "device"
        and "model:OPD2404" in rows[0]
        and "device:OP5D77L1" in rows[0]
        and re.fullmatch("[A-Za-z0-9_-]+", rows[0][0]),
        "只连接一台已授权的 OPD2404，使用 USB ADB",
    )
    return rows[0][0]


class Device:
    def __init__(self):
        self.serial = single()
        self.adbpath = tool("adb")
        self.fastpath = tool("fastboot")

    def adb(self, *args, timeout=120, **kwargs):
        return run(self.adbpath, "-s", self.serial, *args, timeout=timeout, stderr=sp.PIPE, **kwargs)

    def shell(self, cmd, timeout=120, root=True):
        need("'" not in cmd, "命令中出现未预期的引号")
        p = self.adb(
            "shell", "-T", "-n", "su -c '" + cmd + "'" if root else cmd, timeout=timeout, stdout=sp.PIPE
        )
        need(not p.stderr, "ADB 出现意外输出，请停止并检查设备")
        return p.stdout.decode().replace("\r", "").strip()

    def sectors(self, disk):
        need(re.fullmatch("sd[a-f]", disk), "LUN 超出范围")
        size, block = map(
            int,
            self.shell(f"cat /sys/block/{disk}/size /sys/block/{disk}/queue/logical_block_size").split(),
        )
        need(block == 4096 and size % 8 == 0 and size >= 88, "扇区布局异常")
        if disk == "sda":
            need(size == 490446848, "仅支持实测的 256 GB 存储")

        def read(start, n):
            data = self.shell(
                f"set -o pipefail; dd if=/dev/block/{disk} bs=4096 skip={start} count={n} 2>/dev/null | base64 -w 0"
            )
            data = base64.b64decode(data, validate=True)
            need(len(data) == n * 4096, "GPT 读取不完整")
            return data

        return read(0, 6), read(size // 8 - 5, 5)

    def bootsum(self):
        return self.shell("sha256sum /dev/block/sde13", 240).split()[0]

    def probe(self, expected=None, boot=None):
        need(single() == self.serial, "USB 设备已变化")
        sh = self.shell
        props = sh(
            "getprop ro.build.display.id; getprop ro.boot.slot_suffix; getprop sys.boot_completed",
            root=False,
        )
        need(
            props.splitlines() == ["OPD2404_17.0.0.101(CN01)", "_a", "1"],
            "ColorOS 版本、槽位或启动状态不匹配",
        )
        need(sh("id -u") == "0", "需要为 ADB shell 授予 su 权限")
        cfg = dict(re.findall(r'androidboot\.(\S+)\s*=\s*"([^"]*)"', sh("cat /proc/bootconfig")))
        need(
            cfg.get("vbmeta.device_state") == "unlocked"
            and cfg.get("slot_suffix") == "_a"
            and cfg.get("boot_devices") == "soc/1d84000.ufshc",
            "引导锁或启动设备不匹配",
        )
        mem = int(re.search(r"(?m)^MemTotal:\s+(\d+) kB", sh("cat /proc/meminfo"))[1])
        need(9 * 1024**2 < mem < 13 * 1024**2, "仅限 12 GB 内存机型")
        need(int(sh("cat /sys/class/power_supply/battery/capacity")) >= 60, "电量请保持在 60% 以上")
        need(
            sh("cat /sys/block/sda/device/model /sys/block/sda/device/rev").split()
            == ["HN8T15DEHKX075", "A003"],
            "UFS 型号或固件不匹配",
        )
        need(sh("readlink -f /dev/block/by-name/boot_a") == "/dev/block/sde13", "boot_a 映射有误")
        for n, want in ((1, 0), (2, 0), (4, 0), (6, 1), (7, 1)):
            reply = sh(
                "/system/bin/service call android.hardware.boot.IBootControl/default "
                + str(n)
                + (" i32 0" if n >= 6 else "")
            )
            m = re.search(r"Parcel\(\s*00000000\s+([0-9a-fA-F]{8})\b", reply)
            need(m and int(m[1], 16) == want, "A 槽未成功启动或正在合并系统更新")
        need(sh("stat -c %s /metadata/ota/state; ls -A /metadata/ota/snapshots") == "0", "OTA 状态异常")
        pair = self.sectors("sda")
        ident = gpt.inspect(pair)
        if expected is not None:
            need(pair == expected, "GPT 已发生改变")
        if boot is not None:
            need(self.bootsum() == boot, "boot_a 与预期不符")
        size = "326076536" if ident else "460294264"
        need(
            sh("cat /sys/block/sda/sda14/size /sys/block/dm-46/size /sys/block/dm-46/dm/name").split()
            == [size, size, "userdata"],
            "userdata 映射不符",
        )
        need(sh("ls -1 /sys/block/dm-46/slaves") == "sda14", "加密层后端不符")
        if ident:
            need(sh("readlink -f /dev/block/by-name/linux") == "/dev/block/sda15", "Linux 分区映射错误")
            need(
                " 8:15 " not in sh("cat /proc/self/mountinfo")
                and not sh("ls -A /sys/block/sda/sda15/holders"),
                "Linux 分区正在使用",
            )
        else:
            need(
                sh("if test -e /dev/block/sda15; then echo present; fi") == "", "磁盘布局已变，请先检查"
            )
        print("OPD2404 · A 槽 · " + ("已识别 64 GiB linux" if ident else "尚未分区"), flush=True)
        return pair

    def backup(self, work, pair):
        folder = work / "backup"
        folder.mkdir()
        sums = {}
        for disk in ["sda", "sdb", "sdc", "sdd", "sde", "sdf"]:
            data = self.sectors(disk)
            need(data == self.sectors(disk) and (disk != "sda" or data == pair), "GPT 两次读取不一致")
            for side, content in zip(["primary", "secondary"], data):
                f = folder / (disk + "-" + side + ".bin")
                f.write_bytes(content)
                need(f.read_bytes() == content, "备份回读不一致")
                sums[f.name] = sha(f)
        for name in PARTITIONS:
            print("备份和校验", name, flush=True)
            dev = self.shell("readlink -f /dev/block/by-name/" + name)
            need(re.fullmatch(r"/dev/block/sd[a-f][1-9]\d*", dev), "缺少关键分区 " + name)
            block = dev.rsplit("/", 1)[1]
            count = int(self.shell("cat /sys/class/block/" + block + "/size")) * 512
            need(0 < count <= 512 << 20, "关键分区长度异常")
            f = folder / (name + ".img")
            with f.open("xb") as out:
                p = self.adb("exec-out", "su -c 'cat " + dev + "'", stdout=out, timeout=480)
            need(not p.stderr and f.stat().st_size == count, "备份长度不匹配 " + name)
            sums[f.name] = sha(f)
            need(sums[f.name] == self.shell("sha256sum " + dev, 360).split()[0], "校验失败 " + name)
        save(folder / "checksums.json", sums)
        print("关键分区备份位于", folder, "，不含个人文件、应用或旧 Linux。")
        return sums["boot_a.img"]

    def fb(self, *args, timeout=15):
        r = run(self.fastpath, "-s", self.serial, *args, capture_output=True, timeout=timeout)
        return (r.stderr + r.stdout).decode(errors="replace")

    def fastboot(self, with_linux):
        self.adb("reboot", "bootloader")
        for _ in range(60):
            time.sleep(1)
            rows = run(self.fastpath, "devices", capture_output=True, timeout=8).stdout.decode().split()
            if rows:
                break
        need(rows == [self.serial, "fastboot"], "找不到相同设备的 Bootloader Fastboot")
        values = {
            "product": "pineapple",
            "current-slot": "a",
            "unlocked": "yes",
            "is-userspace": "no",
            "slot-successful:a": "yes",
            "slot-unbootable:a": "no",
            "snapshot-update-status": "none",
            "partition-size:boot_a": BOOT_BYTES,
            "partition-size:userdata": (40759567 if with_linux else 57536783) * 4096,
        }
        if with_linux:
            values["partition-size:linux"] = 64 * GIB
        for name, expected in values.items():
            m = re.search("(?m)^" + re.escape(name) + r":\s*(\S+)", self.fb("getvar", name))
            need(
                m and (int(m[1], 0) if isinstance(expected, int) else m[1]) == expected,
                "Fastboot 检查失败 " + name,
            )
        print("已确认 Bootloader Fastboot，A 槽正常且已解锁")

    def wait_android(self, pair, boot):
        print("等待 ColorOS 完成启动，请解锁屏幕并允许 USB 调试。", flush=True)
        self.adb("wait-for-device", timeout=300)
        for _ in range(120):
            if self.shell("getprop sys.boot_completed", root=False) == "1":
                time.sleep(5)
                return self.probe(pair, boot)
            time.sleep(2)
        raise TimeoutError("尚未确认 ColorOS 启动")
