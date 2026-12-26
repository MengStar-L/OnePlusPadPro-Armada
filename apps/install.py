"""Install on a prepared image in the VM or locally in the running Armada OS."""

import base64
import os
from pathlib import Path
import argparse
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from catalog import choose, ITEMS
from kconfig import adjust_kde, DESKTOP


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def pub(data):
    fields = data.strip().split()
    need(
        len(fields) >= 2 and fields[0] == b"ssh-ed25519" and b"\n" not in data.strip(),
        "需要单行 Ed25519 公钥",
    )
    key = base64.b64decode(fields[1], validate=True)
    need(len(key) == 51 and key[:19] == b"\0\0\0\x0bssh-ed25519\0\0\0\x20", "无效的公钥")
    return b" ".join(fields[:2]) + b"\n"


def config(name, old, items):
    on = (b"true", (b"false", b"0", b"1"))
    if name == "plasmakeyboardrc":
        return adjust_kde(
            old, b"General", {b"enabledLocales": (b"en_US,zh_CN", (b"", b"en_US", b"zh_CN"))}
        )
    if "keyboard" in items:
        old = adjust_kde(
            old, b"Wayland", {b"InputMethod": (DESKTOP, (b"",)), b"VirtualKeyboardEnabled": on}
        )
    if "gesture" in items:
        old = adjust_kde(old, b"TouchEdges", {b"Right": (b"ShowDesktop", (b"None", b""))})
        old = adjust_kde(old, b"ScreenEdges", {b"RemainActiveOnFullscreen": on})
    return old


def atomic(f, data, mode):
    if f.is_symlink() or (f.exists() and not f.is_file()):
        raise ValueError(f"拒绝覆盖链接或非文件 {f}")
    f.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=f.parent, delete=False) as out:
        out.write(data)
    tmp = Path(out.name)
    tmp.chmod(mode)
    tmp.replace(f)


def apply(root, items, folder, offline):
    need(set(items) <= ITEMS.keys(), "未知组件")
    home = root / "var/home/armada"

    def src(name):
        return (HERE / name).read_bytes()

    system = {}
    user = {}

    def put(folder, name, dest, mode=0o644):
        system[dest + "/" + name] = (src(folder + "/" + name), mode)

    def desk(folder, name):
        entry = src(folder + "/" + name + ".desktop")
        user["Desktop/" + name + ".desktop"] = (entry, 0o755)
        user[".local/share/applications/" + name + ".desktop"] = (entry, 0o644)

    if "controls" in items:
        put("controls", "opd-tablet", "usr/local/bin", 0o755)
        desk("controls", "opd-tablet")
    if "game-touch" in items:
        for name in ("opd-touch.py", "panel.py"):
            user[".local/share/opd-touch/" + name] = (src("game-touch/" + name), 0o644)
        user[".config/systemd/user/opd-touch.service"] = (src("game-touch/opd-touch.service"), 0o644)
        desk("game-touch", "opd-touch")
    if "keyboard" in items:
        need((root / DESKTOP.decode().lstrip("/")).is_file(), "缺少 Plasma Keyboard")
    if "ssh" in items:
        key = pub((folder / "client.pub").read_bytes())
        old = root / "etc/opd-ssh/client.pub"
        if old.exists():
            need(pub(old.read_bytes()) == key, "已配置其他公钥，拒绝替换")
        system["etc/opd-ssh/client.pub"] = (key, 0o644)
        put("ssh", "opd-ssh", "usr/local/sbin", 0o755)
        put("ssh", "opd-debug", "usr/local/bin", 0o755)
        put("ssh", "sshd_config", "etc/opd-ssh")
        put("ssh", "opd-ssh@.service", "etc/systemd/system")
        put("ssh", "36-opd-ssh.rules", "etc/polkit-1/rules.d")
        put("ssh", "opd-usb.xml", "etc/firewalld/zones")
        desk("ssh", "opd-debug")
    if "mtp" in items:
        elf = (folder / "umtprd").read_bytes()
        need(elf[:6] == b"\x7fELF\x02\x01" and elf[18:20] == b"\xb7\x00", "需 ARM64 静态 umtprd")
        put("mtp", "opd-mtp", "usr/local/sbin", 0o755)
        put("mtp", "opd-usb-transfer", "usr/local/bin", 0o755)
        put("mtp", "35-opd-mtp.rules", "etc/polkit-1/rules.d")
        put("mtp", "opd-mtp.service", "etc/systemd/system")
        put("mtp", "umtprd.conf", "var/lib/opd-mtp")
        system["var/lib/opd-mtp/umtprd"] = (elf, 0o755)
        desk("mtp", "opd-usb-transfer")

    def personal():
        configs = []
        if {"keyboard", "gesture"}.intersection(items):
            configs.append("kwinrc")
        if "keyboard" in items:
            configs.append("plasmakeyboardrc")
        for name in configs:
            f = home / ".config" / name
            old = f.read_bytes() if f.exists() else b""
            edited = config(name, old, items)
            if old != edited and old and not f.with_suffix(".opd-bak").exists():
                atomic(f.with_suffix(".opd-bak"), old, 0o600)
            user[".config/" + name] = (edited, 0o600)
        for dest, (data, mode) in user.items():
            atomic(home / dest, data, mode)
        if "game-touch" in items:
            link = (
                home
                / ".config/systemd/user/gamescope-session-plus@steam.service.wants/opd-touch.service"
            )
            link.parent.mkdir(exist_ok=True, parents=True)
            if not link.is_symlink():
                link.symlink_to("../opd-touch.service")
            need(os.readlink(link) == "../opd-touch.service", "触控服务的链接不一致")

    # Run the home directory step as the desktop user, even for the VM image.
    if os.fork() == 0:
        try:
            os.setgroups([])
            os.setgid(1000)
            os.setuid(1000)
            personal()
        except BaseException as exc:
            print(exc, file=sys.stderr, flush=True)
            os._exit(1)
        os._exit(0)
    need(os.wait()[1] == 0, "用户设置未完成")
    for dest, (data, mode) in system.items():
        f = root / dest
        need(f.parent.resolve().is_relative_to(root), "系统路径越界")
        atomic(f, data, mode)
        need(f.read_bytes() == data, "写后核验失败")
    if "mtp" in items:
        jail = root / "var/lib/opd-mtp"
        for name in (".", "dev", "dev/ffs-mtp", "files"):
            f = jail / name
            need(not f.is_symlink(), "共享目录不能指向链接")
            f.mkdir(exist_ok=True)
            f.chmod(0o700 if name == "files" else 0o755)
            if name == "files":
                os.chown(f, 1000, 1000)
    if not offline and set(items) & {"ssh", "mtp"}:
        sp.run(["systemctl", "daemon-reload"], check=True)


