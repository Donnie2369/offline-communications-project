#!/usr/bin/env python3
"""make-install-kit.py - build the Recovery Kit item "Install a new server" (2026-10-20).

Run on the computer that builds updates (needs git and the Python 'markdown' package), from the repository:

    python3 setup/make-install-kit.py OUT_FOLDER

OUT_FOLDER gets:
  START-HERE.txt           what to do, in order, for Windows, Mac and Linux
  install-guide.html       docs/INSTALL-UBUNTU.md as one page that works offline (pictures included)
  get-server.sh            the one-line start; fetches the server files from a station with a code
  server-files.tar.gz      this server's program files: the repository at HEAD (git archive), so no
                           passwords, .env, certificates or evacuee data can be in it
  SHA256SUMS
An update package copies OUT_FOLDER into data/recovery-kit/9-rebuild-this-server/Install_a_new_server/.
"""

import base64
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STYLE = """
:root{--bg:#fff;--fg:#1d2433;--mute:#5b6577;--line:#d9dee7;--code:#f3f5f8;--accent:#b4461f}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--fg:#e6e9ef;--mute:#a3abb9;--line:#333a45;--code:#1e232b;--accent:#f08a5d}}
body{background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:60rem;margin:0 auto;padding:1rem}
h1,h2,h3{line-height:1.25}h2{border-top:1px solid var(--line);padding-top:1rem;margin-top:2rem}
code,pre{background:var(--code);border-radius:4px;font-family:ui-monospace,Consolas,monospace;font-size:.92em}
code{padding:.1em .3em}pre{padding:.7rem;overflow-x:auto}pre code{padding:0}
table{border-collapse:collapse;width:100%;margin:.6rem 0;display:block;overflow-x:auto}
th,td{border:1px solid var(--line);padding:.35rem .5rem;text-align:left;vertical-align:top}
img{max-width:100%;height:auto;background:#fff;border:1px solid var(--line);border-radius:6px;margin:.4rem 0}
a{color:var(--accent)}.foot{color:var(--mute);font-size:.85em;margin-top:2rem}
"""

START = """START HERE - install a new server like this one
=================================================
(made {when}; from this station's Recovery Kit, group "Rebuild this server")

Which computer? START-HERE-by-device.txt (in this folder) lists the files for each kind.
What you need: a mini PC (Intel or AMD, 8 GB memory or more; the portable kit uses a Beelink Mini S),
a monitor and wired USB keyboard, a network cable to this station's network, a USB stick of 8 GB or more
(it is erased), and a laptop (Windows, Mac or Linux).

1. Open install-guide.html (in this folder) in any web browser. It works with no internet.

2. Download from this Recovery Kit (Manager > Offline Resources, or https://<this station>/recovery/):
     Ubuntu Server (LTS), amd64 ............ group 1 "Operating systems"
     a USB writer ........................... group 2 "Rescue and USB tools":
         Windows: Rufus (or balenaEtcher)
         Mac:     balenaEtcher (x64 for Intel Macs, arm64 for Apple-chip Macs)
         Linux:   balenaEtcher (.deb), or GNOME Disks > Restore Disk Image
     signing in from the laptop ............. Windows: PuTTY / WinSCP (group 5 "Utilities")
                                              Mac and Linux: built in (Terminal: ssh)
   Raspberry Pi instead of a mini PC: Ubuntu Server for ARM and Raspberry Pi, written with
   Raspberry Pi Imager (group 1; Windows, Mac and Linux versions).

3. Follow the guide, parts A to E: write the stick, start the mini PC from it, install Ubuntu Server.
   Read part G first: which steps can't be undone, and what to do if the power cuts out.

4. Ask this station's admin for a code: Manager > System > "Share with a new server" > Make a code.

5. On the new server (signed in at its screen, or with PuTTY / ssh):
     curl -kfsSL https://<this station>/recovery/9-rebuild-this-server/Install_a_new_server/get-server.sh -o get-server.sh
     bash get-server.sh --from <this station>
   It asks for the code, fetches the server's program files, and starts the setup questions.
   At the "content" question press Enter to skip, or choose 1 with a USB seed drive (a Data backup from another
   station; fastest, 34 minutes for 1.7 TB from a USB SSD). Afterwards, copy the library, File Browser files and
   Recovery Kit on the new server's Manager: Offline Resources > Copy from another station (about 4 hours for
   1.5 TB over a cable; it carries on if stopped).

Files here:
  install-guide.html    the full guide with pictures
  get-server.sh         step 5
  server-files.tar.gz   the program files (handed out with a code only; get-server.sh fetches it)
  START-HERE-by-device.txt  which files for which computer (Intel/AMD mini PC, Raspberry Pi)
  vendor-data           Raspberry Pi only: copy onto the card's system-boot drive after writing it (first start)
  pi-first-start.sh     Raspberry Pi only: the same setup by hand:  sudo bash /boot/firmware/pi-first-start.sh
  SHA256SUMS            fingerprints of these files
"""


