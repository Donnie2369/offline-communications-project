package main

// get: copy or update the library from a station, with a code from its Manager (System tab, "Share with a
// new server").  The same protocol as setup/pull-data.py: the station's file lists, then only the files that
// are missing or a different size, each carried on where it stopped, then a check.  Nothing on the station
// changes.  It also brings kiwix-serve (the library program) for every system from the station's Recovery
// Kit, so the folder works on Windows, Mac and Linux.

import (
	"archive/tar"
	"archive/zip"
	"bufio"
	"compress/gzip"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"time"
)

type station struct {
	base   string
	code   string
	client *http.Client
}

type remoteFile struct {
	rel   string
	size  int64
	mtime int64
}

// The station's certificate is made for its web name, not its number, so it is not checked; the code is
// what proves this computer may copy, and every file is checked by size.
func newStation(addr, code string) *station {
	addr = strings.TrimRight(strings.TrimSpace(addr), "/")
	if !strings.Contains(addr, "://") {
		addr = "https://" + addr
	}
	tr := &http.Transport{TLSClientConfig: &tls.Config{InsecureSkipVerify: true}, Proxy: nil}
	return &station{base: addr, code: strings.ToUpper(strings.TrimSpace(code)), client: &http.Client{Transport: tr}}
}

func (s *station) open(p string, start int64, timeout time.Duration) (*http.Response, error) {
	u := s.base + (&url.URL{Path: p}).EscapedPath()
	req, _ := http.NewRequest("GET", u, nil)
	req.Header.Set("X-Share-Code", s.code)
	req.Header.Set("User-Agent", "kj6ttn-personal/"+version)
	if start > 0 {
		req.Header.Set("Range", fmt.Sprintf("bytes=%d-", start))
	}
	c := *s.client
	c.Timeout = timeout
	return c.Do(req)
}

type httpErr struct {
	code int
	msg  string
}

func (e *httpErr) Error() string { return fmt.Sprintf("%d %s", e.code, e.msg) }

func refused(r *http.Response) error {
	b, _ := io.ReadAll(io.LimitReader(r.Body, 4096))
	r.Body.Close()
	var j struct {
		Error string `json:"error"`
	}
	msg := strings.TrimSpace(string(b))
	if json.Unmarshal(b, &j) == nil && j.Error != "" {
		msg = j.Error
	}
	return &httpErr{r.StatusCode, msg}
}

func (s *station) hello() (map[string]interface{}, error) {
	r, err := s.open("/forms/share/hello", 0, 30*time.Second)
	if err != nil {
		return nil, err
	}
	if r.StatusCode != 200 {
		return nil, refused(r)
	}
	defer r.Body.Close()
	var h map[string]interface{}
	return h, json.NewDecoder(r.Body).Decode(&h)
}

func (s *station) listing(part string) ([]remoteFile, error) {
	r, err := s.open("/forms/share/list/"+part, 0, 15*time.Minute)
	if err != nil {
		return nil, err
	}
	if r.StatusCode != 200 {
		return nil, refused(r)
	}
	defer r.Body.Close()
	var out []remoteFile
	done := false
	sc := bufio.NewScanner(r.Body)
	sc.Buffer(make([]byte, 64*1024), 1024*1024)
	for sc.Scan() {
		line := sc.Text()
		switch {
		case strings.HasPrefix(line, "# end"):
			done = true
			continue
		case strings.HasPrefix(line, "# left out "):
			fmt.Println("\n   the station left out", strings.TrimPrefix(line, "# left out "))
			continue
		case line == "" || strings.HasPrefix(line, "#"):
			continue
		}
		f := strings.SplitN(line, "\t", 3)
		if len(f) != 3 {
			continue
		}
		rel := path.Clean(f[2])
		if strings.HasPrefix(rel, "..") || strings.HasPrefix(rel, "/") {
			continue // never write outside the data folder
		}
		size, _ := strconv.ParseInt(f[0], 10, 64)
		mt, _ := strconv.ParseInt(f[1], 10, 64)
		out = append(out, remoteFile{rel, size, mt})
	}
	if !done {
		return nil, errors.New("the list of files from the station was cut off; run again")
	}
	return out, nil
}

func human(n int64) string {
	f := float64(n)
	for _, u := range []string{"B", "kB", "MB", "GB", "TB"} {
		if f < 1000 || u == "TB" {
			if u == "B" || u == "kB" {
				return fmt.Sprintf("%.0f %s", f, u)
			}
			return fmt.Sprintf("%.1f %s", f, u)
		}
		f /= 1000
	}
	return ""
}

func hms(sec float64) string {
	s := int(sec)
	if s >= 3600 {
		return fmt.Sprintf("%dh %02dm", s/3600, s%3600/60)
	}
	return fmt.Sprintf("%dm %02ds", s/60, s%60)
}

