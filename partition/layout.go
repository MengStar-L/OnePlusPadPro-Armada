// Exact four-sector delta. File arguments and arbitrary write offsets are not accepted.
// GPT data comes from the private generated sidecar at compile time.
package main

import (
	"bytes"
	"encoding/base64"
	"fmt"
	"hash/crc32"
	"os"
	"syscall"
	"unsafe"
)

func blob(s string) []byte {
	b, e := base64.StdEncoding.DecodeString(s)
	need(e == nil, "embedded")
	return b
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
	need(len(os.Args) == 2 && os.Args[1] == "commit-"+fmt.Sprint(gib) && os.Getuid() == 0, "args")
	p, s := blob(oldP), blob(oldS)
	np, ns := blob(newP), blob(newS)
	validate(p, s)
	validate(np, ns)
	need(bytes.Equal(p[:block], np[:block]) && bytes.Equal(p[3*block:], np[3*block:]) && bytes.Equal(s[block:4*block], ns[block:4*block]), "preserved")
	x, y := ns[:block], s[:block]
	need(bytes.Equal(y[:13*128+40], x[:13*128+40]) &&
		bytes.Equal(y[13*128+48:14*128], x[13*128+48:14*128]) &&
		bytes.Equal(y[15*128:], x[15*128:]) && bytes.Equal(y[14*128:15*128], make([]byte, 128)), "allowed entries")
	need(le.Uint64(y[13*128+40:]) == last-5 && le.Uint64(x[13*128+32:]) == dataStart &&
		le.Uint64(x[13*128+40:]) == linuxStart-1 && le.Uint64(x[14*128+32:]) == linuxStart &&
		le.Uint64(x[14*128+40:]) == last-5, "split")
	dm := guard(true)
	syscall.Sync()
	safeData(dm, true)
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
	safeData(dm, true)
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