# 2026-10-30 ("keep the recovery files organized so everything needed for each type of device" is easy to find).
# Organised by processor (the only thing that differs), with this index by device name on top.
BY_DEVICE = """WHICH FILES FOR WHICH COMPUTER, AND WHAT EACH PROGRAM IS FOR
=============================================================
(made {when}; Recovery Kit group "Rebuild this server". Every server below uses the same install guide,
start script and server files in the folder Install_a_new_server. Only two things differ: the operating
system download and the saved programs, and both depend on the computer's PROCESSOR, not its brand.)

EASIEST (3 Nov 2026): the folder  Install_on_each_device  (next to Install_a_new_server) has one folder for each
kind of computer (Raspberry Pi 5, PC or laptop, Windows laptop, Chromebook, Mac), with numbered folders saying
exactly what to write or copy onto its SD card and USB drives, and a READ ME FIRST in each.  The notes below
are the long version.

NOT SURE WHAT YOU HAVE?
  - A small board with "Raspberry Pi" printed on it: the Raspberry Pi section.
  - Anything else that runs Windows or Linux today (Dell OptiPlex, Beelink, Intel NUC, most laptops):
    the Intel/AMD section. On Linux, the command  uname -m  says x86_64 (Intel/AMD) or aarch64 (Pi).

INTEL / AMD MINI PC as a SERVER  (the QTH's Dell OptiPlex 7040 Micro, the gobox's Beelink Mini S, any similar PC)
  1. Operating system:  group 1 > Ubuntu Server (LTS) > ...-live-server-amd64.iso
  2. Write it to a USB stick (8 GB or more) on your laptop:  Rufus (Windows) or balenaEtcher (Mac, Linux)
  3. Guide and start:   Install_a_new_server/START-HERE.txt, then install-guide.html
  4. Saved programs:    This_server_s_Docker_images (the .tar files at the top of that folder).
     The installer takes them by itself, from this station, with a code.
  Needs: 8 GB memory or more; a drive of 256 GB or more (1 TB or more for the whole library).

RASPBERRY PI 5 as a SERVER  (the USB-stick messaging kit; 8 GB model)
  1. Operating system:  group 1 > Ubuntu Server for ARM and Raspberry Pi > ...-preinstalled-server-arm64+raspi.img.xz
  2. Write it to the SD card on your laptop:  Raspberry Pi Imager (Windows, Mac, Linux), "Use custom", that file.
     The laptop needs a microSD card reader (a small USB one). Use one marked SDXC for a 64 GB or larger card:
     a reader marked only "SDHC" reads cards up to 32 GB and may not see a 64 GB card at all.
  3. Guide and start:   Install_a_new_server/START-HERE.txt, then install-guide.html (Raspberry Pi part)
  4. Saved programs:    This_server_s_Docker_images/Raspberry_Pi_arm64 (the Pi versions; its README lists what
     is in it). The installer on a Pi takes only these, by itself, with a code.
  5. Right after writing the card, still on the laptop: copy the file  vendor-data  (Install_a_new_server) onto
     the card's "system-boot" drive.  Then on the Pi (no network needed): sign in as ubuntu / ubuntu, set a new
     password when asked, press Enter, and answer the questions (date and time, your own user).
     Forgot vendor-data?  Copy pi-first-start.sh there instead, and type:  sudo bash /boot/firmware/pi-first-start.sh
  Needs: the official Raspberry Pi 27 W USB-C power supply (5.1 V, 5 A).  In testing (30 Oct 2026) a plain
  12 V to 5 V 5 A converter froze the first start; another supply started it at once.  A 64 GB or larger microSD
  card (or an NVMe drive on an M.2 HAT); a network cable to this station for the install.
  A second network port (USB 3 gigabit adapter) only when it runs its own Wi-Fi access point.
  KEEP WITH THE PI: a USB microSD card reader, so any laptop can write the card (most laptops have no
  microSD slot). Get one marked SDXC (or "UHS-I", USB 3): a reader marked only "SDHC" reads cards up to
  32 GB, and the Pi's 64 GB card is SDXC. A spare, already-written microSD card in a labelled case. The Pi 5
  clock battery (official "RTC battery", plugs into the BAT socket): without it the clock is wrong after every
  power cut. And this page, printed.
  Screen edges cut off on a TV?  In the TV's picture menu choose "Just Scan" (or 1:1, Screen Fit, PC).

A WINDOWS, MAC OR LINUX LAPTOP, for one person  (the "personal edition": the library on your own laptop)
  Not a server: no messages, no Wi-Fi for others. The library, info pages and Recovery Kit in your browser.
  Built 21 Oct 2026, not yet tried on real laptops, and not yet in this Recovery Kit: ask for it.
  Until then, to read the library on a laptop:  group 5 > Kiwix Desktop (Windows, Linux), and copy the
  .zim books you want from the station.  On an Android phone: group 5 > Kiwix for Android.

OTHER ARM COMPUTERS (not tested): as the Raspberry Pi, with Ubuntu Server for ARM (...-live-server-arm64.iso).


THE PROGRAMS: WHAT EACH IS FOR, AND WHEN TO CHOOSE IT
------------------------------------------------------
The system for the server (group 1 "Operating systems")
  Ubuntu Server (LTS), amd64 .iso ........ CHOOSE for every Intel/AMD server. Our installer is tested on it.
                                            It has no desktop: you work on it from a laptop (PuTTY or ssh).
  Ubuntu Server for ARM and Raspberry Pi . CHOOSE for a Raspberry Pi: the file ending +raspi.img.xz.
                                            (The ...arm64.iso in the same place is for other ARM computers.)
  Raspberry Pi OS Lite (64-bit) .......... The Pi's own system. Use it only if Ubuntu will not start on a Pi;
                                            our installer is tested on Ubuntu.
  Ubuntu Desktop, Linux Mint, Debian,
  Fedora, Raspberry Pi OS with desktop .... NOT for a server. For a desk computer or laptop that people use
                                            (Linux Mint is the easiest for people used to Windows).
  Windows 10/11 and macOS installers ..... To reinstall a laptop (Windows still needs a licence key).
  Proxmox VE, Alpine, Debian network ..... For technicians; not needed for this server.

Writing the system onto a USB stick or SD card (groups 1 and 2) - on your laptop, before the install
  Rufus (Windows) ........................ CHOOSE on a Windows laptop, for a mini PC's USB stick.
  balenaEtcher (Windows, Mac, Linux) ..... CHOOSE on a Mac or Linux laptop; the same job as Rufus.
  Raspberry Pi Imager (Windows, Mac, Linux) CHOOSE for a Raspberry Pi's SD card. "Use custom" picks the file from
                                            this kit; its settings set the user name and turn on SSH first.
                                            (The laptop reads the card through a USB microSD reader: SDXC for 64 GB+.)
  Ventoy ................................. One stick that holds many .iso files: a technician's stick, not needed here.

Working on the server from your laptop (group 5 "Utilities")
  PuTTY (Windows) ........................ Typing commands on the server (SSH). On a Mac or Linux: Terminal, ssh.
  WinSCP (Windows) ....................... Copying files to and from the server (update packages, lists).
  KeePassXC .............................. Keeping the passwords you choose during the install, offline.
  7-Zip (Windows) ........................ Opening .tar.gz and .xz files (Windows cannot by itself).

If something goes wrong (group 2 "Rescue and USB tools")
  CrystalDiskInfo (Windows), smartmontools  Is a disk failing?
  Memtest86+ ............................. Is the memory failing (random crashes)?
  SystemRescue, GParted Live ............. Repair a disk or a computer that will not start.
  Clonezilla Live, Rescuezilla ........... Copy a whole working disk to a file, and back.
  ShredOS ................................ Wipe a disk before a computer is given away or rebuilt.

The saved programs (group 9) are chosen for you: the installer looks at the processor and takes the right set.
"""


