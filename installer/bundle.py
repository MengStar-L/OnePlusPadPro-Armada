"""A selected set of standalone Armada add-ons. Never copy SSH private keys."""

from common import *

sys.path.insert(0, str(ROOT / "apps"))
from catalog import ITEMS, choose
from install import pub

MTP = "9c39767a2b286eb1a175047475e48b1ee568a7de"


def build_mtp(cache, dest):
    repo = cache / "uMTP-Responder"
    if not repo.exists():
        run("git", "clone", "--no-checkout", "https://github.com/viveris/uMTP-Responder.git", repo)
    import tarfile, tempfile

    with tempfile.TemporaryDirectory(dir=cache) as td:
        src = Path(td)
        run("git", "-C", repo, "archive", "-o", src / "src.tar", MTP, "inc", "src", "LICENSE")
        with tarfile.open(src / "src.tar") as t:
            t.extractall(src, filter="data")
        shutil.copyfile(src / "src.tar", dest / "uMTP-source.tar")
        shutil.copyfile(src / "LICENSE", dest / "LICENSE-uMTP")
        files = sorted((src / "src").rglob("*.c"))
        run(
            tool("zig"),
            "cc",
            "-target",
            "aarch64-linux-musl",
            "-O2",
            "-static",
            "-Wno-date-time",
            "-s",
            "-I" + str(src / "inc"),
            *files,
            "-o",
            dest / "umtprd",
        )


def bundle(work, cache, items, public=None):
    need(set(items) <= ITEMS.keys(), "未知组件")
    cache.mkdir(exist_ok=True, parents=True)
    dst = work / "apps"
    dst.mkdir()
    if "mtp" in items:
        (dst / "BUILD-uMTP.txt").write_text(
            "Extract uMTP-source.tar and run with Zig 0.14.1 in the extracted directory:\n"
            "zig cc -target aarch64-linux-musl -O2 -static -Wno-date-time -s -Iinc $(find src -name '*.c' | sort) -o umtprd\n"
        )
    if "ssh" in items:
        if not public:
            key = work / "opd-client"
            run(tool("ssh-keygen"), "-q", "-t", "ed25519", "-C", "opd-local", "-N", "", "-f", key)
            public = key.with_suffix(".pub")
            print("请妥善保管本机生成的 SSH 私钥，勿分享：", key)
        (dst / "client.pub").write_bytes(pub(public.read_bytes()))
    for name in ("install.py", "catalog.py", "kconfig.py"):
        shutil.copyfile(ROOT / "apps" / name, dst / name)
    for key in items:
        folder = ROOT / "apps" / key
        (dst / key).mkdir()
        for f in folder.iterdir():
            if (
                f.is_file()
                and not f.name.startswith("test_")
                and f.suffix in ("", ".py", ".desktop", ".service", ".xml", ".rules", ".conf", ".md")
            ):
                shutil.copyfile(f, dst / key / f.name)
    if "mtp" in items:
        build_mtp(cache, dst)
    (dst / "selected").write_text(" ".join(items))
    if items:
        for file in ("launch.py","安装所选工具.desktop"):
            shutil.copyfile(ROOT/"apps"/file,dst/file)
    shutil.copyfile(ROOT / "LICENSE", dst / "LICENSE")
    return dst
