// Exact four-sector delta. File arguments and arbitrary write offsets are not accepted.
// GPT data comes from the private generated sidecar at compile time.
package main

import (
	"bytes"
	"encoding/base64"
	"encoding/binary"
	"fmt"
	"hash/crc32"
	"os"
	"strings"
	"syscall"
	"unsafe"
)

func need(ok bool, k string) {
	if !ok {
		fmt.Println("STOP", k)
		os.Exit(3)
	}
}
func get(p string) string {
	a, e := os.ReadFile(p)
	need(e == nil, p)
	return strings.TrimSpace(string(a))
}
func blob(s string) []byte {
	b, e := base64.StdEncoding.DecodeString(s)
	need(e == nil, "embedded")
	return b
}

const block = 4096
const last = 61305855

var le = binary.LittleEndian

func safeData() {
	need(get("/sys/block/dm-46/dm/name") == "userdata" && get("/sys/block/dm-46/size") == "460294264", "data mapping")
	sl, e := os.ReadDir("/sys/block/dm-46/slaves")
	need(e == nil && len(sl) == 1 && sl[0].Name() == "sda14", "slave")
	f, e := os.Open("/dev/block/dm-46")
	need(e == nil, "dm open")
	defer f.Close()
	var a [8192]byte
	n, e := f.ReadAt(a[:], 0)
	need(n == len(a) && e == nil, "sb")
	b := a[1024:4096]
	need(bytes.Equal(b, a[5120:]) && le.Uint32(b) == 0xf2f52010 && le.Uint64(b[36:]) == 40759567 && le.Uint32(b[68:]) == 79265 && le.Uint32(b[92:]) == 175616, "F2FS size")
	need(175616+uint64(le.Uint32(b[68:]))*512 <= 40759567, "end")
	var ver uint64
	var count uint64
	var flags uint32
	for _, off := range []int64{512, 1024} {
		n, e = f.ReadAt(a[:4096], off*4096)
		need(e == nil && n == 4096, "cp")
		if v := le.Uint64(a[:]); v > ver {
			ver = v
			count = le.Uint64(a[8:])
			flags = le.Uint32(a[132:])
		}
	}
	need(count == 40408576 && flags&(0x4000|0x10|0x8|0x1000) == 0, "active checkpoint")
	var stat syscall.Statfs_t
	need(syscall.Statfs("/data", &stat) == nil && stat.Bsize == block && stat.Blocks == 40759055, "mounted size")
}
func validate(p, s []byte) {
	need(len(p) == 6*block && len(s) == 5*block && bytes.Equal(p[2*block:3*block], s[:block]), "array mirror")
	for _, h := range [][]byte{p[block : 2*block], s[4*block:]} {
		a := append([]byte{}, h[:92]...)
		for i := 16; i < 20; i++ {
			a[i] = 0
		}
		need(string(h[:8]) == "EFI PART" && le.Uint32(h[12:]) == 92 && le.Uint32(h[16:]) == crc32.ChecksumIEEE(a) && le.Uint32(h[88:]) == crc32.ChecksumIEEE(s[:block]), "CRC")
	}
}
func main() {
	need(len(os.Args) == 2 && os.Args[1] == "r3-commit-64" && os.Getuid() == 0, "args")
	p, s := blob(oldP), blob(oldS)
	np, ns := blob(newP), blob(newS)
	validate(p, s)
	validate(np, ns)
	need(bytes.Equal(p[:block], np[:block]) && bytes.Equal(p[3*block:], np[3*block:]) && bytes.Equal(s[block:4*block], ns[block:4*block]), "preserved")
	x := ns[:block]
	need(le.Uint64(x[13*128+32:]) == 3769068 && le.Uint64(x[13*128+40:]) == 44528634 && le.Uint64(x[14*128+32:]) == 44528635 && le.Uint64(x[14*128+40:]) == 61305850, "split")
	need(get("/sys/block/sda/device/rev") == "A003" && get("/sys/block/sda/device/model") == "HN8T15DEHKX075" && get("/sys/block/sda/queue/logical_block_size") == "4096", "target")
	need(get("/sys/block/sda/sda14/start") == "30152544" && get("/sys/block/sda/sda14/size") == "460294264" && get("/sys/block/sda/dev") == "8:0", "layout")
	syscall.Sync()
	safeData()
	buf, e := syscall.Mmap(-1, 0, 6*block, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_PRIVATE|syscall.MAP_ANON)
	need(e == nil, "mem")
	fd, e := syscall.Open("/dev/block/sda", syscall.O_RDWR|syscall.O_CLOEXEC|syscall.O_DIRECT|syscall.O_SYNC|syscall.O_NOFOLLOW, 0)
	if e != nil {
		fmt.Println("open", e)
		os.Exit(3)
	}
	defer syscall.Close(fd)
	var st syscall.Stat_t
	need(syscall.Fstat(fd, &st) == nil && st.Mode&syscall.S_IFMT == syscall.S_IFBLK && st.Rdev == 8<<8, "device")
	end, e := syscall.Seek(fd, 0, 2)
	need(e == nil && end == (last+1)*block, "size")
	var logical uint32
	_, _, er := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), 0x1268, uintptr(unsafe.Pointer(&logical)))
	need(er == 0 && logical == 4096, "logical")
	match := func(lba int64, d []byte) bool {
		clear(buf)
		n, e := syscall.Pread(fd, buf[:len(d)], lba*block)
		return e == nil && n == len(d) && bytes.Equal(buf[:n], d)
	}
	put := func(lba int64, d []byte) bool {
		need((lba == 1 && len(d) == 8192) || ((lba == last-4 || lba == last) && len(d) == 4096), "limit")
		copy(buf, d)
		n, e := syscall.Pwrite(fd, buf[:len(d)], lba*block)
		if e != nil || n != len(d) {
			fmt.Println("write failure", lba, n, e)
			return false
		}
		if e = syscall.Fsync(fd); e != nil {
			fmt.Println("sync failure", lba, e)
			return false
		}
		return match(lba, d)
	}
	need(match(0, p) && match(last-4, s), "old table")
	fmt.Println("Current GPT exact and F2FS below new end")
	safeData()
	if !put(last-4, ns[:block]) || !put(last, ns[4*block:]) || !match(last-4, ns) {
		if match(0, p) && !match(last-4, s) {
			fmt.Println("restoring secondary", put(last-4, s[:block]) && put(last, s[4*block:]) && match(last-4, s))
		}
		need(false, "secondary")
	}
	fmt.Println("Secondary committed and verified")
	need(match(0, p), "primary changed unexpectedly")
	need(put(1, np[block:3*block]), "primary write")
	need(match(0, np) && match(last-4, ns), "final readback")
	fmt.Println("COMMITTED two exact copies. No partition re-read requested.")
}
