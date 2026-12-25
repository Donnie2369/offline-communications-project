# Install settings: defaults, install questions and secrets

Every value that is different from one station to the next is listed here. Each one is one of:

- **Asked at install:** the installer asks; the answer is written to the station's own settings (`.env` and the Manager's data folder), never to this repository.
- **Secret:** made or typed at install, kept only on the station. Never in this repository.
- **Default:** ships with a sensible value that works for most stations; changeable later in the Manager or in `.env`.
- **Hard-coded today (KJ6TTN):** still written into the code or config for the first station. Each of these must become an install question or a default before the repository goes public. This is the work list.

Status: started 2026-10-19 while cleaning the code for GitHub. Add to it whenever a new site-specific value appears.

## 1. Asked at install

| Question | Example answer | Used for |
|---|---|---|
| Station call sign | KJ6TTN | Pat (Winlink) identity, radiogram preamble, ICS-309, page titles. **Not asked yet:** a new server shows KJ6TTN / LA CA as built-in examples until set on the Manager (noted 2026-10-21) |
| Place of origin for radiograms | Simi Valley CA | `RRI_ORIGIN_PLACE` / `PAT_ORIGIN_PLACE` |
| **Built (2026-10-20):** Time zone | America/Los_Angeles | `setup/setup.sh timezone` sets the clock and writes `STATION_TIMEZONE`; still to wire: Shelter Feed times, UTC/Local setting (`UPDATES_TIMEZONE`) |
| Site name and web address | kj6ttn.com | nginx `server_name`, captive page links, certificate, health checks |
| Does this site have its own public domain with a certificate? (yes/no) | yes (Cloudflare DNS) | yes: Let's Encrypt via Cloudflare DNS; no: kit certificate only (planned) plus plain http |
| **Built (2026-10-20/21):** Portable kit? (yes/no) | yes | `setup/setup.sh start` writes `KIT` and, for a kit, `COMPOSE_FILE=docker-compose.yml:docker-compose.kit.yml` |
| **Built (2026-10-21):** Kit network on LAN 2; which access point (`docs/ap/`: UniFi, Omada, other with VLANs, basic) and its controller | yes, UniFi, yes | `setup/setup.sh network`: the same addresses as the QTH ([KIT-NETWORK.md](KIT-NETWORK.md)); writes `KIT_*`, `COMPOSE_PROFILES`, `UNIFI_DB_PASS` |
| Network role | "This server is the router" (portable) / "Behind an existing router" (QTH, UniFi) | portable: the server runs DHCP, DNS, captive pop-up and firewall on its two ports; QTH: the router does |
| Server's address on the shelter network | 192.168.208.83 | shelter DNS answer, nginx, health checks, chrony allow list |
| Shelter (guest) network range | 192.168.212.0/22 | captive pop-up, nginx guest rules (`$shelter`) |
| Calls + Info network range (optional) | 192.168.216.0/22 | captive pop-up on the calling network, calling-speed watch |
| Router/controller address for the monitor (optional) | https://192.168.208.1 (UniFi) | System health network card |
| AREDN node LAN on site? (optional) | 10.10.69.128/27 | kit clock serves it; Pat mesh settings |
| **Built (2026-10-20; type 2026-10-21):** Weather station? (yes/no, then which type from `host/weewx/types/`) | yes, Davis Vantage Pro2 on /dev/ttyUSB0 | `setup/setup.sh weather` writes `WEATHER_STATION` (and `WEEWX_PORT`). no: Weather page unpublished, netwatch skips `/weather`, nginx and backups use `./data/weewx-none`. yes: keeps them; installing WeeWX itself is still a manual step |
| **Built (2026-10-20):** Unmetered internet right now? (yes/no) | yes | `setup/setup.sh internet` writes `INTERNET_UNMETERED`; yes offers Ubuntu's updates now; no skips big downloads |
| Weather radio dongle? (yes/no), state and county | CA, Ventura | NOAA card defaults (station picked from the NOAA list) |
| Library shelves to download | Medical, Emergency, Practical skills | sized to the disk; can be changed later in the Manager |
| Served agencies for the sign-in list | ACS, CERT, Police, Sheriff, Fire, Public Works | agency sign-in drop-down (Manager > Users) |
| Default Winlink address for served-agency forms | FORMSERVER | `PAT_DEFAULT_TO` |

## 2. Secrets (made or typed at install, never in this repository)

