"""Local ARM64 menu build, reversible Android payload and local AVB signature."""

from common import *
import struct, re, tempfile
from device import BOOT_BYTES, Slot

B = ROOT / "boot"
lib = B / "third_party/libfdt"
sys.path.insert(0, str(B))
ARG = b"opdshim.v=wait4"
# SHA-256 of the supported v4 header page plus the exact unpadded Android kernel.
# This checks a restored payload, never supplies any boot bytes.
ANDROID_PAYLOAD = "5fbf6a65fc82a559b64095cb42a1d3a5ca528c4bde9fde9ff6c3d5cb37043c12"
MANIFEST = (0x464D504B, 0, 1, 4, 0, 10000)
SAVED_WORDS = (0, 16, 32, 40, 48)


def digest(x):
    return hashlib.sha256(x).hexdigest()


def align(n, size):
    return (n + size - 1) // size * size


def entry(offset, size, kind, flags, alignment, name):
    b = struct.pack("<QQIIQIIIQI", offset, size, kind, flags, 0, 0, 0, alignment, 0, len(name)) + name
    return b.ljust(align(len(b), 4), b"\0")


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def stock(f):
    need(sha(checked(f)) == STOCK, "本机 boot 与已适配版本不匹配")
    with f.open("rb") as b:
        h = b.read(4096)
        k = b.read(u32(h, 8))
    assert (
        h[:8] == b"ANDROID!"
        and u32(h, 40) == 4
        and u32(h, 12) == 0
        and u32(h, 20) == 1584
        and not any(h[44:4096])
    )
    assert len(k) == 35899904 and u64(k, 16) == 37683200
    need(digest(h + k) == ANDROID_PAYLOAD, "原厂 Android 启动载荷不匹配")
    return h, k


def restore_android(blob):
    """Recover the Android header and kernel from our R4 format, never a second shim."""
    error = "当前 boot 不是受支持的双系统菜单，已停止。请保留现场备份。"
    need(len(blob) >= 4096 + 64 and blob[:8] == b"ANDROID!" and u32(blob, 40) == 4
         and blob[44:4096] == ARG.ljust(4052, b"\0"), error)
    image = memoryview(blob)[4096:]
    mo, ms, shim = struct.unpack_from("<QQQ", image, 32)
    need(len(image) == u32(blob, 8) == u64(image, 16) and ms >= 116
         and 64 <= shim < mo and mo + ms <= len(image)
         and struct.unpack_from("<IHHIII", image, mo) == MANIFEST, error)
    start, length, kind = struct.unpack_from("<QQI", image, mo + 60)
    need(start == 0 and kind == 1 and 64 <= length <= shim, error)
    header, kernel = bytearray(blob[:4096]), bytearray(image[:length])
    struct.pack_into("<I", header, 8, length)
    header[44:44 + len(ARG)] = bytes(len(ARG))
    for i, pos in enumerate(SAVED_WORDS):
        struct.pack_into("<Q", kernel, pos, u64(image, mo + 20 + 8 * i))
    need(digest(header + kernel) == ANDROID_PAYLOAD, "菜单内的 Android 内核或启动头不匹配，禁止重装")
    return bytes(header), bytes(kernel)


def installed_payload(f):
    with checked(f).open("rb") as fd:
        need(f.stat().st_size == BOOT_BYTES, "当前 boot 备份长度错误")
        fd.seek(-64, 2)
        footer = fd.read(64)
        length, offset, size = struct.unpack_from(">QQQ", footer, 12)
        need(footer.startswith(b"AVBf") and 4096 < length == offset < 100 * 1024**2
             and length % 4096 == 0 and 0 < size <= BOOT_BYTES - offset - 64,
             "当前 boot 不符合已安装菜单的格式")
        fd.seek(0)
        return fd.read(length)


