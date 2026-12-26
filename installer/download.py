"""Download publicly available v0.2 files or opt into the older CI workflow."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release

from common import NEW, checked, need, sha, tool, run, ROOT, json, sp, shutil
import argparse

TARGET = "repos/Osilvfe/caihong-linux-rootfs/actions/"


def download(dest):
    gh = tool("gh")
    dest.mkdir(parents=True, exist_ok=True)
    todo = []
    for name, (size, digest) in NEW.items():
        f = dest / name
        if f.exists():
            need(sha(checked(f)) == digest, "已有同名文件校验失败，未覆盖 " + name)
        else:
            todo.append((f, size, digest))
    if not todo:
        print("第 54 次构建的五个文件均已存在，校验通过。")
        return
    need(shutil.disk_usage(dest).free > sum(x[1] for x in todo), "下载空间不足")
    data = json.loads(
        run(
            gh, "api", "--hostname", "github.com", TARGET + "runs/51601433827/artifacts", stdout=sp.PIPE
        ).stdout
    )
    rows = {a["name"]: a for a in data["artifacts"] if not a["expired"]}
    for f, size, digest in todo:
        a = rows.get(f.name)
        need(
            a and a["digest"] == "sha256:" + digest and a["size_in_bytes"] == size,
            "上游产物已过期或不匹配，请使用已保存的完整分卷。请勿开始分区。",
        )
    for f, size, digest in todo:
        ident = rows[f.name]["id"]
        tmp = f.with_suffix(f.suffix + ".partial")
        print("下载并校验", f.name, flush=True)
        with tmp.open("xb") as out:
            run(
                gh, "api", "--hostname", "github.com", TARGET + f"artifacts/{int(ident)}/zip", stdout=out
            )
        need(tmp.stat().st_size == size and sha(tmp) == digest, "校验失败，请保留现场检查 " + tmp.name)
        tmp.rename(f)
    print("五个文件均已通过 SHA-256 校验。")


if __name__ == "__main__":
    p = argparse.ArgumentParser(
        description="下载上游 Armada OS v0.2，无需登录或连接设备。"
    )
    p.add_argument("directory", type=Path, nargs="?", default=ROOT / "inputs")
    p.add_argument("--ci54", action="store_true", help="尝试通过已登录的 GitHub CLI 下载 #54")
    args = p.parse_args()
    try:
        dest = args.directory.resolve()
        if args.ci54:
            download(dest)
        else:
            print(release.download(dest, exact=True))
    except (OSError, ValueError, sp.CalledProcessError) as e:
        raise SystemExit(str(e))
