package main

import (
	"encoding/base64"
	"os"
	"testing"
)

func TestVoice(t *testing.T) {
	cwd, _ := os.Getwd()
	defer os.Chdir(cwd)
	os.Chdir(t.TempDir())
	x := Input{Op: "clip", Text: "Hello", Profile: 2, Media: base64.StdEncoding.EncodeToString([]byte("test audio content"))}
	if _, err := api(x); err != nil {
		t.Fatal(err)
	}
	x.Mode = "recordings"
	x.Op = "speech"
	x.Text = "hello"
	if out, e := api(x); e != nil || out != x.Media {
		t.Fatal(out, e)
	}
	x.Profile = 1
	if _, e := api(x); e == nil {
		t.Fatal("profile leakage")
	}
	x.Profile = 2
	x.Op = "removeClip"
	if _, e := api(x); e != nil {
		t.Fatal(e)
	}
	x.Op = "speech"
	if _, e := api(x); e == nil {
		t.Fatal("clip still exists")
	}
	x.Mode = "openai"
	if _, e := api(x); e == nil {
		t.Fatal("missing API key")
	}
}
func TestBoundaries(t *testing.T) {
	for _, x := range []Input{{Op: "run", Text: "cmd"}, {Op: "speech", Profile: -1, Text: "a"}, {Op: "chat", Mode: "cloud"}, {Op: "transcribe", Media: "bad"}, {Op: "save", Data: []byte("broken")}} {
		if _, e := api(x); e == nil {
			t.Fatal(x.Op)
		}
	}
}
func TestVersions(t *testing.T) {
	for _, tag := range []string{"v3.1.0", "v2.7.8", "v3.1.1/..", "4.0", "v3.1.2-beta"} {
		if newer(tag) {
			t.Fatal(tag)
		}
	}
	if !newer("v3.10.0") {
		t.Fatal("semver")
	}
}
