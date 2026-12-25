package main

// The music and manuals lists the info pages read (/info/data/music-index.json, docs-index.json).
// The same lists a station's library helper writes (winlink_forms/info_index.py), made here from the
// shared files on the data drive.

import (
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

var trackNo = regexp.MustCompile(`^\s*(?:\d{1,2}-\d{1,3}[\s._-]+|\d{1,3}[\s._-]+)`)

func skipName(n string) bool { return strings.HasPrefix(n, ".") }

func songTitle(f string) string {
	base := strings.TrimSuffix(f, filepath.Ext(f))
	t := strings.TrimSpace(trackNo.ReplaceAllString(base, ""))
	if t == "" {
		return base
	}
	return t
}

func lowerSort(s []string) {
	sort.Slice(s, func(i, j int) bool { return strings.ToLower(s[i]) < strings.ToLower(s[j]) })
}

func cover(names []string) interface{} {
	var pics []string
	for _, n := range names {
		l := strings.ToLower(n)
		if !skipName(n) && (strings.HasSuffix(l, ".jpg") || strings.HasSuffix(l, ".jpeg") || strings.HasSuffix(l, ".png")) {
			pics = append(pics, n)
		}
	}
	if len(pics) == 0 {
		return nil
	}
	for _, want := range []string{"folder.jpg", "cover.jpg", "front.jpg", "albumartsmall.jpg", "folder.png", "cover.png"} {
		for _, p := range pics {
			if strings.ToLower(p) == want {
				return p
			}
		}
	}
	var small []string
	for _, p := range pics {
		if strings.HasSuffix(strings.ToLower(p), "_small.jpg") {
			small = append(small, p)
		}
	}
	if len(small) > 0 {
		pics = small
	}
	lowerSort(pics)
	return pics[0]
}

func listDir(p string) (dirs, files []string) {
	ents, err := os.ReadDir(p)
	if err != nil {
		return
	}
	for _, e := range ents {
		if skipName(e.Name()) || e.Type()&os.ModeSymlink != 0 {
			continue
		}
		if e.IsDir() {
			dirs = append(dirs, e.Name())
		} else {
			files = append(files, e.Name())
		}
	}
	lowerSort(dirs)
	lowerSort(files)
	return
}

func scanMusic(root string) map[string]interface{} {
	artists := []interface{}{}
	songs, albumsN := 0, 0
	adirs, _ := listDir(root)
	for _, artist := range adirs {
		var albums []interface{}
		var walk func(rel string)
		walk = func(rel string) {
			dirs, files := listDir(filepath.Join(root, artist, rel))
			var tracks []interface{}
			for _, f := range files {
				l := strings.ToLower(f)
				if strings.HasSuffix(l, ".mp3") || strings.HasSuffix(l, ".m4a") {
					tracks = append(tracks, map[string]string{"t": songTitle(f), "f": f})
				}
			}
			if len(tracks) > 0 {
				name, path := "Songs", artist
				if rel != "" {
					name = strings.ReplaceAll(rel, "/", " / ")
					path = artist + "/" + rel
				}
				albums = append(albums, map[string]interface{}{"name": name, "path": path, "cover": cover(files), "tracks": tracks})
				songs += len(tracks)
			}
			for _, d := range dirs {
				if rel == "" {
					walk(d)
				} else {
					walk(rel + "/" + d)
				}
			}
		}
		walk("")
		if len(albums) > 0 {
			artists = append(artists, map[string]interface{}{"name": artist, "albums": albums})
			albumsN += len(albums)
		}
	}
	return map[string]interface{}{"artists": artists, "songs": songs, "albums": albumsN,
		"generated": time.Now().UTC().Format("2006-01-02T15:04:05Z")}
}

var docTypes = map[string]string{".pdf": "pdf", ".txt": "text", ".jpg": "picture", ".jpeg": "picture", ".png": "picture"}

const minPicture = 30 * 1000

type docNode struct {
	Name  string                   `json:"name"`
	Files []map[string]interface{} `json:"files"`
	Dirs  []*docNode               `json:"dirs"`
}

func docTree(base, rel string) *docNode {
	p := base
	if rel != "" {
		p = filepath.Join(base, filepath.FromSlash(rel))
	}
	dirs, names := listDir(p)
	node := &docNode{Name: filepath.Base(rel), Files: []map[string]interface{}{}, Dirs: []*docNode{}}
	if rel == "" {
		node.Name = ""
	}
	for _, d := range dirs {
		r := d
		if rel != "" {
			r = rel + "/" + d
		}
		if sub := docTree(base, r); sub != nil {
			node.Dirs = append(node.Dirs, sub)
		}
	}
	for _, n := range names {
		kind := docTypes[strings.ToLower(filepath.Ext(n))]
		if kind == "" {
			continue
		}
		st, err := os.Stat(filepath.Join(p, n))
		if err != nil || (kind == "picture" && st.Size() < minPicture) {
			continue
		}
		r := n
		if rel != "" {
			r = rel + "/" + n
		}
		node.Files = append(node.Files, map[string]interface{}{"n": strings.TrimSuffix(n, filepath.Ext(n)), "p": r, "t": kind, "s": st.Size()})
	}
	if len(node.Files) == 0 && len(node.Dirs) == 0 {
		return nil
	}
	sort.SliceStable(node.Files, func(i, j int) bool {
		pi, pj := node.Files[i]["t"] == "picture", node.Files[j]["t"] == "picture"
		if pi != pj {
			return !pi
		}
		return strings.ToLower(node.Files[i]["n"].(string)) < strings.ToLower(node.Files[j]["n"].(string))
	})
	for len(node.Files) == 0 && len(node.Dirs) == 1 && node.Name != "" {
		child := node.Dirs[0]
		node = &docNode{Name: node.Name + " / " + child.Name, Files: child.Files, Dirs: child.Dirs}
	}
	return node
}

type section struct{ folder, label string }

func discoverSections(root string) []section {
	var out []section
	dirs, _ := listDir(root)
	for _, d := range dirs {
		b, err := os.ReadFile(filepath.Join(root, d, ".shelter-section"))
		if err != nil {
			continue
		}
		label := strings.TrimSpace(strings.SplitN(string(b), "\n", 2)[0])
		if len(label) > 40 {
			label = label[:40]
		}
		if label == "" {
			label = d
		}
		out = append(out, section{d, label})
	}
	return out
}

func scanDocs(root string, secs []section) map[string]interface{} {
	tabs := []interface{}{}
	total := 0
	for _, s := range secs {
		tree := docTree(filepath.Join(root, s.folder), "")
		for tree != nil && len(tree.Files) == 0 && len(tree.Dirs) == 1 {
			c := tree.Dirs[0]
			tree = &docNode{Name: "", Files: c.Files, Dirs: c.Dirs}
		}
		count := 0
		stack := []*docNode{}
		if tree != nil {
			stack = append(stack, tree)
		}
		for len(stack) > 0 {
			t := stack[len(stack)-1]
			stack = stack[:len(stack)-1]
			count += len(t.Files)
			stack = append(stack, t.Dirs...)
		}
		total += count
		var tv interface{}
		if tree != nil {
			tv = tree
		}
		tabs = append(tabs, map[string]interface{}{"folder": s.folder, "label": s.label, "count": count, "tree": tv})
	}
	return map[string]interface{}{"tabs": tabs, "documents": total, "generated": time.Now().UTC().Format("2006-01-02T15:04:05Z")}
}
