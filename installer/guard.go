// Shared by the three helpers. All expected values are compiled from a single
// validated device plan. No command-line device names, sizes or write offsets.
package main

import (
	"crypto/sha256"
	"fmt"
	"io"
	"os"
	"regexp"
	"strings"
)

const block = 4096
const last = diskBlocks - 1
const linuxBlocks = gib * (1 << 18)
const linuxStart = diskBlocks - 5 - linuxBlocks
const newBlocks = linuxStart - dataStart
const oldBlocks = newBlocks + linuxBlocks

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
func sameTable(r io.ReaderAt, want string) bool {
	var b [11 * block]byte
	n, err := r.ReadAt(b[:6*block], 0)
	if err != nil || n != 6*block {
		return false
	}
	n, err = r.ReadAt(b[6*block:], (last-4)*block)
	return err == nil && n == 5*block && fmt.Sprintf("%x", sha256.Sum256(b[:])) == want
}
func runningSlot(config string) bool {
	matches := regexp.MustCompile("(?m)^[ \\t]*androidboot\\.slot_suffix[ \\t]*=[ \\t]*(.*)$").FindAllStringSubmatch(config, -1)
	return (bootSuffix == "_a" || bootSuffix == "_b") && len(matches) == 1 &&
		strings.TrimSpace(matches[0][1]) == "\""+bootSuffix+"\""
}
func guard(before bool) string {
	const a = "/sys/block/sda/"
	need(os.Getuid() == 0 && get(a+"dev") == "8:0" && get(a+"queue/logical_block_size") == "4096" &&
		get(a+"size") == fmt.Sprint(diskBlocks*8) && get(a+"device/model") == ufsModel && get(a+"device/rev") == ufsRev, "target UFS")
	need(runningSlot(get("/proc/bootconfig")), "slot")
	data, digest := newBlocks, afterSHA
	if before {
		data, digest = oldBlocks, beforeSHA
	}
	f, e := os.Open("/dev/block/sda")
	need(e == nil, "open GPT read only")
	defer f.Close()
	need(sameTable(f, digest), "GPT changed")
	need(get(a+"sda14/start") == fmt.Sprint(dataStart*8) && get(a+"sda14/size") == fmt.Sprint(data*8), "userdata bounds")
	mounts := regexp.MustCompile("(?m)^/dev/block/(dm-[0-9]+) /data f2fs rw,").FindAllStringSubmatch(get("/proc/mounts"), -1)
	need(len(mounts) == 1, "mount")
	dm := mounts[0][1]
	path := "/sys/block/" + dm
	need(get(path+"/size") == fmt.Sprint(data*8) && get(path+"/dm/name") == "userdata", "userdata mapping")
	sl, e := os.ReadDir(path + "/slaves")
	need(e == nil && len(sl) == 1 && sl[0].Name() == "sda14", "userdata backend")
	return dm
}
