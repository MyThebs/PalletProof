// PalletProof serves immutable embedded resources to directly connected local clients.
// It has no file API, database, forwarding proxy, analytics, or upload handler.
package main

import (
	"context"
	_ "embed"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/netip"
	"os"
	"os/signal"
	"syscall"
	"time"
)

//go:embed index.html
var page []byte

//go:embed icon.png
var icon []byte

func allowed(peer string) bool {
	host, _, err := net.SplitHostPort(peer)
	if err != nil {
		return false
	}
	ip, err := netip.ParseAddr(host)
	if err != nil {
		return false
	}
	ip = ip.Unmap()
	return ip.IsLoopback() || ip.IsPrivate()
}

func serve(w http.ResponseWriter, r *http.Request) {
	h := w.Header()
	h.Set("Content-Security-Policy", "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; object-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
	h.Set("X-Content-Type-Options", "nosniff")
	h.Set("X-Frame-Options", "DENY")
	h.Set("Referrer-Policy", "no-referrer")
	h.Set("Cache-Control", "no-store")
	h.Set("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
	if !allowed(r.RemoteAddr) || r.Header.Get("Forwarded") != "" || r.Header.Get("X-Forwarded-For") != "" {
		http.Error(w, "Direct private network connections only.", http.StatusForbidden)
		return
	}
	if r.Method != "GET" && r.Method != "HEAD" {
		h.Set("Allow", "GET, HEAD")
		http.Error(w, "Read only.", http.StatusMethodNotAllowed)
		return
	}
	if r.ContentLength != 0 || len(r.TransferEncoding) != 0 {
		http.Error(w, "No payload accepted.", http.StatusBadRequest)
		return
	}
	var data []byte
	switch r.URL.Path {
	case "/", "/index.html", "/help":
		h.Set("Content-Type", "text/html; charset=utf-8")
		data = page
	case "/icon.png", "/favicon.ico":
		h.Set("Content-Type", "image/png")
		data = icon
	case "/health":
		h.Set("Content-Type", "text/plain; charset=utf-8")
		data = []byte("ok\n")
	default:
		http.NotFound(w, r)
		return
	}
	h.Set("Content-Length", fmt.Sprint(len(data)))
	if r.Method == "GET" {
		_, _ = w.Write(data)
	}
}

func main() {
	addr := flag.String("addr", "127.0.0.1:18763", "HTTP listen address")
	flag.Parse()
	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		fmt.Fprintln(os.Stderr, "Listen error:", err)
		os.Exit(1)
	}
	srv := &http.Server{Handler: http.HandlerFunc(serve), ReadHeaderTimeout: 4 * time.Second, ReadTimeout: 8 * time.Second, WriteTimeout: 15 * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16384, ErrorLog: log.New(io.Discard, "", 0)}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	done := make(chan struct{})
	go func() {
		<-ctx.Done()
		timeout, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		if err := srv.Shutdown(timeout); err != nil {
			_ = srv.Close()
		}
		close(done)
	}()
	if err := srv.Serve(listener); err != nil && !errors.Is(err, http.ErrServerClosed) {
		fmt.Fprintln(os.Stderr, "Server stopped:", err)
		os.Exit(1)
	}
	<-done
}
