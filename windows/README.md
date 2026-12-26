# Windows 图形助手

普通用户直接[下载单文件版](https://github.com/MengStar-L/OnePlusPadPro-Armada/releases/latest/download/Armada-Setup.exe)。无需自行构建。

从对应版本的 Git 检出目录构建时，在 Windows x64 上使用 Python 3.11+ 和系统 .NET Framework 4.x，执行 `python windows/build.py output/Armada-Setup.exe`。构建器只打包 Git 跟踪的项目文件及固定摘要的 Python 官方嵌入式运行库。发布前核对 Git 工作区和文件清单。

运行 `Armada-Setup.exe --offline-test E:\ArmadaTest` 可在测试目录调用实际界面和默认工具打包流程。不会启动 ADB 或调用写入流程。应用正常使用时只在用户点击操作后准备相应工具，运行所需临时文件解包至 Windows 临时目录，下载缓存留在选定工作目录。建议系统盘另留 5 GiB 临时空间。

发行文件未使用商业代码签名证书。请从本仓库 Releases 下载，核对 SHA-256，不要关闭安全软件。