def inline_images(html: str, base: str) -> str:
    def repl(m):
        src = m.group(2)
        path = os.path.normpath(os.path.join(base, src))
        if src.startswith(('http:', 'https:', 'data:')) or not os.path.isfile(path):
            return m.group(0)
        mime = 'image/svg+xml' if path.endswith('.svg') else 'image/png' if path.endswith('.png') else 'image/jpeg'
        with open(path, 'rb') as f:
            data = base64.b64encode(f.read()).decode()
        return '%sdata:%s;base64,%s%s' % (m.group(1), mime, data, m.group(3))
    return re.sub(r'(<img[^>]*\bsrc=")([^"]+)(")', repl, html)


GUIDE_PAGE = os.path.join(ROOT, 'docs', 'install-guide.html')   # 12 Dec 2026: made at release time, copied by stations


def this_version() -> str:
    try:
        with open(os.path.join(ROOT, 'winlink_forms', 'VERSION'), encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return 'unknown'


def guide_html(sha: str = '') -> str:
    """docs/INSTALL-UBUNTU.md as one offline page.  Needs the Python 'markdown' package, so it runs where releases are
    made (python3 setup/make-install-kit.py --guide); stations copy docs/install-guide.html instead."""
    import markdown
    md_path = os.path.join(ROOT, 'docs', 'INSTALL-UBUNTU.md')
    with open(md_path, encoding='utf-8') as f:
        text = f.read()
    body = markdown.markdown(text, extensions=['tables', 'fenced_code', 'toc', 'sane_lists'])
    body = inline_images(body, os.path.dirname(md_path))
    # links to other repository pages do not exist offline: keep the words, drop the link
    body = re.sub(r'<a href="(?!https?:|#)[^"]*">([^<]*)</a>', r'\1', body)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Install a new server</title><style>%s</style></head><body>%s'
            '<p class="foot">Offline copy of docs/INSTALL-UBUNTU.md, version %s.</p></body></html>'
            % (STYLE, body, sha or this_version()))


