package main

// go test ./...   A stand-in station (hello, file lists, files with Range) and a stand-in library shelf;
// checks 'get' end to end (shelves chosen, resumed file, kiwix-serve unpacked) and the addresses the browser uses.

import (
	"archive/tar"
	"bufio"
	"bytes"
	"compress/gzip"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func tarGz(name string, body []byte) []byte {
	var b bytes.Buffer
	gz := gzip.NewWriter(&b)
	tw := tar.NewWriter(gz)
	tw.WriteHeader(&tar.Header{Name: "kiwix-tools_linux-x86_64-3.7.0/" + name, Mode: 0o755, Size: int64(len(body)), Typeflag: tar.TypeReg})
	tw.Write(body)
	tw.Close()
	gz.Close()
	return b.Bytes()
}

func fakeStation(t *testing.T, code string) *httptest.Server {
	files := map[string]map[string][]byte{
		"library": {
			"medical/wikem_en_all_2026-01.zim": bytes.Repeat([]byte("M"), 300000),
			"tech/other_en_all_2026-02.zim":    bytes.Repeat([]byte("T"), 1000),
		},
		"recovery-kit": {
			"5-utilities/kiwix-tools/kiwix-tools_linux-x86_64-3.6.0.tar.gz": tarGz("kiwix-serve", []byte("#!/bin/sh\necho old\n")),
			"5-utilities/kiwix-tools/kiwix-tools_linux-x86_64-3.7.0.tar.gz": tarGz("kiwix-serve", []byte("#!/bin/sh\necho new\n")),
			"index.html": []byte("<h1>Recovery Kit</h1>"),
		},
		"filebrowser": {
			"Music/Artist/Album/01 - First Song.mp3": []byte("mp3"),
			"Manuals/.shelter-section":               []byte("Repair\n"),
			"Manuals/Radio/manual.pdf":               []byte("%PDF"),
			"Private/secret.pdf":                     []byte("%PDF"),
		},
	}
	mt := time.Date(2026, 10, 1, 0, 0, 0, 0, time.UTC).Unix()
	mux := http.NewServeMux()
	ok := func(r *http.Request) bool { return r.Header.Get("X-Share-Code") == code }
	mux.HandleFunc("/forms/share/hello", func(w http.ResponseWriter, r *http.Request) {
		if !ok(r) {
			w.WriteHeader(401)
			json.NewEncoder(w).Encode(map[string]string{"error": "Code not valid"})
			return
		}
		json.NewEncoder(w).Encode(map[string]string{"station": "KJ6TTN", "place": "TEST CA", "expires": "tomorrow"})
	})
	mux.HandleFunc("/forms/share/list/", func(w http.ResponseWriter, r *http.Request) {
		part := strings.TrimPrefix(r.URL.Path, "/forms/share/list/")
		fmt.Fprintf(w, "# kj6ttn share list 1\t%s\tsize\tmtime\tpath\n", part)
		for rel, b := range files[part] {
			fmt.Fprintf(w, "%d\t%d\t%s\n", len(b), mt, rel)
		}
		fmt.Fprintf(w, "# end\t%d\n", len(files[part]))
	})
	mux.HandleFunc("/share/", func(w http.ResponseWriter, r *http.Request) {
		if !ok(r) {
			w.WriteHeader(401)
			return
		}
		p := strings.SplitN(strings.TrimPrefix(r.URL.Path, "/share/"), "/", 2)
		b, found := files[p[0]][p[1]]
		if !found {
			http.NotFound(w, r)
			return
		}
		http.ServeContent(w, r, p[1], time.Unix(mt, 0), bytes.NewReader(b))
	})
	return httptest.NewTLSServer(mux)
}

func TestGetAndServe(t *testing.T) {
	app, data := t.TempDir(), filepath.Join(t.TempDir(), "KJ6TTN-data")
	t.Setenv("KJ6TTN_APP_DIR", app)
	st := fakeStation(t, "ABCD-EFGH-JKLM")
	defer st.Close()

	// a half-copied file from an earlier run: it must carry on, not start again
	os.MkdirAll(filepath.Join(data, "kiwix", "medical"), 0o755)
	os.WriteFile(filepath.Join(data, "kiwix", "medical", "wikem_en_all_2026-01.zim.part"), bytes.Repeat([]byte("M"), 1000), 0o644)
	os.WriteFile(filepath.Join(data, marker), []byte("x"), 0o644)

	// answers, in order: station, code, shelves (only medical), Recovery Kit yes, files yes, copy yes
	answers := strings.Join([]string{strings.TrimPrefix(st.URL, "https://"), "abcd-efgh-jklm", "1", "y", "y", "y"}, "\n") + "\n"
	stdin = newReader(answers)
	s := settings{Data: data, Port: 8400}
	if err := get(&s); err != nil {
		t.Fatal(err)
	}
	if b, _ := os.ReadFile(filepath.Join(data, "kiwix", "medical", "wikem_en_all_2026-01.zim")); len(b) != 300000 {
		t.Fatalf("medical book: %d bytes", len(b))
	}
	if _, err := os.Stat(filepath.Join(data, "kiwix", "tech")); err == nil {
		t.Fatal("a shelf that was not chosen was copied")
	}
	if b, _ := os.ReadFile(filepath.Join(app, "kiwix", "linux-amd64", "kiwix-serve")); !strings.Contains(string(b), "new") {
		t.Fatalf("kiwix-serve for linux-amd64: want the newest version, got %q", b)
	}
	if fi, _ := os.Stat(filepath.Join(data, "filebrowser", "data", "Manuals", "Radio", "manual.pdf")); fi == nil {
		t.Fatal("shared files not copied")
	}
	if _, err := os.Stat(settingsPath()); err != nil {
		t.Fatal("settings not saved")
	}

	// a wrong code is refused with the station's message
	stdin = newReader(strings.TrimPrefix(st.URL, "https://") + "\nWRON-GCOD-EXXX\n")
	if err := get(&s); err == nil || !strings.Contains(err.Error(), "Code not valid") {
		t.Fatalf("wrong code: %v", err)
	}

	// the browser side: a stand-in shelf behind /resources/medical/
	shelfSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { fmt.Fprint(w, "shelf:"+r.URL.Path) }))
	defer shelfSrv.Close()
	u, _ := url.Parse(shelfSrv.URL)
	procs := []*shelfProc{
		{name: "medical", books: map[string]bool{"wikem_en_all_2026-01": true}, proxy: httputil.NewSingleHostReverseProxy(u)},
		{name: "tech", books: map[string]bool{"other_en_all_2026-02": true}, proxy: httputil.NewSingleHostReverseProxy(u)},
	}
	os.MkdirAll(filepath.Join(app, "site", "info"), 0o755)
	os.WriteFile(filepath.Join(app, "site", "info", "index.html"), []byte("info home"), 0o644)
	h := httptest.NewServer(newHandler(data, procs))
	defer h.Close()
	noRedirect := &http.Client{CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	getBody := func(p string) (int, string, string) {
		r, err := noRedirect.Get(h.URL + p)
		if err != nil {
			t.Fatal(err)
		}
		b, _ := io.ReadAll(r.Body)
		r.Body.Close()
		return r.StatusCode, string(b), r.Header.Get("Location")
	}
	cases := []struct {
		path string
		code int
		has  string
	}{
		{"/", 200, "Health &amp; Medicine"},
		{"/info/", 200, "info home"},
		{"/resources/medical/content/wikem_en_all_2026-01/A/x", 200, "shelf:/resources/medical/content/"},
		{"/recovery/", 200, "Recovery Kit"},
		{"/media/docs/Manuals/Radio/manual.pdf", 200, "%PDF"},
		{"/media/docs/Private/secret.pdf", 404, ""},       // not a document section
		{"/media/docs/Manuals/.shelter-section", 404, ""}, // hidden file
		{"/media/music/Artist/Album/01%20-%20First%20Song.mp3", 200, "mp3"},
		{"/media/music/../Private/secret.pdf", 301, ""}, // the server cleans the path ...
		{"/media/Private/secret.pdf", 404, ""},          // ... and that address serves nothing
		{"/forms/send", 404, "Not in the personal edition"},
		{"/resources/nosuchshelf/", 404, "not in this library"},
		{"/info/data/music-index.json", 200, "First Song"},
		{"/info/data/docs-index.json", 200, "manual"},
		{"/info/time/status.json", 200, "updated_epoch"},
	}
	for _, c := range cases {
		code, body, _ := getBody(c.path)
		if code != c.code || !strings.Contains(body, c.has) {
			t.Errorf("%s: got %d %.80q, want %d with %q", c.path, code, body, c.code, c.has)
		}
	}
	// a link to a book on another shelf (and another month) goes to the right shelf
	code, _, loc := getBody("/resources/medical/content/other_en_all_2025-11/A/y")
	if code != 302 || loc != "/resources/tech/content/other_en_all_2026-02/A/y" {
		t.Errorf("cross-shelf link: %d %q", code, loc)
	}
	if runtime.GOOS == "linux" && findData(settings{Data: data}) != data {
		t.Error("findData does not find the saved data folder")
	}
}

