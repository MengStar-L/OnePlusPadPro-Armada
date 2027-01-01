"""Build private, single-device helpers. All tablet writes require typed consent."""

from common import *
import gpt, base64, time
from device import Slot, confirm


def compile_go(work, name, *paths):
    binary = work / (name + ".arm64")
    run(
        tool("go"),
        "build",
        "-trimpath",
        "-ldflags=-s -w",
        "-o",
        binary,
        *paths,
        env=dict(
            os.environ,
            GOARCH="arm64",
            GOOS="linux",
            CGO_ENABLED="0",
            GOTOOLCHAIN="local",
            GOFLAGS="",
            GOWORK="off",
        ),
    )
    with checked(binary).open("rb") as f:
        h = f.read(20)
    need(h[:6] == b"\x7fELF\x02\x01" and h[18:20] == b"\xb7\0", "ARM64 可执行文件不符")
    return binary


def helpers(work, remote, info, target_pair, hardware, slot, old=None, fs=None):
    need(isinstance(slot, Slot), "写入器缺少已检测的启动槽")
    target = gpt.layout(target_pair)
    need(target.ident and target.gib == info["gib"] and hardware.storage == gpt.storage_gb(target.blocks),
         "写入器分区大小不符")
    def fingerprint(pair):
        return hashlib.sha256(b"".join(pair)).hexdigest()
    constants = dict(diskBlocks=target.blocks, dataStart=gpt.DATA, gib=target.gib, bootSuffix=slot.suffix,
                     ufsModel=hardware.model, ufsRev=hardware.revision,
                     beforeSHA=fingerprint(old) if old else "", afterSHA=fingerprint(target_pair))
    if old:
        need(gpt.prepare(old, target.ident, target.gib) == target_pair, "GPT 校验错误")
        main, users = fs
        need(1024 < main < target.userdata and main % 512 == 0 and
             target.gib * gpt.PER_GIB < users <= gpt.layout(old).userdata - main,
             "缩容超出 F2FS 主区范围")
        constants.update(mainBlock=main, userBlocks=users, reserveBlocks=gpt.RESERVE*gpt.PER_GIB)
    (work/"target.go").write_text("package main\n" + "".join(
        f"const {k} = {json.dumps(v)}\n" for k, v in constants.items()))
    shutil.copyfile(ROOT/"installer/guard.go", work/"guard.go")
    shared = [work/"target.go", work/"guard.go"]
    code = (ROOT / "installer/writer.go").read_text()
    for k, v in [
        ("@ARCHIVE@", info["sha256"]),
        ("@IMAGE@", info["image"]),
        ("0 // set by packer", str(info["bytes"])),
        ("/data/local/tmp/opd2404armada01", remote),
    ]:
        need(code.count(k) == 1, "writer 模板不匹配")
        code = code.replace(k, v)
    p = work / "writer.go"
    p.write_text(code)
    files = [compile_go(work, "writer", p, *shared)]
    if old:
        shutil.copyfile(ROOT/"partition/check.go", work/"check.go")
        shared.append(work/"check.go")
        sidecar = "package main\n"
        for key, blob in zip(("oldP", "oldS", "newP", "newS"), old + target_pair):
            sidecar += "const " + key + '="' + base64.b64encode(blob).decode() + '"\n'
        (work / "gptdata.go").write_text(sidecar)
        shutil.copyfile(ROOT / "partition/layout.go", work / "layout.go")
        files.append(compile_go(work, "layout", work / "layout.go", work / "gptdata.go", *shared))
        shutil.copyfile(ROOT/"partition/shrink.go", work/"shrink.go")
        files.append(compile_go(work, "shrink", work/"shrink.go", *shared))
    return {f.name: sha(f) for f in files}