func missing(files []remoteFile, dst string) []remoteFile {
	var out []remoteFile
	for _, f := range files {
		if st, err := os.Stat(filepath.Join(dst, filepath.FromSlash(f.rel))); err == nil && st.Size() == f.size {
			continue
		}
		out = append(out, f)
	}
	return out
}

type progress struct {
	total, done int64
	start, last time.Time
}

func (p *progress) add(n int64, name string) {
	p.done += n
	if time.Since(p.last) < 2*time.Second && p.done < p.total {
		return
	}
	p.last = time.Now()
	rate := float64(p.done) / time.Since(p.start).Seconds()
	left := 0.0
	if rate > 0 {
		left = float64(p.total-p.done) / rate
	}
	if len(name) > 40 {
		name = "..." + name[len(name)-37:]
	}
	fmt.Printf("\r   %s of %s  %5.1f MB/s  about %s left   %-40s", human(p.done), human(p.total), rate/1e6, hms(left), name)
}

// fetch: one file to <name>.part (carrying on from what is there), then moved into place.
func (s *station) fetch(part string, f remoteFile, dst string, pr *progress) error {
	target := filepath.Join(dst, filepath.FromSlash(f.rel))
	if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
		return err
	}
	pf := target + ".part"
	var have int64
	if st, err := os.Stat(pf); err == nil {
		have = st.Size()
		if have > f.size {
			os.Remove(pf)
			have = 0
		}
	}
	pr.add(have, f.rel)
	var lastErr error
	for attempt := 0; attempt < 6; attempt++ {
		lastErr = func() error {
			if have < f.size || f.size == 0 {
				r, err := s.open("/share/"+part+"/"+f.rel, have, 0)
				if err != nil {
					return err
				}
				defer r.Body.Close()
				if r.StatusCode != 200 && r.StatusCode != 206 {
					return refused(r)
				}
				flags := os.O_CREATE | os.O_WRONLY | os.O_APPEND
				if have > 0 && r.StatusCode != 206 { // the station ignored the range: start again
					pr.add(-have, f.rel)
					have = 0
					flags = os.O_CREATE | os.O_WRONLY | os.O_TRUNC
				}
				out, err := os.OpenFile(pf, flags, 0o644)
				if err != nil {
					return err
				}
				buf := make([]byte, 1<<20)
				for {
					n, rerr := r.Body.Read(buf)
					if n > 0 {
						if _, werr := out.Write(buf[:n]); werr != nil {
							out.Close()
							return werr
						}
						have += int64(n)
						pr.add(int64(n), f.rel)
					}
					if rerr == io.EOF {
						break
					}
					if rerr != nil {
						out.Close()
						return rerr
					}
				}
				if err := out.Close(); err != nil {
					return err
				}
			}
			if have != f.size {
				return fmt.Errorf("got %d of %d bytes", have, f.size)
			}
			if err := os.Rename(pf, target); err != nil {
				_ = os.Remove(target) // Windows will not rename over a file
				if err := os.Rename(pf, target); err != nil {
					return err
				}
			}
			t := time.Unix(f.mtime, 0)
			_ = os.Chtimes(target, t, t)
			return nil
		}()
		if lastErr == nil {
			return nil
		}
		var he *httpErr
		if errors.As(lastErr, &he) {
			switch he.code {
			case 401, 429:
				return lastErr
			case 404:
				return nil // gone from the station since the list was made
			case 403:
				fmt.Printf("\n   the station refused %s (403)\n", f.rel)
				return nil
			}
		}
		if st, err := os.Stat(pf); err == nil {
			pr.add(st.Size()-have, f.rel)
			have = st.Size()
		}
		time.Sleep(time.Duration(5*(attempt+1)) * time.Second)
	}
	fmt.Printf("\n   could not copy %s (%v); run again later\n", f.rel, lastErr)
	return nil
}

// kiwix-serve archives in the Recovery Kit, per system: kiwix-tools_<platform>-<version>.tar.gz or .zip
var kiwixPlatforms = map[string]string{
	"linux-amd64":   "linux-x86_64",
	"linux-arm64":   "linux-aarch64",
	"windows-amd64": "win-(?:x86_64|amd64|x64)",
	"windows-arm64": "win-(?:arm64|aarch64)",
	"darwin-amd64":  "macos-x86_64",
	"darwin-arm64":  "macos-(?:arm64|aarch64)",
}

var verPart = regexp.MustCompile(`-([\d.]+)\.(?:tar\.gz|zip)$`)

func newestFor(files []remoteFile, plat string) *remoteFile {
	re := regexp.MustCompile(`(?:^|/)kiwix-tools_` + plat + `-[\d.]+\.(?:tar\.gz|zip)$`)
	var best *remoteFile
	bestV := ""
	for i := range files {
		if !re.MatchString(files[i].rel) {
			continue
		}
		v := verPart.FindStringSubmatch(files[i].rel)[1]
		if best == nil || versionLess(bestV, v) {
			best, bestV = &files[i], v
		}
	}
	return best
}

