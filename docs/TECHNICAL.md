# Technical notes

The code-level companion to [GUIDE.md](GUIDE.md): what runs, where its data is, how a request travels, and how
the pieces are tested and installed. Written 21 Oct 2026. The services table is generated from
`docker-compose.yml` and `docker-compose.kit.yml`.

## Layout

| Folder | What |
|---|---|
| `docker-compose.yml` | every service (the QTH and the kit share it) |
| `docker-compose.kit.yml` | kit additions: kit address ranges for the pop-up and health checks, certbot off, `kit-dns`, the optional UniFi controller |
| `winlink_forms/` | the forms program (Flask): public form, agency forms, the Manager, the welcome pop-up, many helpers (same image, different commands) |
| `winlink_forms_public/` | the older public forms program |
| `nginx/nginx.conf` | the web server (in use as `data/nginx/nginx.conf`) |
| `site/grav-user`, `site/info` | website pages and the info pages (in use under `data/`) |
| `backup/`, `recovery_kit/`, `netwatch/`, `noaa/`, `media/`, `usb_handoff/` | helpers with their own images |
| `hub/` | the check-in hub: a Cloudflare Worker + D1 database, not part of a station (tests: `node --test test/*.test.mjs`) |
| `setup/` | install: `get-server.sh`, `setup.sh` (stages), `import-data.sh` (seed drive), `pull-data.py` (network), `kit_network.py`, `make-kit-settings.sh`, `make-install-kit.py`, `health-check.sh` |
| `host/` | files for Ubuntu itself (USB auto-mount rule, WeeWX) |
| `docs/` | these documents; `docs/tools` makes the pictures |
| `data/` (not in the repository) | everything the station built up: the library, File Browser, the Recovery Kit, messages, settings, certificates |

## Services

| Service (container) | Image / built from | Data it uses | Notes |
|---|---|---|---|
| grav (grav) | `dsavell/grav:admin` | `./data/grav/backup`, `./data/grav/logs`, `./data/grav/user` |  |
| kiwix-shelf-* (10 shelves) (kiwix_shelf_government) | `ghcr.io/kiwix/kiwix-serve:3.8.2` | `./data/kiwix/government` | one per shelf: government, medical, self-reliance, reference, learning, entertainment, videos, faith, tech, stackoverflow |
| filebrowser (filebrowser) | `hurlenko/filebrowser:v2.63.23` | `./data/filebrowser/data`, `./data/filebrowser/settings.json`, `./data/filebrowser/filebrowser.db` |  |
| forms (winlink-forms) | built: `winlink_forms/` | `./data/forms/submissions`, `./data/forms/Standard_Templates`, `./data/pat` |  |
| forms_public (winlink-forms-public) | built: `winlink_forms_public/` | `./data/forms-public/submissions`, `./data/forms-public/Standard_Templates` |  |
| library_helper (library-helper) | built: `winlink_forms/` | `./data/kiwix`, `./data/filebrowser/data`, `./data/info/data` |  |
| zim_maker (zim-maker) | built: `winlink_forms/` | `./data/kiwix`, `./data/forms/submissions`, `./data/zim-maker` |  |
| cert_helper (cert-helper) | built: `winlink_forms/` | `./data/forms/submissions` |  |
| usb_handoff (usb-handoff) | built: `usb_handoff/` | `./data/forms/submissions` |  |
| backup_helper (backup-helper) | built: `backup/` | `./data/forms/submissions` |  |
| recovery_helper (recovery-helper) | built: `recovery_kit/` | `./data/recovery-kit`, `./data/forms/submissions` |  |
| noaa (noaa) | built: `noaa/` | `./data/forms/submissions/manager/noaa` |  |
| media (media) | built: `media/` | `./data/forms/submissions/manager/media`, `./data/info/media` |  |
| netwatch (netwatch) | built: `netwatch/` | `./data/netwatch`, `./data/forms/submissions` |  |
| captive (captive) | built: `winlink_forms/` | `./data/forms/submissions` |  |
| pat (pat) | `docker.io/la5nta/pat:1.1.0` | `./data/pat` |  |
| certbot (certbot) | `certbot/dns-cloudflare:v5.11.0` | `./data/letsencrypt`, `./data/certbot/cloudflare` |  |
| translate (translate) | built: `media/` | `./data/forms/submissions/manager/media/models` |  |
| libretranslate (libretranslate) | `libretranslate/libretranslate:v1.10.0` | - | profile: translator |
| nginx (nginx) | `nginx:1.31-alpine` | `./data/nginx/httproot`, `./data/nginx/nginx.conf`, `./data/nginx/.htpasswd` |  |
| kit_dns (kit-dns) | built: `winlink_forms/` | - | kit only (docker-compose.kit.yml), profile: kitnet |
| unifi-db (unifi-db) | `mongo:7.0` | `./data/unifi/db`, `./setup/unifi/init-mongo.sh` | kit only (docker-compose.kit.yml), profile: unifi |
| unifi (unifi) | `lscr.io/linuxserver/unifi-network-application:10.6.109-ls158` | `./data/unifi/config` | kit only (docker-compose.kit.yml), profile: unifi |

