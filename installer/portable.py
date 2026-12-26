"""Private, verified toolchain for the Windows GUI. Does not change system PATH."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from common import ROOT, checked, need, sha

LOCK = json.loads((ROOT / 'installer/windows.json').read_text())
BINS = {
    'adb.zip': ('platform-tools', 'adb.exe', 'fastboot.exe'),
    '7zip.exe': ('.', '7z.exe'),
    'git.exe': ('usr/bin', 'openssl.exe', 'ssh-keygen.exe'),
    'go.zip': ('go/bin', 'go.exe'),
    'zig.zip': ('ziglang', 'zig.exe'),
    'qemu.exe': ('.', 'qemu-system-x86_64.exe'),
    'pillow.zip': ('.', 'PIL/Image.py'),
    'zstd.zip': ('.', 'zstandard/__init__.py'),
}

def acquire(cache, name):
    url, expected = LOCK[name]
    f = cache / name
    if not f.exists():
        print('准备下载', name, flush=True)
        partial = None
        last = 0
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=120) as src, tempfile.NamedTemporaryFile(
                        dir=cache, delete=False, suffix='.partial') as out:
                    partial = Path(out.name)
                    while data := src.read(1024**2):
                        out.write(data)
                        if time.monotonic() - last > 2:
                            print('下载',name,out.tell()//1024**2,'MB',flush=True)
                            last = time.monotonic()
                need(sha(partial) == expected, name + ' 校验失败，未运行')
                partial.replace(f)
                break
            except OSError as error:
                if attempt == 2:
                    raise ValueError('下载失败，请检查网络后重试。' + name + '  ' + str(error)) from error
                time.sleep(2)
            finally:
                if partial is not None:
                    partial.unlink(missing_ok=True)
    need(sha(checked(f)) == expected, '缓存校验失败，请移除后重试 ' + str(f))
    return f

def prepare(work, mode, selected):
    requested = []
    if mode in ('check', 'backup', 'auto'):
        requested.append('adb.zip')
    if mode == 'full' or 'mtp' in selected or ('ssh' in selected and not shutil.which('ssh-keygen')):
        requested.extend(['7zip.exe','git.exe'])
    if mode == 'full' or 'mtp' in selected:
        requested.append('zig.zip')
    if mode == 'full':
        requested.extend(['go.zip','pillow.zip','zstd.zip','qemu.exe'])
    if not requested:
        return
    cache = work / 'downloads'
    cache.mkdir(exist_ok=True,parents=True)
    # Use signed-off input hashes even when the files are already on disk.
    # Unpack into a private directory for this invocation, never reuse extracted binaries.
    out = ROOT.parent / 'portable'
    out.mkdir(exist_ok=True)
    for name in requested:
        dest = out / name.split('.')[0]
        if name == '7zip.exe':
            unpacker = acquire(cache,'7zr.exe')
        f = acquire(cache,name)
        print('准备工具',name,flush=True)
        dest.mkdir()
        if name.endswith('.zip'):
            with zipfile.ZipFile(f) as z:
                z.extractall(dest)
        else:
            program = unpacker if name == '7zip.exe' else seven
            subprocess.run([program,'x','-y','-o'+str(dest),f],check=True,stdout=subprocess.DEVNULL,
                           timeout=300,stdin=subprocess.DEVNULL)
        sub,*names = BINS[name]
        folder = dest / sub
        for x in names:
            need((folder/x).is_file(), '工具未正确展开 '+x)
        if name == '7zip.exe':
            seven = folder/'7z.exe'
        if name == 'git.exe':
            need((dest/'cmd/git.exe').is_file(), 'Git 不完整')
            # Keep Git and the matching OpenSSL from the same portable distribution.
            os.environ['PATH'] = str(dest/'cmd') + os.pathsep + os.environ['PATH']
            os.environ['MSYS2_ARG_CONV_EXCL'] = '*'
        if name in ('pillow.zip','zstd.zip'):
            sys.path.insert(0,str(folder))
        else:
            os.environ['PATH'] = str(folder) + os.pathsep + os.environ['PATH']
        if name == 'go.zip':
            os.environ['GOROOT'] = str(dest/'go')
            os.environ['GOCACHE'] = str(work/'cache/go')
