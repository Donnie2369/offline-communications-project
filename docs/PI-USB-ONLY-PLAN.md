# Raspberry Pi, USB-stick-only kit: plan (draft for the owner, 30 Oct 2026 evening)

Status: PLAN ONLY. Nothing here is built or installed yet. Questions for the owner are marked **Q**.

## What it is

A small kit for a shelter with no radio on site. The public and staff fill in forms on their phones and laptops.
The messages go out on a **Message Transfer USB** that a radio operator collects (no Pat, no radio).
Hardware: Raspberry Pi 5 (8 GB), card, official 27 W supply (or a 12 V "5V 5A PD for Pi 5" converter), clock
battery, Active Cooler, optional Wi-Fi access point, optional plain switch.

## 1. The install asks one new question

After "Is this a portable kit?" (yes), on a Raspberry Pi only:

    What kind of kit is this?
      1  USB stick only: forms and messages; messages leave on a Message Transfer USB (no radio here)
      2  Full kit: everything (library, File Browser, translator, Pat for a radio operator, ...)
    1 or 2 [1] (Enter keeps it)

**Q1.** (default used: 1 on a Pi) Default 1 on a Pi, and never asked on an Intel/AMD server? (suggested: yes)

## 2. Only the programs it needs (15:00: "if we don't need these, we shouldn't install it")

| Runs (USB only) | Why |
|---|---|
| nginx | the web server |
| forms, forms_public | the forms and the Manager |
| usb_handoff | Message Transfer USB and Server Message Backup USB |
| backup_helper | backups |
| captive, shelter_dns | the Wi-Fi welcome page and names (kj6ttn.com on the kit) |
| netwatch | health and crash notes |
| recovery_helper | the Recovery Kit pages (small) |

Left out: grav (website editor), kiwix shelves and library_helper, zim_maker, filebrowser, libretranslate and
translate, media, noaa, pat, certbot and cert_helper, unifi and its database, omada.

- How: a compose profile list for "usb" (or a COMPOSE_PROFILES / scale-to-0 file) chosen by the answer; setup
  loads only those programs from the stick (about 1 GB instead of 4 GB; faster, less card).
- nginx must start when grav, pat, filebrowser and kiwix are absent: today its settings name them directly, and
  nginx refuses to start if a name is missing. Fix: look those up at request time (a "resolver" and variables), and
  show a plain "not on this kit" page instead of an error.
- **Q2.** (answered 29 Oct 22:53: two buttons, "Send a message to family" and "Served agency forms"; keep the Wi-Fi pop-up) The home page: no Grav website. Suggested: a simple two-button front page, "Send a message" and
  "Shelter information" (the info pages), plus the Manager link for staff. OK?

## 3. The Manager in USB-only mode

- "Send messages by" fixed to USB stick; no Pat card; Waiting to Send shows only the USB path.
- Tabs for things that aren't there are hidden (Offline Resources library parts, Shelter Feed video, translator).
- **Q3.** (answered 29 Oct 22:53: no Shelter Feed on the Pi; tab hidden) Keep Shelter Feed (text posts on the info pages) on the USB-only kit? (suggested: yes, it is small)

## 4. The Pi hands out addresses itself (16:09)

Goal: a laptop plugged straight into the Pi, or several laptops on a plain switch, each get an address from the
Pi, with nothing to set.

The catch: the Pi has ONE network port. Plugged into a network that already hands out addresses (home router,
EOC, the QTH), a second address-giver knocks other people's computers off that network.

Suggested rule: **look before handing out.**
- At start-up and every minute, a small helper asks the cable "does anyone else give out addresses here?"
  (one DHCP request, a few seconds).
- **Nobody answers:** the Pi becomes the network. It takes the fixed address 192.168.212.1 (the kit's info
  network numbers, the same as the gobox's public Wi-Fi), hands out 192.168.212.20 to .215.250, and answers names
  (kj6ttn.com, the welcome pop-up). Laptops then open http://kj6ttn.com or http://192.168.212.1.
- **Someone answers:** the Pi stays quiet, takes an address from that network like any computer, and the
  Manager's connection card shows it.
- If an address-giver appears later (someone plugs in a router), the Pi stops handing out within a minute.
- The Pi's own Wi-Fi (its built-in Wi-Fi as an access point, or an access point on the switch) always hands out
  addresses: that network is always the Pi's own.

**The owner, 16:15 (decision): "the Pi is the network, period."** It always hands out addresses on its port and
Wi-Fi. Whether it should ever take an address from another network instead: a future conversation. So the
"look before handing out" helper below is NOT built now; the guide and kit label say: don't plug the Pi into
someone else's network (home router, EOC) while it is running as the kit.
Earlier, 16:11 (kept for the future conversation): agreed in principle. Guards discussed:
- Manager setting "Hand out addresses: Automatic (default) / Always / Never"; kit label and guide: on an agency or
  EOC network ask their IT first, or set Never (some networks only answer computers they know, so the Pi would
  wrongly think it is alone).
- The Pi never offers a gateway to the internet, only itself: a computer that takes a Pi address by mistake loses
  nothing else on that network.
- At start-up wait ~90 s before deciding (power returning everywhere at once), check every minute, 10-minute leases.
- Red Manager badge when another device hands out addresses on the Pi's network (with its address), so staff can
  find and unplug a travel router.  Client isolation on the Pi's Wi-Fi.
- Guide: laptops on "Automatic (DHCP)", not a fixed address.  The welcome pop-up keeps phones on a no-internet network.

**Q4.** (answered: yes) OK with "look before handing out"? (The alternative is a setting the person chooses, which is easy to get
wrong under stress.)
**Q5.** Pi's built-in Wi-Fi as a small access point (weak, maybe 10-20 phones nearby), or always an external
access point? Suggested: built-in for a small shelter, external when there is one in the kit.

## 5. Also for the next Pi stick (built 30 Oct, not yet on the QTH)

Already done in the repository, to go to the QTH with the next package and a new stick:
- The stick carries this station's site settings (Winlink forms library, info pages), find-by-name, the kit
  network's name service and the kit clock; installs `sudo setup`.
- Setup's questions say what Enter does; the one-port Pi skips the kit network question; programs that write
  files use the installing user's number (Pat works on a Pi); Pat's folder is made first.
- pi-first-start: Enter hint on each question, the 5 A power supply question (wording: The owner to give), start-up
  messages turned off after setup, clock saved into the clock chip.
- The stick installer stops when the Pi's clock is earlier than the stick was made, and says how to set it.

## Order of work (suggested)

1. The owner answers Q1-Q5.
2. Build 2 (programs) and 3 (Manager) and test here; then 4 (addresses) and test here, including "a router is
   already there" (the Pi must stay quiet).
3. Package for the QTH: new Recovery Kit files, then make a new stick.
4. Fresh install on the spare card with the new stick: USB-only, a laptop straight in, then a switch with two
   laptops, then the Pi plugged into the home router (it must not hand out addresses).
