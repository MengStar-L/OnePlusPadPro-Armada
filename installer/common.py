from pathlib import Path
import hashlib, json, os, shutil, subprocess as sp, sys, urllib.request, uuid

if not __debug__ or sys.version_info < (3, 11):
    raise SystemExit("请使用 Python 3.11 或更新版本，禁止 -O")
ROOT = Path(__file__).resolve().parent.parent
STOCK = "e4890b8e56832c75a9a6f8d583c8dbb3d120464a9e725aa4bd15afc412ee0ee9"
SOURCES = json.loads((ROOT / "sources.json").read_text())
NEW = json.loads((ROOT / "sources-54.json").read_text())
RELEASE = json.loads((ROOT / "sources-v02.json").read_text())


def raw_size(sources):
    return 16911433728 if sources == RELEASE else 19058917376


def profile(source):
    choices = [s for s in (SOURCES, NEW, RELEASE) if any((source / key).exists() for key in s)]
    need(len(choices) == 1, "找不到支持的镜像，或混用了两次构建。请将同一版本的所有文件放在单独目录。")
    return choices[0]


def raw_hash(sources):
    if sources == RELEASE:
        return "3914d6aa8f175d7d7ad002f4b2b59c94676980d862619765750c1c5905b4aba8"
    return (
        "0843dc9cda37f9bf5ce7ee09903614fc0711feeb814a4fd908dfe8da4d3a28fe"
        if sources == NEW
        else "d924a9c692c04c7cd7860b18579577522c3351fdaed6580c27425b39a9f469d1"
    )


GIB = 1 << 30
WORK_EXTRA = 26  # tools, device backups, temporary archives, margin


def need(ok, what):
    if not ok:
        raise ValueError(what)


def sha(f):
    with f.open("rb") as fd:
        return hashlib.file_digest(fd, "sha256").hexdigest()


def checked(f):
    need(
        f.is_file() and f.resolve() == f.absolute() and f.stat().st_nlink == 1,
        "拒绝非常规文件或链接 " + str(f),
    )
    return f


def linux_id(value):
    ident = uuid.UUID(value)
    need(ident.int and str(ident) == value, "无效的 Linux PARTUUID")
    return str(ident)


def save(dest, data):
    with dest.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def fetch(f, url, digest):
    if not f.exists():
        f.parent.mkdir(exist_ok=True, parents=True)
        tmp = f.with_suffix(f.suffix + "." + uuid.uuid4().hex + ".partial")
        print("下载并校验", f.name, flush=True)
        try:
            with urllib.request.urlopen(url, timeout=90) as src, tmp.open("xb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            need(sha(tmp) == digest, "下载校验失败 " + str(tmp))
            tmp.rename(f)
        finally:
            tmp.unlink(missing_ok=True)
    need(sha(checked(f)) == digest, "文件校验失败 " + str(f))
    return f


def run(*args, **kwargs):
    return sp.run(list(map(str, args)), check=True, **kwargs)


def tool(name):
    v = shutil.which(name)
    need(v, "找不到 " + name + "，请检查 PATH")
    return str(Path(v).resolve())


def verify_sources(source):
    for name, (size, digest) in profile(source).items():
        f = checked(source / name)
        need(f.stat().st_size == size and sha(f) == digest, "上游文件不完整 " + name)
    print("Armada 全部分卷及配套启动文件 SHA-256 全部匹配")
