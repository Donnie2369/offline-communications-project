# Pi install with a join code: first run (6 Nov 2026, the owner at the Windows laptop)

The online path a tester will follow, as in the guide section "Install over the internet (Raspberry Pi or PC)". The pictures in this folder
are the screens from this run, marked up, with personal details removed.

## Timeline (Pacific)
- About 20:00: Raspberry Pi Imager v2.0.12 downloaded from raspberrypi.com/software and installed (pictures 1-11).
- Imager: Device, OS, Storage, Customisation (12-23). The owner checked each screen with the guide.
- About 20:35: WRITE (24). Writing showed 4%, then 24% at 20:36 (25), 46% at 20:40, 77% at 20:41; verifying started by 20:42 (71 MB/s) (26); write complete at 20:44 (27). About 10-12 minutes from WRITE to done on this card. It is "Limited by storage device speed" (a 256 GB SDXC card
  that was a dashcam's).

## Found on this run (all fixed in the guide)
1. Imager 2.x asks one setting per screen (Hostname, Localisation, User, Wi-Fi, Remote access). There is no single "Edit settings" box.
2. The OS list says "Ubuntu Server 26.04.1 (64-bit)" without "LTS". It is the LTS. The 24.04.5 LTS and 26.10 entries
   are easy to pick by mistake (24.04.5 was picked once, then changed).
3. Imager's Wi-Fi screen joins an EXISTING Wi-Fi; a network name was typed in, thinking it would make one. Cleared again.
   The guide now says to leave it empty on the cable, and explains why.
4. Hostname: a first try was "SimiValleyEOCPi" (16 characters, capitals); changed to "simi-eoc-pi". The guide now has naming rules.
5. A card taken from a dashcam had protected files that Windows would not delete. WRITE erases them anyway; copy off
   anything wanted first. Adapter lock switch noted.
6. Windows "format the disk" / "not accessible" during the write: Cancel / OK (from the 30 Oct rehearsal).
- 21:15: Pi not on the network after the first start; power off and on again, then it showed in UniFi as simi-eoc-pi on the Server network (192.168.208.x). .local and the short name did not resolve before setup.
- About 21:30: join line ran: joined as "Simi Eoc Pi", downloaded dev a25c4f1; setup did NOT open: "open terminal failed: can't use /dev/tty" (tmux refuses the plain /dev/tty the /join script handed it). Reproduced and fixed in hub 2026.11.9 (hand over stderr's real terminal). Carry on with: bash get-server.sh --join (no new code: the join is remembered).
- Re-running `bash get-server.sh --join` asked for a code again (the saved join is removed once the hub details are in the server folder) and the used code was refused (403). Fixed: a re-run on a joined, downloaded station now goes straight to the setup. Tonight: tmux, cd docker/auxcomm, bash setup/setup.sh.
- 21:28 setup started (tmux, cd docker/auxcomm, bash setup/setup.sh). In a small window the top of the terms notice scrolled away: now shown a screenful at a time with Press Enter for more. Terms 2026.11.2 adds "and conditions no one can foresee" (lawyer review list). Wording after I AGREE simplified. Ubuntu's own updates ran first (normal).
- 21:44 restart; 21:48 signed in again, setup carried on by itself in tmux (screen didn't fit the bigger window until resized: tmux redraw; status bar showed twice, check for tmux-in-tmux). No Back option (planned: installer rework, draft 4). Call sign left empty by accident (NOCALL; set on the Manager). 21:51 find-by-name on (simi-eoc-pi.local). Storage: no second drive, 222G free on the card. 21:52 Docker installing. 'Failed to check for processor microcode upgrades' is harmless on a Pi.
- 21:53 Docker 29.9.3 installed; setup paused for sign out and back in (docker group). The tmux closing line said "Setup stopped or finished", which read as an error: now "Paused, not finished" with numbered steps, and the window's closing line is neutral.
- 22:05 SETUP IS FINISHED (about 37 min from tmux/setup start incl. the restart and sign-out). End box said http://kj6ttn.com: on a home network that name means the QTH. Opening http://192.168.209.125 also landed on the QTH: the Pi's nginx sent its own number and .local name to the Wi-Fi pop-up block, which redirects to kj6ttn.com. Fixed in nginx.conf (own number and .local are the station's site; sign-in pages stay on that address; https .local no longer refused; QTH by number unchanged; checked with real nginx). End box and connection card now show <name>.local and the number. Tonight's workaround: https://192.168.209.125/forms/login.
- 22:15 Manager sign-in by https://192.168.209.125/forms/login works. The menu showed Information resources on the USB-stick-only kit (only public messages chosen): removed there (menu shows only what is installed).
- 22:30 Manager signed in by https://<number>/forms/login; Pi checked in (2026.11.5-test, 17 OK 0 WARN 0 FAIL); Batch unlock code from the hub row: unlocked on the Pi. Seen: on a USB-stick-only kit the Single and Batch texts still talk about Pat's / Winlink outbox: to fix.
- 22:45 Fixes from tonight built: B = back in setup (tested), content default skip, file lists one line (full list in the log), crowded lines split, 'installs by itself: about 4 minutes' line, health check no false FAILs on a welfare-only kit, USB-only Single/Batch texts, Next lines. Hub 2026.11.9 live 22:40 (ping).
- 23:00 Card file built (setup/card/vendor-data, served by hub 2026.11.10 at /card): avahi at first start, name and number on the Pi's screen, Join now? at first sign-in. Hub admin: rename, cancel unused code, GET of a button address -> /admin, expired sign-in goes to Access.
