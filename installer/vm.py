"""QEMU has a synthetic disk only. No network, physical devices or USB."""

from common import *
from gpt import MIN_GIB
from initramfs import archive, cpio
import gzip
from concurrent.futures import ThreadPoolExecutor


def tools(host):
    sums = json.loads((ROOT / "installer/alpine.json").read_text())
    url = "https://dl-cdn.alpinelinux.org/alpine/v3.23/"

    def get(name):
        names = {
            "mini.tar.gz": "alpine-minirootfs-3.23.8-x86_64.tar.gz",
            "alpine-virt.iso": "alpine-virt-3.23.8-x86_64.iso",
        }
        if name in names:
            return fetch(host / name, url + "releases/x86_64/" + names[name], sums[name])
        return fetch(host / "apk" / name, url + "main/x86_64/" + name, sums[name])

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(get, sums))
    out = host / "alpine"
    seven = tool("7z")
    run(
        seven,
        "x",
        "-y",
        "-o" + str(out),
        host / "alpine-virt.iso",
        "boot/vmlinuz-virt",
        "boot/modloop-virt",
        stdout=sp.DEVNULL,
    )
    run(
        seven,
        "x",
        "-y",
        "-o" + str(out / "mod"),
        out / "boot/modloop-virt",
        "-ir!*.ko",
        "-ir!modules.dep",
        stdout=sp.DEVNULL,
    )
    return sums


def customize(work, host, ident, bundle, sources, target):
    need(target.ident == ident and target.gib >= MIN_GIB, "目标分区不匹配")
    sectors = str(target.gib * GIB // 512)
    linux_id(ident)
    disk = checked(work / "root.ext4")
    need("," not in str(disk) and disk.stat().st_size == raw_size(sources), "构建路径/尺寸不正确")
    need(sha(disk) == raw_hash(sources), "原始镜像 SHA-256 不符")
    sums = tools(host)
    exe = Path(tool("qemu-system-x86_64"))
    sysdir = ROOT / "system"
    a = archive(host, (sysdir / "init.sh").read_text().replace("@LINUX_SECTORS@", sectors))

    def add(name, data):
        for folder in reversed(Path(name).parents):
            if str(folder) != ".":
                a[folder.as_posix()] = (0o40755, 0, 0, b"")
        a[name] = (0o100644, 0, 0, data)

    for name in sums:
        if name.endswith(".apk"):
            add("apk/" + name, (host / "apk" / name).read_bytes())
    boot = next(name for name in sources if name.startswith("caihong-boot-linux-"))
    kernel = boot.removeprefix("caihong-boot-linux-").removesuffix(".img")
    for f in sysdir.iterdir():
        if f.is_file():
            add(
                "kit/" + f.name,
                f.read_bytes()
                .replace(b"@KERNEL@", kernel.encode())
                .replace(b"@LINUX_START@", str(target.start * 8).encode())
                .replace(b"@LINUX_SECTORS@", sectors.encode())
                .replace(b"@UUID@", ident.encode())
                .replace(b"@DISPLAY@", str(uuid.uuid4()).encode()),
            )
    for f in bundle.rglob("*"):
        if f.is_file():
            add("kit/apps/" + f.relative_to(bundle).as_posix(), f.read_bytes())
    init = work / "alpine.cpio.gz"
    init.write_bytes(gzip.compress(cpio(a), compresslevel=1, mtime=0))
    with disk.open("r+b") as f:
        f.truncate(target.gib * GIB)
    flags = ["-L", str(exe.parent / "share")] if (exe.parent / "share").is_dir() else []
    args = [
        "-machine",
        "q35,accel=tcg",
        "-cpu",
        "max",
        "-no-reboot",
        "-display",
        "none",
        "-nodefaults",
        "-nic",
        "none",
        "-monitor",
        "none",
        "-serial",
        "stdio",
        "-m",
        "2048",
        "-smp",
        "3",
        "-kernel",
        host / "alpine/boot/vmlinuz-virt",
        "-initrd",
        init,
        "-append",
        "console=ttyS0 rdinit=/init loglevel=3 panic=1 random.trust_cpu=on",
        "-drive",
        f"if=none,id=d0,format=raw,file={disk},readonly=off",
        "-device",
        "virtio-blk-pci,drive=d0,serial=OPD-KIT",
    ]
    log = work / "vm.log"
    with log.open("wb") as out:
        run(exe, *flags, *args, stdin=sp.DEVNULL, stdout=out, stderr=sp.STDOUT, timeout=1500)
    need("OPD_KIT_COMPLETE" in log.read_text(errors="replace"), "镜像准备失败，查看 " + str(log))
    print("Armada 镜像已扩容并通过离线文件系统检查")
