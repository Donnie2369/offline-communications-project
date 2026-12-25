package main

import (
	"encoding/json"
	"fmt"
	"html"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strings"
	"sync"
	"syscall"
	"time"
)

// Shelf names as the server shows them (site/info and the Manager); others are shown by their folder name.
var shelfTitle = map[string]string{
	"government":    "Government & Emergency",
	"medical":       "Health & Medicine",
	"self-reliance": "Self-Reliance & Practical Skills",
	"reference":     "Reference (Wikipedia and more)",
	"learning":      "Learning",
	"entertainment": "Entertainment",
	"videos":        "Videos",
	"faith":         "Faith",
	"tech":          "Technology",
	"stackoverflow": "Stack Exchange Q&A",
}

func title(shelf string) string {
	if t, ok := shelfTitle[shelf]; ok {
		return t
	}
	return strings.ReplaceAll(shelf, "-", " ")
}

func kiwixServe() string {
	name := "kiwix-serve"
	if runtime.GOOS == "windows" {
		name += ".exe"
	}
	p := filepath.Join(appDir(), "kiwix", runtime.GOOS+"-"+runtime.GOARCH, name)
	if _, err := os.Stat(p); err == nil {
		return p
	}
	if p, err := exec.LookPath(name); err == nil { // installed on the computer already
		return p
	}
	return ""
}

func freePort() int {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return 0
	}
	defer l.Close()
	return l.Addr().(*net.TCPAddr).Port
}

func waitPort(port int, d time.Duration) bool {
	end := time.Now().Add(d)
	for time.Now().Before(end) {
		c, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 300*time.Millisecond)
		if err == nil {
			c.Close()
			return true
		}
		time.Sleep(250 * time.Millisecond)
	}
	return false
}

type shelfProc struct {
	name  string
	port  int
	books map[string]bool // ZIM file names without .zim (the name kiwix-serve uses in its addresses)
	cmd   *exec.Cmd
	proxy *httputil.ReverseProxy
}

var (
	dateSuffix = regexp.MustCompile(`_\d{4}-\d{2}[a-z]?$`)
	musicFile  = regexp.MustCompile(`(?i)\.(mp3|m4a|jpe?g|png)$`)
	docFile    = regexp.MustCompile(`(?i)\.(pdf|txt|jpe?g|png)$`)
)

// bookOwner: which shelf has this book (exact name, or the same title from another month), for links that
// cross shelves - the server's nginx does the same with a long list of redirects.
func bookOwner(all []*shelfProc, book string) (*shelfProc, string) {
	for _, s := range all {
		if s.books[book] {
			return s, book
		}
	}
	base := dateSuffix.ReplaceAllString(book, "")
	for _, s := range all {
		for b := range s.books {
			if dateSuffix.ReplaceAllString(b, "") == base {
				return s, b
			}
		}
	}
	return nil, ""
}

func startShelves(data, ks string) ([]*shelfProc, error) {
	var out []*shelfProc
	for _, sh := range shelves(data) {
		zims, _ := filepath.Glob(filepath.Join(data, "kiwix", sh, "*.zim"))
		sort.Strings(zims)
		p := &shelfProc{name: sh, port: freePort(), books: map[string]bool{}}
		for _, z := range zims {
			p.books[strings.TrimSuffix(filepath.Base(z), ".zim")] = true
		}
		args := []string{"--address=127.0.0.1", fmt.Sprintf("--port=%d", p.port), "--urlRootLocation=/resources/" + sh}
		args = append(args, zims...)
		p.cmd = exec.Command(ks, args...)
		p.cmd.Stdout, p.cmd.Stderr = nil, nil
		p.cmd.SysProcAttr = childAttr() // Linux: the shelves stop if this program is killed
		if err := p.cmd.Start(); err != nil {
			stopShelves(out)
			return nil, fmt.Errorf("could not start the library program (%s): %v", ks, err)
		}
		target, _ := url.Parse(fmt.Sprintf("http://127.0.0.1:%d", p.port))
		p.proxy = httputil.NewSingleHostReverseProxy(target)
		out = append(out, p)
		fmt.Printf("   shelf %-15s %3d book(s)\n", sh, len(zims))
	}
	for _, p := range out {
		if !waitPort(p.port, 60*time.Second) {
			fmt.Printf("   (shelf %s is slow to start; it may still come up)\n", p.name)
		}
	}
	return out, nil
}

