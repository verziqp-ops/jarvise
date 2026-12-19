package main

import (
	"context"
	"crypto/rand"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"time"
)

func builtin() (string, string, func(), error) {
	fail := func(msg string) (string, string, func(), error) { return "", "", nil, fmt.Errorf("%s", msg) }
	addr, e := net.Listen("tcp4", "127.0.0.1:0")
	if e != nil {
		return fail("Не вдалось виділити порт")
	}
	port := addr.Addr().(*net.TCPAddr).Port
	addr.Close()
	b := make([]byte, 32)
	if _, e = rand.Read(b); e != nil {
		return fail("Немає ключа сеансу")
	}
	key := fmt.Sprintf("%x", b)
	path, _ := filepath.Abs(resource("Models/llama/llama-server.exe"))
	model, _ := filepath.Abs(resource("Models/chat.gguf"))
	if _, e = os.Stat(model); e != nil {
		return fail("Не знайдено Models/chat.gguf. Перезапусти повну збірку Jarvis.exe")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 150*time.Second)
	cmd := exec.CommandContext(ctx, path, "--model", model, "--host", "127.0.0.1", "--port", fmt.Sprint(port), "--api-key", key, "--ctx-size", "4096", "--parallel", "1", "--threads", "4", "--no-webui", "--alias", "jarvis")
	cmd.Dir = filepath.Dir(path)
	silent(cmd)
	if cmd.Start() != nil {
		cancel()
		return fail("Не вдалося запустити llama-server")
	}
	done := make(chan struct{})
	go func() { cmd.Wait(); close(done) }()
	url := fmt.Sprintf("http://127.0.0.1:%d", port)
	client := http.Client{Timeout: time.Second}
	for i := 0; i < 120; i++ {
		select {
		case <-done:
			cancel()
			return fail("Локальний рушій закрився. Перевір сумісність процесора.")
		case <-time.After(250 * time.Millisecond):
		}
		if resp, e := client.Get(url + "/health"); e == nil {
			resp.Body.Close()
			if resp.StatusCode == 200 {
				return url + "/v1/chat/completions", key, cancel, nil
			}
		}
	}
	cancel()
	return fail("Модель не встигла завантажитися")
}
