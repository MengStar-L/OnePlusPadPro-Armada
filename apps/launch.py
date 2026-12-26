"""KDE GUI for the tools-only bundle. No shell interpolation of folder names."""
from pathlib import Path
import subprocess as sp
import sys

base = Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from catalog import ITEMS

def main():
    title = ["kdialog","--title","Armada · 平板工具"]
    items = (base/"selected").read_text().split()
    names = "、".join(ITEMS[k][0] for k in items)
    msg = "将为当前平板安装\n\n" + names
    if 'ssh' in items:
        msg += "\n\n所选电脑的密钥可登录 root。请只使用自己制作的工具包。"
    if not names or sp.call(title+["--warningyesno",msg+"\n\n确认安装吗？"]):
        return
    result = sp.run(['pkexec','/usr/bin/python3','-IB',str(base/'install.py'),'--desktop'],
                    cwd='/',capture_output=True)
    if result.returncode:
        sp.run(title+['--sorry','未完成安装，请核对管理员授权和工具包。\n'+result.stderr.decode(errors='replace')[-300:]])
    else:
        sp.run(title+['--msgbox','已安装 '+names+'。\n保存工作后，重新登录或重启进入 Armada OS。'])

if __name__=='__main__':
    main()