| Secret | How it is set |
|---|---|
| `SECRET_KEY` for the Manager and forms | generated at install (random 64 hex characters) |
| Admin and operator passwords | **Built (2026-10-20):** the Manager admin is typed at `setup.sh start` (8+ characters, stored as a hash in `winlink_forms/.env`); operators are added on the Manager's Users tab ([Guide A2](GUIDE.md#accounts-and-passwords)) |
| Website editor (Grav) account | **Built (2026-10-21):** typed at `setup.sh start`, saved as a bcrypt hash in `data/grav/user/accounts/` ([Guide A3](GUIDE.md#accounts-and-passwords)) |
| UniFi controller database passwords | **Built (2026-10-21):** made by `setup.sh network`, kept in `.env`; nobody types them |
| Winlink (Pat) account password | typed at install into Pat's own config (`data/pat`) |
| Cloudflare API token for certificates | typed at install if the site has a public domain (`data/certbot/cloudflare`) |
| YouTube Data API key (ZIM maker, optional) | typed in the Manager when wanted (`data/zim-maker/youtube_api_key`) |
| Grav admin account and security salt | made by Grav on first start |
| UniFi read-only monitor account (optional) | typed on the Manager's System tab |
| RRI agent token (optional) | `RRI_AGENT_TOKEN`, only for stations running the RRI agent |
| VARA licence, Winlink gateway PC settings | stay on the gateway PC; its backup zip goes into the Manager, never here |

## 3. Defaults (work for most stations)

| Setting | Default |
|---|---|
| Message reserve (space kept free for messages) | 50 GB or 5 % (`MESSAGE_RESERVE_GB`, `RECOVERY_RESERVE_GB`) |
| System backups kept | 5 (`BACKUP_KEEP`) |
| Device settings files kept | newest 3 per box |
| ZIM copies listed | last 5 (`ZIM_KEEP_JOBS`) |
| ZIM maker limits | 2 CPUs, 4 GB memory, 20 GB free space minimum |
| Captive pop-up release time | 12 hours (`CAPTIVE_RELEASE_HOURS`) |
| Agency sign-in lasts | `AGENCY_SIGNIN_HOURS` |
| Public message mode | single (switch to batch on the Public Messages tab) |
| Precedence | TEST W (set per event) |
| Send served-agency forms to Pat on save | on (`PAT_SEND_ON_SAVE=1`) |
| Sending messages | Pat (radio); USB stick hand-off is off |
| Temperature units / times shown | station's choice on the General tab (°F/°C, UTC/Local) |
| Health warnings | CPU 85 °C, certificate under 10 days |
| Clear out old records | off; 6 months when turned on |
| Kit clock time sources | NTS servers (Cloudflare, Netnod, PTB, System76, Ubuntu); serves only the station's own networks |
| Winlink gateway (if any) daily limit | 120 min normally, 240 min during an activation (`docs/SOP-winlink-gateway.md`) |

## 4. Hard-coded today for KJ6TTN (to turn into settings before going public)

| Where | What | Becomes |
|---|---|---|
| `docker-compose.yml` | `RRI_STATION_CALL=KJ6TTN`, `PAT_DEFAULT_SENDER="KJ6TTN"`, `RRI_ORIGIN_PLACE=LA CA` | install: call sign, place |
| `docker-compose.yml` | `NETWATCH_CHECK_HOST=kj6ttn.com`, `NETWATCH_DNS_SERVER=192.168.208.83:53`, `NETWATCH_UNIFI_URL=https://192.168.208.1` | install: site name, server address, router address |
| `docker-compose.yml` | `INFO_DOCS_FOLDERS` names (Repair Manuals, Ham Radio, Maps) | default, editable |
| `docker-compose.captive.yml` | `CAPTIVE_NETWORKS=192.168.212.0/22`, `CAPTIVE_SITE_URL=https://kj6ttn.com/` | install: shelter range, site name |
| `docker-compose.shelterdns.yml` | `SHELTER_DNS_ANSWER` / `BIND=192.168.208.83` | install: server address |
| `nginx/nginx.conf` | `kj6ttn.com`, `hamradiocomms.org`, `192.168.208.83`, `geo $shelter` 192.168.212.0/22, certificate paths | generated from the install answers |
| `host/chrony/chrony.conf` | allow 192.168.208.0/20, 192.168.211.0/24, 10.10.69.128/27 | generated from the network answers |
| `winlink_forms/noaa_view.py` | default station KWO37, California / Ventura | install: state and county |
| `site/grav-user/pages` | KJ6TTN wording, Simi Valley, links to kj6ttn.com | install: site name; pages edited per site |
| `site/info/clock` | map centred on Simi Valley for sunrise/sunset | install: place (latitude/longitude worked out from it) |
| `host/weewx/install-vantage.sh` | Vantage on /dev/ttyUSB0 at 19200 | install: weather station question (asked now; the script still reads its own port setting) |
| `winlink_forms_public/` | the older public copy of the forms app | retire (the Manager's own public form replaces it) |

## 5. Before the repository goes public (from the 2026-10-19 privacy check)
- Done 4 Nov 2026: the owner's name is out of code comments, docs and the `User-Agent` header sent to api.getpat.io (now `offline-comms/winlink_forms`).
- `recovery_kit/manifest.json` says some files come "From the owner's laptop". Make this generic.
- `winlink_forms/offline/RRI Welfare Radiogram Batch File Creator v3.1.html` is a third-party RRI tool containing RRI's published contact details. Confirm its licence allows passing it on, or download it at install instead.
- `kiwix-zim-updater/` is GPL-2.0, which affects the choice of licence for the whole repository.

## Notes
- The installer writes answers to `winlink_forms/.env` (see `.env.example`) and to the Manager's data folder, which the System backup carries. A rebuilt station restores them from its backup instead of asking again.
- The QTH and portable builds are the same code. Only the answers differ.