## How a request travels

nginx (ports 80/443) is the only door. By path:

| Path | Goes to | Notes |
|---|---|---|
| `/` and site pages | `grav` | the website |
| `/info/` | files in `data/info` | plain pages; `/info/noaa/` and `/info/translate/` talk to `noaa` and `translate` |
| `/resources/<shelf>/` | `kiwix-shelf-<shelf>` | the library; old shelf addresses are redirected (maps at the top of nginx.conf) |
| `/forms/` | `forms` (gunicorn, 4 workers × 4 threads) | public form `/forms/send`, agency forms, the Manager `/forms/manager`, sign-in `/forms/login` (rate limited) |
| `/pat/` | `pat` | only after `/forms/auth/pat` says the visitor is signed in to the Manager (auth_request) |
| `/filebrowser/` | `filebrowser` | its own accounts |
| `/recovery/` | files in `data/recovery-kit` | read only, open; never this server's Docker images or `server-files.tar.gz` |
| `/share/<part>/` | files (library, File Browser, Recovery Kit, Docker images) | only after `/forms/auth/share` accepts the code (auth_request, header `X-Share-Code`) |
| `/captive/`, phones' internet checks | `captive` | the welcome pop-up, only for the public information networks |

**The walled garden:** maps at the top of nginx.conf mark the public Wi-Fi ranges. From there, operator paths (`/forms` except the public form and agency pages, `/pat`, `/filebrowser` ...) are refused. Names that aren't ours go to the home page. Old phones stay on plain http, but sign-in pages always use https.

## Website (Grav)

`dsavell/grav:admin`. User folder `data/grav/user` (pages, theme, plugins, accounts). The repository keeps pages and settings in `site/grav-user`; the theme and plugins come from a station (`setup/make-kit-settings.sh`) or Grav's own installer. Admin at `/admin` (its own accounts; never copied to a kit).

## Information pages

Static files (`site/info` → `data/info`). Data lists (`data/info/data/*.json`: manuals, music) are written by `library_helper` every 10 minutes. `js/compat.js` keeps very old phones working.

## Forms program

`winlink_forms/app.py` plus one module per feature (blueprints).
- **Accounts:** Manager accounts come from `winlink_forms/.env` (`ADMIN_PASSWORD_HASH`, `OPERATOR_...`; hashes only, single-quoted because of the `$` signs) plus the Users tab (`manager_users.py`). `SECRET_KEY` signs the sessions.
- **Public single messages:** follow the installed **RRI Welfare Radiogram** exactly (`welfare` modules, `rri_regions.py`). Batches use Steve's BPQ format (`rri_batch.py`).
- **Pat:** messages go to Pat's outbox (`PAT_BASE_URL`), addressed to FORMSERVER.
- **Winlink forms library:** `forms_versions.py`: whole-library updates, 3 kept, revert, change lists.
- **Records:** `data/forms/submissions` (records, logs, Manager settings under `manager/`). Evacuee data, so never copied to a kit or upstream.
- **Tests:** `winlink_forms/tests/test_*.py`. Each runs on its own (`python3 tests/<file>` from `winlink_forms/`) on a temporary copy.
- **Install logs and reports:** `setup.sh` writes `~/kj6ttn-setup-logs/setup-<date-time>.log` (mode 600): every `say`/`note` line, each question and answer (passwords only as "a password"), and each `busy` step's result with a failure's last 20 lines. `setup.sh report` bundles the logs, health check, versions, hardware, setting names (no values), container states and failed containers' last lines into `report-<host>-<date>.txt`, scrubbed of hashes, long hex keys, share codes and password lines, and changes nothing.
- **Hardware by type:** one file per weather station in `host/weewx/types/` (`name:`, `port:`, `driver:`, `steps:`, `check:`) and one page per access point in `docs/ap/` (`name:` line). setup lists them by number; a new model is a new file. The Omada controller is `docker-compose.kit.yml` profile `omada` (not yet tried on hardware); the kit's DHCP gives option 138 for it.
- **Installer test:** `bash setup/tests/test_setup.sh` walks every `setup.sh` stage in a throwaway copy, with no sudo and a stand-in for Docker. It checks the files, settings and accounts each stage makes, that a password question with no keyboard gives up instead of hanging, and that every install script passes `bash -n` and shellcheck. Run it before any change to `setup/` goes to a server.

