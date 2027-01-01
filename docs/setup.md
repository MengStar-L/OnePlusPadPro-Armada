# 命令行版 · 准备电脑和安装文件

> 使用 [Windows 图形助手](../README.md) 可以跳过手动安装工具。

[返回首页](../README.md) · [首次分区](partition.md) · [只装小工具](../apps/README.md)

## 选好要做的事

下载并完整解压 [Windows 安装助手 ZIP](https://github.com/MengStar-L/OnePlusPadPro-Armada/archive/refs/heads/main.zip)。在包含 `Start.cmd` 的目录打开 PowerShell。建议使用路径简短的本地 NTFS 磁盘，目录名避免逗号，工作目录放在仓库外。不要放在公开网盘或共享目录。

| 需求 | 需要准备 |
| --- | --- |
| 看流程、打包游戏触控、键盘、手势、控制台 | [Python 3.13 x64](https://www.python.org/downloads/windows/) |
| 只读检查或备份 | 另装 [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)，让 `adb` 和 `fastboot` 可从终端运行 |
| 打包 USB 传输 | 另装 [Git](https://git-scm.com/download/win) 和 [Zig 0.14.1](https://ziglang.org/download/#release-0.14.1) |
| 打包 SSH | 另启用 Windows OpenSSH 客户端，提供 `ssh-keygen` |
| 安装整套系统 | 以上工具、[Go 1.22+](https://go.dev/dl/)、[7-Zip](https://www.7-zip.org/)、[QEMU x64](https://www.qemu.org/download/#windows)、OpenSSL、下方 Python 依赖及一整套上游文件 |

完整安装需要 Windows 字体 Segoe UI、Segoe UI Semibold 和微软雅黑。OpenSSL 可使用 Git for Windows 附带的版本。安装工具后重开终端，逐项确认可用。若只有当前窗口设置了 PATH，请在该窗口运行 `.\Start.cmd`。

```powershell
Get-Command python, adb, fastboot, git, zig, go, 7z, qemu-system-x86_64, openssl, ssh-keygen
zig version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

窗口中若提示缺少命令，先把对应程序的目录加入 PATH。`Start.cmd` 优先使用项目中的 `.venv`。工作目录默认在用户目录下的 `OPD-Armada`，电脑会生成与所选分区等大的镜像、中间文件、备份和本地密钥。每次新建独立目录。首次构建还要访问 GitHub 和 Alpine 下载站，离线检查与备份不需要联网。

## 下载 Armada OS

运行 `python -X utf8 -IB installer/download.py` 即可把[上游 v0.2](https://github.com/Osilvfe/caihong-linux-rootfs/releases/tag/v0.2) 下载到空的 `inputs` 目录，免登录，支持断点续传。它是 Linux 7.3 实验版，未实机验证。已有其他版本请分目录保存，用 `--source` 指定完整的本地文件夹。

**使用 Linux 7.4 时，只使用同一行的五个文件。** 上游在 GitHub Actions 的 Artifacts 区提供构建文件。登录 GitHub 后进入对应链接，下载文件本体，放入项目根目录的 `inputs` 文件夹。若拿到的是 ZIP，先解出其中的同名文件。保留原始分卷，请勿自行合并或解压 Zstandard 数据。

| 构建 | 对应内核 | 验证范围 |
| --- | --- | --- |
| [#53](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51029485404) · [文件清单](../sources.json) | `7.4.0-g13eb708bbb65` | 实机使用。原下载已过期，适合此前已保存文件的人 |
| [#54](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51601433827) · [文件清单](../sources-54.json) | `7.4.0-g07ea51fc9cd8` | 实验版。电脑构建和文件系统检查通过，尚未在平板启动 |

以 #54 为例，只需以下文件。

```text
inputs/
  caihong-armada-rootfs-7.4.0-g07ea51fc9cd8.ext4.sparse.img.zst.part-00
  caihong-armada-rootfs-7.4.0-g07ea51fc9cd8.ext4.sparse.img.zst.part-01
  caihong-armada-rootfs-7.4.0-g07ea51fc9cd8.ext4.sparse.img.zst.part-02
  caihong-armada-rootfs-7.4.0-g07ea51fc9cd8.ext4.sparse.img.zst.part-03
  caihong-boot-linux-7.4.0-g07ea51fc9cd8.img
```

也可以用已登录的 [GitHub CLI](https://cli.github.com/) 尝试下载 #54。此命令只访问电脑与 GitHub，不连接平板。

```powershell
python -X utf8 -IB installer/download.py --ci54
```

> [!IMPORTANT]
> GitHub Actions 产物有保留期限。上游将 #54 的到期日列为 **2026-12-27 UTC**。如果已经过期，只能用此前留存且与清单匹配的原文件。不要把普通 `caihong-rootfs`、`boot-userdata`、7.3 版或其他构建改名混用。请勿执行上游单系统或 B 槽刷写命令。没有文件仍可独立安装小工具。

## 连接平板

1. 先确认自己能从关机状态用实体按键进入 Bootloader Fastboot。测试设备使用电源键和音量减，其他固件可能不同。只能进 fastbootd 时停止。
2. 在 ColorOS 开启 USB 调试，连接一台平板，解锁屏幕，允许本机调试，在 root 管理器中允许 ADB Shell 使用 `su`。
3. 双击 `Start.cmd`，选 1。通过后选 3 再单独备份。请把整个 `backup` 目录复制到其他存储。不要分享这些文件。
4. [回到命令行说明](manual.md)选择合适入口。安装时会从当前启动槽提取完整的 `boot_a.img` 或 `boot_b.img`，核对提取前后的设备校验值，把槽位记录在 `backup/slot.json`。首次制作菜单仅支持 SHA-256 为 `e4890b8e56832c75a9a6f8d583c8dbb3d120464a9e725aa4bd15afc412ee0ee9` 的原厂引导。该值只用于判断兼容性。
5. 已有双系统菜单时，重装会核对本机菜单中的 Android 启动头和内核、Linux 组件、分区标识和菜单程序。完全匹配才允许保留菜单并重装 Linux。请保留首次安装前的原厂备份用于救援。**仅恢复菜单请勿使用重装入口，重装会清空 Linux。**

<details>
<summary>把镜像和工作目录放在其他磁盘</summary>

将示例路径换为本机路径。无模式参数时仍会显示菜单。连接设备安装时禁止传入 `--stock`。

```powershell
.\Start.cmd --source E:\ArmadaFiles --work E:\ArmadaWork
```

选项 6 会询问首次分区大小，也可用 `--size-gib 64` 指定容量，仍需经过空间检查和写入确认。选项 5 沿用已有分区，指定不同大小时会停止。

选项 4 仅供已有准确分区信息的用户在电脑预构建。需要传入 `--stock`、目标设备 `linux` 分区的 `--partuuid`、`--size-gib` 和 `--disk-blocks`（主盘总 4 KiB 块数，非 512 字节扇区数）。纯离线构建不会生成可执行的设备写入工具。不要使用文件系统 UUID。安装入口会重新构建并校验，不能将预构建文件手动刷入。

</details>
