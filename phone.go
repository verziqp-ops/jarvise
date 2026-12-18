package main

import (
	"crypto/rand"
	"crypto/subtle"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"sync"
	"time"
)

//go:embed phone.html
var remoteUI string
var remote struct {
	sync.Mutex
	s       *http.Server
	until   time.Time
	session string
	paired  bool
}

var privateIP = func() string {
	aa, _ := net.InterfaceAddrs()
	for _, a := range aa {
		ip, _, _ := net.ParseCIDR(a.String())
		if ip.To4() != nil && ip.IsPrivate() {
			return ip.String()
		}
	}
	return ""
}

func phone(op string) (string, error) {
	remote.Lock()
	defer remote.Unlock()
	if remote.s != nil {
		remote.s.Close()
		remote.s = nil
	}
	remote.paired = false
	if op == "disconnect" {
		return "", nil
	}
	ip := privateIP()
	if ip == "" {
		return "", fmt.Errorf("Потрібна локальна мережа IPv4")
	}
	ln, e := net.Listen("tcp4", ip+":0")
	if e != nil {
		return "", e
	}
	code := make([]byte, 32)
	if _, e = rand.Read(code); e != nil {
		ln.Close()
		return "", e
	}
	secret := fmt.Sprintf("%x", code)
	host := ln.Addr().String()
	url := "http://" + host
	remote.until = time.Now().Add(2 * time.Minute)
	remote.session = ""
	s := &http.Server{ReadTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, MaxHeaderBytes: 4096}
	remote.s = s
	last := time.Time{}
	s.Handler = http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("Referrer-Policy", "no-referrer")
		if r.Host != host {
			http.Error(w, "host", 403)
			return
		}
		if r.Method == "GET" && r.URL.Path == "/" {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			io.WriteString(w, remoteUI)
			return
		}
		remote.Lock()
		defer remote.Unlock()
		if remote.s != s || time.Now().After(remote.until) || r.Method != "POST" || r.Header.Get("Origin") != url || subtle.ConstantTimeCompare([]byte(r.Header.Get("X-Pair")), []byte(secret)) != 1 {
			http.Error(w, "expired", 403)
			return
		}
		if time.Since(last) < 180*time.Millisecond {
			http.Error(w, "slow", 429)
			return
		}
		last = time.Now()
		if !remote.paired {
			remote.paired = true
			remote.until = time.Now().Add(30 * time.Minute)
		}
		switch r.URL.Path {
		case "/pair":
		case "/up", "/down", "/play", "/prev", "/next", "/mute":
			if action(r.URL.Path[1:]) != nil {
				http.Error(w, "audio", 500)
				return
			}
		default:
			http.Error(w, "action", 400)
			return
		}
		io.WriteString(w, "ok")
	})
	go s.Serve(ln)
	time.AfterFunc(2*time.Minute, func() {
		remote.Lock()
		defer remote.Unlock()
		if remote.s == s && !remote.paired {
			s.Close()
			remote.s = nil
		}
	})
	time.AfterFunc(32*time.Minute, func() {
		remote.Lock()
		defer remote.Unlock()
		if remote.s == s {
			s.Close()
			remote.s = nil
		}
	})
	out, _ := json.Marshal(map[string]string{"link": url + "/#" + secret, "host": host})
	return string(out), nil
}
