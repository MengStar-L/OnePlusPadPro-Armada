# 代码来源与许可

[返回首页](README.md)

本项目由 MengStar-L 整理，独立于相关厂商和上游社区。项目原创代码按 [GNU GPL v3](LICENSE) 发布，带有单独 SPDX 声明的文件以文件头为准。下列第三方文件保留各自的版权与许可。项目名、商标和识别图案归各自权利人所有。

## 随仓库提供的源码

| 来源 | 本仓库使用的部分 | 许可及改动 |
| --- | --- | --- |
| [sunflower2333/kShimC](https://github.com/sunflower2333/kShimC/tree/82ce6eaa10c36e64cfd3f16799172d854f9a955b) | [清单解析与头文件](boot/third_party/kshim)，包括从上游 `main.c` 提取的解析片段 | [GPL v3](boot/third_party/kshim/LICENSE)。2026-12-26 整理提取，外围加载、按键选择、屏幕菜单、双入口跳转及打包由本项目适配。 |
| [libfdt](https://github.com/sunflower2333/kShimC/tree/82ce6eaa10c36e64cfd3f16799172d854f9a955b/lib/libfdt) 和 [dtc v1.7.0](https://github.com/dgibson/dtc/blob/v1.7.0/libfdt/fdt_check.c) | [设备树读写源码](boot/third_party/libfdt)。沿用 kShimC 的独立运行环境，补充 dtc 的 `fdt_check.c` | David Gibson、IBM 及各文件所列作者。依文件头 GPL-2.0-or-later 或 BSD-2-Clause，本项目按适用的 GPL 选项组合。 |
| [Android Open Source Project](https://android.googlesource.com/platform/external/avb/+/refs/tags/android-16.0.0_r1/avbtool.py) | [原版 avbtool.py](third_party/avbtool.py)，用于本地签名与校验 | Copyright 2016 The Android Open Source Project，MIT。版权声明及完整许可保留在文件头。 |

## 安装时使用的上游项目

- [Osilvfe/caihong-linux-rootfs](https://github.com/Osilvfe/caihong-linux-rootfs) 提供一加平板 Pro 的内核、设备树及 Armada OS 镜像构建。[自动下载来源 v0.2](https://github.com/Osilvfe/caihong-linux-rootfs/releases/tag/v0.2) · [7.3 内核源码](https://github.com/Osilvfe/linux/tree/77f2f22ff4f924640fb06d8818e22385ea17974a) · [构建 #53 源码](https://github.com/Osilvfe/caihong-linux-rootfs/tree/5002490934751e01bced5cd9b4754f4ed4029af0) · [构建 #54 源码](https://github.com/Osilvfe/caihong-linux-rootfs/tree/29f192c32fbde4774d870e6bba011828c76d5d8b) · [上游许可](https://github.com/Osilvfe/caihong-linux-rootfs/blob/5002490934751e01bced5cd9b4754f4ed4029af0/LICENSE)。Linux 内核采用 GPL-2.0-only WITH Linux-syscall-note，其他组件单独授权。
- [Armada OS](https://github.com/armada-os/armada) 提供发行版与游戏环境。原创软件与脚本为 GPL-2.0-or-later，系统其余组件适用[各自的许可](https://github.com/armada-os/armada/blob/4258fd093544984735d4a701961c747a4ba2d005/LICENSE)。菜单中的白色帆船图形来自 [Armada 项目资源](https://github.com/armada-os/armada/blob/4258fd093544984735d4a701961c747a4ba2d005/.github/assets/armada-mark-white.svg)，设计署名 Rax。预览仅用于展示系统选择界面，原始 SVG 在构建时按固定 Git 对象下载并校验。
- [viveris/uMTP-Responder](https://github.com/viveris/uMTP-Responder/tree/9c39767a2b286eb1a175047475e48b1ee568a7de) 提供可选 MTP 服务。选中时才从固定提交构建。遵循[上游 GPL 许可](https://github.com/viveris/uMTP-Responder/blob/9c39767a2b286eb1a175047475e48b1ee568a7de/LICENSE)，本地工具包附 `LICENSE-uMTP`、`uMTP-source.tar` 及 `BUILD-uMTP.txt`。本仓库不提供其预编译程序。
- [Alpine Linux](https://alpinelinux.org/)、[QEMU](https://www.qemu.org/)、[Zig](https://ziglang.org/)、[Go](https://go.dev/)、[7-Zip](https://www.7-zip.org/)、[OpenSSL](https://www.openssl.org/)、[Pillow](https://python-pillow.org/) 与 [python-zstandard](https://github.com/indygreg/python-zstandard) 用于本地构建。Alpine 文件按[摘要清单](installer/alpine.json)下载。字体使用电脑本机已有字体，仓库不提供字体文件。
- 桌面功能调用 [KDE Plasma](https://kde.org/plasma-desktop/)、[Gamescope](https://github.com/ValveSoftware/gamescope)、[OpenSSH](https://www.openssh.com/)、NetworkManager 和 BlueZ 等系统组件。

## 参考资料

感谢 [TB710FU 双启动说明](https://github.com/lich-wang/tb710fu-hyperos-steamos/blob/5e99ee13df849f592a4594910473f1bbdbd79ee3/docs/dualboot-kshim.md) 和 [kShimC-oneplus-pad2-pro](https://github.com/ZEGEIZI/kShimC-oneplus-pad2-pro) 的公开研究。仅作不同设备引导及屏幕寄存器的参考，不包含这些机型的固件或补丁。

本仓库不分发 ColorOS 镜像、分区备份、个人密钥、Armada 系统分卷、厂商固件、Steam 客户端或游戏。下游如需再分发组合镜像，应分别核对软件、固件、图形、字体等的授权与对应源码要求。本项目的 GPL 许可不覆盖这些独立作品。

## Windows 单文件版

图形助手附带来自 [Python Software Foundation](https://www.python.org/downloads/release/python-3139/) 的 Windows x64 嵌入式 CPython 3.13.9。原始运行库及其 LICENSE.txt 一同封装，适用 [PSF 及随附许可](https://docs.python.org/3.13/license.html)。助手的源码和许可随程序一并打包，也可从本仓库相应发行标签获取。Windows 和 .NET Framework 由用户系统提供。

运行时按所选功能从各上游获取工具并校验 [SHA-256 清单](installer/windows.json)。包含 [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)、[Git for Windows](https://gitforwindows.org/)、[QEMU Windows](https://qemu.weilnetz.de/)、[Go](https://go.dev/dl/)、[Zig](https://ziglang.org/)、[7-Zip](https://www.7-zip.org/)、Pillow 和 python-zstandard。这些第三方工具仍适用各自条款。使用者须同意 [Android SDK 许可](https://developer.android.com/studio/terms) 后才可使用相应工具。构建方法见 [Windows 说明](windows/README.md)。
