# 准备 Armada OS 镜像

[返回首页](../README.md)

**已经有五个文件？** 把助手放到它们旁边，或点「选择文件夹」。找到五个文件后，助手会在安装前校验内容。只装小工具可以跳过此页。

## 第一次下载

登录 GitHub，打开 [Caihong 第 54 次构建](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51601433827)。下载下面五项，放进同一文件夹，保留原名。拿到 ZIP 时先解出其中的文件。分卷不必合并。

| 文件 | 上游下载 |
| --- | --- |
| Armada 系统分卷 | [00](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51601433827/artifacts/17778258719)　[01](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51601433827/artifacts/17778243909)　[02](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51601433827/artifacts/17779510461)　[03](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51601433827/artifacts/17778637100) |
| 配套启动文件 | [boot-linux.img](https://github.com/Osilvfe/caihong-linux-rootfs/actions/runs/51601433827/artifacts/17779246110) |

> [!IMPORTANT]
> 这套 #54 仅做过电脑验证。上游标注的保留期限到 **2026 年 12 月 27 日 UTC**。链接失效且构建页面没有文件时，需要使用此前保存的完整文件。项目未另行分发系统镜像。**拿不到文件请不要改分区**。

此前保存的 [#53 实机版](../sources.json) 也能使用。请勿混用两套文件。只选文件名含 **caihong-armada-rootfs** 的四个分卷，以及同一批 **caihong-boot-linux** 文件。文件名里的 7.4 指内核版本。

## 怎么看安装进度？

- 连接平板之前，请先备份个人资料。首次使用调试工具请阅读并同意 [Android SDK 许可](https://developer.android.com/studio/terms)。
- 选择「检查并继续」。请允许平板上的 USB 调试和 root 请求。助手按需下载工具到保存目录，完整安装涉及数百 MB 的工具和构建环境。需要能访问 GitHub、Google、Alpine、PyPI 等站点。
- 已有兼容分区时只进入重装流程。首次分区会弹出额外确认框。没有把握时请点取消。
- 安装需要正常进入两个系统再回到 ColorOS，最后才确认写入常驻菜单。进入 Armada 桌面时短暂黑屏约两秒是预期现象。
- 出现问题请展开「查看详情」。备份和工作目录只供本机使用，请勿公开上传。
