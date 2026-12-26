"""Validate both 4 KiB GPT copies. Only userdata end and free slot 15 can change."""

from common import need, uuid, linux_id
import struct, zlib

B = 4096
LAST = 61305855
END = LAST - 5
START = 44528635
DATA = 3769068
USER = uuid.UUID("1b81e7e6-f50d-419b-a739-2aeef8da3335")
LINUX = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4")
FMT = "<16s16sQQQ72s"
REGIONS = ((1, 2, 1, 2), (4, 0, LAST, LAST - 4))


def inspect(pair):
    p, s = pair
    need(len(p) == 6 * B and len(s) == 5 * B, "GPT 大小异常")
    need(p[510:512] == b"\x55\xaa" and p[450] == 238, "保护 MBR 不符")
    seen = []
    for a, (hi, ei, lba, entries) in zip(pair, REGIONS):
        h = bytearray(a[hi * B : hi * B + 92])
        table = a[ei * B : (ei + 1) * B]
        sig, rev, width, crc, zero, cur, alt, first, last, guid, loc, n, size, arr = struct.unpack(
            "<8s4I4Q16sQ3I", h
        )
        need(
            (sig, rev, width, zero, cur, alt) == (b"EFI PART", 65536, 92, 0, lba, LAST + 1 - lba),
            "GPT 头异常",
        )
        need(
            (first, last, loc, n, size) == (6, END, entries, 32, 128) and any(guid), "不支持的 GPT 容量"
        )
        struct.pack_into("<I", h, 16, 0)
        need(zlib.crc32(h) == crc and zlib.crc32(table) == arr, "GPT CRC 不符")
        seen.append((guid, table))
    need(seen[0] == seen[1], "主备 GPT 不一致")
    guid, t = seen[0]
    total = 15 if any(t[14 * 128 :]) else 14
    need(not any(t[total * 128 :]), "存在其他分区")
    cursor, ids, names = 6, {guid}, set()
    for index in range(1, total + 1):
        kind, u, start, end, attrs, name = struct.unpack_from(FMT, t, (index - 1) * 128)
        label = name.decode("utf-16le").rstrip("\0")
        need(any(kind) and any(u) and u not in ids and label and label not in names, "GPT 条目异常")
        need(cursor == start <= end <= END, "分区重叠或不连续")
        if index == 14:
            need(
                (kind, start, end, attrs, label)
                == (USER.bytes_le, DATA, END if total == 14 else START - 1, 0, "userdata"),
                "userdata 布局不匹配",
            )
        if index == 15:
            need(
                (kind, start, end, attrs, label) == (LINUX.bytes_le, START, END, 0, "linux"),
                "仅支持 64 GiB linux 分区",
            )
        cursor = end + 1
        ids.add(u)
        names.add(label)
    need(total == 15 or "linux" not in names, "Linux 分区名称冲突")
    return str(uuid.UUID(bytes_le=u)) if total == 15 else None


def prepare(pair, ident):
    need(inspect(pair) is None, "已经有分区，拒绝二次缩容")
    result = []
    for data, (hi, ei, _, _) in zip(pair, REGIONS):
        b = bytearray(data)
        ep, hp = ei * B, hi * B
        struct.pack_into("<Q", b, ep + 13 * 128 + 40, START - 1)
        struct.pack_into(
            FMT,
            b,
            ep + 14 * 128,
            LINUX.bytes_le,
            uuid.UUID(linux_id(ident)).bytes_le,
            START,
            END,
            0,
            "linux".encode("utf-16le"),
        )
        struct.pack_into("<I", b, hp + 88, zlib.crc32(b[ep : ep + B]))
        struct.pack_into("<I", b, hp + 16, 0)
        struct.pack_into("<I", b, hp + 16, zlib.crc32(b[hp : hp + 92]))
        need({i // B for i, (x, y) in enumerate(zip(b, data)) if x != y} == {hi, ei}, "变更范围异常")
        result.append(bytes(b))
    need(inspect(result) == ident, "复核分区布局失败")
    return tuple(result)
