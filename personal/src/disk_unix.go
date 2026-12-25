//go:build !windows

package main

import "syscall"

// diskFree: bytes free for this user where dir is (0 when unknown).
func diskFree(dir string) int64 {
	var st syscall.Statfs_t
	if syscall.Statfs(dir, &st) != nil {
		return 0
	}
	return int64(st.Bavail) * int64(st.Bsize)
}
