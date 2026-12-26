import struct, hashlib
from pathlib import Path
import zstandard as zs
from common import RELEASE, raw_hash, raw_size


def extract(source, raw, sources):
    rows = [
        dict(name=k, expected_sha256=v[1], expected_bytes=v[0])
        for k, v in sorted(sources.items())
        if "armada-rootfs" in k
    ]
    assert len(rows) == (3 if sources == RELEASE else 4) and __debug__

    class Split:
        def __init__(self):
            self.n = 0
            self.f = None

        def read(self, n):
            while True:
                if not self.f:
                    if self.n >= len(rows):
                        return b""
                    r = rows[self.n]
                    p = source / r["name"]
                    assert (
                        p.name.endswith("part-%02d" % self.n) and p.stat().st_size == r["expected_bytes"]
                    )
                    self.f = p.open("rb")
                    self.h = hashlib.sha256()
                v = self.f.read(n)
                if v:
                    self.h.update(v)
                    return v
                self.f.close()
                self.f = None
                assert self.h.hexdigest() == rows[self.n]["expected_sha256"]
                print("verified", self.n, flush=True)
                self.n += 1

    stream = Split()
    with (
        zs.ZstdDecompressor().stream_reader(stream, read_across_frames=True, closefd=False) as z,
        raw.open("xb") as out,
    ):

        def read(n):
            b = z.read(n)
            while len(b) < n:
                x = z.read(n - len(b))
                assert x
                b += x
            return b

        magic, maj, mi, h, c, bs, blocks, chunks, crc = struct.unpack("<I4H4I", read(28))
        print(hex(magic), maj, h, c, bs, blocks, chunks, flush=True)
        assert (
            magic == 0xED26FF3A
            and maj == 1
            and h == 28
            and c == 12
            and bs == 4096
            and 0 < blocks <= 2**24
        )
        for i in range(chunks):
            kind, _, n, total = struct.unpack("<HHII", read(12))
            size = n * bs
            if kind == 0xCAC1:
                assert total == 12 + size
                while size:
                    k = min(size, 4 << 20)
                    out.write(read(k))
                    size -= k
            elif kind == 0xCAC2:
                assert total == 16
                value = read(4)
                if value == bytes(4):
                    out.seek(size, 1)
                else:
                    while size:
                        k = min(size, 4 << 20)
                        out.write(value * (k // 4))
                        size -= k
            elif kind == 0xCAC3:
                assert total == 12
                out.seek(size, 1)
            else:
                assert kind == 0xCAC4 and size == 0 and total == 16
                read(4)
            assert out.tell() <= blocks * bs
        assert out.tell() == blocks * bs and not z.read(1) and stream.n == len(rows)
        out.truncate()
    with raw.open("rb") as f:
        assert raw.stat().st_size == raw_size(sources) and hashlib.file_digest(
            f, "sha256"
        ).hexdigest() == raw_hash(sources)
