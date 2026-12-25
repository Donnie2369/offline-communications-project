// kj6ttn-personal: the personal edition of the KJ6TTN offline server (2026-10-21).
//
// One computer, only its own browser: the library (Kiwix ZIM books), the info pages, the Recovery Kit and
// the shared files, at http://127.0.0.1:8400/ and nowhere else.  Windows, Mac and Linux; it can run from
// a USB drive, and the data (often hundreds of GB) can sit on a large external drive.
//
//	kj6ttn-personal            start (finds the data, starts the library, opens the browser)
//	kj6ttn-personal get        copy or update the library from a station, with a code from its Manager
//	kj6ttn-personal where      show or change where the data is
//
// Standard library only, so it builds for every system from one machine (see ../make-personal.sh).
package main

import (
	"bufio"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
)

const version = "2026-10-21"

// The data folder has the same layout as a server's data folder, so the same share code fills it:
//
//	<data>/kiwix/<shelf>/*.zim     the library, one folder per shelf
//	<data>/recovery-kit/...        the Recovery Kit
//	<data>/filebrowser/data/...    the shared files (Music, manuals ...)
//	<data>/KJ6TTN-DATA.txt         the marker that lets the program find the drive again
const marker = "KJ6TTN-DATA.txt"

type settings struct {
	Data string `json:"data"`
	Port int    `json:"port"`
}

func appDir() string {
	if d := os.Getenv("KJ6TTN_APP_DIR"); d != "" { // tests
		return d
	}
	exe, err := os.Executable()
	if err != nil {
		return "."
	}
	exe, _ = filepath.EvalSymlinks(exe)
	// the program lives in <app>/bin/<os>-<arch>/; the app folder is two levels up
	d := filepath.Dir(exe)
	if filepath.Base(filepath.Dir(d)) == "bin" {
		return filepath.Dir(filepath.Dir(d))
	}
	return d
}

func settingsPath() string { return filepath.Join(appDir(), "personal-settings.json") }

func loadSettings() settings {
	s := settings{Port: 8400}
	if b, err := os.ReadFile(settingsPath()); err == nil {
		_ = json.Unmarshal(b, &s)
	}
	if s.Port == 0 {
		s.Port = 8400
	}
	return s
}

func saveSettings(s settings) {
	b, _ := json.MarshalIndent(s, "", "  ")
	if err := os.WriteFile(settingsPath(), b, 0o644); err != nil {
		fmt.Println("   (could not save the settings next to the program:", err, ")")
	}
}

func isData(dir string) bool {
	if dir == "" {
		return false
	}
	if _, err := os.Stat(filepath.Join(dir, marker)); err == nil {
		return true
	}
	_, err := os.Stat(filepath.Join(dir, "kiwix"))
	return err == nil
}

// candidates: where a data folder may be.  The settings file first, then next to the program (a USB drive
// that holds both), then the top of every drive (a big external drive, whatever letter or name it got).
func candidates(s settings) []string {
	var out []string
	add := func(p string) {
		if p != "" {
			out = append(out, p)
		}
	}
	add(s.Data)
	add(filepath.Join(appDir(), "data"))
	add(filepath.Join(filepath.Dir(appDir()), "KJ6TTN-data"))
	var roots []string
	switch runtime.GOOS {
	case "windows":
		for c := 'D'; c <= 'Z'; c++ {
			roots = append(roots, string(c)+":\\")
		}
		roots = append(roots, "C:\\")
	case "darwin":
		roots, _ = filepath.Glob("/Volumes/*")
	default:
		for _, g := range []string{"/media/*/*", "/run/media/*/*", "/mnt/*", "/media/*"} {
			m, _ := filepath.Glob(g)
			roots = append(roots, m...)
		}
	}
	home, _ := os.UserHomeDir()
	if home != "" {
		roots = append(roots, home)
	}
	for _, r := range roots {
		add(filepath.Join(r, "KJ6TTN-data"))
		if m, _ := filepath.Glob(filepath.Join(r, "*", marker)); len(m) > 0 {
			for _, f := range m {
				add(filepath.Dir(f))
			}
		}
	}
	return out
}

func findData(s settings) string {
	for _, c := range candidates(s) {
		if isData(c) {
			return c
		}
	}
	return ""
}