func newReader(s string) *bufioReader { return bufioNewReader(strings.NewReader(s)) }

type bufioReader = bufio.Reader

var bufioNewReader = bufio.NewReader

// The real start path with a stand-in kiwix-serve (Linux test machines only): one process per shelf, on
// 127.0.0.1, stopped again at the end.
func TestShelvesStartAndStop(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("stand-in kiwix-serve is a shell script")
	}
	data := t.TempDir()
	for _, sh := range []string{"medical", "tech"} {
		os.MkdirAll(filepath.Join(data, "kiwix", sh), 0o755)
		os.WriteFile(filepath.Join(data, "kiwix", sh, sh+"_book.zim"), []byte("z"), 0o644)
	}
	fake := filepath.Join(t.TempDir(), "kiwix-serve")
	os.WriteFile(fake, []byte("#!/bin/sh\nfor a; do case $a in --port=*) P=${a#--port=};; --address=*) A=${a#--address=};; esac; done\n"+
		"exec python3 -m http.server \"$P\" --bind \"$A\" >/dev/null 2>&1\n"), 0o755)
	procs, err := startShelves(data, fake)
	if err != nil {
		t.Fatal(err)
	}
	if len(procs) != 2 {
		t.Fatalf("%d shelves started", len(procs))
	}
	for _, p := range procs {
		if !waitPort(p.port, 5*time.Second) {
			t.Errorf("shelf %s not answering", p.name)
		}
	}
	stopShelves(procs)
	time.Sleep(300 * time.Millisecond)
	for _, p := range procs {
		if waitPort(p.port, 500*time.Millisecond) {
			t.Errorf("shelf %s still running after stop", p.name)
		}
	}
}
