<div align="center">

# 一加平板 Pro 双系统

**ColorOS + Armada OS**　·　开机用音量键切换，短按电源键确认

### [⬇ 下载 Windows 安装助手](https://github.com/MengStar-L/OnePlusPadPro-Armada/releases/latest/download/Armada-Setup.exe)

**只下载这一个 EXE。** 助手自动下载和校验系统镜像，支持断点续传，无需登录 GitHub。

<img src="docs/menu-pon.png" width="450" alt="启动菜单中选中了 Armada OS">

</div>

## 安装双系统

适用于 **国行 OPD2404 · ColorOS 17.0.0.101(CN01)**，需已解锁、已 root、能进入 Bootloader Fastboot。使用 Windows x64 电脑。

1. 双击 **Armada-Setup.exe**。没有安装包就选 **自动下载**，已有完整安装包就选 **使用本地文件**。
2. 在 ColorOS 开启 USB 调试，连接电脑，勾选想装的小工具。
3. 点 **检查并继续**，助手会自动识别内存和存储。第一次安装可拖动滑块或输入容量，已有 Armada 分区则沿用原大小。写入前会单独确认。

**分多少合适？** 默认选 64 GiB，空间不足时自动调低，最少 24 GiB。助手会给 ColorOS 和临时安装包留出 16 GiB，并检查电脑空间。比如平板剩 91 GiB，电脑空间充足时最多可分 75 GiB。[容量与安全说明](docs/partition.md)

> [!IMPORTANT]
> **实机记录为 12 + 256 GB、划出 64 GiB。** 12 + 512 GB、16 + 512 GB 等配置仅做过模拟检查，尚未验证实机启动。能否安装还取决于分区布局、文件系统和原厂引导。
>
> 自动下载来自 [Caihong v0.2](https://github.com/Osilvfe/caihong-linux-rootfs/releases/tag/v0.2)，约 **5.23 GiB**，使用 **Linux 7.3 实验版**，仅通过电脑离线验证。实机使用的是 **7.4 #53**，助手找到这套文件时会自动选中，无需重新下载。[版本与下载帮助](docs/images.md)

> [!WARNING]
> 请先另行备份照片、应用和存档。首次分区会修改 GPT，重装会清空 Linux，安装菜单会覆盖引导，失败可能无法开机。遇到异常请[查看恢复指南](docs/recovery.md)。

## 已经装好了，只想加功能？

点 **只装小工具 → 生成工具包**。将生成的 **apps** 文件夹复制到平板，在 Armada 中打开 **安装所选工具**。无需系统镜像或重新刷机。

可选游戏触控、屏幕键盘、右划返回桌面、平板控制台、USB 传输和 SSH 管理员调试。前三项默认勾选。

---

[工具说明](apps/README.md) · [首次分区](docs/partition.md) · [验证范围](docs/validation.md) · [命令行版](docs/manual.md) · [上游与许可](NOTICE.md)
