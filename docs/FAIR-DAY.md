# Event day recorder (built for the 24 Oct 2026 street fair)

One line a minute of **counts only**, for a day, so a public event can be studied afterwards. Runs on the
gobox; the ops laptop copies a one-page summary each minute so the project team can watch over Starlink.

## What it records each minute

| Area | Figures | From |
|---|---|---|
| People | devices on each kit network, new devices, device kinds (Apple, Android, Windows...) | the kit's DHCP leases |
| Welcome pop-up | phones asking, pop-ups shown, Continue tapped | nginx |
| Site | requests by area (library, forms, info...), by network, by browser kind; median and 95th-percentile response time; server errors; different visitors | nginx (`log_format fairlog`) |
| Data | bytes in and out on each kit network and on the internet port | the server's network interfaces |
| Server | processor %, hottest temperature, memory, disk, open connections | /proc, /sys |
| Internet | up or down, loss, delay to 1.1.1.1 | ping |
| Access point | clients per radio, channel busy %, satisfaction, client signal (median, weakest), clients per Wi-Fi name | the kit's UniFi controller, view-only account |
| Health | netwatch problems, containers stopped, unhealthy or restarted | netwatch, Docker |
| Notes | anything typed with `note` (12 V readings, observations) | the operator |

**Privacy:** no names, form contents or addresses are written. Devices are counted by a scrambled ID made
with a random key that exists only while recording; `stop` deletes the key, the IDs and nginx's short-lived
request lines. Nothing personal leaves the gobox: the laptop's summary is counts only.

## Install (once, on the gobox)

```
cd ~ && tar xzf fairday-20261022b.tar.gz && bash ~/fairday-20261022b/install.sh
```
Asks for the sudo password once. nginx restarts once (a few seconds). Ends with a 1-minute self test; recording is
off afterwards. Undo: `~/fairday-20261022b/UNDO.txt`.

**Access point figures** (do this before the day):
1. Gobox UniFi controller (`https://192.168.223.1:8443`) → Settings → Admins & Users → Create admin: name
   `fairlog`, local access only, role **View Only**.
2. `sudo kj6ttn-fairlog set-unifi` (asks the name and password; stored root-only in `/etc/kj6ttn/`). It tests
   the account straight away.

## On the day

| When | Command |
|---|---|
| Morning, once the kit is up | `sudo kj6ttn-fairlog start` (stops itself at 23:59; `--until 18:30` for another time) |
| Any time | `kj6ttn-fairlog status` |
| Power readings, observations | `sudo kj6ttn-fairlog note "12.8 V 3.1 A, 4 people at the table"` |
| Report so far | `sudo kj6ttn-fairlog report` then on the ops laptop `http://192.168.208.83/fairlog/report.html` |
| End | `sudo kj6ttn-fairlog stop` then `sudo kj6ttn-fairlog report` |

Files: `data/fairlog/<day>.jsonl` (the minutes), `data/fairlog/report-<day>.html`, `data/fairlog/notes.jsonl`.

## The ops laptop (for the project team to watch)

1. Laptop on the **KJ6TTN GoBox Ops** Wi-Fi (or a cable on the kit switch), plugged in, chat app open and
   linked to the chat.
2. Run `Server Project\fair-day\fair-day-watch.ps1` (right-click → Run with PowerShell). It fetches
   `http://192.168.208.83/fairlog/latest.json` every minute into `Server Project\fair-day\` and keeps the
   laptop awake while its window is open.
3. The project team checks that folder every 15 minutes and messages only if something needs attention, plus a short
   note each hour.

**Live view (added 22 Oct):** `http://192.168.208.83/fairlog/live.html` on the ops laptop or a phone on the Ops
Wi-Fi. It shows phones per network and per Wi-Fi name, downloading now (Mbit/s per network), the Calls
network's traffic, website speed and errors, the pop-up, gobox health, the access point's radios (busy %) and
the latest notes. It refreshes every 30 seconds from `latest.json`. One file, no program:
```
sudo install -m 644 ~/live.html ~/docker/auxcomm/data/info/.fairlog/live.html
```
To remove it, delete that file.

`/fairlog/` answers only the ops and devices networks; the public Wi-Fi gets 403.

## Files in the repository

- `host/fairlog/kj6ttn-fairlog`: the recorder (Python standard library).
- `host/fairlog/systemd/`: the every-minute timer (does nothing while recording is off).
- `host/fairlog/nginx-fairlog.conf`, `nginx-fairlog-location.conf`: the nginx lines (also in `nginx/nginx.conf`).
- `host/fairlog/laptop/fair-day-watch.ps1`: the laptop script.
- `host/fairlog/tests/test_fairlog.py`: tests with stand-ins (leases, /proc, Docker, nginx, a UniFi controller).