## Library (Kiwix)

Ten `kiwix-serve` containers, one per shelf (`data/kiwix/<shelf>/*.zim`), each with `--urlRootLocation resources/<shelf>`. `library_helper` adds and updates books and restarts a shelf when a book arrives. `zim_maker` makes books from websites or YouTube.

## Weather radio

The `noaa` container: an RTL-SDR dongle (`/dev/bus/usb`, rtl_fm), or a list of internet streams. One encoder shared by every listener. Settings in `data/forms/submissions/manager/noaa`.

## Translator

`translate` (the page's service, also whisper speech to text) and `libretranslate` (profile `translator`; language models in the `lt_models` volume; 10 languages loaded). Both limited to 2 processor cores.

## Welcome pop-up

`captive` answers the phones' internet checks (Apple, Google, Microsoft paths) for the networks in `CAPTIVE_NETWORKS`. Everyone else is told "connected". A phone's tap is remembered for 12 hours (`data/forms/submissions/manager/captive`). The information Wi-Fi's name service answers every name with the server: `winlink_forms/shelter_dns.py`, running as `shelter-dns` (QTH) or `kit-dns` (kit). It answers A records only, and other record types empty and at once, so phones don't wait.

## Share with a new server

- `share_view.py`: codes (12 characters, SHA-256 fingerprint only, 1/3/7 days, max 5 in use, 10 wrong tries per address → 10 minutes out).
- `/forms/auth/share` is nginx's check. `/forms/share/hello` and `/forms/share/list/<part>` give the file list (size, time, path, hidden files included, ending `# end <count>`).
- **Docker images:** `image_scan.py` reads every layer and the image settings, and refuses `.env`, `.htpasswd`, certificate keys, File Browser's database, saved messages, the certbot token, and ENV values named like a password, secret, token or key. Results are cached by size and time; nginx asks again per file (`X-Original-URI`).
- **Client:** `setup/pull-data.py` resumes a cut file (`.part` + Range), checks every file by size, and logs to `data/import-data.log`.

## Recovery Kit

`recovery_helper` reads `recovery_kit/manifest.json` (items by method: github, index, sourceforge, mirror, debmirror, docker_save, manual ...), keeps the newest version plus one older, writes SHA256SUMS, and makes the front page. Its state: `data/forms/submissions/manager/recovery`. The item **Install a new server** is filled by update packages from `setup/make-install-kit.py`.

## Pat

`la5nta/pat`, config in `data/pat` (holds the Winlink password: private, never copied to a kit). Listens on 127.0.0.1:8080 (web, reached through nginx) and 8774 (telnet P2P). Main station: 127.0.0.1 unless `PAT_P2P_BIND` is set (the QTH: the AREDN node via the UniFi firewall). Kit: all addresses (`docker-compose.kit.yml`), limited by the kit firewall to Ops and the devices network, refused from LAN 1.

## Kit network

`setup/kit_network.py` writes the netplan VLANs, dnsmasq (DHCP; names), the firewall (iptables chains `KJ6TTN-IN`, `KJ6TTN-FWD` hooked into `INPUT`, `DOCKER-USER` and `FORWARD`, plus NAT `KJ6TTN-NAT`) and the systemd units. It also swaps the kit's addresses into a station's nginx.conf (`nginx` command). Details and undo: [KIT-NETWORK.md](KIT-NETWORK.md).

## Install and update packages

- **New server:** `get-server.sh` → `setup.sh` stages:
  - internet, timezone, name, storage, docker;
  - content (`import-data.sh` or `pull-data.py`);
  - weather, **start**, **network**.

  Every stage can be run again. A note in the home folder carries setup on after a restart, sign-out or power cut.
- **Updates to a running station:** a package `<name>-<date>.tar.gz` with `install.sh`. It:
  - checks first (`git apply --check` of `changes.diff` against the station's files; the station's own lines are kept);
  - backs up what it changes and writes `UNDO.txt`;
  - rebuilds only the affected services (never `--remove-orphans`), reloads nginx, and runs the checks and tests inside the container.
- **Slow steps show they are working:** `setup/progress.sh` gives `busy "label" SECONDS command…`.
  - On screen: one moving line with a spinner, the time so far and the usual time ("usually about 2 min"). Past twice the usual time it says "taking longer than usual, still working".
  - Into a log (nohup): a start line, a line each minute, and the finish line.
  - The step's own output is kept aside and shown only if it fails.
  - `busy_sudo` asks for the sudo password first, so the question is never hidden behind the moving line.
  - Used for image loads (per image, estimate from its size), downloads and builds, starting containers, the start-up pause and packing kit settings. New packages' `install.sh` files use it too.
- **Health:** `setup/health-check.sh` and the Manager's System health card (`netwatch`).