def stage(dev, work, path, files):
    need(path.startswith("/data/local/tmp/opd-") and path[20:].isalnum(), "临时路径无效")
    dev.shell("umask 077; mkdir " + path, root=False)
    need(dev.shell('stat -c "%u:%a" ' + path) == "2000:700", "临时目录权限异常")
    for name, expected in files.items():
        need(name in ("layout.arm64", "shrink.arm64", "writer.arm64", "armada.opd"), "不允许的文件")
        f = checked(work / name)
        need(sha(f) == expected, "本地文件已更改 " + name)
        print("正在传输", name, flush=True)
        dev.adb("push", "-Z", f, path + "/" + name, timeout=2400)
    names = " ".join(files)
    dev.shell(
        "cd "
        + path
        + " && chown 0:0 . "
        + names
        + " && chmod 700 . *.arm64"
        + (" && chmod 600 armada.opd" if "armada.opd" in files else "")
    )
    need(dev.shell('stat -c "%u:%a" ' + path) == "0:700", "无法保护临时目录")
    for name, expected in files.items():
        need(
            dev.shell("sha256sum " + path + "/" + name, timeout=600).split()[0] == expected,
            "设备文件不完整",
        )


def clean(dev, path, files):
    need(
        sorted(dev.shell("cd " + path + " && ls -A").split()) == sorted(files),
        "临时目录内容异常，未清理",
    )
    dev.shell("cd " + path + " && rm " + " ".join(files) + " && cd .. && rmdir " + path)


def partition(dev, work, path, old, new, boot, files, archive_size=0):
    target = gpt.layout(new)
    gib = target.gib
    before = gpt.layout(old)
    need(gpt.prepare(old, target.ident, gib) == new, "分区规划不一致")
    dev.probe(old, boot)
    def check_space():
        free = dev.free()
        before.require_space(gib, free)
        need(free - gib * GIB > archive_size + 8 * GIB, "请为 ColorOS 和实际安装包再清理一些空间")
    check_space()
    confirm(
        f"高风险！从 userdata 缩小 {gib} GiB 并更新主备 GPT。可能全部丢失数据、无法开机。\n"
        "请确认照片和应用已另行备份，已验证按键可进 Bootloader Fastboot，具备救援条件。",
        f"SHRINK OPD2404 {gib}",
    )
    dev.fastboot(old)
    dev.fb("reboot")
    dev.wait_android(old, boot)
    check_space()
    parts = {k: files[k] for k in ("shrink.arm64", "layout.arm64")}
    stage(dev, work, path, parts)
    dev.probe(old, boot)
    check_space()
    confirm(f"即将为 Armada OS 划出 {gib} GiB，缩小 ColorOS 数据区并修改分区表。不要断电、拔线或中断。", "COMMIT GPT")
    dev.probe(old, boot)
    check_space()
    save(work / "partition-started.json", {"partuuid": target.ident, "gib": gib})
    print("正在缩小 userdata，请等待……", flush=True)
    # Run both helpers on the tablet, including the safety checks between them.
    result = dev.shell(
        "cd " + path + f" && ./shrink.arm64 shrink-{gib} && ./layout.arm64 commit-{gib}", timeout=max(2400, gib*40)
    )
    (work / "partition.log").write_text(result)
    need(
        "ioctl errno 0 " in result and "COMMITTED two exact copies." in result,
        "分区提交未确认。停止操作，保留现场。",
    )
    need(dev.sectors("sda") == new, "分区表回读未通过，请保持开机并寻求帮助")
    save(work / "partition-ok.json", {"verified": True})
    clean(dev, path, parts)
    print("主备 GPT 回读一致。重启回 ColorOS，用新边界复查。", flush=True)
    dev.adb("reboot")
    dev.wait_android(new, boot)


