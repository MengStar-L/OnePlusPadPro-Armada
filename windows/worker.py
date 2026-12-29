"""Local worker for the graphical launcher. No default write mode."""
from pathlib import Path
import json
import os
import shutil
import sys
import traceback
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'installer')]
import flash, device, portable, gpt, release
from common import STOCK, SOURCES, NEW, RELEASE, GIB, WORK_EXTRA, checked, sha, need, profile

def send(kind, *fields):
    print('@@'+json.dumps([kind,*map(str,fields)],ensure_ascii=False),flush=True)

def ask(message, token):
    send("ask",token,message)
    return sys.stdin.readline().strip() == 'OK'

def locate(folder):
    candidates = [folder, folder/'inputs', folder/'ci53', folder/'ci54',
                  folder/'offline/images/ci53',folder/'offline/images/ci54']
    for d in candidates:
        for group in (SOURCES,NEW,RELEASE):
            if all((d/n).is_file() for n in group):
                profile(d)
                return d
    raise ValueError('未找到完整镜像。请切回自动下载，或选择存放同一版本全部文件的文件夹。')

def original():
    send('stock','请选择这台平板之前备份的原厂 boot_a.img。没有备份请取消。')
    result=sys.stdin.readline().strip()
    need(result,'未选择原厂备份，已停止')
    f=Path(result).resolve()
    need(sha(checked(f))==STOCK,'原厂引导校验不匹配')
    return f

def work_ready(path):
    send('folder',path)

def capacity(dev, pair, base, download):
    geom = gpt.layout(pair)
    free = dev.free()
    limit = geom.limit(free)
    need(limit >= gpt.MIN_GIB, f"平板可用 {free/GIB:.1f} GiB，至少需要 {gpt.MIN_GIB+gpt.RESERVE} GiB。"
         "请先清理 ColorOS 空间。")
    overhead = WORK_EXTRA
    cache = base/'images/caihong-v0.2'
    if download:
        left = sum(size for name,(size,_) in RELEASE.items() if not (cache/name).is_file())
        overhead += (left+GIB-1)//GIB
    pc = shutil.disk_usage(base).free//GIB
    need(pc >= overhead + gpt.MIN_GIB,
         f"电脑保存位置至少要有 {overhead+gpt.MIN_GIB} GiB 可用，请点「更改位置」换盘。")
    maximum = min(limit, pc-overhead)
    send('capacity', dev.hardware.label, free//GIB, gpt.RESERVE, gpt.MIN_GIB, maximum, pc, overhead)
    value = sys.stdin.readline().strip()
    need(value.isascii() and value.isdecimal(), "已取消空间分配，未修改平板")
    gib = int(value)
    need(gpt.MIN_GIB <= gib <= maximum, "所选容量超出本次可用范围")
    geom.require_space(gib, dev.free())
    return gib


def route(pair, gib=None):
    if gpt.inspect(pair):
        return 'install'
    need(type(gib) is int and gib >= gpt.MIN_GIB, "尚未选择安装容量")
    device.confirm(f'这是尚未分区的平板。首次安装需从 Android 数据区划出 {gib} GiB，修改 GPT，可能丢失全部数据或无法开机。\n\n只有已另行备份个人文件、确认能手动进入 Bootloader Fastboot 并有救援途径，才选择首次分区。', 'FIRST')
    return 'partition'

def main(config):
    mode,items=config['mode'],config['items']
    need(mode in ('apps','check','backup','auto','download'), '操作无效')
    need(set(items)<=flash.ITEMS.keys(),'工具选择无效')
    device.dialog=ask
    base=Path(config['work']).resolve()
    need(not base.is_relative_to(ROOT) and ',' not in str(base), '请选择不含逗号的本地工作目录')
    base.mkdir(parents=True,exist_ok=True)
    if mode=='download':
        send('stage','从 GitHub 下载 Armada OS v0.2 · 无需连接平板')
        folder=release.download(base)
        send('folder',folder)
        send('done','下载和校验完成。保持保存位置不变，点「检查并继续」即可复用。')
        return
    source=Path(config['source']) if config['source'] else None
    args=SimpleNamespace(work=base,mode=mode,source=source,stock=None,public_key=None)
    if mode=='apps':
        need(items,'请至少勾选一项工具')
        send('stage','正在打包所选工具')
        portable.prepare(base,mode,items)
        result=flash.execute(args,items_selected=items,notify=work_ready)
        send('folder',result.parent)
        send('done','请只复制 apps 文件夹到平板，打开其中的「安装所选工具」。私钥留在电脑。')
        return
    if mode=='auto':
        args.source=locate(source) if source else None
    send('stage','检查平板 · 请允许 USB 调试和 root')
    if not (base/'downloads'/'adb.zip').is_file():
        device.confirm("需要从 Google 下载 Android 调试工具（约 8 MB）。请先阅读使用帮助中的 Android SDK 许可，确认同意后继续。","SDK")
    portable.prepare(base,mode,[])
    if mode=='backup':
        flash.execute(args,notify=work_ready)
        send('done','备份与校验完成。请另存 backup 文件夹，照片与应用需单独备份。')
        return
    dev=device.Device()
    pair=dev.probe()
    current=dev.bootsum()
    exists=gpt.inspect(pair)
    if not exists:
        dev.read_fs(gpt.layout(pair).userdata)
    if mode=='check':
        send('done',dev.hardware.label+"。"+flash.check_space(dev,pair)+
             ('原厂引导匹配。' if current==STOCK else '引导与原厂不同，安装需核对备份。'))
        return
    need(exists or current==STOCK,'原厂引导不匹配，拒绝首次分区')
    if exists:
        args.size_gib=gpt.layout(pair).gib
        send('stage',f"{dev.hardware.label} · 沿用已有 {args.size_gib} GiB 分区")
    else:
        args.size_gib=capacity(dev,pair,base,not args.source)
    flash.require_pc(base, args.size_gib)
    args.mode=route(pair,args.size_gib)
    if current!=STOCK:
        args.stock=original()
    selected=profile(args.source) if args.source else RELEASE
    if selected==RELEASE:
        flash.confirm_release()
        if not args.source:
            send('stage','从 GitHub 下载并校验 Armada OS v0.2')
            args.source=release.download(base,install_gib=args.size_gib)
    send('stage','核对系统文件并备份平板')
    def setup():
        send('stage','准备安装工具 · 首次联网下载可能需要几分钟')
        portable.prepare(base,'full',items)
        send('stage','制作这台平板专用的系统镜像')
    flash.execute(args,items_selected=items,notify=work_ready,request_stock=original,prepare_tools=setup,
                  expected_device=(dev.serial,pair,current,dev.hardware),approved_source=selected)
    send('done','已完成安装。重启时用音量键选择系统，短按电源确认。请妥善保存 backup。')

if __name__=='__main__':
    try:
        main(json.loads(sys.stdin.readline()))
    except Exception as exc:
        traceback.print_exc()
        reason = str(exc) if isinstance(exc,(ValueError,OSError,TimeoutError)) else '操作未完成，请展开详情查看失败步骤。'
        send('fail',reason)
        raise SystemExit(1)
