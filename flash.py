"""User-facing Windows wizard. No connected device in plan, apps or build mode."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "installer"))
from common import *
import argparse, time
from device import Device, confirm
import gpt, actions
from bundle import choose, bundle, ITEMS

MODES = {
    "plan": "查看兼容性与安装流程（默认，离线）",
    "check": "只读检查已连接的 ColorOS",
    "apps": "单独打包小工具，不接平板",
    "backup": "只备份关键分区到电脑",
    "build": "在电脑上构建镜像，不接平板",
    "install": "已有兼容 linux 分区，重装 Armada OS",
    "partition": "首次分区并安装，缩小 userdata 并修改 GPT【高风险】",
}


def select():
    print("\n  OnePlus Pad Pro   /   ColorOS + Armada OS\n")
    for i, title in enumerate(MODES.values()):
        print(f"  {i}   {title}")
    choice = input("\n选择编号 [0]：").strip() or "0"
    need(choice in [str(i) for i in range(len(MODES))], "无效选项")
    return list(MODES)[int(choice)]


def plan():
    print("仅支持 OPD2404 · 按实际内存及 UFS 布局检查 · ColorOS 17.0.0.101(CN01) · 已解锁且 A 槽正常")
    print("已有分区 → 备份 → 可选工具 → 覆盖 linux → 临时试启动两套系统 → 安装菜单")
    print("首次分区还将缩小 userdata 并修改 GPT，有永久丢失数据及无法开机的风险。")
    print("请先阅读 README 和 docs/recovery.md。图形助手可自动下载 v0.2。命令行版可用以下任一套文件。")
    for ver, src in [(53, SOURCES), (54, NEW), ('v0.2', RELEASE)]:
        print("任选一整套，构建 #", ver)
        for name in src:
            print(" ", name)
    print("未连接设备，未写入。")


def check_space(dev, pair):
    geom = gpt.layout(pair)
    free = dev.free()
    if geom.gib:
        return f"已有 {geom.gib} GiB Armada 分区，重装沿用原大小。ColorOS 可用 {free/GIB:.1f} GiB。"
    limit = geom.limit(free)
    return (f"ColorOS 可用 {free/GIB:.1f} GiB，预留 {gpt.RESERVE} GiB，最多可分 {limit} GiB。"
            + (f"不足 {gpt.MIN_GIB} GiB，请先清理平板空间。" if limit < gpt.MIN_GIB else "首次分区有风险。"))


def require_pc(work, gib):
    required = gib + WORK_EXTRA
    need(shutil.disk_usage(work).free >= required * GIB,
         f"电脑工作盘至少需 {required} GiB 可用空间，请更改保存位置")


def supported(pair, mode, gib=None):
    ident = gpt.inspect(pair)
    if mode == "partition":
        need(ident is None, "检测到已有分区，禁止再次缩容。请改用已有分区入口。")
        ident = str(uuid.uuid4())
        return ident, gpt.prepare(pair, ident, gib)
    need(
        mode == "install" and ident,
        "未识别到兼容的 linux 分区。已有分区入口不会自动切换到首次分区。",
    )
    need(gib is None or gib == gpt.layout(pair).gib, "重装只能沿用已有分区大小")
    return ident, pair


def verified_backup(work):
    d = work / "backup"
    manifest = json.loads(checked(d / "checksums.json").read_text(encoding="utf-8"))
    for name, digest in manifest.items():
        need(Path(name).name == name and sha(checked(d / name)) == digest, "备份校验失败 " + name)
    return manifest


def check_current(current, work, ident):
    if current == STOCK:
        return
    # A local R4 can be retained only when its entire unsigned payload matches.
    with (work / "backup/boot_a.img").open("rb") as f:
        temp = (work / "temporary.img").read_bytes()
        need(
            f.read(len(temp)) == temp and ident.encode() in temp,
            "现有引导既非匹配原版也非本次同载荷菜单。停止。",
        )


def build_image(work, cache, src, stock, ident, items, pub, target, *, compact=False):
    from extract import extract
    from pack import pack
    from boot import build
    from vm import customize

    for name in ["go", "zig", "openssl", "7z", "qemu-system-x86_64"]:
        tool(name)
    apps = bundle(work, cache, items, pub)
    meta = build(work, cache, src, stock, ident)
    raw = work / "root.ext4"
    print("正在解压并校验 Armada OS，文件较大，请等待。", flush=True)
    extract(src, raw, profile(src))
    print("正在离线扩容并安装组件，请勿关闭窗口。", flush=True)
    customize(work, cache, ident, apps, profile(src), target)
    arc = work / "armada.opd"
    info = pack(raw, arc, target.gib)
    save(work / "pack.json", info)
    # The validated compressed archive is the only input to the writer.
    if compact:
        need(sha(checked(arc)) == info["sha256"],"打包后校验失败，已保留原镜像")
        checked(raw).unlink()
    print("电脑构建完成，设备专属文件请勿分享。")
    return info, meta


def confirm_release():
    confirm(
        "上游 Armada OS v0.2 使用 Linux 7.3，已通过电脑离线构建检查，尚未在平板上实测。"
        "内核和设备树与实机版 #53（7.4）不同，可能无法启动或部分硬件不可用。"
        "如有 #53 完整文件，建议取消后选择本地文件。继续仍需单独确认写入。",
        "EXPERIMENTAL 73",
    )


def execute(a, *, items_selected=None, notify=None, request_stock=None, prepare_tools=None, expected_device=None, approved_source=None):
    mode = a.mode or select()
    if mode == "plan":
        return plan()
    if mode == "check":
        dev = Device()
        pair = dev.probe()
        print(check_space(dev, pair))
        print("原厂 boot_a 匹配" if dev.bootsum() == STOCK else "非基准原厂引导，暂不能直接安装")
        return
    base = (a.work or (Path.home() / "OPD-Armada")).resolve()
    need(not base.is_relative_to(ROOT) and "," not in str(base), "工作目录必须在仓库外，路径不能含逗号")
    base.mkdir(parents=True, exist_ok=True)
    work = base / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    work.mkdir(mode=0o700)
    if notify:
        notify(work)
    cache = base / "cache"
    print("本次私有工作目录", work, flush=True)
    os.environ["ZIG_GLOBAL_CACHE_DIR"] = str(cache / "zig")
    os.environ["ZIG_LOCAL_CACHE_DIR"] = str(cache / "zig-local")
    if mode == "apps":
        dest = bundle(work, cache, choose() if items_selected is None else items_selected, a.public_key)
        if notify:
            return dest
        print("仅将此 apps 目录复制到 Armada，进入该目录执行 sudo python3 -IB install.py", dest)
        return
    if mode == "backup":
        dev = Device()
        dev.backup(work, dev.probe())
        verified_backup(work)
        return
    gib = getattr(a, "size_gib", None)
    source = a.source.resolve()
    selected = profile(source)
    if approved_source is not None:
        need(selected == approved_source, "镜像版本已变化，请重新检查")
    elif selected == RELEASE and mode != "build":
        confirm_release()
    if selected == NEW and mode != "build":
        confirm(
            "检测到第 54 次构建。仅通过电脑离线验证，尚未在平板上实测，存在启动失败风险。",
            "EXPERIMENTAL 54",
        )
    verify_sources(source)
    old = fs = None
    if mode == "build":
        need(a.stock and a.partuuid, "离线构建需要 --stock 和 --partuuid，仅填写目标平板的值")
        stock = a.stock.resolve()
        ident = linux_id(a.partuuid)
        need(a.disk_blocks and gib, "离线构建需明确提供 --disk-blocks 和 --size-gib")
        gpt.storage_gb(a.disk_blocks)
        target = gpt.Layout(a.disk_blocks, gib, ident)
        need(gpt.MIN_GIB <= gib and target.userdata >= gpt.RESERVE * gpt.PER_GIB, "离线目标越界")
        require_pc(work, gib)
    else:
        dev = Device()
        pair = dev.probe()
        if expected_device:
            need((dev.serial, pair, dev.bootsum(), dev.hardware) == expected_device,
                 "设备、分区或引导已改变，请重新检查")
        before = gpt.layout(pair)
        if mode == "partition":
            need(not before.ident, "已有 Linux 分区，禁止二次缩容")
            free = dev.free()
            if gib is None:
                limit = before.limit(free)
                need(limit >= gpt.MIN_GIB, check_space(dev, pair))
                chosen = input(f"可用 {free/GIB:.1f} GiB，预留 {gpt.RESERVE} GiB。Armada 空间 "
                               f"{gpt.MIN_GIB}–{limit} GiB，输入整数，留空取消：").strip()
                need(chosen.isascii() and chosen.isdecimal(), "已取消或输入无效")
                gib = int(chosen)
            before.require_space(gib, free)
            old, fs = pair, dev.read_fs(before.userdata)
        ident, after = supported(pair, mode, gib)
        target = gpt.layout(after)
        require_pc(work, target.gib)
        if (target.gib != 64 or (dev.hardware.ram, dev.hardware.storage) != (12, 256)
                                    or (dev.hardware.model, dev.hardware.revision) != ("HN8T15DEHKX075","A003")):
            confirm(f"{dev.hardware.label}，Armada {target.gib} GiB。此配置未实机验证，有无法开机风险。",
                    "EXPERIMENTAL SIZE")
        previous = dev.backup(work, pair)
        need(verified_backup(work)["boot_a.img"] == previous, "引导备份不匹配")
        stock = work / "backup/boot_a.img"
        if previous != STOCK:
            if request_stock and mode == 'install' and not a.stock:
                a.stock = request_stock()
            need(
                mode == "install" and a.stock,
                "需要匹配的原厂 boot_a。仅允许原厂或与本工具相同载荷的菜单。",
            )
            stock = a.stock.resolve()
        dev.probe(pair, previous)
    need(sha(checked(stock)) == STOCK, "原厂引导校验失败，禁止继续")
    items = choose() if items_selected is None else items_selected
    if prepare_tools:
        prepare_tools()
    print("所选组件", "、".join(ITEMS[k][0] for k in items) or "无")
    print(f"本次 Armada OS 分区 {target.gib} GiB", flush=True)
    info, meta = build_image(
        work, cache, source, stock, ident, items, a.public_key, target, compact=notify is not None
    )
    if mode == "build":
        return
    check_current(previous, work, ident)
    path = "/data/local/tmp/opd-" + uuid.uuid4().hex
    files = actions.helpers(work, path, info, after, dev.hardware, old, fs)
    save(work / "helpers.json", dict(files=files, path=path, gib=target.gib))
    need(verified_backup(work)["boot_a.img"] == previous, "备份发生变化")
    if mode == "partition":
        actions.partition(dev, work, path, old, after, previous, files, info["bytes"])
    elif previous == STOCK:
        dev.probe(after, previous)
        confirm(
            "将先重启到 Bootloader Fastboot，确认能返回 ColorOS，再进行 Linux 安装。", "TEST FASTBOOT"
        )
        dev.fastboot(after)
        dev.fb("reboot")
        dev.wait_android(after, previous)
    actions.install_root(dev, work, path, after, previous, info, files, ident)
    if previous == STOCK:
        actions.menu(dev, work, after, previous, meta)
    else:
        print("已保留相同载荷的引导菜单，无需重刷 boot_a。")


def main():
    p = argparse.ArgumentParser(description="一加平板 Pro · Armada OS 双系统安装助手")
    p.add_argument("mode", choices=MODES, nargs="?", help="不填时显示菜单")
    p.add_argument("--source", type=Path, default=ROOT / "inputs", help="同一套原始文件所在目录")
    p.add_argument("--work", type=Path, help="仓库之外的私有目录，默认用户目录下 OPD-Armada")
    p.add_argument("--size-gib", type=int, help="首次分区容量，整数 GiB，省略将询问")
    p.add_argument("--disk-blocks", type=int, help="仅离线构建，目标 sda 的 4 KiB 总块数")
    p.add_argument("--stock", type=Path, help="本机原厂 boot_a.img")
    p.add_argument("--partuuid", help="离线构建目标 linux 的 PARTUUID")
    p.add_argument("--public-key", type=Path, help="已有 SSH Ed25519 公钥 .pub")
    try:
        execute(p.parse_args())
    except (Exception, KeyboardInterrupt) as e:
        print(
            "\n已停止。",
            type(e).__name__,
            str(e) if isinstance(e, (ValueError, OSError)) else "请查看上一阶段及工作目录。",
            file=sys.stderr,
        )
        print(
            "如已开始写入，保留现场，切勿拔线、强制重启或重复执行。参见 docs/recovery.md。",
            file=sys.stderr,
        )
        if isinstance(e, sp.CalledProcessError) and e.stderr:
            print(e.stderr.decode(errors="replace")[-600:], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
