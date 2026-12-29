"""Anonymous, resumable downloads of a single pinned upstream Armada release."""
import concurrent.futures
import http.client
import os
import re
import shutil
import stat
import threading
import time
import urllib.request
from pathlib import Path
from common import WORK_EXTRA, GIB, NEW, RELEASE, SOURCES, checked, need, sha

BASE = "https://github.com/Osilvfe/caihong-linux-rootfs/releases/download/v0.2/"
CHUNK = 64 << 20
MIB = 1 << 20


def _partial(path):
    if not os.path.lexists(path):
        return 0
    f = checked(path)
    need(not getattr(f.stat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024),
         "缓存文件不能是链接")
    return f.stat().st_size


def _piece(url, partial, start, total, progress, opener):
    last = min(start + CHUNK, total) - 1
    request = urllib.request.Request(url, headers={
        "Range": f"bytes={start}-{last}", "Accept-Encoding": "identity",
        "User-Agent": "OPD2404-Armada-Assistant/0.3"
    })
    with opener(request, timeout=100) as response:
        need(response.geturl().startswith("https://"), "下载地址不是 HTTPS")
        if response.status == 206:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
            need(match and int(match[1]) == start and start <= int(match[2]) <= last
                 and int(match[3]) == total, "服务器返回的断点范围不符，已停止")
            count = int(match[2]) + 1 - start
        else:
            # An endpoint ignoring Range can still provide a complete, verified file.
            need(response.status == 200 and response.headers.get("Content-Length") == str(total),
                 "镜像下载响应不完整")
            start, count = 0, total
        length = response.headers.get("Content-Length")
        need(length is None or int(length) == count, "镜像分片长度不符")
        need(_partial(partial) <= total, "临时文件过大")
        with partial.open("r+b" if partial.exists() else "xb") as dest:
            if start == 0:
                dest.truncate(0)
            need(dest.seek(0, 2) == start, "本地断点已经变化")
            while count:
                data = response.read(min(count, MIB))
                if not data:
                    raise ConnectionError("连接提前结束")
                dest.write(data)
                count -= len(data)
                progress(dest.tell())


def transfer(dest, name, size, digest, progress, opener=urllib.request.urlopen, pause=time.sleep):
    need(Path(name).name == name and re.fullmatch(r"caihong-[a-z0-9.-]+", name), "非法文件名")
    final = dest / name
    partial = dest / (name + ".partial")
    if os.path.lexists(final):
        need(checked(final).stat().st_size == size and sha(final) == digest,
             "已有文件校验不符，未覆盖。请将该文件移出下载目录再试：" + name)
        progress(size)
        return
    need(_partial(partial) <= size, "断点文件尺寸不符：" + name)
    for cycle in range(2):
        retries = 0
        while (start := _partial(partial)) < size:
            progress(start)
            try:
                _piece(BASE + name, partial, start, size, progress, opener)
                retries = 0
            except (OSError, http.client.HTTPException) as exc:
                retries += 1
                if retries > 3:
                    raise ValueError("下载中断，已保留进度。请检查 GitHub 连接后重试：" + name) from exc
                pause(2**retries)
        if sha(checked(partial)) == digest:
            need(not os.path.lexists(final), "目标文件已存在")
            partial.rename(final)
            progress(size)
            return
        # Only reset our own incomplete cache entry. Never touch the user's local inputs.
        checked(partial).unlink()
        progress(0)
        if cycle:
            raise ValueError("两次 SHA-256 校验均失败，已停止：" + name)
        print("断点内容校验失败，重新下载", name, flush=True)


def download(base, *, install_gib=0, exact=False):
    dest = base if exact else base / "images" / "caihong-v0.2"
    dest.mkdir(parents=True, exist_ok=True)
    need(dest.resolve() == dest.absolute(), "请使用普通本地文件夹")
    need(not any((dest / name).exists() for name in (*SOURCES, *NEW)),
         "目录中已有 7.4 文件，请换空目录，避免混用")
    positions = {k: 0 for k in RELEASE}
    total = sum(size for size, _ in RELEASE.values())
    left = sum(max(0, size - _partial(dest / (name + ".partial")))
               for name, (size, _) in RELEASE.items() if not (dest / name).exists())
    required = left + ((install_gib + WORK_EXTRA) * GIB if install_gib else 128 * MIB)
    need(shutil.disk_usage(base).free >= required,
         f"保存位置空间不足，请选择至少有 {(required + GIB - 1) // GIB} GiB 可用的磁盘")
    gate = threading.Lock()
    last_report = 0.0

    def job(name):
        def status(position):
            nonlocal last_report
            with gate:
                positions[name] = position
                done = sum(positions.values())
                if time.monotonic() - last_report >= 1:
                    print(f"镜像下载与校验  {min(99, 100*done//total)}%   {done/GIB:.2f} / {total/GIB:.2f} GiB", flush=True)
                    last_report = time.monotonic()
        transfer(dest, name, *RELEASE[name], status)

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(job, RELEASE))
    print("镜像下载与校验  100%", flush=True)
    print("上游 Armada OS 镜像与配套启动文件已通过 SHA-256 校验。", flush=True)
    return dest
