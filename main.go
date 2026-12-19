package main

import (
	"bytes"
	"crypto/rand"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"sync/atomic"
	"time"
)

//go:embed qr.js
var qr string

//go:embed studio.js
var studio string

//go:embed speaker.js
var speakerJS string

//go:embed listen.js
var listenJS string

//go:embed desk.js
var desk string

//go:embed desk.css
var style string

//go:embed index.html
var html string
var mu sync.Mutex
var state = "settings.json"

type Msg struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}
type Input struct {
	Language, Quality          string
	Profile                    int
	Media                      string
	Op, Text, Mode, Model, Key string
	History                    []Msg
	Data                       json.RawMessage
}

func chat(x Input) (string, error) {
	url := "http://127.0.0.1:11434/v1/chat/completions"
	if x.Mode == "cloud" {
		url = "https://api.openai.com/v1/chat/completions"
		if x.Key == "" {
			return "", fmt.Errorf("Введи API-ключ у налаштуваннях")
		}
	} else if x.Mode == "builtin" {
		if x.Media != "" {
			return "", fmt.Errorf("Для знімка обери модель із зором")
		}
		local, key, stop, e := builtin()
		if e != nil {
			return "", e
		}
		defer stop()
		url = local
		x.Key = key
		x.Model = "jarvis"
	} else if x.Mode != "local" {
		return "", fmt.Errorf("Обери режим ШІ")
	}
	var messages interface{} = append(x.History, Msg{"user", x.Text})
	if x.Media != "" {
		var mix []interface{}
		for _, m := range x.History {
			mix = append(mix, m)
		}
		messages = append(mix, map[string]interface{}{"role": "user", "content": []interface{}{map[string]string{"type": "text", "text": x.Text}, map[string]interface{}{"type": "image_url", "image_url": map[string]string{"url": "data:image/jpeg;base64," + x.Media}}}})
	}
	body, _ := json.Marshal(map[string]interface{}{"model": x.Model, "messages": messages, "stream": false})
	req, _ := http.NewRequest("POST", url, bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	if x.Mode == "cloud" || x.Mode == "builtin" {
		req.Header.Set("Authorization", "Bearer "+x.Key)
	}
	res, e := (&http.Client{Timeout: 90 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}).Do(req)
	if e != nil {
		return "", fmt.Errorf("Немає з’єднання з моделлю. Перевір сервер або мережу.")
	}
	defer res.Body.Close()
	var v struct{ Choices []struct{ Message Msg } }
	if res.StatusCode != 200 || json.NewDecoder(io.LimitReader(res.Body, 2<<20)).Decode(&v) != nil || len(v.Choices) == 0 {
		return "", fmt.Errorf("Помилка ШІ %d. Перевір назву моделі, ключ і доступ.", res.StatusCode)
	}
	return v.Choices[0].Message.Content, nil
}
func action(s string) error {
	root := filepath.Join(os.Getenv("SystemRoot"), "System32")
	var c *exec.Cmd
	if keys, ok := shortcuts[s]; ok {
		return chord(keys...)
	}
	if s == "spotify" {
		return openSpotify()
	}
	if dest, ok := destinations[s]; ok {
		return openTarget(dest)
	}
	switch s {
	case "wait1", "wait3", "wait5":
		time.Sleep(time.Duration(s[4]-'0') * time.Second)
		return nil
	case "calc", "notepad", "taskmgr", "mspaint":
		c = exec.Command(filepath.Join(root, s+".exe"))
	case "files":
		c = exec.Command(filepath.Join(os.Getenv("SystemRoot"), "explorer.exe"))
	case "youtube", "google", "discord", "settings", "shot":
		u := map[string]string{"youtube": "https://youtube.com", "google": "https://google.com", "discord": "https://discord.com/app", "settings": "ms-settings:", "shot": "ms-screenclip:"}[s]
		return openTarget(u)
	case "up", "down", "mute", "play", "next", "prev":
		k := map[string]int{"up": 175, "down": 174, "mute": 173, "play": 179, "next": 176, "prev": 177}[s]
		return media(k)
	default:
		return fmt.Errorf("Невідома дія")
	}
	if c.Start() != nil {
		return fmt.Errorf("Не вдалося запустити %s", s)
	}
	go c.Wait()
	return nil
}
func api(x Input) (string, error) {
	switch x.Op {
	case "apps", "search", "launch", "findFile", "noteFile":
		return utility(x)
	case "installed":
		exists := func(path string) bool { _, e := os.Stat(resource(path)); return e == nil }
		b, _ := json.Marshal(map[string]bool{"chat": exists("Models/chat.gguf") && exists("Models/llama/llama-server.exe"), "small": exists("Speech/small.bin")})
		return string(b), nil
	case "update":
		return update(x)
	case "input":
		return "", input(x)
	case "exchange":
		remote.Lock()
		defer remote.Unlock()
		return exchange(x.Text, false)
	case "pair", "disconnect":
		return phone(x.Op)
	case "load":
		mu.Lock()
		defer mu.Unlock()
		b, e := os.ReadFile(state)
		if os.IsNotExist(e) {
			return "{}", nil
		}
		return string(b), e
	case "save":
		mu.Lock()
		defer mu.Unlock()
		if !json.Valid(x.Data) {
			return "", fmt.Errorf("Невірні дані")
		}
		if e := os.WriteFile(state+".tmp", x.Data, 0600); e != nil {
			return "", e
		}
		return "", os.Rename(state+".tmp", state)
	case "reference", "clip", "speech", "removeClip":
		return audio(x)
	case "retryTranscript":
		return cloudTranscript(x)
	case "transcribe":
		return transcribe(x)
	case "chat":
		return chat(x)
	case "run":
		return "", action(x.Text)
	case "exit":
		time.AfterFunc(time.Second, func() { os.Exit(0) })
		return "", nil
	}
	return "", fmt.Errorf("Невідома операція")
}
func main() {
	p, _ := os.Executable()
	if e := setupRoot(p); e != nil {
		bootFailure(e.Error())
		return
	}
	if len(os.Args) == 2 && os.Args[1] == "--verify-pack" {
		prepare(p)
		if bootError != "" {
			fmt.Fprintln(os.Stderr, bootError)
			os.Exit(1)
		}
		return
	}
	go prepare(p)
	ln, e := net.Listen("tcp4", "127.0.0.1:0")
	if e != nil {
		panic(e)
	}
	b := make([]byte, 32)
	if _, e = rand.Read(b); e != nil {
		panic(e)
	}
	host := ln.Addr().String()
	url := "http://" + host
	token := fmt.Sprintf("%x", b)
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("Referrer-Policy", "no-referrer")
		if r.Host != host {
			http.Error(w, "host", 403)
			return
		}
		if r.URL.Path == "/nacl.js" {
			w.Header().Set("Content-Type", "text/javascript")
			io.WriteString(w, naclJS)
			return
		}
		if r.URL.Path == "/link.js" {
			w.Header().Set("Content-Type", "text/javascript")
			io.WriteString(w, linkJS)
			return
		}
		switch r.URL.Path {
		case "/Voice/ort.wasm.min.js", "/Voice/ort-wasm-simd.wasm", "/Voice/speaker.onnx":
			<-booted
			if bootError != "" {
				http.Error(w, bootError, 500)
				return
			}
			http.ServeFile(w, r, resource(r.URL.Path[1:]))
			return
		case "/speaker.js", "/listen.js":
			w.Header().Set("Content-Type", "text/javascript")
			if r.URL.Path == "/speaker.js" {
				io.WriteString(w, speakerJS)
			} else {
				io.WriteString(w, listenJS)
			}
			return
		}
		if r.URL.Path == "/desk.js" {
			w.Header().Set("Content-Type", "text/javascript")
			io.WriteString(w, desk)
			return
		}
		if r.URL.Path == "/desk.css" {
			w.Header().Set("Content-Type", "text/css")
			io.WriteString(w, style)
			return
		}
		if r.URL.Path == "/studio.js" {
			w.Header().Set("Content-Type", "text/javascript")
			io.WriteString(w, studio)
			return
		}
		if r.URL.Path == "/qr.js" {
			w.Header().Set("Content-Type", "text/javascript")
			io.WriteString(w, qr)
			return
		}
		if r.URL.Path == "/" && r.Method == "GET" {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			io.WriteString(w, html)
			return
		}
		if r.Method != "POST" || r.Header.Get("Origin") != url || r.Header.Get("X-Session") != token {
			http.Error(w, "denied", 403)
			return
		}
		var x Input
		if json.NewDecoder(http.MaxBytesReader(w, r.Body, 12<<20)).Decode(&x) != nil {
			http.Error(w, "input", 400)
			return
		}
		if x.Op == "boot" {
			select {
			case <-booted:
				if bootError != "" {
					http.Error(w, bootError, 500)
					return
				}
				fmt.Fprint(w, 100)
			default:
				fmt.Fprint(w, atomic.LoadInt32(&progress))
			}
			return
		}
		<-booted
		if bootError != "" {
			http.Error(w, bootError, 500)
			return
		}
		s, e := api(x)
		if e != nil {
			http.Error(w, e.Error(), 400)
			return
		}
		io.WriteString(w, s)
	})
	link := url + "/#" + token
	fmt.Println(link)
	go http.Serve(ln, nil)
	launch(link)
}
