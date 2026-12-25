# Raspberry Pi edition (plan, 22 Oct 2026) — NOT YET TRIED ON A PI

The project brief asks for two versions: the QTH station and a Raspberry Pi with an optional access point.
The gobox (Beelink, Intel) proved the kit design; this page is what changes for a Pi.

## Which Pi
- **Raspberry Pi 5, 8 GB.** A Pi 4 can run the website and library, but **not the UniFi controller**: its
  database (MongoDB 5.0 and newer) needs an ARMv8.2 processor, and the Pi 4's Cortex-A72 is ARMv8.0
  ([MongoDB forum](https://mongodb.com/community/forums/t/core-dump-on-mongodb-5-0-on-rpi-4/115291)).
  - The Pi 5 has Cortex-A76 cores (ARMv8.2).
  - With a Pi 4: pick a UniFi access point managed from a phone app or another controller, or a "basic" or "other" access point (the Wi-Fi monitor then counts from the kit's own address list).
- **Storage: an NVMe drive** on the Pi 5's PCIe connector (an M.2 HAT) or a USB 3 SSD. Not the SD card for the library: it is slow and wears out.
- **Network:** the Pi has one Ethernet port; the kit design uses two (internet and kit network).
  - Add a USB 3 gigabit adapter for LAN 2. The same kind as the gateway PC's and the gobox's mesh adapter works.
  - Setup's network stage takes any interface names (`SETUP_LAN1`, `SETUP_LAN2`).
- **microSD card reader for the laptop** (30 Oct): the Pi's system goes on a microSD card, written from any
  laptop with Raspberry Pi Imager through a small USB card reader. Use a reader marked **SDXC** for a 64 GB or larger
  card; one marked only "SDHC" reads up to 32 GB. Keep the reader, a spare card already written with the system, and the
  printed START-HERE-by-device page with the Pi kit.
- **Power:** the official 27 W USB-C supply, or a 12 V → 5 V 5 A converter for the kit battery.

### A Raspberry Pi 4 (31 Oct 2026, multiplatform; not yet tried on a Pi 4)
- **The same Pi stick and the same steps** as a Pi 5 (below): the installer checks for arm64, not the model.  In
  Imager choose "Raspberry Pi 4" and the same Ubuntu Server 26.04.
- **8 GB:** USB-stick-only kit recommended (a full kit runs, slowly).  **4 GB:** USB stick only.  2 GB or less, Pi 3,
  Pi Zero: not enough memory.
- **Power:** its official 15 W supply (5.1 V 3 A).  `sudo setup` does not ask the Pi 5's "5 A supply" question on a Pi 4.
- **Clock:** a Pi 4 has no clock chip at all (no battery can be added).  The install and `sudo setup` already check and
  set the date; after every power cut, check the time on the Manager's Kit clock card.
- **Slower:** about half a Pi 5's speed; expect the stick install and setup to take about 40 to 60 minutes.
- No UniFi controller (see above).

## Keep with the Pi (30 Oct 2026)
- **A USB microSD card reader**, so any laptop can write the Pi's card (most laptops have no microSD slot).
  Get one marked **SDXC** (or UHS-I / USB 3). A reader marked only "SDHC" reads cards up to 32 GB; the Pi's
  64 GB card is SDXC and may not show up in it.
- **A spare microSD card, already written** with the Pi's system, in a labelled case.
- **The official Raspberry Pi 27 W USB-C power supply** (5.1 V, 5 A). In testing a plain 12 V to 5 V 5 A
  converter froze the first start; another supply started it at once. Test any 12 V converter with the Pi
  before an event.
- **The Pi 5 clock battery** (official "RTC battery", plugs into the BAT socket). Without it the clock is
  wrong after every power cut (no network to set it).
- A network cable, and for the first start a micro-HDMI cable and a USB keyboard.

## First start (no network needed)
**Right after writing the card, still on the laptop:** copy the one file `vendor-data` (Install_a_new_server)
onto the card's **system-boot** drive. Then on the Pi: sign in as `ubuntu` / `ubuntu`, set a new password when
asked, **press Enter**, and answer two questions (is the clock right; your own user's password). The time zone
and the name kj6ttn-pi are set by themselves. Nothing to type from memory.
- Later, or to change something: `sudo setup`
- Forgot `vendor-data`? Copy `pi-first-start.sh` there instead and type `sudo bash /boot/firmware/pi-first-start.sh`.
- Tried on a fresh card 30 Oct 2026 evening: worked. The full steps are below.

## USB stick only (the Pi's default kind of kit; built 30 Oct 2026)
Setup asks on a Pi: **What kind of kit is this?** 1 = USB stick only (default), 2 = full kit.
- USB stick only runs just: web server, forms and Manager, USB sticks, backups, the Wi-Fi pop-up, health watch,
  Recovery Kit pages. No website editor, Pat, library, File Browser, translator, NOAA or UniFi controller
  (`docker-compose.usbonly.yml`); setup loads only those programs from the stick.
- The home page is a front page with two buttons: **Send a message to family** and **Served agency forms**
  (setup/kit-front.html); staff sign in to the Manager from its foot.
- Then (any server, 31 Oct; reworded 13 Nov): **What is this station for?** 1 public messages, 2 served agency,
  3 both (Enter). 1 closes the agency sign-in and forms to visitors (AGENCY_FORMS=no); 2 closes the family form
  (WELFARE_FORMS=no). The front page shows only the button(s) offered.
- **The Pi is the network** (30 Oct): answer **y** to the kit network question. Its one port hands out
  addresses: a laptop straight in, or a plain switch with laptops and the access point. Laptops on the Pi's own
  network open http://kj6ttn.com. Don't plug the running Pi kit into a home router or an EOC network.
- Wi-Fi: an access point on the switch, set up with its own app (no controller runs on the Pi).
- Or no access point (being tested; first test passed 22 Nov 2026): the Pi's own Wi-Fi becomes the open info Wi-Fi
  with the welcome page, about 8 phones. Setup's network step: **1** keeps the cable on a router (Ubuntu, Debian 13,
  Raspberry Pi OS), **2** makes the Pi the whole network (Ubuntu). See docs/ap/6-builtin.md.

## Install the server with no network: the Pi offline install stick
Made on the QTH (needs its internet once): plug in a USB stick (32 GB or more, exFAT), then
`bash setup/make-pi-stick.sh` (15 to 30 minutes; it checks every file by reading it back). Everything goes into
one folder, KJ6TTN-PI-INSTALL, with START-HERE.txt. On the Pi, signed in as your own user:
1. Plug it into a blue USB port.
2. Type `install-server` (it finds the stick and opens it read only; on a Pi set up before 31 Oct:
   `sudo mount /dev/sda1 /mnt`, then `bash /mnt/KJ6TTN-PI-INSTALL/install.sh`).

**Update an installed Pi** (31 Oct): make a newer stick on the QTH (it refuses Pi programs older than the code:
`bash setup/save-images-arm64.sh` first, in tmux; at the end it stops its builder, a privileged container the
security check would list, and keeps its cache), plug it into the Pi and type `update-server` (or the two lines
above with `update.sh`). Only changed files and programs; answers, accounts and messages stay; UNDO list kept.

It checks the stick, installs Docker from it, puts the server's files in ~/docker/auxcomm, copies the Pi set of
programs, then starts setup (answer **n** to internet, **Enter** at content, **1** for the kind of kit, **y** for the kit network).
First run 30 Oct 2026 (full kit): worked offline; notes in docs/images/install-pi/NOTES.md.

## A clean Pi, step by step (as done 30 Oct 2026, evening)
Written from the owner's photos of the first clean install. Times are what it took that night.

**On the laptop (about 15 minutes)**
1. Install Raspberry Pi Imager on the laptop's own drive (C:). The installer may offer the card's drive
   (it did: D:\Imager). Change it to C: first, or the card is never written.
2. Put the microSD card in an SDXC reader. If it shows **system-boot** with files, it came from a working Pi:
   writing erases it.
3. In Imager: device **Raspberry Pi 5**, system **Ubuntu Server 26.04 (64-bit)**, storage = the card.
   Skip Imager's own settings (no Wi-Fi, no user): our vendor-data does that.
4. Write, then let it verify (about 5 to 8 minutes). Pull the card out and put it back.
5. Copy the file `vendor-data` from the Recovery Kit (Install_a_new_server) onto **system-boot**. The name
   must stay exactly `vendor-data`, no `.txt`.
6. Eject the card.

**On the Pi (about 10 minutes to the setup questions)**
7. Card in, screen and keyboard on, nothing needed in the network port. Power on.
8. Wait for the login prompt and about a minute more (the first start is still working, see below).
9. Sign in as `ubuntu` / `ubuntu`; set a new password when asked. The prompt may show `kj6ttn-pi`: that is right.
10. Press Enter and answer the two questions (is the clock right; your own user's password).
11. Sign out, sign in as your own user.

**The server (about 25 minutes with the install stick)**
12. Plug in the Pi install stick (made on the QTH) in a blue port and type `install-server`.
13. Answer setup: **I AGREE**, **n** internet, **Enter** at content
    (skip), **1** USB stick only (messaging only), forms **3** (or 1 / 2), **y** kit network, **y** make it the
    network now. Wi-Fi: none, or the access point you have.
14. At the end box, press Enter. Stay signed out. A laptop on the Pi's port opens http://kj6ttn.com.

**Later updates:** a newer stick and `update-server` (above). No reinstall.

## What runs as it is
| Part | arm64 | Notes |
|---|---|---|
| Our own programs (forms, pop-up, netwatch, Recovery Kit helper, media, backup, USB hand-off) | yes | Built on the Pi from `python:3.x-slim`, which has arm64 |
| nginx, Pat, Kiwix (library), certbot | yes (published multi-processor images) | |
| UniFi controller (linuxserver) + MongoDB 7 | yes on a **Pi 5** | not on a Pi 4 (above) |
| Grav (website), File Browser, LibreTranslate, Omada controller | **check** | `bash setup/arm64-check.sh` on the Pi says yes or no for each |

`setup/arm64-check.sh` asks each image's registry which processors it is built for. It needs internet, and it changes nothing.

## What is lighter on a Pi (`docker-compose.pi.yml`)
- Web programs start 2 workers instead of 4 (memory).
- Captions and translation are off by default (2 cores each while working).
- Video conversion uses 1 core.
- Live video: software encoding takes most of a Pi 5. Plan on short lives only, or none; the
  hardware-encoding work for the gobox (after the fair) does not apply (the Pi 5 has no hardware H.264 encoder).

## Install, in short
1. Raspberry Pi OS Lite 64-bit or Ubuntu Server 26.04 for Raspberry Pi, on the NVMe or SSD.
2. The usual `setup/setup.sh` stages. At "start", answer yes to "portable kit", then add
   `docker-compose.pi.yml` to `COMPOSE_FILE` in `.env`.
3. `bash setup/arm64-check.sh`: anything marked NO needs a replacement image before `docker compose up`.

## To try
- [ ] Pi 5 8 GB + NVMe + USB adapter: every stage of setup.sh.
- [ ] `arm64-check.sh`: all OK, or note replacements.
- [ ] The load test (`host/loadtest/kj6ttn-loadtest.py`), to compare with the gobox.
- [ ] 12 V power draw over a day.

## Troubleshooting (found in use)
| What you see | Why | What to do |
|---|---|---|
| The laptop doesn't see the microSD card at all (no drive appears, Raspberry Pi Imager lists no storage) | The card reader is SDHC only (marked "Micro SD HC"): it reads cards up to 32 GB, and a 64 GB card is SDXC. Found 30 Oct 2026 with the QTH's red-and-grey keyring reader. | Use a reader marked **SDXC** (or UHS-I / USB 3), or the laptop's own SD slot with a microSD-to-SD adapter. A 32 GB card also works in an SDHC reader, but 64 GB is suggested for the Pi. |
| The card opens as **system-boot**, with files already on it | It came from a working Pi: that Pi's whole system is on it. Windows shows only the small "system-boot" part; the rest is invisible on Windows, so it is not as empty as it looks. | Writing erases it all, and that Pi won't start until it gets a card again. Make sure that Pi isn't needed and nothing on it is wanted (copy it off first), or use a new card. |
| Imager installed but the card is never written; the card later shows an "Imager" folder | Imager's installer was pointed at the card's drive (it offered D:) and installed itself there. Found 30 Oct 2026. | Reinstall Imager to C:, then write the card again. |
| "Authentication token manipulation error" at the first `ubuntu` sign-in | The first start (cloud-init) is still setting up users. Found 30 Oct 2026. | Wait a minute and sign in again. It then asks for the new password normally. |
| The red LED stays on, green goes off, after a power-on at home | Often the supply: the Pi 5 wants 5 V 5 A. | Use the official 27 W supply. Note what supply was used. |
| The clock shows a date in the past (red banner in the Manager) | No clock battery, so the time is lost when unplugged. | Fit the Pi 5 RTC battery; set the time in setup. |
