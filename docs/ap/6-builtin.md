# This computer's own Wi-Fi (no access point)

name: This computer's own Wi-Fi (no access point; small shelters, being tested)

**Being tested (21 Nov 2026; first real test passed on a Raspberry Pi 5, 22 Nov).** For a small shelter with no
access point: the server's own built-in Wi-Fi (a Raspberry Pi's, or a laptop's) becomes the shelter's open Wi-Fi.
Phones join it, get the **welcome page**, and can fill out a form and press Send. The same addresses, name service,
pop-up and rules as an access point's info network (phones reach the shelter pages only, never the internet or each
other).

- **How many phones:** about 8 at once (a Raspberry Pi's built-in Wi-Fi). More than that: an access point.
- **Reach:** one room. It uses 2.4 GHz channel 6, which every phone can join and which reaches the farthest.
- **The Wi-Fi name:** **KJ6TTN Pi Info (no internet)** unless you typed another. Open, no password. The pop-up's
  label shows the same name.
- **USB sticks** work as before: messages from phones go onto the Message Transfer stick.

## Two ways to use it

Setup's network step asks **"How should it be used?"**:

| | 1 Wi-Fi for phones, cable to a router | 2 This computer is the whole network |
|---|---|---|
| The network cable | stays on a router (home, EOC, club or shelter network): internet, updates and check-ins keep working | goes to a plain switch: laptops and kiosks get their addresses from this computer |
| Laptops and kiosks | on the router's network; they open http://kj6ttn.com there | on the switch; they land on the staff network (they can see the Manager's sign-in page) |
| Systems | Ubuntu, Debian 13, Raspberry Pi OS | a kit on Ubuntu 26.04 only |
| This computer's internet | yes, through the cable | none |

**Not on the Wi-Fi:** this computer can't use its Wi-Fi for internet while phones use it. Setup stops if the Wi-Fi is
its only internet: plug a network cable into the router first.

## Turning it on

1. **Internet, once:** the Wi-Fi needs one small program, **hostapd** (and dnsmasq). With the cable in a router,
   setup fetches them. (Pi install sticks made after 21 Nov 2026 carry hostapd.)
2. At the computer's own keyboard (not over PuTTY when choosing 2: the cable's settings change), run:
   `cd ~/docker/auxcomm && bash setup/setup.sh network`
3. **"How should it be used?"** **1** (cable to a router) or **2** (this computer is the whole network).
4. Press Enter for the Wi-Fi name (or type your own, up to 32 characters).
5. **1:** answer **y** to "Turn the Wi-Fi for phones on now?". **2:** unplug the cable from any router first, then
   answer **y** to "Make this the network now?".
6. Setup says the Wi-Fi is on. After a restart the Wi-Fi waits for the welcome pop-up to be ready (about a minute
   on a Pi), so the first phones always get the page.

**Raspberry Pi OS:** setup tells NetworkManager to leave the Wi-Fi alone
(`/etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf`). The cable stays under NetworkManager as before.

**A station updated with Install now** gets the new files, but the Wi-Fi is a system setting: turn it on once with
the command in step 2 (it needs your password).

## Checking it with a phone

1. On the phone, Wi-Fi settings: join **KJ6TTN Pi Info (no internet)**.
2. Within a few seconds the **welcome page** pops up (on some phones, a "Sign in to network" notice: tap it).
3. No pop-up? Open the web browser and go to **http://kj6ttn.com**.
4. Fill out a test message and press **Send**. It shows on the Manager's **Waiting to Send** tab.
5. The phone says "no internet": that is right. Keep it on this Wi-Fi when it asks.

The health check (`bash setup/health-check.sh`) shows **Wi-Fi "KJ6TTN Pi Info (no internet)" on wlan0: on, N
phone(s) joined now**.

## If it doesn't work

| What you see | What to do |
|---|---|
| Phones don't see the Wi-Fi name | `systemctl status kj6ttn-kit-wifi` and `journalctl -u kj6ttn-kit-wifi -n 30`. Send those lines to the project team. |
| Phones join, but no page and no address | `systemctl status kj6ttn-kit-dhcp`, and `ip -br addr show wlan0` should show 192.168.212.1/22. |
| Phones join, pages load very slowly or never | The name service isn't running: `docker ps | grep kit-dns`. Run the network step again (it starts it with no internet needed). |
| The page doesn't pop up, but http://kj6ttn.com works | First, **Forget** the Wi-Fi on the phone and join again. Samsung phones only look for the pop-up through a secure check that a kit can't answer: there, open http://kj6ttn.com (signs at the shelter say so). |
| "Staff sign-in" on a phone | Staff pages can't be opened from the public Wi-Fi. Sign in from a laptop on the station's own network. |
| Setup stopped: "sets wlan0 up to join a Wi-Fi" | This computer uses its Wi-Fi for internet. Take wlan0 out of the file setup named, then run setup again. |

`bash setup/setup.sh report` makes one file (no passwords) to send to the project team.

## Turning it off

Run `cd ~/docker/auxcomm && bash setup/setup.sh network` again and answer **3** (neither) to "How should it be
used?". With choice 2, answer **2** and then **n** to "Use this computer's own Wi-Fi for phones?", and pick the access
point you have. By hand: `sudo systemctl disable --now kj6ttn-kit-wifi`.

## What setup installs for it

| File | What it does |
|---|---|
| `/etc/kj6ttn/hostapd-wifi.conf` | the open Wi-Fi: its name, country, channel 6, phones kept apart |
| `kj6ttn-kit-wifi-addr.service`, `/usr/local/sbin/kj6ttn-kit-wifi-addr` | before Docker starts: gives the Wi-Fi 192.168.212.1/22 and the server 192.168.208.83 |
| `kj6ttn-kit-wifi.service`, `/usr/local/sbin/kj6ttn-kit-wifi-wait` | runs hostapd at every start, once the welcome pop-up and name service run |
| `kj6ttn-kit-dhcp.service`, `/etc/kj6ttn/dnsmasq-dhcp.conf` | phones' addresses (choice 1: on the Wi-Fi only) |
| `kj6ttn-kit-firewall.service` | phones reach this server's pages only |
| `/etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf` | (Raspberry Pi OS, Ubuntu desktop) NetworkManager leaves the Wi-Fi alone |

**The pop-up hint for newer phones (DHCP option 114)** is handed out only when this server has a certificate phones
trust (the QTH's). On a kit with its own certificate an iPhone asked that address, failed quietly and showed no pop-up
(22 Nov 2026), so kits leave it out: iPhones, iPads and most Android phones then make their usual check and get the
page. Samsung phones need that hint, so on a kit they don't pop up: they open http://kj6ttn.com.

With choice 2 everything else is the kit network as usual ([KIT-NETWORK.md](../KIT-NETWORK.md)): the info network is
on the Wi-Fi instead of VLAN 20.