func stopShelves(all []*shelfProc) {
	for _, p := range all {
		if p.cmd != nil && p.cmd.Process != nil {
			_ = p.cmd.Process.Kill()
			_, _ = p.cmd.Process.Wait()
		}
	}
}

func openBrowser(u string) {
	var c *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		c = exec.Command("rundll32", "url.dll,FileProtocolHandler", u)
	case "darwin":
		c = exec.Command("open", u)
	default:
		c = exec.Command("xdg-open", u)
	}
	_ = c.Start()
}

// safeJoin: a path under root from a web address, never outside it, never a hidden file.
func safeJoin(root, rel string) (string, bool) {
	rel = filepath.FromSlash(strings.TrimPrefix(rel, "/"))
	clean := filepath.Clean(rel)
	if clean == "." {
		return root, true
	}
	if strings.HasPrefix(clean, "..") || filepath.IsAbs(clean) {
		return "", false
	}
	for _, part := range strings.Split(filepath.ToSlash(clean), "/") {
		if strings.HasPrefix(part, ".") {
			return "", false
		}
	}
	return filepath.Join(root, clean), true
}

const notHere = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Not in the personal edition</title><body style="font:17px/1.5 system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem">
<h1>Not in the personal edition</h1><p>This part (messages, Winlink, the weather radio, the translator, the Manager) needs a station
server and its operators. The personal edition has the library, the info pages, the Recovery Kit and your files.</p>
<p><a href="/">Back to the start page</a></p>`

type indexCache struct {
	mu      sync.Mutex
	made    time.Time
	music   []byte
	docs    []byte
	dataDir string
}

func (c *indexCache) get(which string) []byte {
	c.mu.Lock()
	defer c.mu.Unlock()
	if time.Since(c.made) > 10*time.Minute || c.music == nil {
		files := filepath.Join(c.dataDir, "filebrowser", "data")
		c.music, _ = json.Marshal(scanMusic(filepath.Join(files, "Music")))
		c.docs, _ = json.Marshal(scanDocs(files, discoverSections(files)))
		c.made = time.Now()
	}
	if which == "music" {
		return c.music
	}
	return c.docs
}

func start(s *settings, browser bool) error {
	fmt.Println("== KJ6TTN offline library, personal edition", version)
	data := findData(*s)
	if data == "" {
		fmt.Println("   No library found yet.")
		data = chooseData(s, false)
	} else if data != s.Data {
		s.Data = data
		saveSettings(*s)
	}
	if _, err := os.Stat(filepath.Join(data, marker)); err != nil {
		_ = os.WriteFile(filepath.Join(data, marker), []byte("KJ6TTN personal edition data folder. Keep this file: it lets the program find this drive.\n"), 0o644)
	}
	fmt.Println("   Data folder:", data)
	ks := kiwixServe()
	sh := shelves(data)
	var procs []*shelfProc
	switch {
	case len(sh) == 0:
		fmt.Println("   The library is empty. To fill it: run 'get' (the 'Get or update the library' file),")
		fmt.Println("   or copy a station's kiwix folder into", filepath.Join(data, "kiwix"))
	case ks == "":
		fmt.Println("   The library program (kiwix-serve) is not here yet: run 'get' once with a station code (it")
		fmt.Println("   brings it from the station's Recovery Kit), or put kiwix-serve in",
			filepath.Join(appDir(), "kiwix", runtime.GOOS+"-"+runtime.GOARCH))
	default:
		fmt.Println("   Starting the library ...")
		var err error
		if procs, err = startShelves(data, ks); err != nil {
			return err
		}
	}
	defer stopShelves(procs)

	mux := newHandler(data, procs)

	port := s.Port
	var ln net.Listener
	var err error
	for i := 0; i < 20; i++ { // only this computer: 127.0.0.1, never the network
		if ln, err = net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port+i)); err == nil {
			port += i
			break
		}
	}
	if ln == nil {
		return fmt.Errorf("no free port from %d: %v", s.Port, err)
	}
	u := fmt.Sprintf("http://127.0.0.1:%d/", port)
	fmt.Println()
	fmt.Println("   Open:", u, " (this computer only)")
	fmt.Println("   Leave this window open while you use it. To stop: close it, or press Ctrl+C.")
	if browser {
		openBrowser(u)
	}
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, os.Interrupt, syscall.SIGTERM) // Ctrl+C, closing the window (Windows), or a stop request
	go func() { <-stop; stopShelves(procs); os.Exit(0) }()
	srv := &http.Server{Handler: mux, ReadHeaderTimeout: 20 * time.Second}
	return srv.Serve(ln)
}

func noHidden(h http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		for _, part := range strings.Split(r.URL.Path, "/") {
			if strings.HasPrefix(part, ".") {
				http.NotFound(w, r)
				return
			}
		}
		h.ServeHTTP(w, r)
	})
}

func startPage(data string, procs []*shelfProc) string {
	var b strings.Builder
	b.WriteString(`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Offline library</title><style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#17202c;--muted:#5a6676;--line:#dde2e8;--accent:#1d5fa8}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b2129;--ink:#e8edf3;--muted:#9aa6b4;--line:#2c3540;--accent:#7fb2ee}}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:52rem;margin:0 auto;padding:1.5rem 1rem 3rem}h1{margin:.2rem 0 .3rem;font-size:1.7rem}
