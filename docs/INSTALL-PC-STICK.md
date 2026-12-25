# Install a server on an old laptop or PC, with no internet (the PC install stick)

The install guide (`INSTALL-UBUNTU.md`) has these steps with pictures: part I (Path 2) and part J (sealed kit).

31 Oct 2026, branch multiplatform.  **First real run: 22 Dec 2026** (the Trailer's Beelink Mini S, no internet, a stick
made by the QTH on 2026.12.22-test).  It worked; the problems found are in the User Guide, "Build a new server in the
field" (the table at the end).

Any Intel or AMD laptop, desktop or mini PC from about 2015 on can be the server.  It is wiped and runs only
Ubuntu and the server, like the gobox.  Everything comes from two USB sticks; no network is needed.

| Memory | What it can be |
|---|---|
| 4 GB | a USB-stick-only kit (forms and messages; "What kind of kit?" answer 1) |
| 8 GB or more | a full kit or a main station (library, File Browser, translator, Pat) |

## What you need

- The computer, its charger, a monitor and keyboard (a laptop has its own), and a wired network port.
  No port? A USB network adapter works (Wi-Fi alone can't be the kit's network).
Two sticks, with different jobs (label them so they don't get mixed up):

- **Stick 1: the PC install stick (KJ6TTN)**, made **at a running server** (below).  32 GB or more, exFAT.  The
  server names it KJ6TTN.  It carries the server itself.
- **Stick 2: the Ubuntu installer.**  Ubuntu Server 26.04, written **on a laptop** with Rufus: "Install a new server",
  parts A and B.  The `.iso` and Rufus come from a different card: Manager > Offline Resources > **Download Ready
  Operating Systems**, downloaded to the laptop's Downloads folder.  Take the portable Rufus (the file ending in
  `p.exe`, Rufus 4.16 in the kit now).  It takes about 3 to 5 minutes.

## At a running server: make the PC install stick (stick 1)

**The usual way (since 2026.12.13.1):** every station makes the install files by itself while it has internet.  Plug a
32 GB exFAT stick into the station, then Manager > **System** > card **Install sticks (new server, no internet)** >
**Make the PC install stick**.  The files go straight onto the stick (nothing goes to the laptop), and every file is
read back.  Wait for "every file was read back from the stick and matches" (reload the page with Shift+F5 if the card
doesn't move on), then safely remove it.  Full steps: User Guide, "Build a new server in the field".

**By hand at the QTH (older way, still works):**

1. Format a 32 GB stick on the laptop as **exFAT** with the name **KJ6TTN** (File Explorer > right-click > Format).
2. Plug it into the QTH.  In the Manager, choose **Leave it alone** for it.
3. The first time only, make the PC set of programs (about 15 to 30 minutes; the QTH keeps working):
   `tmux new -s pc-images 'bash setup/save-images-arm64.sh --amd64; read _'`
   At the end it stops the builder it used (a privileged container the security check would list); the next run
   starts it again by itself.
4. Make the stick (about 10 to 30 minutes; sudo once):
   `bash setup/make-pc-stick.sh`   (add `--windows` for the Windows parts as well)
   It stops, with the fix, if the programs are older than the code, the stick is too small or FAT32 with a big file,
   or "Install a new server" is older than this work.  `--check` only checks.
5. Safely remove it, and label it "PC offline install" with the date.

In a hurry and no PC set yet: `bash setup/make-pc-stick.sh --kit-images` uses the copy of the programs the QTH runs.

## On the computer

1. **Install Ubuntu Server** from stick 2 (the Ubuntu installer): "Install a new server", parts C and D.  On a Beelink,
   press **F7 the moment the Beelink logo appears** (about a 1-second window).  With no network, choose
   **Continue without network** when it offers.  This step erases the computer's disk (part G).  With no cable at all,
   "Wait for Network to be Online" counts up to 2 minutes at the installer's first start and at Ubuntu's first start,
   then shows FAILED: that is harmless.  The offline install took about 2 minutes on the Trailer.
2. Sign in with the user you made (the `login:` line may hide among other lines: wait, press Enter).  Plug in stick 1
   (KJ6TTN).
3. Type: `sudo mount -L KJ6TTN /mnt`   (if it says `can't find LABEL=KJ6TTN`, wait about 5 seconds and type it again;
   then see the table at the end)
4. Type: `bash /mnt/KJ6TTN-PC-INSTALL/install.sh`

It does seven steps, each with a moving line and a time:

| Step | What it does |
|---|---|
| 1 | Checks: Intel/AMD, Ubuntu version, disk space, memory. Then it shows the computer's clock and asks **Is that the time now?** Look at a phone: **Enter** if it's right, or type the phone's time (like `20:12`) and it is set |
| 2 | Checks every file on the stick (fingerprints), before changing anything |
| 3 | Installs Docker and helpers from the stick only; adds the commands `install-server` and `update-server` |
| 4 | Puts the server's files in `docker/auxcomm` in your home folder (an older copy is kept beside it) |
| 5 | Copies the programs |
| 6 | A laptop: asks **Keep it running with the lid closed?** (Enter = yes; undo, from your home folder: `sudo bash docker/auxcomm/setup/pc-keep-awake.sh --undo`) |
| 7 | Starts setup's questions (in tmux: if the screen closes, sign in and type `tmux attach -t setup`) |

Setup's answers for a shelter kit (the full list, in order: "Install a new server", parts F and I5): **I AGREE**.
Internet **n**.  Time zone, call sign and website title: yours.  Find-by-name **y** ("Already on").  Storage: **ERASE** for a new, empty second drive (only that
drive is wiped; setup then moves the data folder onto it by itself).  Content: **Enter** (skip): the library comes
afterwards with the Manager's **Copy from another station** card.  Weather station **n**.  Portable kit **y**.  Kind of kit **1** (on
screen "USB stick only": messaging only) on a small or old computer, **2** (full kit) otherwise.  What is this station for: **3** (both).  Kit network **y**
(a computer with one port becomes the network, like the Pi: plug laptops or a plain switch and the access point into
it, never a home router); first check that the LAN 1 and LAN 2 lines name two different ports.  For a main station
that joins a network already there: portable kit **n**.

