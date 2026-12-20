//go:build windows

package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

//go:embed payload.zip
var payload []byte

func unpack(root string) (string, error) {
	digest := fmt.Sprintf("%x", sha256.Sum256(payload))
	target := filepath.Join(root, "App-"+digest[:16])
	r, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return "", err
	}
	valid := true
	for _, f := range r.File {
		if !filepath.IsLocal(f.Name) || strings.Contains(f.Name, ":") || !f.Mode().IsRegular() {
			return "", fmt.Errorf("invalid entry")
		}
		if s, e := os.Lstat(filepath.Join(target, f.Name)); e != nil || !s.Mode().IsRegular() || s.Size() != int64(f.UncompressedSize64) {
			valid = false
		}
	}
	if valid {
		return target, nil
	}
	tmp, e := os.MkdirTemp(root, ".setup-")
	if e != nil {
		return "", e
	}
	defer os.RemoveAll(tmp)
	for _, f := range r.File {
		p := filepath.Join(tmp, f.Name)
		if e = os.MkdirAll(filepath.Dir(p), 0700); e != nil {
			return "", e
		}
		in, e := f.Open()
		if e != nil {
			return "", e
		}
		out, e := os.OpenFile(p, os.O_CREATE|os.O_WRONLY|os.O_EXCL, 0600)
		if e != nil {
			in.Close()
			return "", e
		}
		_, e = io.Copy(out, in)
		in.Close()
		closeErr := out.Close()
		if e != nil {
			return "", e
		}
		if closeErr != nil {
			return "", closeErr
		}
	}
	if _, e = os.Lstat(target); e == nil {
		if e = os.Rename(target, tmp+".old"); e != nil {
			return "", e
		}
	}
	return target, os.Rename(tmp, target)
}
func start() error {
	root := `E:\Freefall`
	if _, e := os.Stat(`E:\`); e != nil {
		return fmt.Errorf("E: недоступний / диск E: недоступен")
	}
	for _, sub := range []string{"Temp", "Models", "Cache"} {
		if e := os.MkdirAll(filepath.Join(root, sub), 0700); e != nil {
			return e
		}
	}
	for _, name := range []string{"TMP", "TEMP", "TMPDIR"} {
		os.Setenv(name, filepath.Join(root, "Temp"))
	}
	os.Setenv("PYTHONDONTWRITEBYTECODE", "1")
	os.Setenv("HF_HOME", filepath.Join(root, "Cache"))
	os.Setenv("LLAMA_CACHE", filepath.Join(root, "Cache"))
	dir, e := unpack(root)
	if e != nil {
		return e
	}
	app := exec.Command(filepath.Join(dir, "FreefallUI.exe"), os.Args[1:]...)
	app.Dir = root
	if len(os.Args) > 1 && os.Args[1] == "--selftest" {
		return app.Run()
	}
	return app.Start()
}
func main() {
	if e := start(); e != nil {
		if len(os.Args) > 1 {
			os.Exit(1)
		}
		u, _ := syscall.UTF16PtrFromString("Freefall • E:\\Freefall\n" + e.Error())
		t, _ := syscall.UTF16PtrFromString("Freefall")
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(u)), uintptr(unsafe.Pointer(t)), 16)
		os.Exit(1)
	}
}
