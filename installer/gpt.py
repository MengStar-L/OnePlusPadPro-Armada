"""Validate both 4 KiB GPT copies. Only userdata end and free slot 15 can change."""

from common import need, uuid, linux_id, GIB
from dataclasses import dataclass
import struct, zlib

B = 4096
PER_GIB = GIB // B
MIN_GIB = 24
RESERVE = 16
DATA = 3769068
PREFIX = "ssd persist misc keystore frp vbmeta_system_a vbmeta_system_b vbmeta_vendor_a vbmeta_vendor_b metadata rawdump splash_odm super".split()
USER = uuid.UUID("1b81e7e6-f50d-419b-a739-2aeef8da3335")
LINUX = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4")
FMT = "<16s16sQQQ72s"


def regions(last):
    return ((1, 2, 1, 2), (4, 0, last, last - 4))


def storage_gb(blocks):
    for gb in (128, 256, 512):
        if gb * 900_000_000 <= blocks * B <= gb * 1_000_000_000:
            return gb
    raise ValueError("无法识别 UFS 容量，支持 128、256、512 GB 档位")


@dataclass(frozen=True)
class Layout:
    blocks: int
    gib: int = 0
    ident: str = ""

    @property
    def start(self):
        return self.blocks - 5 - self.gib * PER_GIB

    @property
    def userdata(self):
        return self.start - DATA

    def limit(self, free):
        need(not self.gib and type(free) is int and 0 <= free <= self.userdata * B,
             "可用空间读数异常或已有 Linux 分区")
        return max(0, free // GIB - RESERVE)

    def require_space(self, gib, free):
        limit = self.limit(free)
        need(type(gib) is int and MIN_GIB <= gib <= limit,
             f"平板可用 {free/GIB:.2f} GiB，预留 {RESERVE} GiB 后最多可分 {limit} GiB，至少需要 {MIN_GIB} GiB")
        return gib


def layout(pair):
    p, s = pair
    need(len(p) == 6 * B and len(s) == 5 * B, "GPT 大小异常")
    need(p[510:512] == b"\x55\xaa" and p[450] == 238, "保护 MBR 不符")
    last_lba = struct.unpack_from("<Q", p, B + 32)[0]
    storage_gb(last_lba + 1)
    end_lba = last_lba - 5
    seen = []
    for a, (hi, ei, lba, entries) in zip(pair, regions(last_lba)):
        h = bytearray(a[hi * B : hi * B + 92])
        table = a[ei * B : (ei + 1) * B]
        sig, rev, width, crc, zero, cur, alt, first, last, guid, loc, n, size, arr = struct.unpack(
            "<8s4I4Q16sQ3I", h
        )
        need(
            (sig, rev, width, zero, cur, alt) == (b"EFI PART", 65536, 92, 0, lba, last_lba + 1 - lba),
            "GPT 头异常",
        )
        need(
            (first, last, loc, n, size) == (6, end_lba, entries, 32, 128) and any(guid), "不支持的 GPT 容量"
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
        need(cursor == start <= end <= end_lba, "分区重叠或不连续")
        if index <= 13:
            need(label == PREFIX[index-1], "系统分区顺序不匹配")
        if index == 14:
            need(
                (kind, start, attrs, label) == (USER.bytes_le, DATA, 0, "userdata")
                and (total == 15 or end == end_lba) and end-start+1 >= RESERVE * PER_GIB,
                "userdata 布局不匹配",
            )
        if index == 15:
            need(
                (kind, end, attrs, label) == (LINUX.bytes_le, end_lba, 0, "linux")
                and (end-start+1) % PER_GIB == 0 and end-start+1 >= MIN_GIB * PER_GIB,
                "仅接受尾部连续、整 GiB 且至少 24 GiB 的 linux 分区",
            )
        cursor = end + 1
        ids.add(u)
        names.add(label)
    need(total == 15 or "linux" not in names, "Linux 分区名称冲突")
    if total == 14:
        return Layout(last_lba + 1)
    return Layout(last_lba + 1, (end-start+1)//PER_GIB, str(uuid.UUID(bytes_le=u)))


def inspect(pair):
    return layout(pair).ident or None


def prepare(pair, ident, gib=64):
    before = layout(pair)
    need(not before.ident, "已经有分区，拒绝二次缩容")
    need(type(gib) is int and MIN_GIB <= gib <= before.userdata // PER_GIB - RESERVE, "分区大小越界")
    target = Layout(before.blocks, gib, linux_id(ident))
    result = []
    for data, (hi, ei, _, _) in zip(pair, regions(before.blocks - 1)):
        b = bytearray(data)
        ep, hp = ei * B, hi * B
        struct.pack_into("<Q", b, ep + 13 * 128 + 40, target.start - 1)
        struct.pack_into(
            FMT,
            b,
            ep + 14 * 128,
            LINUX.bytes_le,
            uuid.UUID(linux_id(ident)).bytes_le,
            target.start,
            target.blocks - 6,
            0,
            "linux".encode("utf-16le"),
        )
        struct.pack_into("<I", b, hp + 88, zlib.crc32(b[ep : ep + B]))
        struct.pack_into("<I", b, hp + 16, 0)
        struct.pack_into("<I", b, hp + 16, zlib.crc32(b[hp : hp + 92]))
        need({i // B for i, (x, y) in enumerate(zip(b, data)) if x != y} == {hi, ei}, "变更范围异常")
        result.append(bytes(b))
    need(layout(result) == target, "复核分区布局失败")
    return tuple(result)
