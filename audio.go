package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"mime/multipart"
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
	if x.Op == "reference" {
		b, e := base64.StdEncoding.DecodeString(x.Media)
		if e != nil || len(b) < 44 || len(b) > 6<<20 || string(b[:4]) != "RIFF" || string(b[8:12]) != "WAVE" {
			return "", fmt.Errorf("Обери WAV до 6 МБ")
		}
		if e = os.MkdirAll("Clips", 0700); e != nil {
			return "", e
		}
		return "", os.WriteFile(fmt.Sprintf("Clips/ref-%d.wav", x.Profile), b, 0600)
	}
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
	if x.Language == "ru" || x.Language == "en" {
		v[1] = strings.ReplaceAll(v[1], "Ukrainian", map[string]string{"ru": "Russian", "en": "English"}[x.Language])
	}
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	defer cancel()
	var data []byte
	if x.Mode == "piper" || x.Mode == "reference" {
		exe, _ := filepath.Abs(resource("Speech/piper/piper.exe"))
		name := "voice"
		if x.Language == "ru" {
			name = "ru_RU-natasha-medium"
			if x.Profile == 0 {
				name = "ru_RU-dmitri-medium"
			}
		} else if x.Language == "en" {
			name = "en_US-kathleen-low"
			if x.Profile == 0 {
				name = "en_US-ryan-low"
			}
		}
		if name != "voice" {
			v[2] = "0"
		}
		model, _ := filepath.Abs(resource("Speech/" + name + ".onnx"))
		if _, e := os.Stat(model); e != nil {
			return "", fmt.Errorf("Немає голосу %s у Speech. Додай пакет або обери голос браузера", name)
		}
		dir, e := os.MkdirTemp(".", "speech-")
		if e != nil {
			return "", e
		}
		defer os.RemoveAll(dir)
		wav, _ := filepath.Abs(filepath.Join(dir, "out.wav"))
		config, e := piperConfig(model, dir)
		if e != nil {
			return "", fmt.Errorf("Piper config: %w", e)
		}
		args := []string{"--model", model, "--config", config, "--length_scale", []string{"1.03", "0.96", "0.88", "1.13"}[x.Profile], "--output_file", wav}
		if name == "voice" {
			args = append(args, "--speaker", v[2])
		}
		cmd := exec.CommandContext(ctx, exe, args...)
		silent(cmd)
		cmd.Dir = filepath.Dir(exe)
		line := x.Text
		if name == "voice" {
			line = strings.NewReplacer("YouTube", "ютуб", "Discord", "діскорд", "Google", "гугл", "Spotify", "спотіфай", "Windows", "віндовс", "OpenAI", "оупен ей ай", "AI", "ей ай", "Jarvis", "джарвіс", "Paint", "пейнт", "Steam", "стім", "Chrome", "хром").Replace(line)
			line = strings.ToLower(line)
		}
		cmd.Stdin = strings.NewReader(strings.Join(strings.Fields(line), " ") + "\n")
		if output, err := cmd.CombinedOutput(); err != nil {
			if os.Getenv("JARVIS_TEST_RUNTIME") != "" {
				return "", fmt.Errorf("Piper: %w %s", err, output)
			}
			return "", fmt.Errorf("Piper · %s · %w", name, err)
		}
		if x.Mode == "reference" {
			ref := fmt.Sprintf("Clips/ref-%d.wav", x.Profile)
			if _, e := os.Stat(ref); e != nil {
				return "", fmt.Errorf("Додай WAV цього профілю")
			}
			result := filepath.Join(dir, "converted.wav")
			cctx, stop := context.WithTimeout(context.Background(), 5*time.Minute)
			defer stop()
			convert := exec.CommandContext(cctx, resource("VoiceLab/Scripts/python.exe"), resource("voices.py"), wav, ref, result)
			silent(convert)
			if e = convert.Run(); e != nil {
				return "", fmt.Errorf("Перевір встановлення VoiceLab, наявність моделей і якість WAV")
			}
			wav = result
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
	ctx, cancel := context.WithTimeout(context.Background(), 85*time.Second)
	defer cancel()
	lang := map[string]string{"uk-UA": "uk", "ru-RU": "ru", "en-US": "en"}[x.Mode]
	if lang == "" {
		lang = "auto"
	}
	model := "Speech/base.bin"
	if x.Quality == "small" {
		model = "Speech/small.bin"
	}
	model = resource(model)
	if _, e := os.Stat(model); e != nil {
		if x.Quality == "small" {
			return "", fmt.Errorf("Додай Speech/small.bin для точного режиму")
		}
		model = resource("Speech/tiny.bin")
	}
	args := []string{"-m", model, "-l", lang, "-f", file, "-otxt", "-nt", "-np", "-bs", "1", "-bo", "1", "-nf", "-t", "4"}
	if x.Text != "" && len(x.Text) < 600 {
		args = append(args, "--prompt", x.Text)
	}
	cmd := exec.CommandContext(ctx, resource("Speech/whisper/whisper-cli.exe"), args...)
	silent(cmd)
	if cmd.Run() != nil {
		return "", fmt.Errorf("Перевір локальний пакет Whisper у Speech")
	}
	t, e := os.ReadFile(file + ".txt")
	return strings.TrimSpace(string(t)), e
}

func cloudTranscript(x Input) (string, error) {
	if x.Key == "" {
		return "", fmt.Errorf("Потрібен ключ API OpenAI у налаштуваннях")
	}
	b, e := base64.StdEncoding.DecodeString(x.Media)
	if e != nil || len(b) < 44 || len(b) > 2000000 || string(b[:4]) != "RIFF" {
		return "", fmt.Errorf("Некоректний WAV")
	}
	var buf bytes.Buffer
	form := multipart.NewWriter(&buf)
	part, e := form.CreateFormFile("file", "command.wav")
	if e != nil {
		return "", e
	}
	part.Write(b)
	form.WriteField("model", "gpt-transcribe")
	for _, code := range []string{"uk", "ru", "en"} {
		form.WriteField("languages[]", code)
	}
	for _, term := range strings.Split("Jarvis,Джарвіс,Джарвис,YouTube,Discord,"+x.Text, ",") {
		if t := strings.TrimSpace(term); t != "" && !strings.ContainsAny(t, "<>\r\n") {
			form.WriteField("keywords[]", t)
		}
	}
	form.Close()
	req, _ := http.NewRequest("POST", "https://api.openai.com/v1/audio/transcriptions", &buf)
	req.Header.Set("Authorization", "Bearer "+x.Key)
	req.Header.Set("Content-Type", form.FormDataContentType())
	res, e := (&http.Client{Timeout: 45 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}).Do(req)
	if e != nil {
		return "", e
	}
	defer res.Body.Close()
	var v struct{ Text string }
	if res.StatusCode != 200 || json.NewDecoder(io.LimitReader(res.Body, 65536)).Decode(&v) != nil || v.Text == "" {
		return "", fmt.Errorf("OpenAI Speech · %d. Перевір доступ до gpt-transcribe", res.StatusCode)
	}
	return v.Text, nil
}

// The native Piper reader only accepts one Unicode code point per entry.
// Preserve each individual sound and remove unsupported compound keys in a
// per-request copy. The downloaded model and its settings stay untouched.
func piperConfig(model, dir string) (string, error) {
	src := model + ".json"
	b, e := os.ReadFile(src)
	if e != nil {
		return "", e
	}
	var cfg map[string]json.RawMessage
	if e = json.Unmarshal(b, &cfg); e != nil {
		return "", e
	}
	var ids map[string][]int
	if e = json.Unmarshal(cfg["phoneme_id_map"], &ids); e != nil {
		return "", e
	}
	changed := false
	for key := range ids {
		if len([]rune(key)) == 1 {
			continue
		}
		for _, r := range key {
			if len(ids[string(r)]) == 0 {
				return "", fmt.Errorf("Missing phoneme %q", r)
			}
		}
		delete(ids, key)
		changed = true
	}
	if !changed {
		return src, nil
	}
	cfg["phoneme_id_map"], e = json.Marshal(ids)
	if e != nil {
		return "", e
	}
	b, e = json.Marshal(cfg)
	if e != nil {
		return "", e
	}
	target, e := filepath.Abs(filepath.Join(dir, "voice.json"))
	if e != nil {
		return "", e
	}
	return target, os.WriteFile(target, b, 0600)
}
