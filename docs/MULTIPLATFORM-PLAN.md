# Installing the server on other kinds of computers (plan, 31 Oct 2026)

The owner, 30 Oct 22:28: "work on all those other packages ... the installation for the different types of
computers, Windows, as well as other popular devices people may use."  22:31: "if there are particular devices
where we know we're good, I'm OK pushing forward with it as an example.  In case there's a disaster tomorrow
night, we have built as far as we can."

Every path below works with **no internet**, from a USB stick made on the QTH (or from another station).
Built on branch `multiplatform` (from after-fair).  Nothing here is on the QTH, the gobox or the Pi yet.

## The short answer

| Device | Can it be the server? | Status 31 Oct |
|---|---|---|
| Raspberry Pi 5 (8 GB) | **Yes.** The proven path (clean offline install 30 Oct). | In use; unchanged |
| Raspberry Pi 4 (4 or 8 GB) | **Yes**, the same Pi stick.  Slower; USB-only kit recommended. | Small fix built (no Pi 5 power question on a Pi 4); not tried on a Pi 4 |
| Old Intel/AMD laptop or desktop, wiped to Ubuntu | **Yes.** Same as the QTH and gobox. | **PC offline stick built** (mirrors the Pi stick); tested here in a throwaway folder, not on a real PC |
| Windows 10/11 PC, keeping Windows | **Yes, as a station that joins an existing network** (not as a kit that hands out addresses). | **Windows package built** (WSL2 + Ubuntu + Docker, all from the stick); not tested on Windows |
| Mac (Apple chip or Intel) | Possible as a station, not as a kit.  Needs Docker Desktop. | Plan only |
| Orange Pi / other arm boards | Maybe, only with an Ubuntu 26.04 image for that board. | Plan only |
| NAS (Synology, QNAP) | Only with an IT person: its own web pages hold ports 80 and 443. | Plan only; not for a stressed volunteer |
| Chromebook | **No** as a server (its Linux needs internet to set up; school/work ones block it).  Fine as a browser. | Not planned |
| Phone or tablet | **No** as a server.  Fine to fill in forms. | Not planned |

Recommended order: **1 PC stick, 2 Pi 4 on the Pi stick, 3 Windows, 4 Mac, then the rest only if asked.**

## What every path shares

The server is Docker programs plus the server's files.  So every computer needs the same four things, all on
the stick: (1) Docker for that computer, (2) the server's files (`server-files.tar.gz`), (3) the programs
(Docker images) **built for that computer's processor**, (4) this station's site settings (no passwords).
Intel/AMD computers (PCs, Windows, Intel Macs, Intel NAS) all take the **amd64** set; Raspberry Pis, Apple-chip
Macs and arm boards take the **arm64** set (the Pi set).

