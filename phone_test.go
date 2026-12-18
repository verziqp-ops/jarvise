package main

import (
	"encoding/json"
	"net/http"
	"strings"
	"testing"
	"time"
)

func TestPair(t *testing.T) {
	old := privateIP
	privateIP = func() string { return "127.0.0.1" }
	defer func() { privateIP = old; phone("disconnect") }()
	link, e := phone("pair")
	if e != nil {
		t.Fatal(e)
	}
	var v map[string]string
	json.Unmarshal([]byte(link), &v)
	parts := strings.Split(v["link"], "/#")
	check := func(path, key string, want int) {
		req, _ := http.NewRequest("POST", parts[0]+path, nil)
		req.Header.Set("Origin", parts[0])
		req.Header.Set("X-Pair", key)
		res, e := http.DefaultClient.Do(req)
		if e != nil {
			t.Fatal(e)
		}
		defer res.Body.Close()
		if res.StatusCode != want {
			t.Fatal(path, res.StatusCode)
		}
	}
	check("/pair", "wrong", 403)
	check("/pair", parts[1], 200)
	time.Sleep(200 * time.Millisecond)
	check("/save", parts[1], 400)
}