def payloads(source):
    sources = profile(source)
    name = next(n for n in sources if n.startswith("caihong-boot-"))
    blob = checked(source / name).read_bytes()
    need(digest(blob) == sources[name][1], "配套启动文件校验失败")
    size = u32(blob, 8)
    off = 4096 + align(size, 4096)
    k, d = blob[4096 : 4096 + size], blob[off : off + u32(blob, 1648)]
    if sources == RELEASE:
        assert digest(k) == "24c1019550241e18504c148ffdf68680b84e1b7f37a87f1b5b9ecce9ea9457ef"
        assert digest(d) == "b92da2dd6f16fffe6f7241ce2ebc7758b9b87f5b4d63e1d2b997e4cc2072f4c8"
        assert b"Linux version 7.3.0-g77f2f22ff4f9 " in k
    else:
        assert digest(k) == (
            "93af065c3aef8b587390a4ddc2e0012bcf7858ec4278f1108a71cfa116f427b5"
            if sources == NEW
            else "c2e1c60352a9d612803d2b2eab55a6c6f43a470d2c50b343f90b90bcc0d8285c"
        )
        assert digest(d) == "efd64c43c27dd96937ab1b9b692a82a3201bcbd557ce61183f468de9696156f4"
    assert u64(k, 16) >= len(k) and k[56:60] == b"ARMd" and u64(k, 8) == 0 and len(d) <= 262144
    return k, d


def compile_shim(W, cache, k, ident, upstream_73=False, *, compare_r4=False):
    from lettering import write_font

    mark = cache / "armada-mark-white.svg"
    digest = "ee27cf5a201b9c8240ed540f676d31be4ee7e27688fe62c08ced54bb1050711b"
    if not mark.exists():
        import base64

        url = "https://api.github.com/repos/armada-os/armada/git/blobs/ca2eb74e509d18961008a81da6080fcfa45d4c21"
        with urllib.request.urlopen(url, timeout=30) as r:
            data = base64.b64decode(json.load(r)["content"])
        need(hashlib.sha256(data).hexdigest() == digest, "图标下载校验失败")
        with mark.open("xb") as f:
            f.write(data)
    need(sha(checked(mark)) == digest, "图标不符")
    write_font(W / "font.h", mark)
    keys = (
        (B / "keys.h")
        .read_text()
        .split("static const char *select_key(const void *dt){")[1]
        .split("    int released=")[0]
    )
    assert 'return "nokey"' in keys
    (W / "keysetup.inc").write_text(keys)
    zig = tool("zig")
    need(run(zig, "version", capture_output=True).stdout.strip() == b"0.14.1", "引导使用 Zig 0.14.1")
    kind = "menu"
    run(
        zig,
        "cc",
        '-DOPD_UUID="' + linux_id(ident) + '"',
        "-DOPD_KSIZE=" + str(len(k)),
        "-DOPD_KRUNTIME=" + str(u64(k, 16)),
        "-D" + kind.upper(),
        *(["-DOPD_COMPARE_R4"] if compare_r4 else []),
        *(["-DOPD_V02"] if upstream_73 else []),
        "-target",
        "aarch64-freestanding-none",
        "-Os",
        "-ffreestanding",
        "-fno-builtin",
        "-nostdlib",
        "-fno-stack-protector",
        "-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables",
        "-fno-stack-check",
        "-mgeneral-regs-only",
        "-mstrict-align",
        "-fpie",
        "-fno-sanitize=all",
        "-ffunction-sections",
        "-fdata-sections",
        "-fstack-usage",
        "-I",
        W,
        "-I",
        B,
        "-I",
        lib / "include",
        "-I",
        B / "third_party/kshim",
        "-Wl,--gc-sections,-T," + str(B / "entry.ld"),
        B / "entry.S",
        B / "route.c",
        B / "minlib.c",
        *(
            lib / f
            for f in ["fdt.c", "fdt_ro.c", "fdt_rw.c", "fdt_wip.c", "fdt_check.c", "fdt_addresses.c"]
        ),
        "-o",
        W / (kind + ".elf"),
    )
    run(zig, "objcopy", "-O", "binary", W / (kind + ".elf"), W / (kind + ".raw"))
    raw = (W / "menu.raw").read_bytes()
    assert 4096 < len(raw) < 0xC000 and raw[56:60] == b"ARMd" and u64(raw, 16) == 65536
    assert ident.encode() in raw
    return raw


