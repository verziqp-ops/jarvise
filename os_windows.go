package main

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	webview "github.com/jchv/go-webview2"
	"golang.org/x/sys/windows/registry"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"syscall"
	"unicode/utf16"
	"unsafe"
)

func media(k int) error {
	f := syscall.NewLazyDLL(filepath.Join(os.Getenv("SystemRoot"), "System32", "user32.dll")).NewProc("keybd_event")
	f.Call(uintptr(k), 0, 0, 0)
	f.Call(uintptr(k), 0, 2, 0)
	return nil
}
func launch(url string) {
	runtime.LockOSThread()
	cwd, _ := os.Getwd()
	w := webview.NewWithOptions(webview.WebViewOptions{DataPath: filepath.Join(cwd, "WebView"), AutoFocus: true, WindowOptions: webview.WindowOptions{Title: "Джарвіс", Width: 1180, Height: 820, Center: true}})
	if w == nil {
		return
	}
	defer w.Destroy()
	w.Navigate(url)
	w.Run()
}
func silent(cmd *exec.Cmd) { cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true} }
func input(x Input) error {
	var m struct {
		X, Y  float64
		Value string
	}
	if e := json.Unmarshal(x.Data, &m); e != nil {
		return e
	}
	user := syscall.NewLazyDLL(filepath.Join(os.Getenv("SystemRoot"), "System32", "user32.dll"))
	mouse := func(flag, amount uintptr) { user.NewProc("mouse_event").Call(flag, 0, 0, amount, 0) }
	switch x.Text {
	case "tap", "right", "double":
		if m.X < 0 || m.X > 1 || m.Y < 0 || m.Y > 1 {
			return fmt.Errorf("coordinates")
		}
		w, _, _ := user.NewProc("GetSystemMetrics").Call(0)
		h, _, _ := user.NewProc("GetSystemMetrics").Call(1)
		user.NewProc("SetCursorPos").Call(uintptr(m.X*float64(w-1)), uintptr(m.Y*float64(h-1)))
		if x.Text == "right" {
			mouse(8, 0)
			mouse(16, 0)
		} else {
			mouse(2, 0)
			mouse(4, 0)
			if x.Text == "double" {
				mouse(2, 0)
				mouse(4, 0)
			}
		}
	case "scroll":
		v := 120
		if m.Value == "-1" {
			v = -120
		}
		mouse(0x800, uintptr(v))
	case "type":
		if len(m.Value) > 1200 {
			return fmt.Errorf("text length")
		}
		for _, u := range utf16.Encode([]rune(m.Value)) {
			if u < 32 {
				continue
			}
			for _, flag := range []uint32{4, 6} {
				var b [40]byte
				b[0] = 1
				binary.LittleEndian.PutUint16(b[10:], u)
				binary.LittleEndian.PutUint32(b[12:], flag)
				user.NewProc("SendInput").Call(1, uintptr(unsafe.Pointer(&b[0])), 40)
			}
		}
	default:
		if key := map[string]int{"enter": 13, "back": 8, "escape": 27, "tab": 9, "left": 37, "up": 38, "rightKey": 39, "down": 40}[x.Text]; key != 0 {
			return media(key)
		}
		return fmt.Errorf("unsupported input")
	}
	return nil
}

func chord(keys ...int) error {
	f := syscall.NewLazyDLL(filepath.Join(os.Getenv("SystemRoot"), "System32", "user32.dll")).NewProc("keybd_event")
	for _, k := range keys {
		f.Call(uintptr(k), 0, 0, 0)
	}
	for i := len(keys) - 1; i >= 0; i-- {
		f.Call(uintptr(keys[i]), 0, 2, 0)
	}
	return nil
}

func bootFailure(msg string) {
	text, _ := syscall.UTF16PtrFromString("Перемісти Jarvis.exe в папку з правом запису.\n" + msg)
	title, _ := syscall.UTF16PtrFromString("Джарвіс")
	syscall.NewLazyDLL(filepath.Join(os.Getenv("SystemRoot"), "System32", "user32.dll")).NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(text)), uintptr(unsafe.Pointer(title)), 16)
}

// Launch an allow-listed target synchronously through the desktop shell.
// The return code indicates acceptance, not when the app finishes loading.
func openTarget(target string) error {
	p, err := syscall.UTF16PtrFromString(target)
	if err != nil {
		return err
	}
	shell := syscall.NewLazyDLL(filepath.Join(os.Getenv("SystemRoot"), "System32", "shell32.dll"))
	result, _, _ := shell.NewProc("ShellExecuteW").Call(0, 0, uintptr(unsafe.Pointer(p)), 0, 0, 1)
	runtime.KeepAlive(p)
	if result <= 32 {
		return fmt.Errorf("Windows не відкрила програму (код %d)", result)
	}
	return nil
}
func openSpotify() error {
	if base := os.Getenv("APPDATA"); base != "" {
		exe := filepath.Join(base, "Spotify", "Spotify.exe")
		if info, e := os.Stat(exe); e == nil && info.Mode().IsRegular() && openTarget(exe) == nil {
			return nil
		}
	}
	if key, e := registry.OpenKey(registry.CLASSES_ROOT, "spotify", registry.QUERY_VALUE); e == nil {
		defer key.Close()
		if _, _, e = key.GetStringValue("URL Protocol"); e == nil && openTarget("spotify:") == nil {
			return nil
		}
	}
	if path := apps()["Spotify"]; path != "" && openTarget(path) == nil {
		return nil
	}
	return openTarget(destinations["spotify"])
}