def install_root(dev, work, path, pair, previous, info, files, ident):
    need(gpt.inspect(pair) == ident, "分区标识不符")
    dev.probe(pair, previous)
    gib = gpt.layout(pair).gib
    need(gib == info["gib"], "安装包大小和目标分区不符")
    need(dev.free() > info["bytes"] + 6 * GIB, "Android 可用空间不足，请为安装包及系统留出空间")
    confirm(f"将完整覆盖 {gib} GiB 的 linux 分区，包括旧系统、游戏和存档。", "ERASE LINUX")
    dev.probe(pair, previous)
    need(dev.free() > info["bytes"] + 6 * GIB, "Android 可用空间已经变化")
    staged = {"writer.arm64": files["writer.arm64"], "armada.opd": info["sha256"]}
    stage(dev, work, path, staged)
    dev.probe(pair, previous)
    save(work / "root-started.json", {"image": info["image"], "stage": path})
    status = dev.shell(
        "cd "
        + path
        + " || exit 2; umask 077; /system/bin/nohup /system/bin/setsid ./writer.arm64 install-armada </dev/null >install.log 2>&1 & echo started:$!"
    )
    need(status.startswith("started:"), "写入程序启动未确认")
    last = ""
    for _ in range(max(720, gib*12)):
        time.sleep(5)
        log = dev.shell("cat " + path + "/install.log")
        (work / "install.log").write_text(log)
        line = log.splitlines()[-1] if log else ""
        if last != line:
            print(line, flush=True)
            last = line
        need(
            not any(
                x in log for x in ("STOP", "ERROR", "panic:", "denied", "not found", "inaccessible")
            ),
            "写入停止，请查看 install.log",
        )
        if "ARMADA VERIFIED" in log:
            break
    need(
        "ARMADA VERIFIED" in log
        and "full readback " + info["image"] in log
        and f"written GiB {gib} elapsed" in log
        and f"readback GiB {gib} elapsed" in log,
        "全盘回读未确认。写入器可能仍在工作，请勿重启。",
    )
    fs = dev.shell("/system/bin/e2fsck -fn /dev/block/sda15 2>&1", timeout=600)
    (work / "fsck.log").write_text(fs)
    need("Pass 5" in fs and "linux:" in fs, "ext4 检查未通过")
    dev.probe(pair, previous)
    save(work / "root-ok.json", info)
    clean(dev, path, [*staged, "install.log"])
    print(f"Armada OS 写入及 {gib} GiB 完整回读通过。")


def menu(dev, work, pair, previous, meta):
    slot = dev.slot
    need(meta.get("slot") == slot.value, "菜单与设备本次启动槽不符")
    need(gpt.inspect(pair) == meta["partuuid"], "菜单目标错误")
    need(meta.get("live_boot_sha256") == previous == STOCK and meta.get("retained") is False,
         "仅允许安装从本次现场原厂 boot 构建的菜单")
    temp, perm = work / "temporary.img", work / "boot.img"

    def check():
        need(
            sha(checked(temp)) == meta["image_sha256"] and sha(checked(perm)) == meta["signed"],
            "引导文件已变化",
        )
        folder = work / "backup"
        need(dev.slot is slot and sha(checked(folder / slot.filename)) == previous
             and json.loads(checked(folder / "slot.json").read_text(encoding="utf-8")) == slot.record(previous),
             "当前槽与引导备份不匹配")
        dev.probe(pair, previous)

    for system, token in [("ColorOS", "COLOROS"), ("Armada OS", "ARMADA")]:
        confirm(
            f"当前 {slot.name} 槽，将从内存临时启动菜单。请选择 {system} 并短按电源确认。"
            "若没有出现菜单、黑屏或卡住，请停止。",
            "TEST " + token,
        )
        check()
        dev.fastboot(pair)
        need(sha(checked(temp)) == meta["image_sha256"], "临时文件已改变")
        dev.verify_fastboot_slot()
        reply = dev.fb("boot", temp, timeout=120)
        need("Booting" in reply and reply.count("OKAY") >= 2, "临时启动命令未确认")
        if system == "Armada OS":
            print("确认桌面及触控正常后从 KDE 重启，松开按键回 ColorOS。")
        confirm("仅当看到菜单、已成功选择并进入 " + system + " 且已回到 ColorOS 才继续。", token + " OK")
        dev.wait_android(pair, previous)
    check()
    confirm(
        f"本次只覆盖当前 {slot.name} 槽的 {slot.boot}，可能无法开机。"
        f"请确认两套系统均测试成功，并保留 backup/{slot.filename}。",
        "FLASH " + slot.boot.upper(),
    )
    check()
    dev.fastboot(pair)
    need(sha(checked(perm)) == meta["signed"], "AVB 文件已改变")
    dev.verify_fastboot_slot()
    save(work / "boot-started.json", meta)
    result = dev.fb("flash", slot.boot, perm, timeout=180)
    writing = f"Writing '{slot.boot}'"
    need(
        result.count(writing) == 1 and "OKAY" in result.split(writing)[-1],
        "请停留在 Fastboot 检查引导",
    )
    dev.verify_fastboot_slot()
    print("请让默认项进入 ColorOS。")
    dev.fb("reboot")
    dev.wait_android(pair, meta["signed"])
    save(work / "boot-ok.json", meta)
    print(f"ColorOS 启动成功，完整 {slot.boot} 回读一致。")
