# Welcome pop-up for the shelter Wi-Fi

Written 2026-10-11. Local copy only; nothing here is on the server or the gateway yet.

## What it is for

The shelter Wi-Fi ("WiFi Server Access Only") gives evacuees the server and no internet. Phones dislike that. When a phone joins any Wi-Fi it quietly asks its maker "is there internet here?" by fetching one small fixed address. With no internet the check fails, and the phone treats the Wi-Fi as broken: it stays stuck in the sign-in window, asks whether to "continue without internet", and browses slowly afterwards.

Tested on 2026-10-11 with UniFi's own hotspot portal: the page popped up, but after Enter the iPhone stayed in the sign-in window, then offered "continue without internet", and the site loaded slowly or not at all in Safari. UniFi's portal is built for networks that give internet after sign-in, so it has no answer for this.

This program answers the phones' checks from the server instead:

1. A phone that has just joined gets the welcome page in place of the answer it expected. Phones show that in a pop-up by themselves.
2. The person taps the one button.
3. From then on the phone gets the answer it expects, marks the Wi-Fi as working, and stops complaining.

It needs no internet, so it also suits the Raspberry Pi version.

## The pieces

| Piece | Where | What it does |
|---|---|---|
| `captive_portal.py` | `winlink_forms/` | The program. Runs as its own service, `captive`, from the same image as the forms. |
| `templates/captive/welcome.html`, `connected.html` | `winlink_forms/` | The two pages. Each is one self-contained file. |
| `captive` service | `docker-compose.yml`, and alone in `docker-compose.captive.yml` | Starts the program on port 5080 inside Docker. No port on the server itself. |
| Catch-all on port 80, and `/captive/` | `data/nginx/nginx.conf` | Passes the phones' checks to the program. If the program is not running, every phone is told "connected" so nobody is stuck. |
| Local name records | UniFi gateway | Point the phones' check addresses at the server. Not created yet. |

Originals kept beside the changed files: `nginx.conf.bak-before-captive-20261011`, `docker-compose.yml.bak-before-captive-20261011`.

## Who sees the pop-up

Only devices whose address is in `CAPTIVE_NETWORKS` (set in the compose file, now `192.168.212.0/22`, the shelter Wi-Fi). Every other network is always told "connected" and never sees it. If the shelter Wi-Fi range is ever changed on the gateway, change this to match.

A tap on the button lasts `CAPTIVE_RELEASE_HOURS` (12). The program remembers the phone's network address and the time, nothing else, in `submissions/manager/captive/released.json`, so a restart does not bring the pop-up back for everyone.

## Changing the words, or switching it off

Put a file named `settings.json` in the data folder `submissions/manager/captive/`. It is read on every request; no restart. Any of these, all optional:

```json
{
  "mode": "welcome",
  "title": "Shelter Information",
  "message": "This Wi-Fi gives you shelter information and lets you send a message to family. It does not give internet access.",
  "button": "Continue",
  "connected_title": "You are connected",
  "connected_message": "You can now open the shelter page.",
  "site_label": "Open the shelter page",
  "site_url": "https://kj6ttn.com/",
  "site_name": "kj6ttn.com"
}
```

`"mode": "pass"` switches the pop-up off: every phone is told "connected" at once and joins silently. A card for this in the Manager page is not built yet.

## Checking it

`https://kj6ttn.com/captive/status` shows what the program makes of the device asking: its address, whether it is on the shelter Wi-Fi, whether it has tapped the button.

## Putting it on the server (not done)

Needs the owner's go-ahead. The server must be able to build the image, which it can do offline as long as the forms image was built there before.

Pop-up alone, without the rest of the new forms work:

