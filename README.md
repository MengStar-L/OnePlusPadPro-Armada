<div align="center">

# 一加平板 Pro 双系统

**ColorOS + Armada OS**　·　开机用音量键切换，短按电源键确认

</div>

> [!WARNING]
> **刷机前请先做好救机准备。** 请确保自己有基本的刷机经验，或提前在另一台设备上准备好可用的 AI 助手，方便出错时查阅资料、排查问题。AI 无法保证救机成功。
>
> 首次分区会修改分区表，重装会清空 Linux，写入引导失败可能导致平板无法开机。请先备份个人资料，确认能手动进入 Bootloader Fastboot，并读完[恢复指南](docs/recovery.md)。遇到异常请保留日志，不要反复刷写。

<div align="center">

### [⬇ 下载 Windows 安装助手](https://github.com/MengStar-L/OnePlusPadPro-Armada/releases/latest/download/Armada-Setup.exe)

**只下载这一个 EXE。** 助手自动下载和校验系统镜像，支持断点续传，无需登录 GitHub。

<img src="docs/menu-pon.png" width="450" alt="启动菜单中选中了 Armada OS">

</div>

## 安装双系统

适用于 **国行 OPD2404 · ColorOS 17.0.0.101(CN01)**，需已解锁、已 root、能进入 Bootloader Fastboot。使用 Windows x64 电脑。

1. 双击 **Armada-Setup.exe**。没有安装包就选 **自动下载**，已有完整安装包就选 **使用本地文件**。
2. 在 ColorOS 开启 USB 调试，连接电脑，勾选想装的小工具。
3. 点 **检查并继续**，助手会自动识别内存和存储。第一次安装可拖动滑块或输入容量，已有 Armada 分区则沿用原大小。写入前会单独确认。

**不用选槽位，也不用准备 ColorOS 的 boot 文件。** 助手从本次开机使用的槽位提取引导，在电脑上制作菜单。当前是 A 就只处理 `boot_a`，当前是 B 就只处理 `boot_b`。不切槽。下载包里的启动文件只用于提取 Armada 内核和设备树。

**分多少合适？** 默认选 64 GiB，空间不足时自动调低，最少 24 GiB。助手会给 ColorOS 和临时安装包留出 16 GiB，并检查电脑空间。比如平板剩 91 GiB，电脑空间充足时最多可分 75 GiB。[容量与安全说明](docs/partition.md)

> [!IMPORTANT]
> **实机记录为 A 槽、12 + 256 GB、划出 64 GiB。** 新版菜单、B 槽和其他容量仅做过离线验证。系统正在更新或检测到槽位变化时会停止，请勿自行切槽。自动识别槽位仍要求固件和原厂引导匹配。
>
> 自动下载来自 [Caihong v0.2](https://github.com/Osilvfe/caihong-linux-rootfs/releases/tag/v0.2)，约 **5.23 GiB**，使用 **Linux 7.3 实验版**，仅通过电脑离线验证。实机使用的是 **7.4 #53**，助手找到这套文件时会自动选中，无需重新下载。[版本与下载帮助](docs/images.md)

## 已经装好了，只想加功能？

点 **只装小工具 → 生成工具包**。将生成的 **apps** 文件夹复制到平板，在 Armada 中打开 **安装所选工具**。无需系统镜像或重新刷机。

可选游戏触控、屏幕键盘、右划返回桌面、平板控制台、USB 传输和 SSH 管理员调试。前三项默认勾选。

---

[工具说明](apps/README.md) · [首次分区](docs/partition.md) · [验证范围](docs/validation.md) · [命令行版](docs/manual.md) · [上游与许可](NOTICE.md)
