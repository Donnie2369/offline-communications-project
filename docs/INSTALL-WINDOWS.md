# The server on a Windows 10/11 PC (keeps Windows)

31 Oct 2026, branch multiplatform.  **NOT TESTED ON A REAL WINDOWS PC YET.**  Try it on a spare PC first.

## What it is

Windows has its own Linux built in (WSL 2).  The installer puts Ubuntu 26.04 inside it, then the same PC install
stick installs the server inside that Ubuntu.  No internet, no Docker Desktop, no account.

| Works | Doesn't work on Windows |
|---|---|
| Website, public message form, served agency forms, Manager | Being the network (no addresses handed out, no kj6ttn.com name, no Wi-Fi pop-up): use a router or access point that hands out addresses |
| Pat, so Winlink Express can collect messages | USB sticks inside the server: download every message from the Manager (zip) and copy it to a stick in File Explorer |
| The library (if copied in) | Sleep: the installer turns sleep off (on charger and battery) and lid closed = keep running |

Other devices open it at the PC's own address (for example http://192.168.1.50).  On Windows 10 the ports are
forwarded, so the server sees every visitor as coming from the PC itself.

**For a shelter kit that is its own network, wipe a spare laptop and use the PC install stick
(docs/INSTALL-PC-STICK.md) instead.**

## Needs

- Windows 10 version 2004 or newer, or Windows 11 (Windows 11 22H2 or newer is best), 64-bit, Intel or AMD
  (not ARM/Snapdragon).
- Virtualization on in the BIOS (the installer says so if it's off, and how to turn it on).
- 8 GB of memory or more, 40 GB free on C:, the charger plugged in.
- Signed in as a user who is an administrator.  Company PCs may block WSL.
- The PC install stick made with `bash setup/make-pc-stick.sh --windows` (it adds the `windows` folder: WSL's
  installer and Ubuntu 26.04 for WSL, downloaded on the QTH).

## Steps

1. Plug in the stick.  In File Explorer open it, then the **windows** folder.
2. Right-click **INSTALL.cmd** > **Run as administrator** > Yes.
3. Answer its questions; Enter keeps the answer shown.
   - It may say **Windows must restart once**: Enter restarts.  Sign in again and do step 2 again.
   - It asks a name for the server's Ubuntu user (Enter = kj6ttn) and a password, typed twice in Ubuntu's own
     prompt (your typing may show as stars, or not at all: both are normal, the keyboard is working).  Keep it in your password manager; it is not saved in any file.
4. A black Ubuntu window opens and installs the server (20 to 40 minutes).  Its questions: Enter keeps the
   answer shown.  Internet **n**.  **Is this a portable kit? n**.
5. When it says SETUP IS FINISHED, close that window.  The first window shows the PC's address.

| Step | What it changes in Windows | Undo |
|---|---|---|
| 2 | Turns on Virtual Machine Platform and Windows Subsystem for Linux | listed in C:\KJ6TTN\backup\UNDO.txt |
| 3 | Installs WSL from the stick if missing or older than 2.0 | Settings > Apps |
| 4 | Ubuntu as "KJ6TTN" in C:\KJ6TTN\wsl | not undone (it holds the messages) |
| 6 | `.wslconfig` (network, memory 75%; your own lines kept), firewall rules for 80, 443, 8774, never sleep, lid = keep running, a start-up task "KJ6TTN server", a desktop icon | **C:\KJ6TTN\UNDO.cmd** (Run as administrator) |

Every change is written down first in C:\KJ6TTN\backup.  Logs: C:\KJ6TTN\logs.  C:\KJ6TTN can only be changed by
administrators (the start-up script there runs with full rights).

## Afterwards

- The server starts at every Windows start and comes back by itself if Ubuntu stops.
- The **KJ6TTN Ubuntu** icon on the desktop opens the server's Ubuntu window.
- A newer PC stick: plug it in, open the icon, type `update-server`.

## Still to prove on a real Windows PC

1. That the start-up task (which runs before anyone signs in) can start WSL; if not, sign in once after each restart.
2. That other devices reach the server with mirrored networking on Windows 11 (and with forwarding on Windows 10).
3. That the elevated start-up task and the desktop icon share one Ubuntu.
4. Ubuntu's own first-start question about a user, if it appears when the icon is opened the first time.
