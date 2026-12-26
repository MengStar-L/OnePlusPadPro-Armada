// Android ARM64, Armada installation only. No user-selectable target device.
package main

import (
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const (
	archiveSize = 0 // set by packer
	image       = "@IMAGE@"
	archive     = "@ARCHIVE@"
	file        = "/data/local/tmp/opd2404armada01/armada.opd"
	n           = 8 << 20
	count       = 8192
)

func need(b bool, k string) {
	if !b {
		fmt.Println("STOP", k)
		os.Exit(3)
	}
}
func ok(e error) {
	if e != nil {
		fmt.Println("ERROR", e)
		os.Exit(4)
	}
}
func get(p string) string { b, e := os.ReadFile(p); ok(e); return strings.TrimSpace(string(b)) }
func check() {
	const a = "/sys/block/sda/"
	const l = a + "sda15/"
	need(os.Getuid() == 0 && get(a+"size") == "490446848" && get(a+"device/model") == "HN8T15DEHKX075" && get(a+"device/rev") == "A003", "hardware")
	need(get(a+"queue/logical_block_size") == "4096" && get(l+"partition") == "15" && get(l+"dev") == "8:15", "identity")
	need(get(l+"size") == "134217728" && get(l+"start") == "356229080" && get(a+"sda14/start") == "30152544" && get(a+"sda14/size") == "326076536", "extent")
	need(strings.Contains("\n"+get(l+"uevent")+"\n", "\nPARTNAME=linux\n") && get(l+"ro") == "0", "linux")
	need(get("/sys/block/dm-46/size") == "326076536" && get("/sys/block/dm-46/dm/name") == "userdata", "userdata")
	files, e := os.ReadDir(l + "holders")
	ok(e)
	need(len(files) == 0, "mapped")
	need(!strings.Contains(get("/proc/self/mountinfo"), " 8:15 "), "mounted")
	need(strings.Contains(get("/proc/bootconfig"), "androidboot.slot_suffix = \"_a\""), "slot")
}
func disk(write bool) int {
	flags := syscall.O_RDONLY
	if write {
		flags = syscall.O_RDWR
	}
	fd, e := syscall.Open("/dev/block/sda15", flags|syscall.O_DIRECT|syscall.O_NOFOLLOW|syscall.O_CLOEXEC|syscall.O_EXCL, 0)
	ok(e)
	var st syscall.Stat_t
	ok(syscall.Fstat(fd, &st))
	need(st.Mode&syscall.S_IFMT == syscall.S_IFBLK && st.Rdev == 8<<8|15, "device number")
	var size uint64
	_, _, er := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), 0x80081272, uintptr(unsafe.Pointer(&size)))
	need(er == 0 && size == 64<<30, "size")
	return fd
}
func write(buf []byte) {
	f, e := os.Open(file)
	ok(e)
	defer f.Close()
	fi, e := f.Stat()
	ok(e)
	need(fi.Mode().IsRegular() && fi.Size() == archiveSize, "archive size")
	sum := sha256.New()
	_, e = io.CopyBuffer(sum, f, buf)
	ok(e)
	need(fmt.Sprintf("%x", sum.Sum(nil)) == archive, "transport hash")
	_, e = f.Seek(0, 0)
	ok(e)
	var h [40]byte
	_, e = io.ReadFull(f, h[:])
	ok(e)
	need(string(h[:8]) == "OPDARM01" && fmt.Sprintf("%x", h[8:]) == image, "magic")
	check()
	fd := disk(true)
	defer syscall.Close(fd)
	fmt.Println("ARM64 archive SHA256 matched. Exclusive sda15, 64 GiB")
	raw := make([]byte, n+65536)
	var head [36]byte
	var single [1]byte
	t := time.Now()
	for i := 0; i < count; i++ {
		_, e = io.ReadFull(f, head[:])
		ok(e)
		length := int(binary.LittleEndian.Uint32(head[:4]))
		need(length <= len(raw), "size cap")
		if length == 0 {
			clear(buf)
		} else {
			_, e = io.ReadFull(f, raw[:length])
			ok(e)
			z, e := gzip.NewReader(bytes.NewReader(raw[:length]))
			ok(e)
			_, e = io.ReadFull(z, buf)
			ok(e)
			a, err := z.Read(single[:])
			need(a == 0 && err == io.EOF, "z stream")
			ok(z.Close())
		}
		digest := sha256.Sum256(buf)
		need(bytes.Equal(digest[:], head[4:]), "payload hash")
		if i == 0 {
			need(binary.LittleEndian.Uint16(buf[1080:]) == 0xef53 && binary.LittleEndian.Uint32(buf[1028:]) == 16777216 && binary.LittleEndian.Uint32(buf[1048:]) == 2, "ext4")
		}
		size, e := syscall.Pwrite(fd, buf, int64(i)*n)
		ok(e)
		need(size == n, "short write")
		if (i+1)%128 == 0 {
			ok(syscall.Fsync(fd))
			fmt.Println("written GiB", (i+1)/128, "elapsed", time.Since(t).Round(time.Second))
		}
	}
	pos, e := f.Seek(0, 1)
	ok(e)
	need(pos == fi.Size(), "end")
	ok(syscall.Fsync(fd))
}
func main() {
	need(len(os.Args) == 2 && (os.Args[1] == "install-armada" || os.Args[1] == "verify-armada"), "mode")
	check()
	buf, e := syscall.Mmap(-1, 0, n, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_PRIVATE|syscall.MAP_ANON)
	ok(e)
	if os.Args[1] == "install-armada" {
		write(buf)
	}
	check()
	fd := disk(false)
	defer syscall.Close(fd)
	t := time.Now()
	h := sha256.New()
	for i := 0; i < count; i++ {
		a, e := syscall.Pread(fd, buf, int64(i)*n)
		ok(e)
		need(a == n, "read size")
		h.Write(buf)
		if (i+1)%512 == 0 {
			fmt.Println("readback GiB", (i+1)/128, "elapsed", time.Since(t).Round(time.Second))
		}
	}
	v := fmt.Sprintf("%x", h.Sum(nil))
	fmt.Println("full readback", v)
	need(v == image, "readback hash")
	fmt.Println("ARMADA VERIFIED")
}
