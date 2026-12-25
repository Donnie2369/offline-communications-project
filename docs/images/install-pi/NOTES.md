# Pi install rehearsal, 30 Oct 2026 (the owner at the HF laptop): notes and pictures for the install guide's Pi part

1. 12:33 The red-and-grey keyring reader ("Micro SD HC") did not see the 64 GB card: SDHC-only. Another reader worked.
2. 12:36 Downloaded from the QTH's Recovery Kit (https://kj6ttn.com/recovery/, group 1):
   ubuntu-26.04.1-preinstalled-server-arm64+raspi.img.xz and Raspberry Pi Imager imager-v2.0.12.exe
   (01-downloads.png: Windows shows the .img.xz as a zipped folder; that is normal, Imager opens it as it is).
3. 12:36 The card was not empty: it opened as "system-boot (D:)" with an earlier Pi system (files from Jan 2025,
   .fseventsd/.Spotlight folders = written on a Mac) (02-card-had-files.png). Writing the card erases all of it.
4. 12:38 the owner: OK to erase it. Guide note for this step: **a card taken from a working Pi** (it opens as
   "system-boot", or Windows offers to format part of it) holds that Pi's whole system. Writing erases it all, and
   that Pi will not start until it gets a card again. Before writing: is that Pi still needed? Is anything on it
   (settings, messages, logs) wanted? Copy it off first, or use a new card. Windows shows only the small
   "system-boot" part of the card; the rest (the Pi's files) is invisible on Windows, so "it looks almost empty"
   does not mean it is.
5. 12:45 Installing Raspberry Pi Imager v2.0.12 on Windows: language (03), the setup wizard (04), Windows' "allow
   changes" prompt (no picture: Windows blocks screenshots of it), then Windows Security asks to install the device
   software "Raspberry Pi Ltd Universal Serial Bus devices" (05). That driver is only for writing to a Pi or Compute
   Module plugged in by USB cable (rpiboot); an SD card in a reader does not need it. Guide: "Don't Install" is
   fine (nothing else changes); Install is also safe (signed by Raspberry Pi Ltd).
6. The owner: no more pictures needed from him; use the official Raspberry Pi documentation for these steps where it
   fits (to do: put Raspberry Pi's own guides in the Recovery Kit, group 7 manuals, and link them from the guide).
7. 12:47-12:51 Imager v2.0.12 with "Use custom": Storage shows only the card ("SDXC SCSI Disk Device, 63.9 GB,
   Mounted as D:\"); leave "Exclude system drives" ticked (hides the laptop's own drives). It SKIPS Customisation for
   a custom file (it can't tell whether that system takes its settings): Ubuntu's first start is used instead
   (user ubuntu / password ubuntu, changed at once), then user kj6ttn, name kj6ttn-pi and time zone set on the Pi.
   Write > "You are about to ERASE all data on: SDXC SCSI Disk Device" > I understand, erase and write.
   While it writes, File Explorer windows on the card close, and Windows asks "You need to format the disk in drive D:
   before you can use it" (Format disk / Cancel): ALWAYS Cancel. After Cancel, Windows may show "D:\ is not
   accessible. The volume does not contain a recognized file system": click OK. Both are normal; Imager carries on.
8. 12:52 Write complete, verified (do not press Skip verification); the card is ejected by Imager (06-imager-done.png). About 5 minutes in all.
9. ~12:56 Card into the Pi 5, monitor and keyboard, power last. NO network cable: The owner made this a true offline
   test (the Pi kit is USB-stick only). Timing so far: from opening the Recovery Kit page to powering on the Pi,
   about 25 minutes (12:31 to 12:56), including finding a reader that sees a 64 GB card.
   Gaps found for a truly offline Pi install: (a) the installer expects some network for the server files and
   Docker; (b) the Recovery Kit's Docker packages are Intel/AMD only; (c) a Pi has no clock battery unless one is
   added, so offline it may start with the wrong date. To build: a "Pi offline install stick" maker on the QTH
   (server files + Pi program set + Docker for arm64 + START-HERE), and a clock check in the guide.

10. First start, screen full of text (30 Oct, ~13:00).  Normal.  Lines like "genpd_provider USB: Failed to set
    power to 1 (-22)", "rpi-hevc-dec ... Failed to probe hardware -517" and "raspberrypi-firmware ... returned
    status 0x00000000" are harmless Pi 5 start-up messages (-517 means "try again later"; it does).  The last
    line "File System Check on /dev/disk/by-label/system-boot" is a quick card check.  With no network the first
    start can sit still for a few minutes (it waits for a network that isn't there), then shows "login:".
    Guide note: "If the screen stops on text for a few minutes on the first start, wait.  Press Enter if you
    don't see login:."

11. Screen edges cut off (30 Oct).  On the Audiobox monitor the left edge of the text (the green OK marks)
    is off the screen.  Usually the monitor zooms in like a TV ("overscan").  Later: first try the monitor's own
    menu (Picture size / Aspect: "Just Scan", "1:1", "Screen fit" or "PC").  If that doesn't help, the Pi can shrink
    its picture to fit (a margin setting in the Pi's start-up files).  Idea for later: have setup check the screen and
    offer to fit it.
    FIXED (30 Oct): on the Audiobox TV, the picture setting "Just Scan" shows the whole screen.  Guide/troubleshooting
    line: "Screen edges cut off?  In the TV's menu choose Just Scan (or 1:1 / Screen Fit / PC)."

12. Froze on first start: POWER SUPPLY (30 Oct).  On a 12-24 V to 5 V 5 A USB-C converter (Klunoxj, 25 W) the
    first start stopped for over 10 minutes at "File System Check on ... system-boot": green light steady, Enter and
    Alt+F2 did nothing.  Changed to another power supply: it started quickly.  Likely why: a plain converter can't tell
    the Pi 5 what it can supply (USB-PD), and gives 5.0 V where the official supply gives 5.1 V.  Troubleshooting line:
    "Stuck on text, light steady, keys do nothing?  Try the official Pi 27 W supply (or a good USB-C charger, 3 A+)."
    Kit note: for 12 V running, test the converter with the Pi before an event (a PD-capable 12 V to USB-C 27 W
    converter is the safer buy).

13. Signed in (30 Oct 13:31).  Ubuntu 26.04.1 LTS, kernel 7.0.0-1017-raspi aarch64.  ubuntu/ubuntu, then forced
    password change (current, new, new again; nothing shows while typing).  Welcome screen points out:
    - Clock wrong: "Wed Aug 26 03:22 UTC 2026" (the card image's date; no clock battery, no network to set it).
      Set the time zone, then the time by hand, before installing anything.
    - "This power supply is not capable of supplying 5A; power to peripherals will be restricted."  Boots OK, but
      a USB drive (SSD, sticks) may not get enough power.  For a server with a USB drive, use the official 27 W supply.
    - eth0 had an address (10.10.10.2), so a cable was in; check what it's plugged into for a true offline test.

14. Name, user, by hand (30 Oct 13:41).  the owner typed timedatectl / date / hostnamectl / adduser / usermod by hand
    (the card had no pi-first-start.sh yet).  For next time: put pi-first-start.sh on the system-boot drive right
    after writing the card (laptop), so the first start is one command.  By hand also needs the 127.0.1.1 line in
    /etc/hosts and preserve_hostname for cloud-init (the script does both).

15. Typing under pressure (30 Oct 13:48).  The /etc/hosts line was retyped 4 times with an opening " and no closing
    one (the ">" prompt; Ctrl+C).  Nothing was changed.  Also: on Ubuntu 26.04 sudo gave NO "unable to resolve host"
    warning after the rename, so the hosts line isn't needed.  Lesson : in an emergency people are under
    stress; never ask them to type lines with quotes.  The answer is vendor-data + the first-sign-in prompt
    (press Enter), and the short command  sudo setup .

16. Restart test (30 Oct 13:49): came back as "kj6ttn-pi login:", so the name stays without the cloud-init line.
    Pi's own setup DONE, offline: about 50 minutes from power-on, most of it the power-supply freeze and retyping.
    With the right supply and vendor-data it should be about 5 minutes.  Next stage: the server install, from the
    Pi offline install stick (to be built).

17. Clock went back after the restart (30 Oct 14:42).  Set by hand to 30 Oct with date -s at 13:36; after the
    sudo reboot at 13:49 the Pi said 27 Jul (the time of day was about right).  date -s sets only the running clock;
    on restart the Pi read its own clock chip, which was never set.  Fix: after setting the time, also
    sudo hwclock --systohc  (pi-first-start.sh does this; it is on the stick: server/pi-first-start.sh).
    Without the clock battery even that is lost when the power is pulled.  install.sh should check the date
    against the stick's date and ask to fix it before going on (to build).
18. Stick install, first run (30 Oct 14:42): sudo mount /dev/sda1 /mnt worked (exFAT/FAT stick, 114.6 GB).
    The mount printed "fstab has been modified, use systemctl daemon-reload": harmless.  Typing install.sh before
    the mount gives "No such file or directory".

19. Setup questions from the stick (30 Oct 14:48-14:58), what the rehearsal found (fix on the stick / setup):
    - Internet: offered [y/N] (the stick's "no" default worked) but "y" was typed by habit.  Then "find by name"
      tried to download avahi-daemon from the internet and failed (harmless, long red text).  Fix: setup should test
      the internet itself before believing "yes"; the stick should carry avahi-daemon and its 5 libraries too.
    - Clock now: Mon Jul 27 (see 17): setup should show the date and ask "Is this right?" like pi-first-start.
    - Storage: no second drive, data on the card (49 GB free): fine.
    - Content: 3 (skip): fine for a test; the stick could carry a small seed (Recovery Kit start-here, forms library).
    - Kit: Y.  "No kit-settings file in your home folder": the stick should carry the kit-settings file (website theme,
      plugins, Winlink forms library) made by make-kit-settings.sh on the QTH.
    - Manager admin and website editor passwords: typed twice each .
    - (15:00) Setup loads EVERY program (Kiwix, File Browser, LibreTranslate, UniFi, mongo ...).  For the
      USB-stick-only choice, load and start only what it needs (nginx, forms, forms_public, usb_handoff,
      backup_helper, captive, DNS); don't install the rest.  Goes with the USB-only install choice (to build):
      the recipe picks the programs, and start_images loads only those.  Saves card space and start time on a Pi.
20. End of setup (30 Oct 15:03): 25 OK, 4 WARN, 14 FAIL right after start (Pi busy: load 5.7; temperature 82 C).
    - Home page and library shelf 502: programs still starting; health check runs only ~20 s after start (a Pi
      needs longer: wait for them, or re-check after a few minutes).
    - Forms library has no Winlink templates: expected (no kit-settings file on the stick yet).
    - 82 C: a Pi 5 slows itself at 85 C.  Kit needs the Active Cooler (or a fan case).  Add to "Keep with the Pi".
    - Kit network question on a ONE-port Pi with no internet: LAN 1 guessed "enp1s0" (doesn't exist), the Pi's only
      port eth0 called LAN 2.  Answered n.  Fix: on a one-port computer, skip with "one network port" (the check
      only counts other ports; with no default route the guess goes wrong).
21. (15:08) "Where is ~ on a keyboard?"  Guide rule: no ~ in anything typed by hand (sign-in starts in the
    home folder, so  cd docker/auxcomm  works).  Same for quotes (item 15).  Scripts and START-HERE files too.
22. (15:15) Note for future users: pressing Enter accepts what's shown in [brackets].  pi-first-start.sh
    now says "(just press Enter to keep it)" on every question.  To do: setup.sh's questions too (ask_yn / ask_text;
    then the Install Screen Demo and install guide in step, per RULES.md), and the guide's first lines.
23. Pat keeps restarting (15:19): "open /app/pat/config.json: permission denied".  Two causes:
    - data/pat did not exist, so Docker made it owned by root (setup should make it first, owned by the user).
    - Pat runs as user 1000 (docker-compose.yml "user: 1000:1000").  On the Pi, 1000 is the image's ubuntu user;
      kj6ttn is 1001 (made second).  Fix: setup writes the installing user's own number (id -u) instead of a fixed
      1000 (same for the other 1000 lines and the usb mount helper's uid=1000), or pi-first-start makes kj6ttn
      take over number 1000.  Not needed for the USB-only Pi (no Pat), but needed for a full Pi with a radio.
    Fix on this Pi for the test:  sudo chown -R 1000:1000 data/pat   then   docker compose restart pat
    Result (15:23): after the chown Pat starts ("Listening for incoming traffic on telnet", "Starting HTTP service").
    It says "Missing mycall": no Winlink call sign in Pat's settings yet (the kit-settings file, or the Manager's
    Pat card, gives it one).  Cause confirmed.
24. Every start (15:56): after sign-in, Ubuntu's start-up helper (cloud-init) prints its last lines
    ("cloud-init ... finished ... Up 36 seconds") over the prompt about 35 s after power-on, so the screen looks
    stuck.  It isn't: press Enter for a clean prompt.  Guide line for every start.  Could be quietened later
    (cloud-init's console output off once the Pi is set up).
    Clock after sudo poweroff with the power cable left in: still right (the clock chip runs while plugged in).
25. (15:58) Typed "sudo install -m 755 /bootfirmware/setup-pi.sh/usr/local/bin/setup": a missing "/" and a missing
    space.  Long paths fail under pressure.  Rule: one short line per step (cd first, then a short command), or
    better, nothing typed at all (vendor-data puts "setup" in place by itself).
26. (16:04) REMINDER for the owner: change the wording of pi-first-start's step 5 (power supply) question;
    the owner will give the new wording later.  (On this Pi it was answered y on the 3 A supply: set, takes effect
    after a restart.)
