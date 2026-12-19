package main

import (
	"encoding/json"
	"fmt"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

func apps() map[string]string {
	list := map[string]string{}
	for _, base := range []string{os.Getenv("APPDATA"), os.Getenv("ProgramData")} {
		if base == "" {
			continue
		}
		root := filepath.Join(base, "Microsoft", "Windows", "Start Menu", "Programs")
		filepath.Walk(root, func(path string, info os.FileInfo, e error) error {
			if e != nil || info.IsDir() || !strings.EqualFold(filepath.Ext(path), ".lnk") {
				return nil
			}
			n := strings.TrimSuffix(info.Name(), filepath.Ext(info.Name()))
			if !strings.Contains(strings.ToLower(n), "uninstall") && len(n) < 100 {
				list[n] = path
			}
			return nil
		})
	}
	return list
}
func utility(x Input) (string, error) {
	var target string
	switch x.Op {
	case "apps":
		names := []string{}
		for n := range apps() {
			names = append(names, n)
		}
		out, _ := json.Marshal(names)
		return string(out), nil
	case "launch":
		target = apps()[x.Text]
		if target == "" {
			return "", fmt.Errorf("Застосунок не знайдено")
		}
	case "search":
		base := "https://www.google.com/search?q="
		if x.Mode == "video" {
			base = "https://www.youtube.com/results?search_query="
		}
		target = base + url.QueryEscape(x.Text)
	case "findFile":
		q := strings.ToLower(strings.TrimSpace(x.Text))
		if q == "" || len(q) > 160 {
			return "", fmt.Errorf("Вкажи назву файлу")
		}
		roots := []string{}
		for _, k := range []string{"USERPROFILE", "HOME"} {
			if v := os.Getenv(k); v != "" {
				roots = append(roots, v)
			}
		}
		seen := map[string]bool{}
		results := []string{}
		for _, root := range roots {
			filepath.WalkDir(root, func(path string, d os.DirEntry, e error) error {
				if e != nil || len(results) >= 20 {
					return filepath.SkipDir
				}
				if d.IsDir() {
					n := strings.ToLower(d.Name())
					if n == "appdata" || n == "node_modules" || n == ".git" {
						return filepath.SkipDir
					}
					return nil
				}
				if strings.Contains(strings.ToLower(d.Name()), q) && !seen[path] {
					seen[path] = true
					results = append(results, path)
				}
				return nil
			})
			if len(results) >= 20 {
				break
			}
		}
		out, _ := json.Marshal(results)
		return string(out), nil
	case "noteFile":
		if len(x.Text) > 50000 {
			return "", fmt.Errorf("Завеликий документ")
		}
		if e := os.MkdirAll("Documents", 0700); e != nil {
			return "", e
		}
		path := filepath.Join("Documents", time.Now().Format("20060102-150405.000")+".txt")
		return path, os.WriteFile(path, []byte(x.Text), 0600)
	}
	if target == "" {
		return "", fmt.Errorf("Порожній запит")
	}
	c := exec.Command(filepath.Join(os.Getenv("SystemRoot"), "System32", "rundll32.exe"), "url.dll,FileProtocolHandler", target)
	if e := c.Start(); e != nil {
		return "", e
	}
	go c.Wait()
	return "", nil
}

var shortcuts = map[string][]int{
	"desktop": {91, 68}, "minimize": {91, 40}, "maximize": {91, 38}, "snapLeft": {91, 37}, "snapRight": {91, 39}, "switch": {18, 9}, "tasks": {91, 9}, "emoji": {91, 190}, "access": {91, 85}, "keyboard": {91, 17, 79}, "project": {91, 80}, "zoomIn": {91, 187}, "zoomOut": {91, 189}, "zoomOff": {91, 27}, "actionCenter": {91, 65}, "notifications": {91, 78}, "voiceType": {91, 72}, "clipboard": {91, 86}, "color": {91, 17, 67}, "gameBar": {91, 71}, "searchPC": {91, 83},
}
var destinations = map[string]string{
	"network": "ms-settings:network", "wifi": "ms-settings:network-wifi", "bt": "ms-settings:bluetooth", "volume": "ms-settings:apps-volume", "audio": "ms-settings:sound", "display": "ms-settings:display", "wall": "ms-settings:personalization-background", "theme": "ms-settings:themes", "power": "ms-settings:powersleep", "devices": "ms-settings:connecteddevices", "storage": "ms-settings:storagesense", "screenTime": "ms-settings:display-advanced", "watch": "ms-clock:", "camera": "microsoft.windows.camera:", "calendar": "https://calendar.google.com", "mail": "https://mail.google.com", "translator": "https://translate.google.com", "github": "https://github.com", "maps": "https://maps.google.com", "spotify": "https://open.spotify.com", "weather": "https://www.meteoblue.com", "chatgpt": "https://chatgpt.com", "tele": "https://web.telegram.org", "docs": "https://docs.google.com", "ytmusic": "https://music.youtube.com", "drive": "https://drive.google.com",
}
