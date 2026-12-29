import struct, hashlib, gzip, concurrent.futures as cf
from common import sha, GIB, need

n = 8 << 20
zero = bytes(n)


def encode(d):
    blob = b"" if d == zero else gzip.compress(d, compresslevel=1, mtime=0)
    assert len(blob) <= n + 65536
    return struct.pack("<I", len(blob)) + hashlib.sha256(d).digest() + blob


def pack(target, arc, gib):
    need(target.stat().st_size == gib * GIB, "镜像容量与分区不符")
    h = hashlib.sha256()
    with target.open("rb") as src, arc.open("xb") as dest, cf.ThreadPoolExecutor(max_workers=5) as pool:
        dest.write(b"OPDARM01" + bytes(32))
        for j in range(gib * 8):
            blocks = [src.read(n) for _ in range(16)]
            assert all(len(b) == n for b in blocks)
            for d, t in zip(blocks, pool.map(encode, blocks)):
                h.update(d)
                dest.write(t)
            if j % 32 == 31 or j + 1 == gib * 8:
                print((j + 1) // 8, "GiB", dest.tell(), flush=True)
        assert not src.read(1)
        dest.seek(8)
        dest.write(h.digest())
    return dict(gib=gib, bytes=arc.stat().st_size, sha256=sha(arc), image=h.hexdigest())