# The Pi's sign-in starts setup by itself, once, until it has been done (or skipped with n).
PI_LOGIN_HOOK = r"""# kj6ttn: first sign-in on a new Pi starts its setup (made by pi-first-start / vendor-data)
if [ -t 0 ] && [ ! -e /var/lib/kj6ttn/pi-first-start.done ] && [ ! -e "$HOME/.kj6ttn-setup-skipped" ]; then
    echo ""
    echo "  This Pi is new.  Let's finish setting it up: time, name and your own user (about 2 minutes)."
    printf "  Press Enter to start (or type n then Enter to do it later with:  sudo setup ) "
    read -r _a
    case "$_a" in [Nn]*) touch "$HOME/.kj6ttn-setup-skipped";; *) sudo /usr/local/bin/setup;; esac
    unset _a
fi
"""


def pi_vendor_data():
    """cloud-init vendor-data for the Raspberry Pi's system-boot drive: an extra file, read with the image's own
    user-data (that one keeps ubuntu / ubuntu, change at first sign-in).  No password in it."""
    import base64
    script = open(os.path.join(ROOT, 'setup', 'pi-first-start.sh'), 'rb').read()
    b64 = lambda b: base64.b64encode(b).decode()
    return ('#cloud-config\n'
            '# KJ6TTN: copy this file onto the Raspberry Pi card\'s "system-boot" drive, right after writing the card.\n'
            '# First start: time zone and name set by themselves; the first sign-in then starts "setup" (clock, own user).\n'
            'timezone: America/Los_Angeles\n'
            'hostname: kj6ttn-pi\n'
            'manage_etc_hosts: true\n'
            'write_files:\n'
            '  - path: /usr/local/bin/setup\n'
            '    permissions: "0755"\n'
            '    encoding: b64\n'
            '    content: %s\n'
            '  - path: /etc/profile.d/zz-kj6ttn-first-start.sh\n'
            '    permissions: "0644"\n'
            '    encoding: b64\n'
            '    content: %s\n' % (b64(script), b64(PI_LOGIN_HOOK.encode())))


