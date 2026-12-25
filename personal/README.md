# Personal edition (one computer, its own browser only)

The library, info pages, Recovery Kit and shared files on one Windows, Mac or Linux computer, at
`http://127.0.0.1:8400/` (never the network). It runs from a folder or a USB drive and installs nothing;
the data can be on a big external drive. User instructions: [START-HERE.txt](START-HERE.txt).

Built 21 Oct 2026; **not yet tried on real Windows or Mac computers** (planned after the street fair).

| Path | What it is |
|---|---|
| `src/` | The program (Go, standard library only): `main.go` finding the data drive and settings, `serve.go` the web side, `get.go` copying from a station, `index.go` the music and manuals lists, tests |
| `launchers/` | The double-click files: `Start (...)` and `Get or update the library (...)` for Windows (.bat), Mac (.command) and Linux (.sh) |
| `START-HERE.txt` | The user's instructions, copied to the top of the package |
| `make-personal.sh` | Builds `KJ6TTN-Personal-<date>.zip`: the program for 6 systems, the info pages, the launchers, and optionally kiwix-serve from a Recovery Kit folder |

How it works:
- **Data folder:** the same layout as a server's `data/` (`kiwix/<shelf>/*.zim`, `recovery-kit/`, `filebrowser/data/`), so the same share code fills it. It is found again through `KJ6TTN-DATA.txt` at its top. Search order: `personal-settings.json`, `./data`, `../KJ6TTN-data`, the top of every drive (Windows D:-Z: and C:, `/Volumes/*` on a Mac, `/media`, `/run/media` and `/mnt` on Linux), and the home folder.
- **Library:** one `kiwix-serve` per shelf on a free 127.0.0.1 port with `--urlRootLocation=/resources/<shelf>`, behind the program's own web server. The info pages' links work unchanged. A link to a book on another shelf (or another month's copy) is redirected, as the station's nginx does.
- **kiwix-serve** comes from `kiwix/<os>-<arch>/`, or from the computer if installed. `get` brings the newest one for all 6 systems from the station's Recovery Kit (item `kiwix-tools`; macOS added 21 Oct).
- **Copying (`get`):** the station's share protocol (hello, file lists ending in `# end`, files with Range, resume from `.part`, size check). It picks shelves with their sizes against the free space, and optionally copies the Recovery Kit and shared files. A 403 is reported, not retried.
- **Not included:** the Manager and forms, Pat, NOAA, the translator, the welcome pop-up; those addresses show "Not in the personal edition".

Test: `cd personal/src && go test ./...`. It uses a stand-in station (get end to end, including a resumed file and the kiwix-serve unpacking), checks every web address, and starts and stops shelves with a stand-in kiwix-serve.

Build: `bash personal/make-personal.sh [--kiwix-from <Recovery Kit kiwix-tools folder>] [--out DIR]` (needs Go).