def main():
    arg = argparse.ArgumentParser(description="在本机 Armada 中独立安装所选组件")
    arg.add_argument("--bundle", type=Path, default=HERE)
    arg.add_argument("--only", nargs="+", choices=ITEMS)
    arg.add_argument("--vm", action="store_true", help=argparse.SUPPRESS)
    arg.add_argument("--desktop", action="store_true", help=argparse.SUPPRESS)
    a = arg.parse_args()
    if a.vm:
        need(
            Path("/sys/block/vda/serial").read_text().strip() == "OPD-KIT" and HERE == Path("/kit/apps"),
            "仅限构建虚拟机",
        )
    root = Path("/mnt") if a.vm else Path("/")
    need("ID=armada" in (root / "usr/lib/os-release").read_text().splitlines(), "仅供 Armada 使用")
    need(
        "device=caihong" in (root / "etc/caihong-rootfs-build-info").read_text().splitlines(),
        "设备不匹配",
    )
    need(
        os.getuid() == 0 and (root / "var/home/armada").stat().st_uid == 1000,
        "请用 sudo 运行，要求 armada 用户 UID 为 1000",
    )
    if a.vm:
        items = (HERE / "selected").read_text().split()
    else:
        items = a.only or (
            (HERE / "selected").read_text().split() if (HERE / "selected").is_file() else choose()
        )
        if not items:
            return
        if set(items) & {"mtp", "ssh"}:
            need((root / "usr/local/sbin/opd-storage").is_file(), "USB 和 SSH 需要本项目的存储保护服务")
        print("将安装", ", ".join(items))
        if a.desktop:
            need(os.environ.get("PKEXEC_UID")=="1000" and (HERE/"selected").is_file() and not a.only and a.bundle==HERE, "请通过桌面入口授权")
        elif input("确认安装请输入 INSTALL：") != "INSTALL":
            return
    apply(root, items, a.bundle.resolve(), a.vm)
    print("组件安装完成，下次登录后生效", items)


if __name__ == "__main__":
    main()