When setup says SETUP IS FINISHED, open the new server from a laptop:

- **On the kit's own network** (the laptop's cable in LAN 2, or in the switch on it): http://kj6ttn.com
- **On LAN 1's side** (a plain switch or a straight cable): `https://<server name>.local/forms/login`, or its link
  address, `https://169.254.…/forms/login` (in the list of network ports setup shows at the end).  kj6ttn.com doesn't
  open this server there.

The browser warns about the certificate (with no internet the server makes its own): **Advanced**, then go on.

**Next: copy the library and the install sticks from the running server.**  LAN 1 is the port for your internet and for
this copy.  Make the code with **Shares: Everything**, or the install sticks don't come along.  Step by step: User Guide,
"Build a new server in the field", *After setup*.

## Later: a newer stick

Plug it in and type `update-server`.  Your answers, accounts and messages stay; the old files are kept in
`kj6ttn-updates/<time>/before` with UNDO.txt.

## If something goes wrong

| It says | Do this |
|---|---|
| this stick is for an Intel or AMD computer ... Use the Pi stick | You have the Pi stick, or the computer is a Pi. |
| The clock is wrong (it stops) | The clock is earlier than the day the stick was made.  Type the line it shows with today's date and time, then run install.sh again.  (A clock only hours off doesn't stop it: it asks for the time.) |
| a file on the stick is damaged | Make the stick again on the QTH (or use the spare). |
| not enough room | Use a computer with a bigger disk (about 30 GB free for a full kit). |
| the Ubuntu version note | The stick's Docker is for Ubuntu 26.04: install 26.04 if Docker then fails. |
| `mount: can't find LABEL=KJ6TTN` | Wait about 5 seconds and try again (the stick may not be ready yet).  Then type `lsblk`, find the stick by its size, and use `sudo mount /dev/sdX1 /mnt`. |
| `LAN 1 (enp1s0) … LAN 2 (enp1s0)`: the same port twice | Fixed in 2026.12.23.  On 2026.12.22-test: answer **n**, then `SETUP_LAN1=enp1s0 SETUP_LAN2=enp2s0 bash setup/setup.sh network`. |
