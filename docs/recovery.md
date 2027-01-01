# 恢复与故障处理

[返回首页](../README.md) · [首次分区](partition.md)

先看电脑窗口和本次私有工作目录。**写入过程中不要重启平板。** 只要尚未确认写入已经结束，即便电脑断线，平板上的写入器也可能仍在运行。

| 看到的情况 | 先做什么 |
| --- | --- |
| 只读检查、下载、编译或电脑上的 QEMU 失败 | 确认没有进入写入阶段。检查固件、文件校验、工具路径、`vm.log` 和剩余空间。不要通过删除脚本检查来适配其他机型。 |
| 出现 `partition-started.json`，没有 `partition-ok.json` | 可能只完成 F2FS 缩容或只更新了部分 GPT。保持电源和当前系统，**不要重启、重跑或写回旧 GPT**。保留原始备份及日志，交由熟悉 UFS 和 F2FS 的人员只读核对。 |
| 出现 `root-started.json`，没有 `root-ok.json` | 查看 `install.log`。电脑失联时保留设备供电，先确定后台写入器是否结束。没有完整回读和文件系统检查成功记录时，禁止安装常驻引导。 |
| 临时菜单没有出现或选择 Armada 后黑屏 | 这一步尚未安装常驻菜单。正常进入 KDE 时背光会短暂关闭。等待并优先正常重启。仅在确认没有写入、持续无响应且已接受丢失未保存数据的风险时，才考虑强制重启。测试机同时长按电源和音量加约 10 秒，背光灭或出现标志后立即松开。 |
| 已安装菜单，Armada 启动失败 | 重启时松开所有按键，等默认项回到 ColorOS。只要能回来就先保存资料，无需改槽或恢复 GPT。 |
| 出现 `boot-started.json`，没有 `boot-ok.json` | 尚未确认常驻引导写入或开机回读成功。优先确认平板所处模式，检查下面的恢复条件。 |

## 仅恢复原来的启动镜像

**仅限** 同一平板、同一固件、同一槽位、分区状态正常、仅当前槽的启动镜像有问题且有安装前的已验证备份。请先确认没有其他 Android 更新。这个操作无法修复已损坏的 GPT、文件系统或用户数据。

1. 找到本次安装对应的 `backup` 文件夹。核对 `slot.json` 和上一级的 `boot-started.json`，两处槽位必须相同。早期 A 槽专版没有 `slot.json`，请按对应版本的恢复指南核对，不要猜测或把备份改名。
2. 从关机状态进入已实测可用的 Bootloader Fastboot。测试机使用电源和音量减。请只连接这一台平板。

```powershell
$record = Get-Content -LiteralPath .\slot.json -Raw | ConvertFrom-Json
$sums = Get-Content -LiteralPath .\checksums.json -Raw | ConvertFrom-Json
$started = Get-Content -LiteralPath ..\boot-started.json -Raw | ConvertFrom-Json
$slot = $record.slot
if ($slot -cnotin @('a','b') -or $started.slot -cne $slot) { throw '无法确定原槽位' }
$part = "boot_$slot"
$file = "$part.img"
if ((Get-FileHash .\slot.json).Hash -ne $sums.'slot.json' -or
    $record.partition -cne $part -or $record.file -cne $file -or
    (Get-Item -LiteralPath $file).Length -ne 201326592 -or
    (Get-FileHash -LiteralPath $file).Hash -ne $sums.$file -or
    $record.sha256 -ne $sums.$file -or $started.live_boot_sha256 -ne $sums.$file) { throw '备份不匹配' }
"备份槽位 $slot，分区 $part，文件 $file"
fastboot devices
fastboot getvar product
fastboot getvar is-userspace
fastboot getvar current-slot
fastboot getvar unlocked
fastboot getvar "partition-size:$part"
fastboot getvar snapshot-update-status
```

在 `backup` 文件夹中用 PowerShell 执行上方检查。清单必须可信，检查必须无报错。结果依次应为单台已确认设备、`pineapple`、`no`、与备份一致的当前槽、`yes`、`0xC000000`、`none`。**如果已自动回退到另一槽，立即停止，不要切槽、改名或覆盖另一槽。**

3. 只有上面条件全部满足且接受再次写入引导的风险时，才在同一 PowerShell 窗口执行下方命令。它会再次核对当前槽。只有发送和写入都成功后才能执行 `fastboot reboot`。

```powershell
$current = (fastboot getvar current-slot 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0 -or $slot -cnotin @('a','b') -or
    $current -cnotmatch "(?m)^current-slot: +$slot\s*$" -or
    $part -cne "boot_$slot" -or $file -cne "$part.img" -or
    (Get-FileHash -LiteralPath $file).Hash -ne $started.live_boot_sha256) { throw '停止恢复' }
fastboot flash $part $file
```

请勿刷写 `temporary.img`，也不要把没有匹配原机的启动镜像或 GPT 当作通用救砖包。若仅有 9008 或完全无法进入 Bootloader Fastboot，本项目无法救援，请联系具备该型号恢复条件的维修渠道。

## 哪些文件要留好

整份 `backup` 和校验清单、原始系统版本、使用的镜像批次、安装阶段记录以及 SSH 私钥都请妥善保管。`root.ext4`、`armada.opd`、`local.pem` 和生成的 GPT 代码同样仅供本人本机使用。报告问题时只描述阶段和脱敏后的错误，**不要上传完整工作目录、分区文件、密钥、账号、网络凭据或设备唯一标识**。
