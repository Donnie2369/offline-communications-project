# The kit's own network (go-box)

The portable kit hands out its own addresses and names and runs its own Wi-Fi, so it works anywhere: a
shelter, an EOC, a field site, and with **nothing plugged into the internet port**. When there is internet
(Starlink, an EOC network, the house), operators and Wi-Fi calling use it; the information side never does.

Set up by `bash setup/setup.sh network` (asks first; nothing changes until you say yes). Written 21 Oct 2026
for the first kit (Beelink Mini S13, IM-PS054BGE PoE switch, Ubiquiti U7 Pro Outdoor).

## How it is wired

```
 Starlink / EOC / house ──► LAN 1 (enp1s0)      ┌──────────────┐
                                                │  gobox       │
 kit switch (IM-PS054BGE) ◄── LAN 2 (enp2s0) ──│  server      │
   │  uplink ◄── LAN 2                          └──────────────┘
   ├─ any PoE port (port 4 at the fair) ──► U7 Pro Outdoor (access point: three Wi-Fi names)
   ├─ PoE port 2 ──► (optional) a wired table for the public: see "Wired ports"
   └─ ...
```

On the Beelink Mini S the two network ports are **side by side**, not one above the other. Ubuntu calls them `enp1s0` (LAN 1) and `enp2s0` (LAN 2); to tell which socket is which, plug one cable in and look at `ip -br link` (the one that says UP).

