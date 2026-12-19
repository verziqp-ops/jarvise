package main

import (
	"archive/zip"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync/atomic"
)

var payloadSize, payloadHash, assetRoot string
var progress int32
var bootError string
var booted = make(chan struct{})

func resource(rel string) string { return filepath.Join(assetRoot, filepath.FromSlash(rel)) }
func unpack(exe, dir string, size int64, checksum string) error {
	f, e := os.Open(exe)
	if e != nil {
		return e
	}
	defer f.Close()
	info, e := f.Stat()
	if e != nil {
		return e
	}
	if size <= 0 || size > info.Size() {
		return fmt.Errorf("Неповний файл Jarvis.exe")
	}
	part := io.NewSectionReader(f, info.Size()-size, size)
	z, e := zip.NewReader(part, size)
	if e != nil {
		return e
	}
	var total uint64
	for _, entry := range z.File {
		if !fs.ValidPath(entry.Name) || strings.ContainsAny(entry.Name, "\\:") || entry.Name == "." || !entry.Mode().IsRegular() || entry.UncompressedSize64 > 2<<30 {
			return fmt.Errorf("Недопустимий файл пакета")
		}
		total += entry.UncompressedSize64
		if total > 3<<30 {
			return fmt.Errorf("Завеликий пакет")
		}
	}
	if total == 0 {
		return fmt.Errorf("Пакет порожній")
	}
	if b, e := os.ReadFile(filepath.Join(dir, ".ready")); e == nil && string(b) == checksum {
		ok := true
		for _, entry := range z.File {
			stat, err := os.Lstat(filepath.Join(dir, entry.Name))
			if err != nil || !stat.Mode().IsRegular() || uint64(stat.Size()) != entry.UncompressedSize64 {
				ok = false
				break
			}
		}
		if ok {
			atomic.StoreInt32(&progress, 100)
			return nil
		}
	}
	hash := sha256.New()
	if _, e = io.Copy(hash, part); e != nil {
		return e
	}
	if hex.EncodeToString(hash.Sum(nil)) != checksum {
		return fmt.Errorf("Не збігається SHA256. Завантаж Jarvis.exe повторно")
	}
	atomic.StoreInt32(&progress, 10)
	staging, e := os.MkdirTemp(filepath.Dir(dir), ".preparing-")
	if e != nil {
		return e
	}
	defer os.RemoveAll(staging)
	var written int64
	for _, entry := range z.File {
		dest := filepath.Join(staging, entry.Name)
		if e = os.MkdirAll(filepath.Dir(dest), 0700); e != nil {
			return e
		}
		in, err := entry.Open()
		if err != nil {
			return err
		}
		out, err := os.OpenFile(dest, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			in.Close()
			return err
		}
		n, err := io.Copy(out, in)
		in.Close()
		closeErr := out.Close()
		if err != nil {
			return err
		}
		if closeErr != nil {
			return closeErr
		}
		written += n
		atomic.StoreInt32(&progress, 10+int32(written*89/int64(total)))
	}
	if e = os.WriteFile(filepath.Join(staging, ".ready"), []byte(checksum), 0600); e != nil {
		return e
	}
	backup := staging + ".previous"
	if _, e = os.Lstat(dir); e == nil {
		if e = os.Rename(dir, backup); e != nil {
			return e
		}
	}
	if e = os.Rename(staging, dir); e != nil {
		os.Rename(backup, dir)
		return e
	}
	atomic.StoreInt32(&progress, 100)
	return nil
}
func prepare(exe string) {
	defer close(booted)
	if payloadSize == "" {
		return
	}
	n, e := strconv.ParseInt(payloadSize, 10, 64)
	if e == nil {
		e = unpack(exe, assetRoot, n, payloadHash)
	}
	if e != nil {
		bootError = e.Error()
	}
}
func setupRoot(exe string) error {
	base := filepath.Dir(exe)
	if payloadSize != "" {
		if len(payloadHash) != 64 {
			return fmt.Errorf("Пошкоджена збірка")
		}
		folder := filepath.Join(base, "JarvisData")
		if custom := strings.TrimSpace(os.Getenv("JARVIS_DATA_DIR")); custom != "" {
			folder = custom
		} else if runtime.GOOS == "windows" {
			if _, e := os.Stat(`E:\`); e == nil {
				folder = `E:\JarvisData`
			}
		}
		if e := os.MkdirAll(folder, 0700); e != nil {
			return e
		}
		assetRoot = filepath.Join(folder, "Runtime-"+payloadHash[:12])
		base = folder
	}
	return os.Chdir(base)
}
