from pathlib import Path
import io, stat, tarfile


def cpio(entries):
    out = io.BytesIO()

    def pad():
        out.write(bytes(-out.tell() % 4))

    for i, (name, (mode, uid, gid, data)) in enumerate(
        list(entries.items()) + [("TRAILER!!!", (0, 0, 0, b""))]
    ):
        name = name.encode() + b"\0"
        fields = [i + 1, mode, uid, gid, 1, 1797900000, len(data), 0, 0, 0, 0, len(name), 0]
        out.write(b"070701" + b"".join(b"%08x" % n for n in fields))
        out.write(name)
        pad()
        out.write(data)
        pad()
    return out.getvalue()


def archive(H, script):
    arch = "x86_64"
    a = {}
    mini = "mini.tar.gz" if arch == "x86_64" else "arm-mini.tar.gz"
    with tarfile.open(H / mini) as tar:
        for f in tar:
            path = f.name.removeprefix("./")
            if path == ".":
                continue
            if path.startswith("/") or ".." in Path(path).parts:
                raise ValueError(path)
            if f.isfile():
                kind, data = stat.S_IFREG, tar.extractfile(f).read()
            elif f.isdir():
                kind, data = stat.S_IFDIR, b""
            elif f.issym():
                kind, data = stat.S_IFLNK, f.linkname.encode()
            else:
                raise ValueError(f.name)
            a[path] = (kind | f.mode, f.uid, f.gid, data)

    def add(name, data, mode=0o644):
        a[name] = (stat.S_IFREG | mode, 0, 0, data)

    add("init", script.encode(), 0o755)
    modroot = next((H / ("alpine" if arch == "x86_64" else "arm") / "mod/modules").glob("*-virt"))
    deps = {
        k: v.split()
        for k, v in (line.split(":", 1) for line in (modroot / "modules.dep").read_text().splitlines())
    }
    loaded = []

    def ins(rel):
        if rel in loaded:
            return
        for dep in reversed(deps[rel]):
            ins(dep)
        loaded.append(rel)
        add(Path(rel).name, (modroot / rel).read_bytes())

    for mod in ["virtio_pci", "virtio_blk", "crc32c-cryptoapi", "ext4"] if arch == "x86_64" else []:
        for rel in deps:
            if rel.endswith("/" + mod + ".ko"):
                ins(rel)
    add("load.sh", ("set -e\n" + "".join("insmod /" + Path(r).name + "\n" for r in loaded)).encode())
    if arch == "x86_64":
        a["apk"] = (stat.S_IFDIR | 0o755, 0, 0, b"")
    return a
