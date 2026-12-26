# 只装你需要的功能

[返回首页](../README.md) · [下载助手](https://github.com/MengStar-L/OnePlusPadPro-Armada/releases/latest/download/Armada-Setup.exe)

1. 在 Windows 双击 **Armada-Setup.exe**，选择 **只装小工具**。勾选需要的项目，点 **生成工具包**。
2. 点 **打开文件夹**。将里面的 **apps** 整个文件夹复制到平板的下载目录。可以通过 U 盘、已有的 SFTP 或局域网传输。不要复制旁边的私钥。
3. 在 Armada 的文件管理器中打开 **apps → 安装所选工具**，核对列表，确认并授权。保存工作，重新登录或重启进入 Armada 即可。

KDE 可能要求先将桌面启动器标记为可信。仅对自己打包且未经他人修改的工具包执行此操作。若系统没有可用的图形授权服务，可在该目录打开终端执行 `sudo python3 -IB install.py`。不勾选的工具会保留原状。

<details>
<summary>手动打包与单独安装</summary>

命令行版可打开 `Start.cmd` 选择 2。

只装游戏触控时，还可以直接复制仓库里的完整 `apps` 目录，在其中执行 `sudo python3 -IB install.py --only game-touch`。直接复制源码时不含 MTP 二进制或 SSH 公钥，这两项请使用选项 2 打包。

</details>

| 选项 | 使用方法 |
| --- | --- |
| `game-touch` | KDE 打开「游戏触控」，推荐只在游戏中模拟左键并隐藏光标。改完点保存。游戏模式下，输入焦点和画面属于同一游戏时切到模式 1，退出后还原。 |
| `keyboard` | 触摸 KDE 输入框调出 Plasma Keyboard。启用中英文布局，中文输入能力取决于语言包。 |
| `gesture` | 在 KDE 从屏幕右边缘往左划显示桌面。应用不会被强制关闭。独立 Gamescope 会话不使用 KWin 手势。 |
| `controls` | 打开「平板控制台」检查联网、蓝牙和声音。需要 GTK 3、PyGObject、Python D-Bus 等运行环境。实验性，缺少依赖时请用 KDE 系统设置。 |
| `mtp` | 打开「USB 文件传输」，电脑从「此电脑」进入 Transfer。平板端目录为 `/var/lib/opd-mtp/files`。传完先等复制结束，再关闭开关。 |
| `ssh` | 打开「SSH 与文件管理」，按需启用 USB 或 Wi-Fi。普通账号和管理员账号都只接受专用密钥。 |

### 不用时怎么关

游戏触控选择交给 Steam 控制并保存。键盘和触摸边缘可在 KDE 系统设置调整。安装器在首次修改非空配置前会尝试保留 `~/.config/kwinrc.opd-bak`、`~/.config/plasmakeyboardrc.opd-bak`。已有不同的输入法或手势时会拒绝覆盖，请先核对设置。网络服务使用各自的开关关闭。

### 连接 SSH 和 SFTP

开机后请先等约 25 秒让 USB 启动标识释放接口。USB 调试与 MTP 不能同时开启。Wi-Fi 请使用可信的私人网络。服务开关要求本项目的存储保护服务，首次运行时平板自行创建主机密钥。

电脑首次打包 SSH 时会在私有工作目录生成 **无口令** 的 `opd-client` 私钥。它可以登录 root，务必单独保管。`apps/client.pub` 是可复制的公钥。再次打包请用 `.\Start.cmd apps --public-key E:\Keys\opd-client.pub` 指向此前的公钥，安装器拒绝覆盖不同的旧公钥。请勿安装别人代为生成的 SSH 包。

在私钥所在目录打开电脑终端，首次连接请先核对平板显示的主机指纹。Wi-Fi 连接把地址换成面板给出的 IP。

```powershell
ssh -i .\opd-client armada@192.168.234.1
sftp -i .\opd-client armada@192.168.234.1
```

只有管理系统文件时才把 `armada` 换成 `root`。使用结束后关闭开关。不要把私人工作目录、密钥或平板备份发到 GitHub。
