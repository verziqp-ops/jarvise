package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

var cast = [][3]string{
	{"cedar", "Precise, calm male technical aide. Short measured phrases, subtle dry humour. Natural Ukrainian.", "1"},
	{"coral", "Warm playful mystery, a small pause then a sudden change to a quiet serious delivery. Natural Ukrainian.", "0"},
	{"shimmer", "Cheerful and bright anime comedy, smiling inflection, act out written meows and giggles. Natural Ukrainian.", "2"},
	{"sage", "Mature and assured female coach. Low register, firm but kind directions with deliberate pacing. Natural Ukrainian.", "0"}}

func audio(x Input) (string, error) {
	if x.Profile < 0 || x.Profile >= len(cast) || strings.TrimSpace(x.Text) == "" || len(x.Text) > 8000 {
		return "", fmt.Errorf("Перевір профіль і довжину фрази")
	}
	id := fmt.Sprintf("%x", sha256.Sum256([]byte(fmt.Sprint(x.Profile, "|", strings.TrimSpace(strings.ToLower(x.Text))))))
	path := filepath.Join("Clips", id+".audio")
	if x.Op == "removeClip" {
		return "", os.Remove(path)
	}
	if x.Op == "clip" {
		data, e := base64.StdEncoding.DecodeString(x.Media)
		if e != nil || len(data) < 12 || len(data) > 6<<20 {
			return "", fmt.Errorf("Запис до 6 МБ")
		}
		if e = os.MkdirAll("Clips", 0700); e != nil {
			return "", e
		}
		return "", os.WriteFile(path, data, 0600)
	}
	if data, e := os.ReadFile(path); e == nil {
		return base64.StdEncoding.EncodeToString(data), nil
	}
	if x.Mode == "recordings" {
		return "", fmt.Errorf("Для цієї фрази ще немає запису")
	}
	if x.Mode == "system" {
		return "", nil
	}
	v := cast[x.Profile]
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	defer cancel()
	var data []byte
	if x.Mode == "piper" {
		exe, _ := filepath.Abs("Speech/piper/piper.exe")
		model, _ := filepath.Abs("Speech/voice.onnx")
		dir, e := os.MkdirTemp(".", "speech-")
		if e != nil {
			return "", e
		}
		defer os.RemoveAll(dir)
		wav, _ := filepath.Abs(filepath.Join(dir, "out.wav"))
		cmd := exec.CommandContext(ctx, exe, "--model", model, "--speaker", v[2], "--length_scale", []string{"1.03", "0.96", "0.88", "1.13"}[x.Profile], "--output_file", wav)
		cmd.Dir = filepath.Dir(exe)
		cmd.Stdin = strings.NewReader(strings.Join(strings.Fields(x.Text), " ") + "\n")
		if cmd.Run() != nil {
			return "", fmt.Errorf("Piper недоступний. Встанови локальний пакет у Speech")
		}
		data, e = os.ReadFile(wav)
		if e != nil {
			return "", e
		}
	} else if x.Mode == "openai" {
		if x.Key == "" {
			return "", fmt.Errorf("Введи ключ OpenAI у налаштуваннях")
		}
		body, _ := json.Marshal(map[string]string{"model": "gpt-4o-mini-tts", "input": x.Text, "voice": v[0], "instructions": v[1], "response_format": "mp3"})
		req, _ := http.NewRequestWithContext(ctx, "POST", "https://api.openai.com/v1/audio/speech", bytes.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer "+x.Key)
		res, e := (&http.Client{CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}).Do(req)
		if e != nil {
			return "", fmt.Errorf("Синтез недоступний")
		}
		defer res.Body.Close()
		if res.StatusCode != 200 {
			return "", fmt.Errorf("OpenAI Speech · %d. Перевір ключ і баланс", res.StatusCode)
		}
		data, e = io.ReadAll(io.LimitReader(res.Body, 12<<20))
		if e != nil {
			return "", e
		}
	} else {
		return "", fmt.Errorf("Обери рушій голосу")
	}
	return base64.StdEncoding.EncodeToString(data), nil
}
func transcribe(x Input) (string, error) {
	b, e := base64.StdEncoding.DecodeString(x.Media)
	if e != nil || len(b) < 44 || string(b[:4]) != "RIFF" || len(b) > 2000000 {
		return "", fmt.Errorf("Помилка запису")
	}
	dir, e := os.MkdirTemp(".", "listen-")
	if e != nil {
		return "", e
	}
	defer os.RemoveAll(dir)
	file := filepath.Join(dir, "input.wav")
	if e = os.WriteFile(file, b, 0600); e != nil {
		return "", e
	}
	ctx, cancel := context.WithTimeout(context.Background(), 35*time.Second)
	defer cancel()
	lang := map[string]string{"uk-UA": "uk", "ru-RU": "ru", "en-US": "en"}[x.Mode]
	if lang == "" {
		lang = "uk"
	}
	cmd := exec.CommandContext(ctx, "Speech/whisper/whisper-cli.exe", "-m", "Speech/tiny.bin", "-l", lang, "-f", file, "-otxt", "-nt", "-np")
	if cmd.Run() != nil {
		return "", fmt.Errorf("Перевір локальний пакет Whisper у Speech")
	}
	t, e := os.ReadFile(file + ".txt")
	return strings.TrimSpace(string(t)), e
}
