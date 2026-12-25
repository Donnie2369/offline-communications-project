# Boot stick: a message station on any laptop (test version, 11 Nov 2026)

One USB stick starts any 64-bit laptop (about 2012 or newer, 4 GB memory or more) as a message station.
The laptop's own drive and Windows are never touched.

## How it works
1. Plug in the boot stick, turn the laptop on, tap the boot menu key (Toshiba F12) and choose the stick.
2. Boot menu: **1. Run from memory** starts by itself after 30 seconds (press an arrow key to stop the countdown and choose). Copying into memory takes about 1 to 3 minutes. Lines like `mount: mounting /dev/sda1 on /cdrom failed: No such device` may show while it copies: normal (it looks past the laptop's own drive for the stick); nothing on the laptop is changed. A plain blue screen for a minute or more, start-up lines, and `Temporary failure resolving archive.ubuntu.com` (offline on purpose) are normal too.
3. The screen says **Leave the boot stick in** (19 Nov 2026): the laptop runs from memory, and the stick, left in,
   keeps the laptop's log and is offered first as its backup stick. (Before, it said to remove it.)
4. Put a Message Transfer USB (a second boot stick works too) in another port.
5. Start questions, one per page (Back on every page, then "Check your answers"): site name, location, what the
   front page offers (both / family messages / served agency forms), laptop name (made from its serial number),
   time zone, a time check, the Manager password (typed twice), and, if no stick knows this laptop yet,
   its last message number.
6. The front page opens. Messages go to the Message Transfer USB in Winlink format, as on the Pi kit.
   Volunteers sign in to the Manager as **admin** to set up new sticks, print hand-off slips and Mark sent.

## Remembering between starts
- The laptop is known by its serial number (read only). Its answers and next message number are kept on every stick
  it has set up, in `KJ6TTN-boot-stick/laptops/<laptop id>.json`, refreshed every few seconds.
- Next start: "Welcome back: this laptop (NAME) was set up for SITE, last message 00041. 1. Same site / 2. New site".
- Each laptop has its own name and numbers, so two laptops at one site never mix up their messages.

## Winlink forms
Put the Winlink standard forms zip in the stick's `forms` folder (or a `KJ6TTN-forms` folder on any stick).
The newest is used at start. Without it, the start screen shows a red warning.

## Not in this test version
- Menu choice 3 (install onto the laptop, erasing Windows) only shows its warning page and Back.
- A stick set up on one laptop is "from another server" on a second laptop (an admin takes it over, as today).

## Building it
`bootstick/build-image.sh base | custom | image` on an Ubuntu machine with internet, as root (see the script's top).
The image has one FAT32 partition labelled KJ6TTNBOOT and starts on both BIOS and UEFI laptops, with Secure Boot on
(signed Ubuntu shim, GRUB and kernel). Write it with Rufus (it picks DD image mode for .img files).

## Log on the stick, sync record (19 Nov 2026)
- `kj6ttn-sticklog` (every image, asleep unless turned on) writes this start's log to `KJ6TTN-boot-stick/logs/` on the
  boot stick every minute and at shut down; with no boot stick in, on approved message sticks instead. Level from the
  stick's record (`logging`: full / light / off, written by the station that made it, from its channel) or a
  `LOGGING-FULL.txt` / `LOGGING-LIGHT.txt` / `LOGGING-OFF.txt` file; `BOOTSTICK_TEST_LOG=1` builds always log fully.
  The folder is kept under 100 MB (logs a station has collected go first).
- `kj6ttn-prepare` opens the boot stick again read-write once the laptop runs from memory (`99-kj6ttn-usb.rules`).
- A station's USB helper collects the logs, appends to `KJ6TTN-boot-stick/sync.txt` and lists them in
  `logs/collected.txt`; the forms program sends them to the hub (`winlink_forms/stick_logs.py`). The laptop itself
  does not collect (`HANDOFF_COLLECT_LOGS=0`).