1. Upload into `/home/kj6ttn/docker/auxcomm/` on the server: `winlink_forms/captive_portal.py`, the folder `winlink_forms/templates/captive/`, `docker-compose.captive.yml`, and `data/nginx/nginx.conf` (keep the server's copy first: `cp data/nginx/nginx.conf data/nginx/nginx.conf.bak-before-captive`).
2. `cd ~/docker/auxcomm`
3. `docker compose -f docker-compose.yml -f docker-compose.captive.yml build captive`
4. `docker compose -f docker-compose.yml -f docker-compose.captive.yml up -d captive`
5. `docker exec nginx grep -c captive /etc/nginx/conf.d/default.conf` must print a number above 0. If it prints 0 the web server is still looking at the old file; stop and say so.
6. `docker exec nginx nginx -t` must end with "test is successful". If not, stop: the site keeps running on the old settings until a reload.
7. `docker exec nginx nginx -s reload`
8. From the laptop open `https://kj6ttn.com/captive/status`. The site itself should look unchanged.

If `docker compose` is "not found", the server has the older spelling: use `docker-compose` with a hyphen in steps 3 and 4.

To undo: put the kept `nginx.conf` back, run steps 6 and 7 again, and `docker stop captive`.

With the full upload of the new forms work, the `captive` service is already in `docker-compose.yml` and the extra file is not needed.

## Gateway changes (not done)

After the server part is working. Take a fresh UniFi backup first.

1. **Local name records** (Settings > Policy Engine > DNS Records, the same place `kj6ttn.com` is defined). One Host (A) record each, all pointing at `192.168.208.83`:
   - `captive.apple.com` (iPhone, iPad, Mac)
   - `connectivitycheck.gstatic.com` and `connectivitycheck.android.com` (Android)
   - `www.msftconnecttest.com` (Windows)
   - `detectportal.firefox.com` (Firefox)
2. **Let the Wi-Fi calling network reach the server on port 80.** These records apply to every network on the gateway. "WiFi Calling Access" is isolated and cannot reach the server today, so its phones' checks would fail and they would wrongly decide that Wi-Fi has no internet. One firewall rule: allow WiFi Internet Access (192.168.6.0/24) to 192.168.208.83, TCP port 80. Do this in the same sitting as step 1.
3. **Switch "WiFi Server Access Only" from Hotspot to Standard** (Settings > WiFi > that name > Application). This takes UniFi's portal out of the way. Leave it open, with client isolation on.
4. Test with an iPhone and an Android, on each access point in turn.

To undo: set the Wi-Fi back to Hotspot and delete the records and the rule.

Side effect to know: on every network, staff included, phones are now told "connected" by the server even when the kit has no internet. They will not warn about a dead internet link.

## What to expect on the phones

- iPhone: pop-up with the welcome page, tap Continue, the top-right button turns to Done, tap it. Safari then works normally. Expected to be clean; not yet tried on a real phone.
- Android: "Sign in to network" shows the welcome page; after Continue the window closes by itself. Android also makes a second, secure check that cannot be answered locally, so it will probably say the network has no internet and ask once whether to stay connected. A line on the printed sign covers it.
- The pop-up cannot open the phone's normal browser. The second page tells the person to open it and type the address. A QR code on the sign that opens the site is the shortcut.
- Secure (https) addresses typed by hand, other than the site's own, show the browser's "can't connect" page; they cannot be redirected.

## Tests

- `tests/test_captive.py`: 27 checks, run on Python 3.9 with the server's Flask 2.0.1. All pass. Covers each maker's check before and after the button, other networks, the 12 hours running out, restarts, a broken or unwritable data folder, the settings file, and the status page.
- The changed `nginx.conf` passes `nginx -t` (tested on nginx 1.24; the server runs 1.31).
- Run end to end through a local nginx with the program behind it: welcome page before the button, each maker's expected answer after, the site's own http-to-https redirect unchanged, "connected" for everyone while the program is stopped, the tap remembered across a restart, 60 requests at once.
- Not tested: a real phone, the real gateway records, Docker on the server.

## Open items

- Slow loading in Safari on the shelter Wi-Fi is not explained yet. The home page fetches nothing from outside sites (checked from the laptop), so that is not it. To be tried again once UniFi's portal is out of the path.
- The shelter Wi-Fi can still reach the gateway's own page and other inside networks (see `wifi-plan.md` in the project). Separate gateway change.
- `/pat/` and `/filebrowser/` are still open to the shelter Wi-Fi. Separate nginx change.
