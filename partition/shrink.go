// The kernel accepts a section-aligned target and retains the partial tail.
// Never allow a second attempt against an already shrunk filesystem.
package main

import (
	"fmt"
	"os"
	"syscall"
	"time"
	"unsafe"
)

func main() {
	need(len(os.Args) == 2 && os.Args[1] == "shrink-"+fmt.Sprint(gib), "args")
	dm := guard(true)
	f, e := os.Open("/data")
	need(e == nil, "dir")
	defer f.Close()
	target := uint64(newBlocks / 512 * 512)
	syscall.Sync()
	safeData(dm, false)
	start := time.Now()
	fmt.Println("Request F2FS_IOC_RESIZE_FS", target)
	_, _, err := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), 0x4008f510, uintptr(unsafe.Pointer(&target)))
	fmt.Println("ioctl errno", int(err), "elapsed", time.Since(start))
	syscall.Sync()
	need(err == 0, "resize not confirmed")
	safeData(dm, true)
}