p.sub{color:var(--muted);margin:0 0 1.5rem}h2{font-size:1.05rem;margin:1.6rem 0 .6rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(14rem,1fr));gap:.7rem}
a.card{display:block;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:.9rem 1rem;color:var(--ink);text-decoration:none}
a.card:hover{border-color:var(--accent)}a.card b{display:block;color:var(--accent)}a.card span{color:var(--muted);font-size:.92rem}
footer{margin-top:2rem;color:var(--muted);font-size:.9rem}code{font-size:.9em}</style></head><body><main>
<h1>Offline library</h1><p class="sub">Everything here works with no internet, on this computer only.</p>
<h2>Start here</h2><div class="grid">
<a class="card" href="/info/"><b>Info pages</b><span>Manuals, map, World Clock, games</span></a>
<a class="card" href="/recovery/"><b>Recovery Kit</b><span>Rebuild computers and radios with no internet</span></a>
<a class="card" href="/files/"><b>Files</b><span>Documents, music and other shared files</span></a></div>
<h2>Library shelves</h2>`)
	if len(procs) == 0 {
		b.WriteString(`<p>No shelves yet. Run <b>Get or update the library</b> (next to the Start file) with a code from a station's Manager.</p>`)
	} else {
		b.WriteString(`<div class="grid">`)
		for _, p := range procs {
			fmt.Fprintf(&b, `<a class="card" href="/resources/%s/"><b>%s</b><span>%d book(s)</span></a>`,
				html.EscapeString(p.name), html.EscapeString(title(p.name)), len(p.books))
		}
		b.WriteString(`</div>`)
	}
	fmt.Fprintf(&b, `<footer>Data folder: <code>%s</code> &middot; KJ6TTN personal edition %s</footer></main></body></html>`,
		html.EscapeString(data), version)
	return b.String()
}

