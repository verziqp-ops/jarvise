package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
)

func media(k int) error {
	f := syscall.NewLazyDLL(filepath.Join(os.Getenv("SystemRoot"), "System32", "user32.dll")).NewProc("keybd_event")
	f.Call(uintptr(k), 0, 0, 0)
	f.Call(uintptr(k), 0, 2, 0)
	return nil
}
func launch(url string) {
	for _, dir := range []string{"ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"} {
		for _, app := range []string{"Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"} {
			path := filepath.Join(os.Getenv(dir), app)
			if _, e := os.Stat(path); e == nil {
				cwd, _ := os.Getwd()
				cmd := exec.Command(path, "--app="+url, "--user-data-dir="+filepath.Join(cwd, "Browser"), "--disk-cache-size=16777216", "--no-first-run")
				if cmd.Start() == nil {
					cmd.Wait()
					os.Exit(0)
				}
			}
		}
	}
	exec.Command(filepath.Join(os.Getenv("SystemRoot"), "System32", "rundll32.exe"), "url.dll,FileProtocolHandler", url).Run()
}