def write_station_texts(out: str, when: str) -> None:
    """The files every copy of the folder has besides the program files (no git, no markdown: stations run this too)."""
    shutil.copy(os.path.join(ROOT, 'setup', 'get-server.sh'), os.path.join(out, 'get-server.sh'))
    shutil.copy(os.path.join(ROOT, 'setup', 'pi-first-start.sh'), os.path.join(out, 'pi-first-start.sh'))
    shutil.copy(os.path.join(ROOT, 'setup', 'install-server.sh'), os.path.join(out, 'install-server.sh'))
    with open(os.path.join(out, 'START-HERE.txt'), 'w', encoding='utf-8', newline='\r\n') as f:   # opens in Notepad too
        f.write(START.format(when=when))
    with open(os.path.join(out, 'START-HERE-by-device.txt'), 'w', encoding='utf-8', newline='\r\n') as f:
        f.write(BY_DEVICE.format(when=when))
    with open(os.path.join(out, 'vendor-data'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(pi_vendor_data())


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--guide':
        # 12 Dec 2026: run where releases are made; the page is checked in so stations can copy it with no internet.
        with open(sys.argv[2], 'w', encoding='utf-8') as f:
            f.write(guide_html())
        print('wrote %s' % sys.argv[2])
        return
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    sha = subprocess.check_output(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], text=True).strip()
    dirty = subprocess.check_output(['git', '-C', ROOT, 'status', '--porcelain', '--untracked-files=no'], text=True).strip()
    if dirty:
        print('note: uncommitted changes are NOT in server-files.tar.gz (it is made from HEAD %s)' % sha)
    # The update packages (setup/packages) are not part of a server: leave them out (30 Oct: one of them held an
    # earlier server-files.tar.gz, which doubled the size).
    subprocess.check_call(['git', '-C', ROOT, 'archive', '--format=tar.gz', '--prefix=offline-communications-project/',
                           '-o', os.path.abspath(os.path.join(out, 'server-files.tar.gz')), 'HEAD', '--',
                           '.', ':(exclude)setup/packages'])
    with open(os.path.join(out, 'install-guide.html'), 'w', encoding='utf-8') as f:
        f.write(guide_html(sha))
    # get-server.sh, the Raspberry Pi first-start files (Linux line ends: bash needs them), install-server.sh, START texts
    write_station_texts(out, time.strftime('%Y-%m-%d'))
    names = ['START-HERE.txt', 'START-HERE-by-device.txt', 'install-guide.html', 'get-server.sh', 'pi-first-start.sh',
             'install-server.sh', 'vendor-data', 'server-files.tar.gz']
    with open(os.path.join(out, 'SHA256SUMS'), 'w') as f:
        for n in names:
            with open(os.path.join(out, n), 'rb') as g:
                f.write('%s  %s\n' % (hashlib.sha256(g.read()).hexdigest(), n))
    for n in names:
        print('%10d  %s' % (os.path.getsize(os.path.join(out, n)), n))


if __name__ == '__main__':
    main()