// newHandler: every address the browser can open.  Only the data folder and the app's own info pages.
func newHandler(data string, procs []*shelfProc) http.Handler {
	infoDir := filepath.Join(data, "info") // a station's own copy, when one was brought along
	if _, err := os.Stat(filepath.Join(infoDir, "index.html")); err != nil {
		infoDir = filepath.Join(appDir(), "site", "info")
	}
	files := filepath.Join(data, "filebrowser", "data")
	idx := &indexCache{dataDir: data}
	mux := http.NewServeMux()

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/" {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprint(w, startPage(data, procs))
	})
	mux.HandleFunc("/info/time/status.json", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store")
		now := time.Now()
		fmt.Fprintf(w, `{"updated":"%s","updated_epoch":%.3f,"source_kind":"own","level":"green","personal":true}`,
			now.UTC().Format(time.RFC3339), float64(now.UnixNano())/1e9)
	})
	mux.HandleFunc("/info/data/music-index.json", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Write(idx.get("music"))
	})
	mux.HandleFunc("/info/data/docs-index.json", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Write(idx.get("docs"))
	})
	mux.Handle("/info/", http.StripPrefix("/info/", noHidden(http.FileServer(http.Dir(infoDir)))))
	mux.Handle("/recovery/", http.StripPrefix("/recovery/", noHidden(http.FileServer(http.Dir(filepath.Join(data, "recovery-kit"))))))
	mux.Handle("/files/", http.StripPrefix("/files/", noHidden(http.FileServer(http.Dir(files)))))
	// Music and manuals as the info pages ask for them (the same addresses as on a station)
	mux.HandleFunc("/media/music/", func(w http.ResponseWriter, r *http.Request) {
		p, ok := safeJoin(filepath.Join(files, "Music"), strings.TrimPrefix(r.URL.Path, "/media/music/"))
		if !ok || !musicFile.MatchString(p) {
			http.NotFound(w, r)
			return
		}
		http.ServeFile(w, r, p)
	})
	mux.HandleFunc("/media/docs/", func(w http.ResponseWriter, r *http.Request) {
		rel := strings.TrimPrefix(r.URL.Path, "/media/docs/")
		sec := strings.SplitN(rel, "/", 2)[0]
		if _, err := os.Stat(filepath.Join(files, sec, ".shelter-section")); err != nil {
			http.NotFound(w, r)
			return
		}
		p, ok := safeJoin(files, rel)
		if !ok || !docFile.MatchString(p) {
			http.NotFound(w, r)
			return
		}
		http.ServeFile(w, r, p)
	})
	mux.HandleFunc("/resources/", func(w http.ResponseWriter, r *http.Request) {
		parts := strings.SplitN(strings.TrimPrefix(r.URL.Path, "/resources/"), "/", 4)
		var shelf *shelfProc
		for _, p := range procs {
			if p.name == parts[0] {
				shelf = p
			}
		}
		if shelf == nil {
			w.WriteHeader(http.StatusNotFound)
			fmt.Fprint(w, strings.Replace(notHere, "Not in the personal edition</h1>", "That shelf is not in this library</h1>", 1))
			return
		}
		// a book that lives on another shelf: send the browser there
		if len(parts) >= 3 && parts[1] == "content" && !shelf.books[parts[2]] {
			if other, book := bookOwner(procs, parts[2]); other != nil {
				rest := ""
				if len(parts) == 4 {
					rest = "/" + parts[3]
				}
				u := "/resources/" + other.name + "/content/" + book + rest
				if r.URL.RawQuery != "" {
					u += "?" + r.URL.RawQuery
				}
				http.Redirect(w, r, u, http.StatusFound)
				return
			}
		}
		shelf.proxy.ServeHTTP(w, r)
	})
	for _, p := range []string{"/forms/", "/noaa/", "/translate/", "/pat/", "/filebrowser/", "/admin", "/weather/"} {
		mux.HandleFunc(p, func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.WriteHeader(http.StatusNotFound)
			fmt.Fprint(w, notHere)
		})
	}

	return mux
}