def make(android, source, raw):
    h, base = android
    k, tree = payloads(source)
    shim = raw.ljust(65536, b"\0")
    assert len(shim) == 65536
    s = align(max(u64(base, 16), len(base)), 65536)
    off = align(s + len(shim), 2097152)
    dt = align(off + max(len(k), u64(k, 16)), 65536)
    mo = dt + 262144
    man = struct.pack(
        "<IHHIII5Q", *MANIFEST, *(u64(base, o) for o in SAVED_WORDS)
    )
    man += (
        entry(0, len(base), 1, 5, 21, b"ColorOS")
        + struct.pack("<QQIIQIIIQI", off, len(k), 1, 12, 0, 0, 2, 21, 0, 8)
        + (b"Linux7.3" if profile(source) == RELEASE else b"Linux7.4")
    )
    man += entry(dt, 262144, 5, 0, 16, b"caihong") + entry(s, len(shim), 3, 4, 16, b"kShimC")
    img = bytearray(align(mo + len(man), 4096))
    for pos, x in [(0, base), (s, shim), (off, k), (dt, tree), (mo, man)]:
        assert pos + len(x) <= len(img)
        img[pos : pos + len(x)] = x
    assert s < 0x8000000 and off % 2097152 == dt % 65536 == 0 and dt >= off + u64(k, 16)
    struct.pack_into("<I", img, 0, 0x94000000 + s // 4)
    struct.pack_into("<Q", img, 16, len(img))
    struct.pack_into("<QQQ", img, 32, mo, len(man), s)
    hdr = bytearray(h)
    struct.pack_into("<I", hdr, 8, len(img))
    hdr[44 : 44 + len(ARG)] = ARG
    return bytes(hdr) + img


def verify(blob, android, source, raw):
    h, k = android
    alt, d = payloads(source)
    assert blob == make(android, source, raw)
    assert blob[:8] == h[:8] and blob[12:44] == h[12:44] and blob[44:4096] == ARG.ljust(4052, b"\0")
    image = blob[4096:]
    mo, ms, s = struct.unpack_from("<QQQ", image, 32)
    assert len(image) == u32(blob, 8) == u64(image, 16) < 100 * 1024**2
    assert u32(image, 0) == 0x94000000 + s // 4 and (u32(image, 4) >> 26) == 5
    need(restore_android(blob) == android, "构建后无法逐字节还原原始 Android 引导")
    cur = mo + 60
    entries = []
    for j in range(4):
        a = struct.unpack_from("<QQIIQIIIQI", image, cur)
        entries.append(a)
        cur += align(56 + a[-1], 4)
    assert cur == mo + ms and not any(image[cur:])
    off = entries[1][0]
    dt = entries[2][0]
    assert entries[1][7] == 21 and entries[1][6] == 2 and entries[3][0] == s and entries[2][1] == 262144
    assert s >= u64(k, 16) and s + 65536 <= off and off + u64(alt, 16) <= dt and dt + 262144 == mo
    assert (
        image[off : off + len(alt)] == alt
        and image[dt : dt + len(d)] == d
        and not any(image[dt + len(d) : mo])
    )
    return {
        "image_sha256": digest(blob),
        "size": len(blob),
        "boot_header": 4,
        "android_payload_sha256": digest(h + k),
        "shim_offset": s,
        "linux_offset": off,
        "dt_offset": dt,
        "manifest_offset": mo,
        "android_restorable": True,
        "linux_kernel_sha256": digest(alt),
        "linux_dtb_sha256": digest(d),
        "runtime_sha256": digest(image[s : s + 65536]),
        "external_ramdisk": 0,
        "timeout_ms": 10000,
        "default": "ColorOS",
    }


avbtool = ROOT / "third_party/avbtool.py"


def avb(*args):
    return run(
        sys.executable,
        "-B",
        avbtool,
        *args,
        env={**os.environ, "MSYS2_ARG_CONV_EXCL": "*"},
        capture_output=True,
    ).stdout.decode()


def details(f):
    t = avb("info_image", "--image", f)
    assert re.search("Algorithm: +SHA256_RSA4096", t)
    assert "Partition Name:        boot" in t
    fields = re.findall(r"Prop: ([a-z0-9._]+) -> '([^']+)'", t)
    assert len(fields) == 4 and all(k.startswith("com.android.build.boot.") for k, v in fields)
    assert all(
        int(re.search(re.escape(k) + ": +([0-9]+)", t)[1]) == 0
        for k in ["Rollback Index", "Flags", "Rollback Index Location"]
    )
    return re.search("Salt: +([a-f0-9]+)", t)[1], fields


def build(work, cache, source, original, ident, *, live_sha=None, slot=None):
    tool("openssl")
    need(
        sha(avbtool) == "e5a664a38db623da00f080219bc0ee60a640a9dc4a872803616fae4938ac749b",
        "avbtool 不匹配",
    )
    if live_sha is not None:
        need(isinstance(slot, Slot) and original == work / "backup" / slot.filename
             and sha(checked(original)) == live_sha, "安装必须使用本次从平板当前槽提取的 boot")
    else:
        need(slot is None, "离线构建不能指定设备写入槽")
    retained = live_sha is not None and live_sha != STOCK
    if retained:
        print("正在核对本机已有菜单、Android 内核和 Armada 版本。", flush=True)
        current = installed_payload(original)
        android = restore_android(current)
    else:
        print("正在用本机原厂 boot 制作双系统菜单。", flush=True)
        android = stock(original)
    kernel, v02 = payloads(source)[0], profile(source) == RELEASE
    raw = compile_shim(work, cache, kernel, ident, v02)
    b = make(android, source, raw)
    legacy = False
    if retained:
        # An existing R4 must still match exactly. It only supports A and is
        # never used to create a new temporary image or a signed boot.
        if current != b and slot is Slot.A:
            with tempfile.TemporaryDirectory(dir=work) as tmp:
                raw = compile_shim(Path(tmp), cache, kernel, ident, v02, compare_r4=True)
            b = make(android, source, raw)
            legacy = True
        need(current == b, "本机菜单与所选 Armada 版本、分区或菜单程序不匹配。请使用原安装版本，已停止。")
    meta = verify(b, android, source, raw)
    meta.update(partuuid=ident, live_boot_sha256=live_sha, retained=retained,
                slot=slot.value if slot else None, legacy_r4=legacy)
    if retained:
        # avbtool resolves the hash descriptor relative to a file named boot.img.
        # Work in an isolated directory so it cannot verify an unrelated sibling.
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            copy = Path(tmp) / "boot.img"
            shutil.copyfile(original, copy)
            need(sha(copy) == live_sha, "本次引导备份已变更")
            details(copy)
            avb("verify_image", "--image", copy)
        save(work / "menu.json", meta)
        print("本机现有菜单与本次构建完全匹配，将保留原引导。", flush=True)
        return meta
    meta["stock_boot_sha256"] = sha(checked(original))
    need(meta["stock_boot_sha256"] == STOCK, "原厂备份在构建期间发生变化")
    (work / "temporary.img").write_bytes(b)
    salt, props = details(original)
    key = work / "local.pem"
    need(not key.exists(), "请用空目录构建")
    run(
        tool("openssl"),
        "genpkey",
        "-algorithm",
        "RSA",
        "-pkeyopt",
        "rsa_keygen_bits:4096",
        "-out",
        key,
        stderr=sp.PIPE,
    )
    f = work / "boot.img"
    f.write_bytes(b)
    opts = []
    for k, v in props:
        opts += ["--prop", k + ":" + v]
    avb(
        "add_hash_footer",
        "--image",
        f,
        "--partition_size",
        str(BOOT_BYTES),
        "--partition_name",
        "boot",
        "--hash_algorithm",
        "sha256",
        "--salt",
        salt,
        "--rollback_index",
        "0",
        "--algorithm",
        "SHA256_RSA4096",
        "--key",
        key,
        *opts,
    )
    assert details(f) == (salt, props)
    out = avb("verify_image", "--image", f, "--key", key)
    print(out[:310])
    assert f.stat().st_size == BOOT_BYTES
    with f.open("rb") as fd:
        assert fd.read(len(b)) == b
        fd.seek(-64, 2)
        foot = fd.read(64)
        assert foot.startswith(b"AVBf") and struct.unpack_from(">QQ", foot, 12) == (len(b), len(b))
    meta.update(signed=sha(f))
    save(work / "menu.json", meta)
    return meta