func versionLess(a, b string) bool {
	pa, pb := strings.Split(a, "."), strings.Split(b, ".")
	for i := 0; i < len(pa) || i < len(pb); i++ {
		var x, y int
		if i < len(pa) {
			x, _ = strconv.Atoi(pa[i])
		}
		if i < len(pb) {
			y, _ = strconv.Atoi(pb[i])
		}
		if x != y {
			return x < y
		}
	}
	return false
}

// extractKiwixServe: the kiwix-serve program out of a downloaded archive, into kiwix/<os>-<arch>/.
func extractKiwixServe(archive, osArch string) error {
	dest := filepath.Join(appDir(), "kiwix", osArch)
	if err := os.MkdirAll(dest, 0o755); err != nil {
		return err
	}
	want := "kiwix-serve"
	if strings.HasPrefix(osArch, "windows") {
		want += ".exe"
	}
	write := func(r io.Reader) error {
		p := filepath.Join(dest, want)
		f, err := os.OpenFile(p, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o755)
		if err != nil {
			return err
		}
		if _, err := io.Copy(f, r); err != nil {
			f.Close()
			return err
		}
		return f.Close()
	}
	if strings.HasSuffix(archive, ".zip") {
		z, err := zip.OpenReader(archive)
		if err != nil {
			return err
		}
		defer z.Close()
		for _, f := range z.File {
			if path.Base(f.Name) == want {
				rc, err := f.Open()
				if err != nil {
					return err
				}
				defer rc.Close()
				return write(rc)
			}
		}
		return errors.New(want + " is not in " + filepath.Base(archive))
	}
	fh, err := os.Open(archive)
	if err != nil {
		return err
	}
	defer fh.Close()
	gz, err := gzip.NewReader(fh)
	if err != nil {
		return err
	}
	tr := tar.NewReader(gz)
	for {
		h, err := tr.Next()
		if err == io.EOF {
			return errors.New(want + " is not in " + filepath.Base(archive))
		}
		if err != nil {
			return err
		}
		if path.Base(h.Name) == want && h.Typeflag == tar.TypeReg {
			return write(tr)
		}
	}
}

func freeSpace(dir string) int64 { return diskFree(dir) }

