package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"syscall"
)

var le = binary.LittleEndian

// Match both superblocks and the active checkpoint against the original
// filesystem and the exact number of whole sections removed.
func geometry(r io.ReaderAt, shrunk bool) bool {
	var a [8192]byte
	n, e := r.ReadAt(a[:], 0)
	if e != nil || n != len(a) || !bytes.Equal(a[1024:4096], a[5120:]) {
		return false
	}
	b := a[1024:4096]
	total, users := uint64(oldBlocks), uint64(userBlocks)
	if shrunk {
		total -= linuxBlocks
		users -= linuxBlocks
	}
	if le.Uint32(b) != 0xf2f52010 || le.Uint32(b[16:]) != 12 || le.Uint32(b[20:]) != 9 ||
		le.Uint32(b[24:]) != 1 || le.Uint64(b[36:]) != total || le.Uint32(b[72:]) != 512 ||
		le.Uint32(b[76:]) != 512 || le.Uint32(b[92:]) != mainBlock || total <= mainBlock {
		return false
	}
	segs := (total - mainBlock) / 512
	if uint64(le.Uint32(b[44:])) != segs || uint64(le.Uint32(b[68:])) != segs || users > segs*512 {
		return false
	}
	var ver, count, valid uint64
	var flags uint32
	for _, off := range []int64{512, 1024} {
		n, e = r.ReadAt(a[:block], off*block)
		if n != block || e != nil {
			return false
		}
		if v := le.Uint64(a[:]); v > ver {
			ver, count, valid, flags = v, le.Uint64(a[8:]), le.Uint64(a[16:]), le.Uint32(a[132:])
		}
	}
	return ver > 0 && count == users && valid > 0 && valid <= count && flags&0x7818 == 0
}

func safeData(dm string, shrunk bool) {
	need(get("/sys/fs/f2fs/"+dm+"/main_blkaddr") == fmt.Sprint(mainBlock), "main")
	f, e := os.Open("/dev/block/" + dm)
	need(e == nil, "dm open")
	defer f.Close()
	need(geometry(f, shrunk), "F2FS geometry or active checkpoint")
	var st syscall.Statfs_t
	total, minFree := uint64(oldBlocks), uint64(linuxBlocks+reserveBlocks)
	if shrunk {
		total, minFree = newBlocks, 10 << 18
	}
	need(syscall.Statfs("/data", &st) == nil && st.Type == 0xf2f52010 && st.Bsize == block &&
		st.Blocks == total-512 && st.Bavail >= minFree && st.Bavail <= st.Blocks, "mounted size or space")
	fmt.Println("blocks", st.Blocks, "free", st.Bavail)
}
