//go:build windows

package main

import (
	"syscall"
	"unsafe"
)

// diskFree: bytes free for this user where dir is (0 when unknown).
func diskFree(dir string) int64 {
	k := syscall.NewLazyDLL("kernel32.dll").NewProc("GetDiskFreeSpaceExW")
	p, err := syscall.UTF16PtrFromString(dir)
	if err != nil {
		return 0
	}
	var free, total, all uint64
	r, _, _ := k.Call(uintptr(unsafe.Pointer(p)), uintptr(unsafe.Pointer(&free)), uintptr(unsafe.Pointer(&total)), uintptr(unsafe.Pointer(&all)))
	if r == 0 {
		return 0
	}
	return int64(free)
}
