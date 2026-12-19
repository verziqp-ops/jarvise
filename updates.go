package main

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"
)

const version = "3.2.0"
const repoName = "verziqp-ops/jarvise"

type release struct {
	Tag    string `json:"tag_name"`
	Assets []struct {
		Name, Digest string
		Size         int64
		URL          string `json:"browser_download_url"`
	}
}

func newer(s string) bool {
	if !regexp.MustCompile(`^v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$`).MatchString(s) {
		return false
	}
	curr := strings.Split(version, ".")
	for i, p := range strings.Split(s[1:], ".") {
		a, _ := strconv.Atoi(p)
		b, _ := strconv.Atoi(curr[i])
		if a != b {
			return a > b
		}
	}
	return false
}

var updateLock sync.Mutex

func update(x Input) (string, error) {
	updateLock.Lock()
	defer updateLock.Unlock()
	client := http.Client{Timeout: 45 * time.Minute, CheckRedirect: func(req *http.Request, via []*http.Request) error {
		if len(via) > 5 || req.URL.Scheme != "https" || !(req.URL.Hostname() == "github.com" || strings.HasSuffix(req.URL.Hostname(), ".githubusercontent.com")) {
			return fmt.Errorf("Неперевірене джерело")
		}
		return nil
	}}
	r, e := client.Get("https://api.github.com/repos/" + repoName + "/releases/latest")
	if e != nil {
		return "", e
	}
	defer r.Body.Close()
	if r.StatusCode == 404 {
		return "", nil
	}
	if r.StatusCode != 200 {
		return "", fmt.Errorf("GitHub · %d", r.StatusCode)
	}
	var v release
	if e = json.NewDecoder(io.LimitReader(r.Body, 1<<20)).Decode(&v); e != nil {
		return "", e
	}
	if !newer(v.Tag) {
		return "", nil
	}
	for _, a := range v.Assets {
		if a.Name != "Jarvis.exe" || a.URL != "https://github.com/"+repoName+"/releases/download/"+v.Tag+"/Jarvis.exe" || !strings.HasPrefix(a.Digest, "sha256:") || a.Size < 1000000 || a.Size > 1800<<20 || (payloadSize != "" && a.Size < 500<<20) {
			continue
		}
		if x.Text == "" {
			return v.Tag, nil
		}
		if x.Text != v.Tag {
			return "", fmt.Errorf("Версія змінилась. Перевір знову")
		}
		exe, e := os.Executable()
		if e != nil || !strings.EqualFold(filepath.Base(exe), "Jarvis.exe") {
			return "", fmt.Errorf("Файл має називатися Jarvis.exe")
		}
		resp, e := client.Get(a.URL)
		if e != nil {
			return "", e
		}
		defer resp.Body.Close()
		if resp.StatusCode != 200 {
			return "", fmt.Errorf("Помилка завантаження")
		}
		f, e := os.CreateTemp(filepath.Dir(exe), "jarvis-*.tmp")
		if e != nil {
			return "", e
		}
		defer os.Remove(f.Name())
		h := sha256.New()
		n, e := io.Copy(io.MultiWriter(f, h), io.LimitReader(resp.Body, a.Size+1))
		closeErr := f.Close()
		if e != nil || closeErr != nil || n != a.Size || fmt.Sprintf("sha256:%x", h.Sum(nil)) != a.Digest {
			return "", fmt.Errorf("Пошкоджено файл або SHA256")
		}
		backup := exe + "." + version + ".bak"
		if _, e := os.Stat(backup); e == nil {
			return "", fmt.Errorf("Вже є резервна копія цієї версії")
		}
		if e = os.Rename(exe, backup); e != nil {
			return "", e
		}
		if e = os.Rename(f.Name(), exe); e != nil {
			if restore := os.Rename(backup, exe); restore != nil {
				return "", fmt.Errorf("Віднови файл %s", backup)
			}
			return "", e
		}
		return v.Tag, nil
	}
	return "", fmt.Errorf("Немає сумісного пакета з SHA256")
}
