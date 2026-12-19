package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/base64"
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"testing"
)

func TestOffline(t *testing.T) {
	root := t.TempDir()
	dir := filepath.Join(root, "bundle")
	exe := filepath.Join(root, "fake.exe")
	create := func(name string) (int64, string) {
		var b bytes.Buffer
		z := zip.NewWriter(&b)
		w, _ := z.Create(name)
		w.Write([]byte("ok"))
		z.Close()
		os.WriteFile(exe, append([]byte("MZ"), b.Bytes()...), 0600)
		return int64(b.Len()), fmt.Sprintf("%x", sha256.Sum256(b.Bytes()))
	}
	size, sum := create("Speech/test.bin")
	if unpack(exe, dir, size, "wrong") == nil {
		t.Fatal("unchecked bundle")
	}
	for i := 0; i < 3; i++ {
		if i == 2 {
			os.Remove(filepath.Join(dir, "Speech/test.bin"))
		}
		if e := unpack(exe, dir, size, sum); e != nil {
			t.Fatal(e)
		}
		if b, e := os.ReadFile(filepath.Join(dir, "Speech/test.bin")); e != nil || string(b) != "ok" {
			t.Fatal("extract")
		}
	}
	size, sum = create("../outside")
	if unpack(exe, dir, size, sum) == nil {
		t.Fatal("traversal")
	}
}
func TestPackedBinary(t *testing.T) {
	if os.Getenv("CHECK_PACK") == "" {
		t.Skip("optional payload check")
	}
	stat, e := os.Stat(filepath.Join(os.Getenv("CHECK_PACK"), "payload.zip"))
	if e != nil {
		t.Fatal(e)
	}
	f, e := os.Open(filepath.Join(os.Getenv("CHECK_PACK"), "payload.zip"))
	if e != nil {
		t.Fatal(e)
	}
	defer f.Close()
	hash := sha256.New()
	if _, e = io.Copy(hash, f); e != nil {
		t.Fatal(e)
	}
	dest := t.TempDir() + "/bundle"
	for i := 0; i < 2; i++ {
		if e = unpack(filepath.Join(os.Getenv("CHECK_PACK"), "Jarvis.exe"), dest, stat.Size(), fmt.Sprintf("%x", hash.Sum(nil))); e != nil {
			t.Fatal(e)
		}
	}
	for _, p := range []string{"Speech/whisper/whisper-cli.exe", "Speech/piper/piper.exe", "Models/llama/llama-server.exe", "Models/chat.gguf", "Speech/voice.onnx", "Speech/small.bin", "Speech/base.bin", "Voice/speaker.onnx", "Voice/ort.wasm.min.js", "Voice/ort-wasm-simd.wasm"} {
		if _, e := os.Stat(filepath.Join(dest, p)); e != nil {
			t.Error(e)
		}
	}
}

// Exercise the unpacked Windows CPU engines without a microphone or a cloud API.
func TestEngines(t *testing.T) {
	root := os.Getenv("JARVIS_TEST_RUNTIME")
	if root == "" {
		t.Skip("requires the Windows pack")
	}
	previous := assetRoot
	assetRoot = root
	defer func() { assetRoot = previous }()
	samples := []struct {
		lang, phrase string
		profile      int
	}{
		{"uk", "Джарвіс, відкрий калькулятор, будь ласка.", 0},
		{"uk", "Джарвіс, відкрий Spotify і потім відкрий Google.", 0},
		{"ru", "Поставь таймер на пять минут.", 1},
		{"ru", "Джарвис, открой блокнот.", 0},
		{"en", "Please open the calculator on my computer.", 2},
		{"en", "Open the calculator.", 0},
	}
	for _, s := range samples {
		raw, e := audio(Input{Op: "speech", Text: s.phrase, Language: s.lang, Profile: s.profile, Mode: "piper"})
		if e != nil {
			t.Fatal(s.lang, e)
		}
		wav, e := base64.StdEncoding.DecodeString(raw)
		if e != nil || len(wav) < 5000 || string(wav[:4]) != "RIFF" || string(wav[36:40]) != "data" {
			t.Fatal("Piper WAV", s.lang)
		}
		// Piper PCM is mono, 16-bit. Supply the same 16 kHz format as the microphone.
		u := binary.LittleEndian
		hz := int(u.Uint32(wav[24:]))
		if hz < 8000 || hz > 48000 || u.Uint16(wav[22:]) != 1 || u.Uint16(wav[34:]) != 16 {
			t.Fatal("PCM format")
		}
		dst := append([]byte{}, wav[:44]...)
		for n := 0; ; n++ {
			pos := 44 + 2*(n*hz/16000)
			if pos+2 > len(wav) {
				break
			}
			dst = append(dst, wav[pos:pos+2]...)
		}
		u.PutUint32(dst[4:], uint32(len(dst)-8))
		u.PutUint32(dst[24:], 16000)
		u.PutUint32(dst[28:], 32000)
		u.PutUint32(dst[40:], uint32(len(dst)-44))
		text, e := transcribe(Input{Quality: "small", Mode: "auto", Text: "Джарвіс, відкрий. Джарвис, открой. Jarvis, open. Spotify, Google. Джарвис, Jarvis, Discord, YouTube, Windows", Media: base64.StdEncoding.EncodeToString(dst)})
		if e != nil || text == "" {
			t.Fatal(s.lang, e, "empty transcript")
		}
		t.Logf("%s: %s -> %s", s.lang, s.phrase, text)
	}
	reply, e := chat(Input{Mode: "builtin", Text: "Answer with one word. What color is snow?"})
	if e != nil || reply == "" {
		t.Fatal("Qwen", e)
	}
	t.Log("Qwen:", reply)
}

func TestPiperConfig(t *testing.T) {
	dir := t.TempDir()
	model := filepath.Join(dir, "model.onnx")
	original := []byte(`{"num_speakers":1,"phoneme_id_map":{"a":[14],"ɪ":[74],"aɪ":[99]}}`)
	if e := os.WriteFile(model+".json", original, 0600); e != nil {
		t.Fatal(e)
	}
	path, e := piperConfig(model, dir)
	if e != nil {
		t.Fatal(e)
	}
	fixed, e := os.ReadFile(path)
	if e != nil || !bytes.Contains(fixed, []byte(`"ɪ":[74]`)) || bytes.Contains(fixed, []byte("aɪ")) {
		t.Fatal("incompatible map")
	}
	src, _ := os.ReadFile(model + ".json")
	if !bytes.Equal(src, original) {
		t.Fatal("model was changed")
	}
}