func get(s *settings) error {
	fmt.Println("== Copy or update the library from a station")
	fmt.Println("   On the station's Manager: System tab, 'Share with a new server', make a code.")
	fmt.Println("   This computer must be on the station's own network (a cable or the operators' Wi-Fi).")
	data := findData(*s)
	if data == "" || !isData(data) {
		data = chooseData(s, false)
	} else {
		fmt.Println("   Data folder:", data, "  (to change it: run 'where')")
		s.Data = data
		saveSettings(*s)
	}
	addr := ask("   The station's address (for example 192.168.208.83)", "192.168.208.83")
	code := ask("   The code (12 letters, like ABCD-EFGH-JKLM)", "")
	st := newStation(addr, code)
	h, err := st.hello()
	if err != nil {
		var he *httpErr
		if errors.As(err, &he) {
			return fmt.Errorf("the station refused: %s", he.msg)
		}
		return fmt.Errorf("could not reach %s (%v). Is this computer on the station's own network?", st.base, err)
	}
	fmt.Printf("\n== Station %v %v; the code works until %v\n", h["station"], h["place"], h["expires"])

	// the library, by shelf
	fmt.Print("   reading the list of the library ...")
	lib, err := st.listing("library")
	if err != nil {
		return err
	}
	shelfSize := map[string]int64{}
	shelfCount := map[string]int{}
	for _, f := range lib {
		sh := strings.SplitN(f.rel, "/", 2)[0]
		shelfSize[sh] += f.size
		shelfCount[sh]++
	}
	var names []string
	for k := range shelfSize {
		names = append(names, k)
	}
	sort.Strings(names)
	fmt.Println("\r   The station's library:                 ")
	for i, n := range names {
		have := ""
		if z, _ := filepath.Glob(filepath.Join(data, "kiwix", n, "*.zim")); len(z) > 0 {
			have = "  (some here already)"
		}
		fmt.Printf("     %2d  %-34s %9s  %4d file(s)%s\n", i+1, title(n), human(shelfSize[n]), shelfCount[n], have)
	}
	free := freeSpace(data)
	if free > 0 {
		fmt.Println("   Free space where the data goes:", human(free))
	}
	pick := ask("   Which shelves? Numbers with commas (1,3,4), 'all', or 'none'", "all")
	want := map[string]bool{}
	switch strings.ToLower(pick) {
	case "all":
		for _, n := range names {
			want[n] = true
		}
	case "none":
	default:
		for _, p := range strings.Split(pick, ",") {
			if i, err := strconv.Atoi(strings.TrimSpace(p)); err == nil && i >= 1 && i <= len(names) {
				want[names[i-1]] = true
			}
		}
	}
	var libWant []remoteFile
	for _, f := range lib {
		if want[strings.SplitN(f.rel, "/", 2)[0]] {
			libWant = append(libWant, f)
		}
	}

	type planItem struct {
		part, dst string
		files     []remoteFile
		todo      []remoteFile
	}
	var plan []planItem
	plan = append(plan, planItem{"library", filepath.Join(data, "kiwix"), libWant, missing(libWant, filepath.Join(data, "kiwix"))})

	// the Recovery Kit (also where kiwix-serve comes from) and the shared files: optional
	fmt.Print("   reading the list of the Recovery Kit ...")
	kit, kerr := st.listing("recovery-kit")
	fmt.Print("\r")
	if kerr == nil {
		var tot int64
		for _, f := range kit {
			tot += f.size
		}
		if strings.HasPrefix(strings.ToLower(ask(fmt.Sprintf("   Also copy the Recovery Kit (%s)? y/n", human(tot)), "n")), "y") {
			plan = append(plan, planItem{"recovery-kit", filepath.Join(data, "recovery-kit"), kit, missing(kit, filepath.Join(data, "recovery-kit"))})
		}
	}
	if fb, err := st.listing("filebrowser"); err == nil {
		var tot int64
		for _, f := range fb {
			tot += f.size
		}
		if strings.HasPrefix(strings.ToLower(ask(fmt.Sprintf("   Also copy the shared files: music, manuals ... (%s)? y/n", human(tot)), "y")), "y") {
			dst := filepath.Join(data, "filebrowser", "data")
			plan = append(plan, planItem{"filebrowser", dst, fb, missing(fb, dst)})
		}
	}

	var total int64
	for _, p := range plan {
		var need int64
		for _, f := range p.todo {
			need += f.size
		}
		total += need
		fmt.Printf("   %-13s to copy: %9s in %d file(s)\n", p.part, human(need), len(p.todo))
	}
	if free > 0 && total > free {
		return fmt.Errorf("not enough room: %s to copy, %s free. Pick fewer shelves, or use a bigger drive", human(total), human(free))
	}

	// kiwix-serve for every system, from the station's Recovery Kit (small; so the folder runs anywhere)
	if kerr == nil {
		for osArch, plat := range kiwixPlatforms {
			f := newestFor(kit, plat)
			if f == nil {
				if osArch == runtime.GOOS+"-"+runtime.GOARCH {
					fmt.Println("   (the station's Recovery Kit has no kiwix-serve for this computer; get it from kiwix.org)")
				}
				continue
			}
			tmpDir := filepath.Join(os.TempDir(), "kj6ttn-kiwix")
			pr := &progress{total: f.size, start: time.Now()}
			if err := st.fetch("recovery-kit", *f, tmpDir, pr); err == nil {
				got := filepath.Join(tmpDir, filepath.FromSlash(f.rel))
				if err := extractKiwixServe(got, osArch); err == nil {
					fmt.Printf("\r   library program for %-14s ready (%s)                    \n", osArch, path.Base(f.rel))
				} else {
					fmt.Printf("\r   library program for %s: %v\n", osArch, err)
				}
				os.Remove(got)
			}
		}
	}

	if total > 0 {
		if strings.HasPrefix(strings.ToLower(ask(fmt.Sprintf("   Copy %s now? (about %s over a cable) y/n", human(total), hms(float64(total)/110e6)), "y")), "n") {
			fmt.Println("   Nothing copied.")
			return nil
		}
		pr := &progress{total: total, start: time.Now()}
		for _, p := range plan {
			for _, f := range p.todo {
				if err := st.fetch(p.part, f, p.dst, pr); err != nil {
					fmt.Printf("\n   The station stopped the copy (%v): the code ran out or was stopped. Get a new code and run again; it carries on.\n", err)
					break
				}
			}
		}
		fmt.Printf("\n   Copy time: %s\n", hms(time.Since(pr.start).Seconds()))
	}

	fmt.Println("\n== Check: every chosen file is here with the same size")
	bad := 0
	for _, p := range plan {
		left := missing(p.files, p.dst)
		if len(left) == 0 {
			fmt.Printf("   OK   %s: %d files, all here\n", p.part, len(p.files))
		} else {
			bad += len(left)
			fmt.Printf("   MISSING %s: %d file(s), for example %s\n", p.part, len(left), left[0].rel)
		}
	}
	if bad == 0 {
		fmt.Println("\n== All files here. Start the library with the Start file.")
	} else {
		fmt.Printf("\n== %d file(s) missing: run again to copy them.\n", bad)
	}
	return nil
}