- **LAN 1:** whatever internet is available. Optional: everything on the information side works without it.
- **LAN 2:** one cable to the kit switch. It carries four networks, kept apart by VLAN tags. An unmanaged switch passes the tags through; the access point puts each Wi-Fi name on its VLAN. A **managed** switch (the Trailer's Linovision, 23 Dec 2026) can also give each wired port one network: step by step in the User Guide, *Set up the kit's switch and access point in the field*.

## The networks: the same numbers as the QTH

Decided by the owner, 21 Oct (option A): the kit uses **the same addresses as the QTH**.
- Every station and kit looks alike: `kj6ttn.com` = 192.168.208.83 everywhere.
- The public Wi-Fi ranges are the same, so the QTH's web server settings work unchanged.

| Network | VLAN | Kit address | Addresses handed out | Wi-Fi name | Reaches |
|---|---|---|---|---|---|
| server | – | 192.168.208.83 | – | – | the server itself, as at the QTH |
| devices | none (untagged) | 192.168.223.1 | .223.50 – .223.250 | – (access point, switch) | everything; the UniFi controller |
| ops | 10 | 192.168.210.1 | .210.50 – .210.250 | **KJ6TTN GoBox Ops** (password) | the server (all of it, including Pat's P2P port 8774 for Winlink Express) and the internet |
| info | 20 | 192.168.212.1 | .212.20 – .215.250 (about 1,000) | **KJ6TTN GoBox Info (no internet)** | **the server only**, with the welcome pop-up; no internet |
| calling | 30 | 192.168.216.1 | .216.20 – .219.250 (about 1,000) | **KJ6TTN GoBox Calls Only + Info** | **Wi-Fi calling only** (to the phone company) plus the server |

The kit leaves out the QTH's Switch network (192.168.209.x) on purpose (see below).

### Plugging the kit into the QTH for internet (known limit)

- **Use a QTH Switch-network port** (192.168.209.x), e.g. EdgeSwitch #2 port 3 "TRUSTED". The kit gets a 209 address, and the kit and its Wi-Fi users get internet through the QTH with no clash.
- **Don't use an Ops or Agency port** (192.168.210.x). The kit uses 210 for its own Ops network, so it would clash.
- **While plugged in, the kit can't reach the QTH's server**: both are 192.168.208.83, and the kit answers for itself. Copying the library or sharing from the QTH over the network won't work in this setup. The USB seed drive still does.
- **To manage both:** PuTTY to the QTH as `kj6ttn.com` (or its own address) and to the gobox as `kj6ttn-gobox.local`.
- **Two kits:** don't plug one kit's internet port into another kit's network; they use the same numbers. The same
  for the QTH's own server or default network (a QTH Switch-network port is fine). Since 2026.12.24 the Manager's
  **Network ports** card says so when LAN 1 gets one of the kit's own numbers, and when a router answers on the kit's
  port (the internet cable is in the wrong port).
- **LAN 1 is whatever internet there is:** a home router, Starlink, an EOC network, any address range. It asks for an
  address itself (since 2026.12.24) and the internet cable always goes in that same port. Each port is tied to its name
  by its hardware address, so a port that drops off the computer can't swap the names round.
- **Operators** reach the Manager over the **Ops** Wi-Fi or the switch's service port (the devices network), never
  the public Wi-Fi (it shows the welcome page).
- **Work-around to come after the 24 Oct street fair.** Options:
  - a setup question that moves one side to other numbers when they meet;
  - or a second address for the QTH server that the kit can reach.

**What setup installs:**

| File | What it does |
|---|---|
| `/etc/netplan/60-kj6ttn-kit.yaml` | LAN 2, its three VLANs and the server's own address (192.168.208.83, on a dummy device `kit-server`); both ports marked optional, so the kit starts with no cables |
| `/etc/kj6ttn/dnsmasq-dhcp.conf` + `kj6ttn-kit-dhcp.service` | hands out addresses on all four networks; tells UniFi devices where the controller is |
| `/etc/kj6ttn/dnsmasq-dns.conf` + `kj6ttn-kit-dns.service`, `/etc/kj6ttn/kit-hosts` | names for ops, devices and calling: the site names answer locally; others go to the internet when there is one |
| `kit-dns` container (`docker-compose.kit.yml`) | the info network's name service: **every** name points at the kit, so phones show the welcome pop-up (the same program as the QTH's shelter-dns) |
| `/usr/local/sbin/kj6ttn-kit-firewall` + `kj6ttn-kit-firewall.service` | what each network may reach (table above); passing traffic out of LAN 1 under the kit's own address |
| `docker-compose.kit.yml` | the welcome pop-up and health checks use the kit's ranges; certbot off; the optional UniFi controller |

Every file setup replaces is kept as `<name>.before-kit-<date>`. Undo: put those back, `sudo netplan apply`, and `sudo systemctl disable --now kj6ttn-kit-dhcp kj6ttn-kit-dns kj6ttn-kit-firewall`.

## The computer's own Wi-Fi instead of an access point (21 Nov 2026, being tested)

On a small kit (a Raspberry Pi) the info network can run on the computer's built-in Wi-Fi instead of VLAN 20:
`kit_network.py ... --wifi wlan0`. hostapd makes an open Wi-Fi (default name **KJ6TTN Pi Info (no internet)**,
2.4 GHz channel 6, phones kept apart), systemd-networkd gives it 192.168.212.1/22, and the rest is unchanged: the
same address range and pop-up hint (dnsmasq), the same name service (kit-dns) and the same firewall rules, with
the Wi-Fi in place of kit-info. Extra files: `/etc/kj6ttn/hostapd-wifi.conf`, `/etc/systemd/network/60-kj6ttn-wifi.network`,
`kj6ttn-kit-wifi.service`. `.env`: `KIT_WIFI_IF`, `WIFI_COUNTRY`, `AP_TYPE=other` (the Wi-Fi monitor counts phones
from the address list). Steps: docs/ap/6-builtin.md.

**Wi-Fi only (22 Nov 2026):** `kit_network.py ... --mode wifi --wifi wlan0` writes only the Wi-Fi's files: hostapd,
our address service (the Wi-Fi's 192.168.212.1/22 and the server's 192.168.208.83, before Docker), DHCP on the Wi-Fi
only, and a firewall for the Wi-Fi only. No netplan file, so it also runs on Debian 13 and Raspberry Pi OS
(NetworkManager is told to leave the Wi-Fi alone with `--nm`). The cable stays on its router. `.env`:
`KIT_NETWORK=wifi`. The pop-up API hint (DHCP option 114) is only handed out with `--captive-api`, which setup adds
when the certificate is one phones trust.

## Wi-Fi names (decided 21 Oct)

| Network | Wi-Fi name | Characters | Security |
|---|---|---|---|
| info | **KJ6TTN GoBox Info (no internet)** | 31 | open, client isolation |
| calling | **KJ6TTN GoBox Calls Only + Info** | 30 | open, client isolation |
| ops | **KJ6TTN GoBox Ops** | 16 | WPA2/WPA3 password |

Why these names:
- **Different from the QTH's names** (KJ6TTN Info (no internet), KJ6TTN WiFi Calling Only, KJ6TTN Ops), so a phone at the house never joins the wrong one.
- **Not "shelter"**, because the kit may be at an EOC or anywhere.
- **"Calls Only + Info"** says the calling network is for calls and the info pages, nothing else (no web browsing).
- **"(no internet)"** on the info network tells people up front what they're getting.

The limit is 32 characters. Other languages go on the signs and the welcome page, not in the names.

## The access point: UniFi U7 Pro Outdoor

Other makes: setup asks which access point the kit uses; each has a short page in [ap/](ap/) (TP-Link Omada, another make with VLANs, a basic one).


- **Power:** PoE+ (802.3at), up to 21 W. The kit switch gives 802.3at, up to 30 W per port, at full power on 12 V (the owner checked, 21 Oct). Use one of its 4 PoE ports.
- **Why a controller:** a UniFi access point on its own (the phone app's standalone mode) gives one Wi-Fi name and no VLANs. Three names on three VLANs need the UniFi controller. The kit has no UniFi gateway, so the controller runs on the gobox (Docker profile `unifi`: the linuxserver.io UniFi Network Application plus MongoDB 7.0). It listens only on the kit's devices network.
- **Version:** use a current UniFi Network 10.x. The U7 Pro Outdoor is Wi-Fi 7 and needs a recent release. The image is pulled while there is internet; after that, the Recovery Kit's weekly image copy keeps it for offline rebuilds.

### Moving it from the QTH to the kit (one time)

1. **On the QTH's UniFi:** Devices → U7 Pro Outdoor (shown Offline) → Settings → **Remove / Forget**. Without this, the QTH's UniFi still claims it.
2. **Factory reset the access point:** with it powered, hold the reset button about **10 seconds**, until the light changes; let go. When it's ready to adopt, the light is **solid white**. Too short just restarts it. Holding much longer can put it into recovery mode; if that happens, unplug and try again.
3. **Plug it into the kit switch** (a PoE port). It gets an address on the devices network (192.168.223.x). The gobox answers the name `unifi` and hands out UniFi's DHCP hint, so it finds the controller by itself.
4. **Open the controller** from a laptop on the ops Wi-Fi or a cable on the devices network: `https://192.168.223.1:8443` (type the `https://`: plain http gives "Bad Request – This combination of host and port requires TLS"). The first time, it asks you to create a local admin. Choose "advanced", **skip the cloud sign-in**, and write the password down.
5. **Adopt** the access point when it appears (Devices → Adopt).

   A "brand new" access point can arrive already adopted somewhere (steady **blue** light): reset it until the light is steady **white**. On the Trailer (23 Dec 2026, UniFi Network 10.6) a U7 Pro Outdoor went from Pending to Online in about 2 minutes; at **"Enable 6 GHz?"** press Cancel (outdoor 6 GHz in the US needs an online location check). The controller's dashboard shows a Docker-internal "Server IP" (172.x); adoption worked anyway. If an access point ever loops Adopting → Disconnected, set Settings → System → Inform Host override to `192.168.223.1`.

   If it doesn't appear after a few minutes: from the gobox, `ssh ui@<its address>` (password `ui` after a reset on current firmware; older units: `ubnt` / `ubnt`), then `set-inform http://192.168.223.1:8080/inform`, then press Adopt.
6. **Networks** (Settings → Networks → New, type **VLAN Only** / **Third-party Gateway** (the name in Network 10.6), because the gobox does the addresses). In each one, **DHCP Guarding**: clear the address it suggests and add the gobox's address on that network (192.168.210.1, 192.168.212.1, 192.168.216.1):
   - "GoBox Ops": VLAN **10**;
   - "GoBox Info": VLAN **20**;
   - "GoBox Calls": VLAN **30**.
7. **Wi-Fi names** (Settings → WiFi → Create), each on its network:
   - **KJ6TTN GoBox Info (no internet):** Open, Network = GoBox Info, **Client Device Isolation on**, 2.4 + 5 GHz.
   - **KJ6TTN GoBox Calls Only + Info:** Open, Network = GoBox Calls, **Client Device Isolation on**.
   - **KJ6TTN GoBox Ops:** WPA2/WPA3, a strong password, Network = GoBox Ops.

   Leave Guest Hotspot / portal **off**: the gobox's own welcome pop-up does that job.
8. **Busy places** (street fair, shelter): 20 MHz channels on 2.4 GHz, 40 MHz on 5 GHz, minimum data rate 12 Mb/s or higher on Info and Calls (off on Ops). Minimum data rate is a floor, not a speed cap: it keeps very old or far-away devices from slowing everyone down. Keep to these three names (each extra name costs airtime).
9. **Back up the controller:** Settings → System → Backups → Download. Then add it on the Manager: Backups → Network device settings.

## Check it (after setup and adoption)

- `bash setup/health-check.sh` shows the three kit networks UP, the three kit services running, and how many devices have a kit address.
- **VLAN tags really pass through the switch:** a laptop on the ops Wi-Fi gets 192.168.210.x. Then from the gobox: `ping -M do -s 1472 192.168.210.<laptop>` should succeed (full-size tagged frames).
- **Info Wi-Fi:** a phone shows the welcome pop-up; the home page loads; any other site lands on the kit's home page; there's no internet.
- **Calling Wi-Fi** (with Starlink on LAN 1): a Wi-Fi call goes through; a web page other than the kit's does not open.
- **Ops Wi-Fi:** the Manager opens; with Starlink, the internet works.
- **Unplug LAN 1:** everything on info still works, and phones keep their addresses.

## Wired ports

An unmanaged kit switch (the go box's) carries everything on every port, untagged as the devices network. Don't plug public computers into it: they would land on the devices network. For a wired public table, use a managed switch with one port untagged on VLAN 20 (the Trailer's Linovision does this: ports 4-6), or a second access point. A wired operator laptop on the kit switch is fine: it lands on the devices network, which reaches everything.

## Notes and choices (21 Oct, overnight; the owner to review)

- **The gobox routes, instead of putting the Wi-Fi straight onto Starlink's network.** The kit must work with nothing on LAN 1. Behind Starlink's router, the ops network would get no addresses when Starlink is off.
- **One cable with VLANs, instead of more network ports.** The Beelink has two ports, and LAN 1 is for internet.
- **Same programs and the same numbers as the QTH** for the pop-up, the info name service and the walled garden (nginx). They are proven, and the web server settings need no changes (only the gobox's own name is added).
- **The firewall works alongside Docker** (in Docker's `DOCKER-USER` chain, plus a direct hook that holds even while Docker is stopped).
- **Not yet tested on the real hardware:** the switch passing tags, the U7 adoption, and the pop-up on the kit. Tested in the workspace:
  - `netplan generate` and `dnsmasq --test` accept the files;
  - the firewall ran twice in an empty network namespace with no duplicate rules;
  - `docker compose config` resolves the kit settings.
