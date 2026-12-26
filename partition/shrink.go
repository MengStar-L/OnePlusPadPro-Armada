// One operation on the running vendor kernel. Does not write partition tables.
package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"os"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

func require(x bool, k string) {
	if !x {
		fmt.Println("STOP", k)
		os.Exit(2)
	}
}
func get(p string) string {
	b, e := os.ReadFile(p)
	require(e == nil, p)
	return strings.TrimSpace(string(b))
}
func fsinfo() uint64 {
	d, e := os.Open("/dev/block/dm-46")
	require(e == nil, "read dm")
	defer d.Close()
	var b [8192]byte
	n, e := d.ReadAt(b[:], 0)
	require(n == 8192 && e == nil, "read two superblocks")
	a := b[1024:4096]
	require(bytes.Equal(a, b[5120:]), "F2FS superblocks differ")
	u := binary.LittleEndian
	require(u.Uint32(a) == 0xf2f52010 && u.Uint32(a[16:]) == 12 && u.Uint32(a[20:]) == 9 && u.Uint32(a[24:]) == 1, "F2FS geometry")
	count := u.Uint64(a[36:])
	segments := u.Uint32(a[44:])
	main := u.Uint32(a[92:])
	fmt.Println("F2FS", count, segments, "sections", main, "first main")
	require(main == 175616 && u.Uint32(a[68:]) == segments && uint64(main)+uint64(segments)*512 <= count && count-uint64(main)-uint64(segments)*512 < 512, "allocation bounds")
	return count
}
func main() {
	require(os.Getuid() == 0 && get("/sys/block/dm-46/dm/name") == "userdata" && get("/sys/block/dm-46/size") == "460294264" && get("/sys/block/sda/sda14/start") == "30152544" && get("/sys/block/sda/sda14/size") == "460294264", "device")
	require(strings.Contains(get("/proc/mounts"), "/dev/block/dm-46 /data f2fs rw,"), "mount")
	require(get("/sys/block/sda/device/rev") == "A003" && get("/sys/block/sda/device/model") == "HN8T15DEHKX075", "model")
	require(get("/sys/fs/f2fs/dm-46/main_blkaddr") == "175616", "main")
	var st syscall.Statfs_t
	require(syscall.Statfs("/data", &st) == nil && st.Type == 0xf2f52010 && st.Bsize == 4096, "statfs")
	fmt.Println("blocks", st.Blocks, "free", st.Bavail)
	require(fsinfo() == 57536783 && st.Bavail > 20000000, "size or space")
	require(len(os.Args) == 2 && os.Args[1] == "shrink-r3-64", "args")
	f, e := os.Open("/data")
	require(e == nil, "dir")
	defer f.Close()
	// FS sections are 512 blocks. The ioctl rounds the shrink amount down to a section.
	// The existing 271-block partial tail remains inside the new partition.
	newBlocks := uint64(40759296)
	syscall.Sync()
	start := time.Now()
	fmt.Println("Request F2FS_IOC_RESIZE_FS", newBlocks)
	_, _, err := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), 0x4008f510, uintptr(unsafe.Pointer(&newBlocks)))
	fmt.Println("ioctl errno", int(err), "elapsed", time.Since(start))
	syscall.Sync()
	v := fsinfo()
	require(err == 0 && v <= 40759567 && v >= 40759296, "resize not confirmed")
	require(syscall.Statfs("/data", &st) == nil && st.Bavail > 2500000, "post statfs")
	fmt.Println("resized", st.Blocks, "free", st.Bavail)
}