var stdin = bufio.NewReader(os.Stdin) // one reader for every question (a new one each time would lose typed-ahead lines)

func ask(q, def string) string {
	if def != "" {
		fmt.Printf("%s [%s]: ", q, def)
	} else {
		fmt.Printf("%s: ", q)
	}
	line, err := stdin.ReadString('\n')
	line = strings.TrimSpace(line)
	if err != nil && line == "" {
		return def
	}
	if line == "" {
		return def
	}
	return line
}

func suggestedData() string {
	if d := filepath.Join(appDir(), "data"); writable(appDir()) {
		return d
	}
	home, _ := os.UserHomeDir()
	return filepath.Join(home, "KJ6TTN-data")
}

func writable(dir string) bool {
	f, err := os.CreateTemp(dir, ".kj6ttn-write-test-*")
	if err != nil {
		return false
	}
	name := f.Name()
	f.Close()
	os.Remove(name)
	return true
}

// chooseData asks where the data is (or should go), makes the folder and its marker, and saves the answer.
func chooseData(s *settings, mustExist bool) string {
	fmt.Println()
	fmt.Println("== Where is the library (the data folder)?")
	fmt.Println("   It can be next to this program (a USB drive that holds both) or on a big external drive,")
	fmt.Println("   for example E:\\KJ6TTN-data on Windows, /Volumes/MyDrive/KJ6TTN-data on a Mac,")
	fmt.Println("   /media/" + os.Getenv("USER") + "/MyDrive/KJ6TTN-data on Linux.")
	def := findData(*s)
	if def == "" {
		def = suggestedData()
	}
	for {
		d := ask("   Folder", def)
		d = filepath.Clean(strings.Trim(d, "\"'"))
		if mustExist && !isData(d) {
			fmt.Println("   No library there (no kiwix folder and no " + marker + "). Try again, or run 'get' first.")
			continue
		}
		if err := os.MkdirAll(d, 0o755); err != nil {
			fmt.Println("   Could not make that folder:", err)
			continue
		}
		_ = os.WriteFile(filepath.Join(d, marker), []byte("KJ6TTN personal edition data folder. Keep this file: it lets the program find this drive.\n"), 0o644)
		s.Data = d
		saveSettings(*s)
		fmt.Println("   Data folder:", d)
		return d
	}
}

func shelves(data string) []string {
	var out []string
	ents, _ := os.ReadDir(filepath.Join(data, "kiwix"))
	for _, e := range ents {
		if !e.IsDir() || strings.HasPrefix(e.Name(), ".") {
			continue
		}
		if z, _ := filepath.Glob(filepath.Join(data, "kiwix", e.Name(), "*.zim")); len(z) > 0 {
			out = append(out, e.Name())
		}
	}
	sort.Strings(out)
	return out
}

func usage() {
	fmt.Print(`KJ6TTN offline library, personal edition ` + version + `

  (no command)   start: find the data, start the library, open the browser
  get            copy or update the library from a station (a code from its Manager)
  where          show or change where the data is

Options:  --data FOLDER   --port 8400   --no-browser
`)
}

func main() {
	fs := flag.NewFlagSet("kj6ttn-personal", flag.ExitOnError)
	dataFlag := fs.String("data", "", "the data folder")
	portFlag := fs.Int("port", 0, "the port for the browser (default 8400)")
	noBrowser := fs.Bool("no-browser", false, "do not open the browser")
	args := os.Args[1:]
	cmd := ""
	if len(args) > 0 && !strings.HasPrefix(args[0], "-") {
		cmd, args = args[0], args[1:]
	}
	_ = fs.Parse(args)
	s := loadSettings()
	if *dataFlag != "" {
		s.Data = *dataFlag
	}
	if *portFlag != 0 {
		s.Port = *portFlag
	}
	var err error
	switch cmd {
	case "", "start":
		err = start(&s, !*noBrowser)
	case "get":
		err = get(&s)
	case "where":
		d := findData(s)
		if d != "" {
			fmt.Println("Data folder now:", d)
		}
		chooseData(&s, false)
	case "help", "-h", "--help":
		usage()
	default:
		usage()
		os.Exit(2)
	}
	if err != nil {
		fmt.Println()
		fmt.Println("STOPPED:", err)
		os.Exit(1)
	}
}