Lessons from the 30 Oct clean Pi install, used everywhere below: short entries, no quotes or `~` to type, every
question says "(Enter = ...)", the stick starts what it can by itself, never sit silent, a computer with no clock
battery goes back in time (checked against the stick's date), the stick's programs must match the code (BUILT.txt),
install programs like Imager or Rufus onto C:, not onto the stick or card.

---

## 1. Old Intel/AMD laptop or desktop wiped to Ubuntu (the main path) - BUILT

**What works:** everything the gobox does (it is the same kind of computer): full kit or station, library,
Pat, USB sticks, kit network.  A laptop with one network port (or a USB network adapter) can be the network
for a kit, like the Pi.  4 GB memory: USB-only kit only; 8 GB or more: full kit.

**Gap closed tonight:** until now a PC needed internet, or a cable to a working station plus a share code.
Now there is a **PC offline install stick** (`KJ6TTN-PC-INSTALL`), made on the QTH like the Pi stick.

**Steps for a stressed non-programmer** (docs/INSTALL-PC-STICK.md):
1. Two sticks: the Ubuntu installer stick (Rufus, guide parts A-B) and the PC install stick (from the QTH).
2. Install Ubuntu Server 26.04 (guide parts C-D; with no network, pick "Continue without network").
3. Sign in, plug in the PC install stick, type:
   `sudo mount -L KJ6TTN /mnt`  then  `bash /mnt/KJ6TTN-PC-INSTALL/install.sh`
4. It checks the stick, installs Docker, puts the files in place, copies the programs, offers "keep running
   with the lid closed" on a laptop, then starts setup's questions.  About 20 to 40 minutes.
5. Later, a newer stick: plug it in, type `update-server`.

**On the stick:** install.sh, update.sh, START-HERE.txt, STICK-KIND, Docker for Ubuntu 26.04 amd64 and the
helpers (avahi, mdns, dnsmasq, chrony, tmux), the server files, the amd64 programs (about 7 to 11 GB), site
settings, fingerprints.  A 32 GB stick, exFAT, named **KJ6TTN** when formatted.  Optional: the windows folder.

**Risks:** Secure Boot or a BIOS boot menu key the user can't find (guide has a table); a PC with no wired port
(use a USB network adapter; Wi-Fi alone can't be the kit network); the laptop lid (handled); a PC whose disk is
erased by mistake (the Ubuntu install is the one step that can't be undone; guide part G); Ubuntu version
different from the stick's Docker (stick says so).

**Next (not built):** ONE stick for everything with Ventoy (the Ubuntu installer and the PC install folder on
the same exFAT stick; Ventoy needs Secure Boot off or a one-time key enrolment, so test first).  Later: Ubuntu
"autoinstall" with no questions (dangerous: it erases the disk without asking; only with a big warning screen).

## 2. Raspberry Pi 4 - small fix BUILT, same stick

**What works:** the Pi stick is for any 64-bit Pi on Ubuntu 26.04 (the installer checks arm64, not the model).
Pi 4 8 GB: full kit possible but slow; USB-only kit recommended (9 programs).  Pi 4 4 GB: USB-only only.
Pi 4 2 GB or less, Pi 3, Pi Zero: not realistic (memory).

**Differences from the Pi 5:** official supply is 5.1 V 3 A USB-C (15 W), not 27 W; no "5 A supply" question
(built: `sudo setup` asks it only on a Pi 5); no clock chip at all (no battery option: the clock is set at every
start, which `sudo setup` and the install already handle); USB 3 ports are the blue ones (same); one network
port (same as the Pi 5: the Pi is the network); about half the speed (install about 40-60 minutes).

**Steps:** exactly the Pi 5 steps (docs/PI-EDITION.md), with Imager's "Raspberry Pi 4" choice.
**Test needed:** a real Pi 4 (the owner or a club member).

## 3. Windows 10/11 PC, keeping Windows - BUILT (not tested on Windows)

**The way:** WSL2 (Windows' own Linux, built in) with Ubuntu 26.04 inside it, and Docker inside that Ubuntu.  The
same PC install stick then installs the server inside it.  No Docker Desktop (it needs sign-in and a licence
question for big organisations, and its own installer is 600 MB more).
A whole virtual machine (VirtualBox/Hyper-V) was considered: it would allow USB sticks and the kit network,
but it's two more programs to install and configure; WSL is built into Windows.  Kept as plan B.

**What works:** the website, the public form, served agency forms, the Manager, Pat (P2P from Winlink Express on
the same laptop or the network), the library.  Other devices reach it at the Windows PC's own address
(http://<PC address>).

**What does NOT work on Windows (said plainly in the guide):**
- **Not a kit network:** Windows keeps its own network; the server can't hand out addresses or names
  (no kj6ttn.com name, no Wi-Fi pop-up).  Use a router or access point that hands out addresses.
- **USB sticks:** the server can't see them (WSL doesn't pass USB sticks in).  Use the Manager's
  "Download (zip)" of every message and copy it to the stick in File Explorer.
- **Sleep and restarts:** Windows sleeps, and Windows Update restarts it.  The installer sets "never sleep"
  and "lid closed: do nothing" (with an undo), and starts the server at every Windows start.
- **Windows 10:** WSL's "mirrored" networking needs Windows 11 22H2 or later.  On Windows 10 the server is
  reached through port forwarding that the start-up task sets each time (the WSL address changes).
- Needs virtualization on in the BIOS (most PCs from 2015 on have it; some ship with it off).

**Steps** (docs/INSTALL-WINDOWS.md): plug in the PC install stick (made with the Windows parts), open its
`windows` folder, right-click `INSTALL.cmd` > Run as administrator; answer the questions (Enter keeps the
answer shown); it may ask for one Windows restart, then run INSTALL.cmd again; a black Ubuntu window opens and
the same PC stick install runs inside it; at "Is this a portable kit?" answer **n**.

**On the stick (windows folder):** INSTALL.cmd, Install-KJ6TTN.ps1, Start-KJ6TTN.ps1 (the start-up task),
Undo-KJ6TTN.ps1, the WSL installer (wsl.x64.msi, about 200 MB, from Microsoft's GitHub page), Ubuntu 26.04 for
WSL (about 350 MB, from Ubuntu's cloud-images site).  Both are downloaded by the stick maker on the QTH.

**Risks:** untested on a real Windows PC; company PCs may block WSL or virtualization (Group Policy); a Windows
PC with Hyper-V-based anti-cheat or other virtual machine programs may clash; the start-up task's "start
without signing in" (S4U) is not proven with WSL: if it fails, sign in once after each restart.

## 4. Mac - PLAN ONLY

**Realistic:** as a station that joins a network, with Docker Desktop for Mac (its .dmg installs with no
internet; the "sign in" screen can be skipped).  Apple-chip Macs (M1 and later) take the **Pi set** (arm64);
Intel Macs take the PC set (amd64).  The server's folder and setup are the same; no kit network, no USB stick
helper (macOS mounts sticks itself), sleep must be turned off (System Settings, or `caffeinate` while it runs).
Docker Desktop's terms: free for personal use and small organisations (under 250 people and under $10 million).
**Not built:** setup.sh assumes Ubuntu (apt, systemd, netplan).  A Mac path needs a smaller "mac-start.sh" that
loads the programs and runs `docker compose up` with a ready .env.  About a day's work plus a Mac to test on.
Colima (free, no licence question) is the other choice, but it is installed with Homebrew (internet).

## 5. Other single-board computers (Orange Pi 5, Rock 5, Odroid) - PLAN ONLY

They are arm64, so the Pi set of programs runs.  The catch is Ubuntu: the stick's Docker is for Ubuntu 26.04,
and these boards need their own Ubuntu or Armbian image (often older, or Debian).  Path: an Ubuntu 26.04 image
for the board (e.g. the community ubuntu-rockchip images), then the Pi stick as is.  If only Debian or an older
Ubuntu exists, the stick maker needs a second Docker download for that system.  Test needed on a real board.

## 6. NAS (Synology, QNAP) - PLAN ONLY, IT person

Synology "Container Manager" and QNAP "Container Station" run Docker programs, and can load our .tar programs
(Intel models take the PC set; ARM models the Pi set).  But: the NAS's own pages hold ports 80 and 443 (the
server's front door needs them), there is no apt/systemd for setup.sh, USB sticks belong to the NAS, and every
model is different.  Realistic only for an EOC's IT person running the library or the website on a different
port.  Not for a volunteer under stress.  Better: put a mini PC or a Pi beside the NAS and use the NAS for
backups.

## 7. Chromebook, phones, tablets - NOT REALISTIC as servers

- **Chromebook:** its Linux (Crostini) is downloaded when turned on (internet needed), school and work
  Chromebooks usually block it, Docker inside it is unsupported, and it sleeps when the lid closes.  An old
  Chromebook could be wiped to Ubuntu with replacement firmware: a technician's job, not for a shelter.
  As a **browser** to fill in forms or run the Manager: yes.
- **Phones and tablets (iPhone, Android, iPad):** can't run Docker.  They are the visitors' devices.
- **32-bit or tiny computers** (Pi 3 and older, Pi Zero, netbooks with 2 GB): not enough memory.

---

## Built and tested, 31 Oct 2026 overnight (branch multiplatform, commits deefb28 and 2d4137c, pushed)

Nothing here is on the QTH, the gobox or the Pi.  after-fair and main were not touched.

| Piece | File(s) | Tested how | Not tested |
|---|---|---|---|
| PC set of programs (amd64) | `setup/save-images-arm64.sh --amd64` (default arm64 run unchanged) | shellcheck; review | a real run on the QTH (needs Docker + internet) |
| PC install stick maker | `setup/make-pc-stick.sh` (`--check`, `--windows`, `--kit-images`) | full dry run in a throwaway folder: stick made, every fingerprint read back, second run copies nothing, refuses stale programs, refuses a half-made set, refuses old server files, kit-images path | Docker's package download, a real USB stick, site settings |
| Install from the stick | `setup/stick-install.sh` (install.sh on the stick; PC, inside Windows, later the Pi) | dry run into a pretend new computer: files, .env, programs in the right folder, second run skips, refuses a Pi, wrong clock, damaged file | Docker really installing, programs loading, setup on a real PC |
| Update from the stick | `setup/stick-update.sh` (update.sh) | dry run: changed file put back, old one in before/, .env untouched | the program-loading half |
| install-server / update-server | `setup/stick-commands.sh` | finds the stick as a Windows drive letter; update vs install; Pi refuses PC stick | real USB disks, WSL drive mounting |
| Laptop lid / sleep | `setup/pc-keep-awake.sh` (`--undo`) | in a pretend root folder: file written, undo removes it, copy kept | on a real laptop |
| setup.sh | "What kind of kit?" on any kit (Enter = 2 on a PC, 1 on a Pi, or the earlier choice); a one-port PC can be the network; no kit network inside Windows | test_setup 82 ok; install demo check in step; demo and guide row updated | - |
| Pi 4 | `setup/pi-first-start.sh`: no 5 A question unless the model is a Pi 5 | model check by hand | a real Pi 4 |
| Windows package | `windows/INSTALL.cmd`, `Install-KJ6TTN.ps1`, `Start-KJ6TTN.ps1`, `Undo-KJ6TTN.ps1`, `UNDO.cmd`, `START-HERE-WINDOWS.txt` | read through by an independent reviewer (no PowerShell here); ASCII, CRLF, brackets balanced; 13 of its findings fixed | **everything on real Windows** |
| Guides | `docs/INSTALL-PC-STICK.md`, `docs/INSTALL-WINDOWS.md`, `docs/PI-EDITION.md` (Pi 4), this plan | - | the Install Guide / demo pages are not republished (branch only) |

Tests: `bash setup/tests/test_multiplatform.sh` (89 ok), `bash setup/tests/test_setup.sh` (82 ok),
`python3 setup/check-install-demo.py` (all in step).

Left from the review for later: the update tool doesn't remove old program files from the stick; install.sh,
update.sh and stick-commands.sh are checked only by SHA256SUMS.top (the PC checks SHA256SUMS); on merge, link the
new guides from INSTALL-UBUNTU.md / START-HERE-by-device and republish the guide pages; make-pi-stick could switch to
the generic stick-install/stick-update after Monday (the Pi stick's own scripts were left alone on purpose).

## For the owner to decide or test

1. A real **old PC or laptop** at the QTH: make the PC stick (`bash setup/make-pc-stick.sh`), install on it
   with no network.  (The first PC stick also needs the PC set of programs: `bash setup/save-images-arm64.sh --amd64`,
   about 15 to 30 minutes.)
2. A **Windows** laptop to try the Windows package on (a spare one; it turns on WSL and changes sleep settings,
   with an undo).
3. A **Pi 4** (anyone's) to try the Pi stick on.
4. Whether laptops/PCs may also offer the **USB stick only** kind of kit (built: setup asks "What kind of kit?" on
   any kit now, Enter keeps full kit on a PC, USB stick only on a Pi).
5. Ventoy for one stick (needs a test), and whether Mac is worth a day's work.
