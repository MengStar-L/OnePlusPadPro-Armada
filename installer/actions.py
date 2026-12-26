"""Build private, single-device helpers. All tablet writes require typed consent."""

from common import *
import gpt, base64, time
from device import confirm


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


def helpers(work, remote, info, old=None, new=None):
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
    files = [compile_go(work, "writer", p)]
    if old:
        need(gpt.prepare(old, gpt.inspect(new)) == new, "GPT 校验错误")
        sidecar = "package main\n"
        for key, blob in zip(("oldP", "oldS", "newP", "newS"), old + new):
            sidecar += "const " + key + '="' + base64.b64encode(blob).decode() + '"\n'
        (work / "gptdata.go").write_text(sidecar)
        shutil.copyfile(ROOT / "partition/layout.go", work / "layout.go")
        files.append(compile_go(work, "layout", work / "layout.go", work / "gptdata.go"))
        files.append(compile_go(work, "shrink", ROOT / "partition/shrink.go"))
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


def partition(dev, work, path, old, new, boot, files):
    # This branch is unreachable from the normal installation entry point.
    need(gpt.prepare(old, gpt.inspect(new)) == new, "分区规划不一致")
    dev.probe(old, boot)
    confirm(
        "高风险！从 userdata 缩小 64 GiB 并更新主备 GPT。可能全部丢失数据、无法开机。\n"
        "请确认照片和应用已另行备份，已验证按键可进 Bootloader Fastboot，具备救援条件。",
        "SHRINK OPD2404 64",
    )
    dev.fastboot(False)
    dev.fb("reboot")
    dev.wait_android(old, boot)
    parts = {k: files[k] for k in ("shrink.arm64", "layout.arm64")}
    stage(dev, work, path, parts)
    dev.probe(old, boot)
    confirm("即将执行 F2FS 在线缩容，随后立即核对边界并提交 GPT。不要断电、拔线或中断。", "COMMIT GPT")
    save(work / "partition-started.json", {"partuuid": gpt.inspect(new)})
    print("正在缩小 userdata，请等待……", flush=True)
    # Run both helpers on the tablet, including the safety checks between them.
    result = dev.shell(
        "cd " + path + " && ./shrink.arm64 shrink-r3-64 && ./layout.arm64 r3-commit-64", timeout=2400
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
    free = int(dev.shell("df -k /data").splitlines()[-1].split()[3]) * 1024
    need(free > info["bytes"] + 6 * GIB, "Android 可用空间不足，请至少留出 14 GiB")
    confirm("将完整覆盖 64 GiB 的 linux 分区，包括旧系统、游戏和存档。", "ERASE LINUX")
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
    for _ in range(720):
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
        and "written GiB 64" in log
        and "readback GiB 64" in log,
        "全盘回读未确认。写入器可能仍在工作，请勿重启。",
    )
    fs = dev.shell("/system/bin/e2fsck -fn /dev/block/sda15 2>&1", timeout=600)
    (work / "fsck.log").write_text(fs)
    need("Pass 5" in fs and "linux:" in fs, "ext4 检查未通过")
    dev.probe(pair, previous)
    save(work / "root-ok.json", info)
    clean(dev, path, [*staged, "install.log"])
    print("Armada OS 写入及 64 GiB 完整回读通过。")


def menu(dev, work, pair, previous, meta):
    need(gpt.inspect(pair) == meta["partuuid"], "菜单目标错误")
    temp, perm = work / "temporary.img", work / "boot.img"

    def check():
        need(
            sha(checked(temp)) == meta["image_sha256"] and sha(checked(perm)) == meta["signed"],
            "引导文件已变化",
        )
        need(sha(checked(work / "backup/boot_a.img")) == previous, "旧引导备份不匹配")
        dev.probe(pair, previous)

    for system, token in [("ColorOS", "COLOROS"), ("Armada OS", "ARMADA")]:
        check()
        confirm(
            "将从内存临时启动菜单。请选择 " + system + " 并短按电源确认。若出现黑屏或卡住，请停止。",
            "TEST " + token,
        )
        dev.fastboot(True)
        need(sha(temp) == meta["image_sha256"], "临时文件已改变")
        reply = dev.fb("boot", temp, timeout=120)
        need("Booting" in reply and reply.count("OKAY") >= 2, "临时启动命令未确认")
        if system == "Armada OS":
            print("确认桌面及触控正常后从 KDE 重启，松开按键回 ColorOS。")
        confirm("仅当已成功进入 " + system + " 且已回到 ColorOS 才继续。", token + " OK")
        dev.wait_android(pair, previous)
    check()
    confirm(
        "最后一步会覆盖 boot_a，可能无法开机。请确认两套系统均测试成功，并保留 backup/boot_a.img。",
        "FLASH BOOT_A",
    )
    dev.fastboot(True)
    need(sha(perm) == meta["signed"], "AVB 文件已改变")
    save(work / "boot-started.json", meta)
    result = dev.fb("flash", "boot_a", perm, timeout=180)
    need(
        "Writing 'boot_a'" in result and "OKAY" in result.split("Writing 'boot_a'")[-1],
        "请停留在 Fastboot 检查引导",
    )
    need("current-slot: a" in dev.fb("getvar", "current-slot"), "槽位异常")
    print("请让默认项进入 ColorOS。")
    dev.fb("reboot")
    dev.wait_android(pair, meta["signed"])
    save(work / "boot-ok.json", meta)
    print("ColorOS 启动成功，完整 boot_a 回读一致。")
