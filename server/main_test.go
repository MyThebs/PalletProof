package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestRoutes(t *testing.T) {
	for _, tc := range []struct {
		url  string
		code int
		text string
	}{{"/", 200, "PalletProof"}, {"/help", 200, "PalletProof"}, {"/index.html", 200, "PalletProof"}, {"/health", 200, "ok"}, {"/icon.png", 200, "PNG"}, {"/unknown", 404, "404"}} {
		r := httptest.NewRequest("GET", tc.url, nil)
		r.RemoteAddr = "192.168.1.4:12345"
		w := httptest.NewRecorder()
		serve(w, r)
		if w.Code != tc.code || !strings.Contains(w.Body.String(), tc.text) {
			t.Fatalf("%s: %d", tc.url, w.Code)
		}
	}
}
func TestPolicy(t *testing.T) {
	for _, a := range []string{"127.0.0.1:9", "[::1]:4", "10.0.0.20:7", "172.31.0.2:7", "[fd00::5]:4", "[::ffff:192.168.20.1]:20"} {
		if !allowed(a) {
			t.Fatal(a)
		}
	}
	for _, a := range []string{"", "example.com:66", "198.51.100.2:8", "[2001:db8::1]:12", "172.32.0.2:55"} {
		if allowed(a) {
			t.Fatal(a)
		}
	}
	for _, tc := range []struct {
		m, ip, fwd, body string
		status           int
	}{{"HEAD", "127.0.0.1:4", "", "", 200}, {"POST", "127.0.0.1:4", "", "test", 405}, {"GET", "192.0.2.13:4", "", "", 403}, {"GET", "192.168.0.2:4", "192.168.0.3", "", 403}, {"GET", "10.0.0.2:4", "", "test", 400}} {
		r := httptest.NewRequest(tc.m, "/", strings.NewReader(tc.body))
		r.RemoteAddr = tc.ip
		if tc.fwd != "" {
			r.Header.Set("Forwarded", tc.fwd)
		}
		w := httptest.NewRecorder()
		serve(w, r)
		if w.Code != tc.status || tc.m == "HEAD" && w.Body.Len() != 0 {
			t.Fatal(tc.m, tc.ip, w.Code)
		}
	}
}
