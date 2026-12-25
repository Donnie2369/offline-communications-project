# Installing the server, step by step

This guide takes any Intel or AMD computer (a mini PC, a desktop or a laptop) from the box to a running server. It was written from the first build of the portable kit (a Beelink Mini S with Intel N150, 16 GB of memory, a 512 GB drive and a 4 TB NVMe drive) on 20 Oct 2026; that computer's own values are shown as examples, marked "(Gobox: ...)". Other computers differ only where this guide says so: the key that opens the boot menu, the BIOS screens, and whether there is one drive or two. The pictures are **redrawn screens** with the same words as the real ones. Anything that is different on every computer (drive names, the server's name, version numbers, addresses) is shown as **‹amber placeholders›**, with the gobox's own value under the picture as an example. Under each picture a table says what every choice on that screen means and when to pick it.

**Try it first:** the **Install Screen Demo** (`docs/demo/install-screen-demo.html`; open it in any browser, no internet needed) lets you click through every screen below and every setup question, with a plain-words note under each one. It uses this guide's wording and links back to each part. `python3 setup/check-install-demo.py` checks that the demo, this guide and the installer still say the same thing.

**Time:** about 45 minutes, plus downloads. **You need:** the computer with a monitor and a **wired USB keyboard** (a laptop's own screen and keyboard are fine), a network cable to your router, a second computer to make the stick, and a spare USB stick of **8 GB or more** (it is erased). **It needs:** an Intel or AMD processor, 4 GB of memory or more (8 GB for a full kit with the library and translator), and a wired network port (a USB network adapter works). Installing **erases the computer's drive, including Windows**: copy off anything you want to keep first.

### What you are doing, in plain words

A computer needs an **operating system** before it can run anything: on most PCs that is Windows. This server runs on **Ubuntu Server**, a free version of **Linux** (another operating system) made for computers that work quietly in the background, with no desktop or mouse. So the job has three stages:

1. **Make an installer stick (parts A and B).** Ubuntu comes as one large file, an **image** (it ends in `.iso`): a copy of a whole installer disc in a single file. A computer can't start from a file. A small program, **Rufus** (on Windows) or **balenaEtcher** (on a Mac), writes the image onto a USB stick in the special way that makes the stick **startable**, so the computer can run the Ubuntu installer from it. This is why you can't just copy the file onto the stick.
2. **Put Ubuntu on the computer (parts C to E).** You start the computer from that stick instead of from its own drive (the **boot menu** lets you choose), then answer the installer's screens. The installer **replaces whatever was on the drive, Windows included**, with Ubuntu. Afterwards the stick comes out and is no longer needed.
3. **Install the server itself (part F).** With Ubuntu running, one typed line downloads this server and asks a few questions about your station. That is the step that turns an ordinary Ubuntu computer into a message server.

Words you'll meet: **BIOS / UEFI** is the computer's own start-up settings, before any operating system loads. **Boot** means start up. **LTS** ("long-term support") is the Ubuntu version that gets security fixes for five years: always choose it. **amd64**, **x64**, **x86-64** and **64-bit** all mean the same kind of processor: the Intel or AMD kind in almost every PC sold since about 2010.

### Choose your path

There are three ways to build a server. They share the same Ubuntu steps (parts A to E); what differs is where the files come from, a few "no network" choices, and the last step that installs the server itself.

| Path | When | Ubuntu and Rufus from | The server from | Steps |
|---|---|---|---|---|
| **1. With internet** | At home, an EOC, anywhere with a working internet connection | ubuntu.com and rufus.ie (or a station's Recovery Kit) | The project hub, with a **join code** | A to F |
| **2. No internet, from a running station** | In the field: a go box or Trailer is running and you need another server | That station's Recovery Kit | An **install stick** made on that station, or **over a cable** with a share code | A to E (with the **No internet** notes), then **I** |
| **3. From a sealed kit** (cyber attack) | Nothing can be trusted yet: build one station you can prove is clean | The kit's own sticks, made and sealed beforehand | The kit's **install stick**, checked against the printed **kit card** | **J** (it uses A to E and I) |

Where a screen looks different with no network, this guide says so in a **No internet** note. Parts G (critical steps and power cuts) and H (an Intel Mac) apply to every path.

| Part | What happens | Time (first build) |
|---|---|---|
| [A. Get Ubuntu](#a-get-ubuntu-server) | Download the installer image and check it | a few minutes |
| [B. Make the USB stick](#b-make-the-usb-stick) | Write the image to the stick | about 3 to 5 min |
| [C. Start from the stick](#c-start-the-computer-from-the-stick) | BIOS check, then boot the installer | 2-4 min |
| [D. Install Ubuntu Server](#d-install-ubuntu-server) | Answer the installer's screens | about 7 1/2 min with internet, about 2 min without |
| [E. First start](#e-first-start-and-check) | Sign in and check | about 3 min |
| [F. The server's own setup](#f-the-servers-own-setup-questions) | Questions for this station (weather station, internet, ...) | growing |
| [G. Critical steps and power cuts](#g-critical-steps-and-power-cuts) | Which steps can't be undone, and what to do if the power goes out at each step | read before you start |
| [H. An Intel Mac as the server](#h-an-intel-mac-as-the-server-being-tested-22-nov-2026) | The Mac's own steps (being tested) | the same, plus the Option key |
| [I. Path 2: no internet, from a running station](#i-path-2-no-internet-from-a-running-station) | Install sticks, or a cable from the station | about 30 min after Ubuntu |
| [J. Path 3: from a sealed kit](#j-path-3-from-a-sealed-kit-cyber-attack) | Check the seal and fingerprints, build one trusted station | about an hour |

Steps marked **⚠ CRITICAL** can't be undone, or a power cut during them needs a repair. Part G explains each one.

---

## A. Get Ubuntu Server

Use **Ubuntu Server 26.04 LTS, amd64** (LTS = five years of security fixes). A newer 26.04.‹x› release is fine: the steps are the same. "amd64" is the right file for any Intel or AMD computer (the go box's Beelink N150, an old desktop, a laptop). The ARM64 file is only for ARM computers and will not start on it.

**Which download do I need?** Download pages offer several versions. Here is what each choice means:

| You see | Choose | Why |
|---|---|---|
| **Server** or **Desktop** | **Server** | The server needs no desktop screen; Server is smaller and is what this guide and the setup expect. |
| **26.04 LTS** or a newer number (such as **25.10** or **26.10**) | **LTS** | LTS gets security fixes for 5 years; the others only for 9 months. |
| **amd64** (also called **x64**, **x86-64**, **64-bit**) or **ARM64** | **amd64** | Intel and AMD processors are amd64. ARM64 is for Raspberry Pis and Apple-chip Macs, and won't start on a PC. |
| **32-bit** (also called **i386** or **x86**) | Not offered | Ubuntu stopped making 32-bit versions. A computer that can only run 32-bit (some netbooks from before about 2010) is too old to be a server. |
| **Download** or **torrent** | **Download** | Same file; the plain download is simpler. |
| Ubuntu Server **minimized** | No (a screen in part D) | Leaves out tools the setup uses. |

**Is my computer amd64?** Almost certainly, if it has an Intel or AMD sticker or runs ordinary Windows. In Windows: **Settings > System > About > System type** says "64-bit operating system, **x64-based** processor" (see the picture in part A's "With internet" steps).


**From a station that already runs this server (no internet needed):** open the Manager, **Offline Resources** tab, card **Download Ready Operating Systems**:

![Download Ubuntu Server and Rufus from the Recovery Kit card](images/install/01-download.svg)

1. **Operating systems -> Ubuntu Server (LTS) -> Download** gives `ubuntu-26.04.1-live-server-amd64.iso` (2.9 GB).
2. **Rescue and USB tools -> Rufus -> Download (2) -> the file ending in `p.exe`** (for example `rufus-4.16p.exe`): the **portable** version. It runs straight from the Downloads folder with nothing to install, so it suits a borrowed or shared laptop. The other file (no `p`) is the standard version of the same program. Both are for ordinary (**x64**) Windows laptops: the kit has no build for a Windows laptop with an **ARM** processor (Snapdragon), so use another laptop, or get the ARM64 build from rufus.ie with internet. Rufus is Windows only: Mac and Linux users take **balenaEtcher** from the same group.

Anyone on the network can also browse the kit directly at `https://<your site>/recovery/` (the Ubuntu image is in `1-operating-systems/Ubuntu_Server_LTS/26.04.1/`).

**Not sure which files your computer needs?** The Recovery Kit page opens with **Which files for which computer, and what each program is for** (`https://<your site>/recovery/9-rebuild-this-server/START-HERE-by-device.txt`, also in the *Install a new server* item): how to tell an Intel/AMD mini PC from a Raspberry Pi, the files for each in order, and when to choose each program.

**Path 3 (sealed kit):** the kit already holds a written Ubuntu installer stick: skip parts A and B and go to part J.

**With internet instead:**

1. Go to <https://ubuntu.com/download/server> and press the main **Download 26.04 LTS** button (Option 1, manual installation). The file is `ubuntu-26.04.‹x›-live-server-amd64.iso`, about 3 GB, in your **Downloads** folder.

![Ubuntu Server download page: the main LTS button](images/install/26-ubuntu-download.svg)

2. Go to <https://rufus.ie> and, under **Download**, choose **Rufus ‹4.x› Portable** (Windows x64). Portable means it runs straight from the file, with nothing to install. The **Standard** x64 line is the same program; it keeps its settings in Windows instead of in a file beside it. Neither needs installing.

![Rufus download list: the x64 lines](images/install/27-rufus-download.svg)

3. **Which Rufus?** Most Windows computers need **x64**. To be sure, press the Windows key, type **About your PC**, and read **System type**: "x64-based processor" means x64; "ARM-based processor" (Windows on Snapdragon laptops) means the **ARM64** line. The **x86** line is only for very old 32-bit Windows.

![Windows System type: x64-based processor](images/install/28-windows-system-type.svg)


### Check the download (recommended)

The fingerprint (SHA-256) proves the file arrived intact. Ubuntu Server 26.04.1 amd64 must give:

```
cc8a95cde20f6ced61a322420de00f10cc3c90ced545daa46cb9c1a117f1d927
```

| On | Do this |
|---|---|
| Windows | In File Explorer open **Downloads**, click the address bar, type `cmd`, press Enter, then: `certutil -hashfile ubuntu-26.04.1-live-server-amd64.iso SHA256` |
| Mac | Terminal: `shasum -a 256 ~/Downloads/ubuntu-26.04.1-live-server-amd64.iso` |
| Linux | `sha256sum ~/Downloads/ubuntu-26.04.1-live-server-amd64.iso` |

Compare the first and last 8 characters. A different answer means a damaged download: delete it and download again.

---

## B. Make the USB stick

**What Rufus does:** it unpacks the Ubuntu image onto the stick and adds the start-up parts a computer looks for, so the stick becomes a startable Ubuntu installer. Copying the .iso file onto a stick does **not** work: the computer would see an ordinary file, not something it can start from. **⚠ CRITICAL: it erases the whole stick**, so unplug every other USB drive first (backup drives, Message Transfer USBs, other sticks) and check the **Device** size twice. A backup drive can look much like a stick in Rufus's list; picking it by mistake erases it.

![Rufus settings](images/install/02-rufus.svg)

1. Run Rufus and answer **Yes** to "allow this app to make changes" (Windows' administrator prompt; it cannot be screenshotted).
2. **Device:** your spare stick. Check the size in brackets.
3. **SELECT** the Ubuntu .iso (from the Downloads folder). Leave the settings Rufus picks: **MBR**, **BIOS or UEFI**, **FAT32**, persistence off (0). These work on most computers.
4. **START**. Rufus may ask up to three questions:
   - **"ISOHybrid image detected":** keep **Write in ISO Image mode (Recommended)** and press OK. This is the usual way; the other (DD Image mode) is only a fallback if the stick later won't start.

     ![Rufus ISOHybrid question: keep ISO Image mode](images/install/29-rufus-isohybrid.svg)

   - **"Download required"** (Rufus offering to fetch GRUB start-up files that match the image; on 22 Dec 2026, with Rufus 4.16 and Ubuntu 26.04.1, it named **GRUB 2.14** and **2.16**) or **"DBX update available"**: **Yes** if you have internet, **No** if not; both are fine.
   - **"WARNING: ALL DATA ON DEVICE ... WILL BE DESTROYED":** read the stick's name and size in the message. If it is your spare stick, press **OK**; if it names anything else, press **Cancel**.

     ![Rufus erase warning: read the name first](images/install/30-rufus-erase.svg)

5. Wait for the green **READY**: about **3 to 5 minutes** on a USB 3 stick (3 min 28 s with Rufus 4.15 on the go box's stick, 21 Oct; 4 min 06 s with Rufus 4.16 Portable on a 32 GB stick, 22 Dec), slower on USB 2. Press **CLOSE**. In File Explorer the stick is now called **Ubuntu-Server 26.04.1 LTS amd64** (the version of your image): a quick check it worked. Take the stick out (Windows' "Safely remove" first if it offers).

   ![Rufus READY](images/install/31-rufus-ready.svg)

**Mac / Linux:** balenaEtcher: *Flash from file* (the .iso) -> *Select target* (the stick) -> *Flash!*. On Linux, GNOME Disks -> *Restore Disk Image* also works.

---

## C. Start the computer from the stick

**How to read the pictures in parts C to E:** each picture is a redrawn copy of the real screen. Words in **‹amber angle brackets›** are different on every computer (your drive names, your server's name, version numbers, addresses). Your screen shows your own values there; everything else is word for word what you will see. The gobox's own values are given under each picture as an example.

### C1. Look in the BIOS first (nothing is changed here)

The BIOS is the computer's own settings program. It runs before Ubuntu and is made by the computer's maker, so it looks different on other makes; the words below are the Beelink's (AMI "Aptio"). **This look is optional:** it checks the computer sees its drives. If you just want to install, skip to C2. On other makes the BIOS key is often **F2** (Dell, Lenovo, Acer, ASUS) or **F10** (HP) instead of **Del**.

Plug in the stick, press power and **tap Del** about twice a second straight away. On the Beelink the window is only **1 second**, so it is easy to miss. If Windows first-time setup appears instead (holding the power button only brings it back): press **Shift + F10**, type `shutdown /r /fw /t 0`, press Enter: it restarts straight into the BIOS.

![BIOS main page](images/install/03-bios-main.svg)

| On this screen | What it means | What to do |
|---|---|---|
| Main, Advanced, Chipset, Security, Boot, Save & Exit | The BIOS tabs. Move between them with the left and right arrow keys. | Look only. Nothing on this tab needs changing. |
| ‹BIOS version›, ‹date›, ‹serial number› | Details of the BIOS and this computer. | Nothing. (Gobox: MS2V003.) |
| ‹processor›, ‹cores›, ‹memory› | What is inside the computer. | Check it matches what you bought. (Gobox: Intel N150, 4 cores, 16384 MB.) |
| System Date | The computer's own clock. | Leave it; the server sets its clock later. |

![NVMe list](images/install/04-bios-nvme.svg)

| On this screen | What it means | What to do |
|---|---|---|
| Advanced > NVMe Configuration | The list of fast NVMe drives the computer has found. | Check your big library drive is listed. (Gobox: Samsung SSD 990 EVO Plus 4TB.) If it is missing, switch off and reseat the drive before installing. |
| (the small drive is not here) | A SATA drive (the gobox's 512 GB) is a different kind and only shows on the Boot page. | Nothing. |

![Boot page and the 1-second timeout](images/install/05-bios-boot.svg)

| On this screen | What it means | What to do |
|---|---|---|
| Setup Prompt Timeout | How many seconds the computer waits for Del or F7 at power-on. 1 is why the key is hard to catch. | Optional: set it to 5 (Enter, type 5, Enter), then Save Changes. |
| Boot Option #1, #2 ... | The order the computer tries its drives in. | Leave it. The install sets the right order by itself. |
| Hard Disk: Windows Boot Manager (‹small drive›) | The Windows the computer came with, on the small drive. | Nothing now; the install replaces it. |
| USB Device: UEFI: USB, Partition 1 | The install stick. | Nothing here; you pick it on the next screen. |

### C2. Start the installer from the stick

Two ways; both start from the stick once without changing any setting.

- **The quick way:** at power-on, tap the boot menu key about twice a second until a menu of drives appears. It depends on the maker:

  | Maker | Boot menu key |
  |---|---|
  | Beelink, MinisForum and most mini PCs (AMI BIOS) | F7 (some: F11 or Esc) |
  | Dell | F12 |
  | HP | Esc, then F9 |
  | Lenovo | F12 (some: Enter, then F12; IdeaPad: the small Novo button) |
  | ASUS | Esc or F8 |
  | Acer, Toshiba / Dynabook, Intel NUC | F12 (NUC: F10) |
  | MSI | F11 |

  **On a Beelink:** press **F7 the moment the Beelink logo appears**. Its BIOS waits only about 1 second (Setup Prompt Timeout = 1 s), so pressing earlier or later misses it.

  If none works, use the sure way below, or look for "boot menu" with the computer's model. Windows' Fast Startup can skip the menu: in Windows hold **Shift** while choosing **Restart**, then **Use a device**.

  **Missed it, and Windows first-time setup came up?** Holding the power button only brings setup back. Instead press **Shift + F10** (a black command window opens), type `shutdown /r /o /t 0` and press Enter. The computer restarts into a blue menu: choose **Use a device** and the USB stick (or **Troubleshoot -> Advanced options -> UEFI Firmware Settings**, then **Boot Override** in the BIOS).
- **The sure way** (if F7 is hard to catch): in the BIOS, **Save & Exit -> Boot Override -> UEFI: USB, Partition 1**.

![Boot Override](images/install/06-bios-saveexit.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| Save Changes and Exit / Discard Changes and Exit | Leave the BIOS, keeping or throwing away anything you changed. | Only if you changed something (Save) or want to leave it as it was (Discard). |
| Boot Override | Start from one device once, without changing the order. | Use this to start the installer. |
| Windows Boot Manager (‹small drive›) | Starts the Windows the computer came with. | Not for the install. |
| **UEFI: USB, Partition 1 ( USB)** | Starts the install stick, the modern way (UEFI). | **Pick this one.** |
| UEFI: Built-in EFI Shell / Launch EFI Shell | A technical tool for experts. | Never needed here. |

![F7 boot menu](images/install/07-bootmenu.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| Please select boot device | Everything the computer can start from. "Boot" means start up. | |
| UEFI: | The modern way a computer starts (it replaced the old BIOS start-up). | If the stick is listed twice, pick the line that starts with UEFI. |
| Windows Boot Manager (‹small drive›) | The Windows the computer came with, if any. | Not for the install. |
| **UEFI: USB, Partition 1 ( USB)** | The install stick. Partition 1 is the part of the stick it starts from. | **Pick this one.** |
| UEFI: Built-in EFI Shell | A technical tool for experts. | Never needed here. |
| Enter Setup | Opens the BIOS settings (part C1). | Only to change a setting. |
| (the big empty drive) | Not listed: an empty drive has nothing to start from. | Normal. |

### C3. The stick has started (GRUB)

The black menu is the stick's own start menu. It means the stick is working.

![GRUB](images/install/08-grub.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| **\*Try or Install Ubuntu Server** | Starts the installer. The star marks the one that starts by itself. | **Pick this** (Enter), or wait: it starts by itself after 7 seconds. |
| Boot from next volume | Skips the stick and starts the next drive. | Only to leave without installing. |
| UEFI Firmware Settings | Goes to the BIOS settings. | Only to change a setting. |
| GNU GRUB version ‹version› | The version of the start menu; it changes with each Ubuntu release. | Nothing. |
| 'e' to edit, 'c' for a command-line | Expert tools. | Only for the "black screen" fix below. |

Text then scrolls for a minute or two before the installer appears. That is normal.

| Problem | Fix |
|---|---|
| Windows starts anyway | Too late on the key; try again, or Shift + F10 as above. Use a wired keyboard. |
| No USB entry | Another USB port, or write the stick again. |
| Black screen after GRUB | Wait 2 minutes; else restart, press **e** on the GRUB line, add `nomodeset`, press F10. |
| `grub>` prompt / "file not found" | Write the stick again, in DD mode. |

---

## D. Install Ubuntu Server

These screens are Ubuntu's own installer. There is no mouse: **arrow keys or Tab** to move, **Enter** to choose, **Space** to tick a box. **Done** goes to the next screen, **Back** to the one before. Nothing is written to the drives until the confirm box in step 8, so until then you can go Back or switch off safely.

**(X)** is the one choice picked from a list; **[X]** is a box that is ticked.

### D1. Language

![Language](images/install/09-language.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| Willkommen! Bienvenue! Welcome! ... | Ubuntu's fixed greeting in a few languages. It can't be changed. | |
| **English** | The installer's screens and Ubuntu's messages in English (US). | **Pick this**: this guide, the demo and the server's own setup questions are in English. |
| English (UK), Español, Русский, Українська and others (scroll down) | The same screens in another language. | Only if the person installing reads that language better; the steps are the same. |

If it then says **Installer update available**: choose **Continue without updating**, so the screens stay the same as this guide. (Update to the new installer also works with internet.) **No internet:** this question doesn't appear.

### D2. Keyboard

![Keyboard](images/install/10-keyboard.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| Layout / Variant: English (US) | Which letter each key types. | **Keep it** for a normal American keyboard. |
| Identify keyboard | Asks you to press keys and works out the layout. | Only for a keyboard from another country. |
| **Done** | Next screen. | |

### D3. Type of installation

![Install type](images/install/11-type.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| **(X) Ubuntu Server** | The normal version, with the tools the setup uses. | **Pick this.** |
| ( ) Ubuntu Server (minimized) | A smaller version for computers nobody signs in to. It leaves out tools the setup needs. | Not for this server. |
| [ ] Search for third-party drivers | Extra drivers from other companies. | Leave unticked; these computers don't need them. |

### D4. Network

![Network](images/install/12-network.svg)

| On this screen | What it means | What to do |
|---|---|---|
| ‹LAN 1› eth, DHCPv4 ‹the address your router gave it› | The network socket with the cable, and the address the router gave it. An address means the cable works. (Gobox: enp1s0, 192.168.209.28.) | Nothing: **Done**. |
| ‹MAC address› / ‹network chip› | The socket's fixed hardware number and the maker of its chip. | Nothing. |
| ‹LAN 2› eth, not connected | A second socket with no cable. (Gobox: enp2s0, used later for the kit's own network.) | Nothing; that is fine. |
| ‹Wi-Fi› wlan, not connected | The built-in Wi-Fi. The server works on cables. | Nothing. |
| (no address on any port) | The cable or the router is not working. | Check the cable, or carry on: the install works without internet, just without updates. |

**No internet (Paths 2 and 3):** every port says *not connected* or *autoconfiguration failed*, and the button at the bottom reads **Continue without network**. Choose it. Ubuntu installs everything from the stick; nothing is missing for this server. (With a cable to a switch that has no router, a port may get no address at all: the same choice applies.)

![Network screen with no network: Continue without network](images/install/33-network-offline.svg)

### D5. Proxy and mirror

The **Proxy** screen comes first: a proxy is a go-between some offices use to reach the internet. **Leave it blank** at home or at a shelter, then Done.

![Mirror](images/install/13-mirror.svg)

| On this screen | What it means | What to do |
|---|---|---|
| Mirror address: http://‹country›.archive.ubuntu.com/ubuntu/ | Where Ubuntu downloads updates from. It is picked for your country by itself. (Gobox: us.) | **Keep it.** |
| This mirror location passed tests. | It reached the internet. | **Done.** |
| (a warning instead) | No internet. | **Done** anyway; updates come later from the setup. |

**No internet:** the mirror screen says the mirror location **cannot be checked because no network has been configured** (seen 22 Dec 2026, Ubuntu 26.04.1, no cable). Press **Done**; if the installer asks whether to carry on without it: **Continue**. Ubuntu installs from the stick; updates wait until the station has internet.

### D6. ⚠ CRITICAL: Storage (which drive Ubuntu goes on)

![Guided storage](images/install/14-guided.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| **(X) Use an entire disk** | Ubuntu takes the whole drive picked on the line below and erases it. | **Keep this.** |
| [ ‹your biggest drive› ... ‹size› ] | The drive Ubuntu will go on. **The installer picks the biggest drive by itself.** | **Change it** (Enter on the line) to the **small** drive. The big drive is for the library. (Gobox: change the Samsung 4 TB to SSD 512GB, 476.9G.) On a computer with only one drive, keep it. |
| **[X] Set up this disk as an LVM group** | A flexible way of dividing the drive. | **Keep it ticked.** |
| [ ] Encrypt the LVM group with LUKS | Locks the drive with a passphrase typed at every start. | **Leave it off**: a kit must restart by itself after a power cut, with nobody there to type it. |
| ( ) Custom storage layout | Divide the drives by hand. | Not needed; for experts only. |

### D7. Storage summary

![Storage summary](images/install/15-summary.svg)

| On this screen | What it means | What to do |
|---|---|---|
| / ‹size› new ext4 | The main part, where Ubuntu and the server program live. **Ubuntu first makes it only 100G.** | Enter on **ubuntu-lv** (under USED DEVICES) -> **Edit** -> Size = **the maximum it shows** -> **Save**. (Gobox: 473.886G.) |
| /boot 2.000G, /boot/efi 1.049G | Small parts the computer needs to start. The same on every computer. | Leave them. |
| AVAILABLE DEVICES: [ ‹big drive› ] free space | Drives that are **not** being touched. | Check your big library drive is here, as free space. |
| USED DEVICES: ubuntu-vg, ‹small drive› | The drive that will be erased and used. | Check it is the **small** drive. |

### D8. ⚠ CRITICAL: Confirm destructive action

![Confirm](images/install/16-confirm.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| Confirm destructive action | Destructive means it erases. After Continue there is no going back. | |
| **Continue** | Erases the drive picked in step 6 (and any Windows on it) and starts the install. | When you are sure the drive in step 7 was the small one. |
| No | Back to the storage screens. Nothing is erased. | If you are not sure. |

### D9. Profile (your name, the server's name, your sign-in)

![Profile](images/install/17-profile.svg)

| On this screen | What it means | What to type |
|---|---|---|
| Your name | Just a label for you. | Any name. |
| Your servers name | What the server is called on the network; laptops find it as ‹name›.local later. | Lowercase letters, numbers and dashes only, e.g. a call sign and a word. (Gobox: kj6ttn-gobox.) |
| Pick a username | The name you sign in with. | Lowercase, no spaces. (Gobox: kj6ttn.) |
| Choose a password / Confirm password | Your sign-in password. It is also the admin (**sudo**) password the setup asks for later. Dots show as you type. | Write it down, or keep it in a password manager (KeePassXC is in the Recovery Kit). It is never written in any file. |

### D10. Ubuntu Pro

![Ubuntu Pro](images/install/18-pro.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| ( ) Enable Ubuntu Pro | Paid-for extras from the company behind Ubuntu; needs an Ubuntu account. | Not for this server. |
| **(X) Skip for now** | Carry on without it. It can be added later with `pro attach`. | **Pick this**, then Continue. |

### D11. SSH (working from a laptop)

![SSH](images/install/19-ssh.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| **[X] Install OpenSSH server** | Lets PuTTY or WinSCP on a laptop sign in to the server over the network, instead of using its own screen and keyboard. | **Tick it.** |
| **[X] Allow password authentication over SSH** | Lets PuTTY sign in with your password. | **Tick it.** |
| Import SSH key | Sign in with a key file instead of a password. | Not needed; for experts. |

### D12. Featured server snaps

![Snaps](images/install/20-snaps.svg)

| On this screen | What it means | When to pick it |
|---|---|---|
| microk8s, nextcloud, canonical-livepatch, mosquitto, prometheus, lxd | Add-on programs Ubuntu can put in now. | **Tick none.** The server doesn't use them. If **docker** is ever listed, leave it too: the setup puts Docker in later, the way the server needs it. |

**No internet:** the list is empty or says it couldn't be loaded. That is expected: **Done**.

### D13. ⚠ Installing

![Installing](images/install/21-installing.svg)

| On this screen | What it means | What to do |
|---|---|---|
| configuring installed system ... installing grub ... final system configuration | Ubuntu being copied onto the small drive and made to start, one step after another. | Wait, about **7 1/2 minutes** with internet (go box), about **2 minutes** with none (Trailer, 22 Dec 2026). |
| downloading and installing security updates | Ubuntu's latest fixes, if there is internet. | It can sit on this line for several minutes; that is normal. |
| View full log | Every detail, for a helper if something went wrong. | Not needed. |

**Don't switch off or unplug.** If the power does cut out, start again from part C: nothing of value is on the drive yet.

### D14. Reboot Now, then pull out the stick

![Complete](images/install/22-complete.svg)

Choose **Reboot Now**. Then:

![Remove the stick](images/install/23-remove.svg)

Pull out the install stick, then press **Enter**. If you leave it in, the computer may start the installer again instead of Ubuntu.

---

## E. First start and check

The first start takes about 3 minutes and the `login:` prompt hides among `cloud-init` lines: wait for the text to stop, press Enter, sign in.

![First start](images/install/24-firstboot.svg)

| On this screen | What it means | What to do |
|---|---|---|
| cloud-init ... key pair, key fingerprint | A first-start helper making this server's own keys. Its lines can keep coming after the login line. | Wait until the text stops, then press Enter once for a clean `login:` line. |
| Ubuntu ‹version› LTS ‹server name› tty1 | Ubuntu has started. ‹server name› is the name from step D9. | |
| ‹server name› login: | Type your username from D9, press Enter. | |
| Password: | Type your password. **Your typing may show as stars, or not at all: both are normal, the keyboard is working**. | |
| IPv4 address for ‹LAN 1›: ‹address› | The server's number on the network. (Gobox: 192.168.209.28.) | Write it down: PuTTY on a laptop connects to it. |
| ‹number› updates can be applied immediately | Ubuntu's own updates. | Nothing: the setup installs them in its first step (part F). **No internet:** this line may be missing; updates wait until the station has internet. |
| IPv4 address ... (missing) | **No internet / no network:** no address yet. | Normal on Paths 2 and 3 with no cable. Work at the server's own screen and keyboard. |
| ‹username›@‹server name›:~$ | The prompt: Ubuntu waits for you to type. Signed in means Ubuntu is installed. | Go on to part F. |

From here you can work from a laptop: PuTTY (Windows) or `ssh` (Mac/Linux) to the address shown on the welcome screen, with your username and password. Check (reads only):

```
lsblk -o NAME,SIZE,TYPE,MOUNTPOINT,MODEL; ip -br a; systemctl --failed --no-pager; uptime
```

| Expect | Meaning |
|---|---|
| System drive: `/boot/efi`, `/boot`, `/` (LVM, full size) | Installed as planned |
| Library drive: no partitions | Untouched, set up later |
| Cabled port UP with an address | Network works |
| `systemd-networkd-wait-online` failed | Harmless if a second port has no cable; fixed when that port is marked optional |

**No cable at all (an offline build):** on the installer's first start **and** on Ubuntu's first start, the screen shows a line with **Wait for Network to be Online** counting up to **2 minutes**, then **FAILED**. That is harmless: wait, and it carries on. The same service then shows as failed in the check above.

### Write down how to reach it

Later work is done from a laptop with **PuTTY** (Windows) or `ssh` (Mac/Linux), so record these now and keep them with the kit. The setup script (part F) prints the same card and saves it as `data/connection-card.txt`.

| Item | Where to find it | First build |
|---|---|---|
| Server name | the `login:` prompt (`<name> login:`) | kj6ttn-gobox |
| Username | chosen in the Profile screen | kj6ttn |
| Password | chosen in the Profile screen | (write it down; never in this repository) |
| Address of the cabled port | welcome screen ("IPv4 address for ..."), or type `ip -br a` | 192.168.209.28 (from the router; can change) |
| By name | after the setup question `name`: `<server name>.local` | kj6ttn-gobox.local |
| SSH fingerprint | `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` | PuTTY shows it the first time; it must match |

**PuTTY:** Host Name = the address (or `<name>.local`), Port 22, Open, sign in. Save it under *Saved Sessions* so you don't need to remember it.

**More than one server:** each server has its own sign-ins. Your browser keeps one sign-in per web address, so two servers reached by the same name (such as `kj6ttn.com`) look like one: you get whichever server that name leads to on the network you are on. To reach a particular server, use its address, for example `https://192.168.209.28/forms/manager` (continue past the certificate warning). See the User guide, *More than one server*.

**No internet or no router (in the field):** the address still works on the local network. With no network at all, plug a screen and keyboard into the server: `ip -br a` shows the current addresses. A fixed address for the kit is set in a later step, so it no longer changes.

Then install Ubuntu's updates and set the time zone by hand, or let the setup script do both and restart (part F):

```
sudo apt update && sudo apt full-upgrade -y
sudo timedatectl set-timezone America/Los_Angeles
sudo reboot
```

The first build installed 38 updates (54 MB). Lines saying "File descriptor 3 ... leaked on vgs invocation" are a harmless warning from the boot loader checking LVM.

---

## F. The server's own setup questions

The Ubuntu installer only asks about Ubuntu. This server's setup is done by `setup/setup.sh`, in stages, with a check at each step and a break where one is needed. **Path 2 (no internet):** start it from the install stick or over a cable, as in part I, then come back here for the questions. **Path 3 (sealed kit):** part J. **Path 1:** start it with one line on the new server (signed in with PuTTY or at the screen):

**With a join code from the project team** (testers; no GitHub account needed):

```
curl -fsSL https://hub.hamradiocomms.org/join | bash
```

One space between each part. The **|** before `bash` is the "pipe" key: hold **Shift** and press the **\** key (on a US keyboard, above Enter).

![The pipe key: Shift and the backslash key](images/install/25-pipe-key.svg)

(The longer line it stands for, if you'd rather keep the installer file: `curl -fsSL "https://hub.hamradiocomms.org/get-server.sh?channel=test" -o get-server.sh && bash get-server.sh --join`.) **To copy and paste instead of typing**, work from a laptop: in Windows' Command Prompt type `ssh <username>@<address>` (the address the server shows after you sign in, "IPv4 address for ..."), answer **yes** the first time, then your password; copy the line and **right-click** to paste.

![Command Prompt: ssh, yes the first time, the hidden password, then paste](images/install/32-ssh-command-prompt.svg)

It asks for the join code (it works once, for 7 days), a name for this station and what kind of computer it is. The station joins the project hub as a **TEST** station and downloads the server files from it. If the download is interrupted, run the same line again: the computer has joined already, so no new code is needed. After the setup, the Manager's **System › Hub** card shows the station and it checks in once a day.

**With access to the GitHub repository:**

```
curl -fsSL https://raw.githubusercontent.com/Donnie2369/Offline-Communications-Project/stable/setup/get-server.sh -o get-server.sh && bash get-server.sh
```

**No internet, but another station on the network?** Its admin makes a code on the Manager (**System -> Share with a new server -> Make a code**), then on the new server:

```
curl -kfsSL https://192.168.208.83/recovery/9-rebuild-this-server/Install_a_new_server/get-server.sh -o get-server.sh
bash get-server.sh --from 192.168.208.83
```

(use that station's address: on its kit network a kit station answers at 192.168.208.83; on a home network, the address in your router's list). Setup uses the same code again, by itself, for the server's programs (about 5 GB) and the translator voices; library books are then chosen on the Manager (Offline Resources › **Copy from another station**), where nothing starts ticked. The Recovery Kit item **Install a new server** (group *Rebuild this server*) holds this guide as one offline page, a START-HERE note and `get-server.sh`.

`get-server.sh` downloads the server files into `~/docker/auxcomm` (from the hub with a join code, or from GitHub), or unpacks a file you copied over: `bash get-server.sh ~/gobox-server-YYYYMMDD.tar.gz`. It then starts the setup inside **tmux**, so a dropped connection does not stop it: reconnect with `tmux attach -t setup`.

### F0. Before you install: the terms

The first thing setup shows, once per server, is a short notice: this is **not a guaranteed or life-safety system**,
**you are responsible for testing it** (before every event, after any change, update, move or power cut, and at
regular intervals you set), and it is provided **as is**, without warranty. The full words are in
[docs/TERMS.md](TERMS.md). Type **I AGREE** to go on; pressing Enter stops setup with nothing installed. The answer
is kept in the settings file (`TERMS_ACCEPTED`, with the date) and the setup log, so it is not asked again: a later
run (one stage, or the update helper) just says "Terms already accepted on <date>." If the terms change (a new
version), the notice is shown again and needs I AGREE again.

| Stage | What it does | Break |
|---|---|---|
| internet | asks about unmetered internet; installs Ubuntu's updates | restart if needed |
| timezone | sets the clock | |
| station | the station's call sign (blank when no ham runs it: messages then say NOCALL) and the website title; the location is set later in the Manager (General > This site) | |
| name | find-by-name (`<server name>.local`) | |
| storage ⚠ | finds an empty second drive and suggests it; reuses a drive set up before (label `kitdata`) without erasing it | waits for you to type `ERASE` |
| docker | installs Docker (from Docker or another station's Recovery Kit) | sign out and back in |
| content | **Enter** skips it (the usual choice): the library, files and Recovery Kit are copied afterwards with the Manager's **Copy from another station** card. **1** copies them now from a seed drive, then checks every file | asks before copying |
| weather | weather station yes / no | |
| start | site settings (from a working station's `kit-settings` file, else the repository's), this server's own certificate, Manager admin account and secret keys, the programs (Docker images from the Recovery Kit copy, else downloaded), then starts everything and runs the health check | asks for the Manager admin password |
| network | **kit only:** LAN 2 as the kit's own network (four networks on VLANs, addresses and names from the kit, firewall), optional UniFi controller for the access point ([KIT-NETWORK.md](KIT-NETWORK.md)) | shows the files, installs only on yes |
| host | the helpers on Ubuntu itself: USB sticks open by themselves, Safely remove, the stick names, the kit clock (chrony) and time watch | shows the files, installs only on yes |

After a break, setup carries on by itself the next time you sign in. **It does the same after a power cut or a dropped connection:** it keeps a note of the stage it is on until the end, and every stage is safe to run again. Before it asks anything, it waits for any updates Ubuntu is installing by itself, and it finishes updates that were cut off halfway. Any stage can be run on its own, or again to change an answer:

```
bash setup/setup.sh            # every stage, in order
bash setup/setup.sh weather    # one stage
```

The questions, **in the order setup asks them** (from `setup/setup.sh` of 2026.12.24-test). Press Enter for the answer in [brackets]; type `B` to go back.

| Question (stage) | Answer | What it does |
|---|---|---|
| Before you install: please read … **Type I AGREE to continue** (first run) | `I AGREE` | part F0 |
| `internet`: **Is this computer on unmetered internet right now?** | yes / no (no cable: **n**) | yes offers to install Ubuntu's updates; no skips big downloads until later |
| `internet`: **Install Ubuntu's updates now (a few minutes)?** (only after yes) | yes | may ask to restart: yes, and setup carries on when you sign in again |
| `timezone`: **Time zone** | e.g. America/Los_Angeles | sets the server clock (sudo); saved as `STATION_TIMEZONE` |
| `station`: **Station call sign** and **Website title** | e.g. KJ6TTN, up to 10 (or Enter for none) / a title, up to 40 | the call sign goes on every public message; blank = NOCALL and the sending operator puts in their own. The location is not asked here: set it on the Manager's General > This site |
| `name`: **Turn on find-by-name?** | yes | lets laptops reach it as `<server name>.local`: the operator's laptop opens the **Manager** and signs in with **PuTTY/WinSCP** by that name (for example `kj6ttn-trailer.local`). The number can change whenever the server moves to a new network (shelter, EOC, Starlink); the name keeps working. Installs `avahi-daemon` (needs internet once), or says **Already on** when the install stick already put it on |
| `storage` ⚠: **Type ERASE to format /dev/…, or press Enter to skip** | ERASE / Enter | the drive is for the **library, File Browser files, Recovery Kit and backups**: the big things that would fill the system drive. ERASE wipes **only the drive named** (with its size), never the drive Ubuntu is on: on a **new or empty** second drive that is what you want. If it holds anything you need, press Enter and copy it off first. Makes one ext4 partition labelled `kitdata`, opened at `/srv/data` at every start; the data folder goes there. A drive set up before (`kitdata`) is reused **without** erasing and without the question. Example: the Trailer's new Samsung 4 TB |
| `docker`: install Docker | automatic | Docker's packages (from the install stick, Docker's site, or another station: then it asks **Other station's address**); your user joins the docker group (setup may pause: sign out and back in) |
| `content`: **1 or Enter** (Where from?) | **Enter** skip / 1 seed drive | **Enter** (always, since 2026.12.23) skips: the Manager's **Copy from another station** card copies the library, File Browser files and Recovery Kit later, lets you pick what to copy and shows progress. **1:** finds a USB drive holding another station's Data backup (`KJ6TTN-backup`), opens it read-only and copies (`setup/import-data.sh`): the fastest if one is at hand. (Copying from another station over the network is no longer offered here. Since 2026.12.24 the Copy card works with no internet too.) |
| `weather`: **Is a weather station connected to this computer?** | yes / no | no hides the Weather page, stops the health check for it, and points the web server and backups at an empty folder instead of WeeWX's; yes keeps them and asks the logger's type and serial port (default `/dev/ttyUSB0`) |
| `start`: **Is this a portable kit?** | yes / no | y = carried to a shelter, makes its own network; n = the main station, joins the network there. yes uses `docker-compose.kit.yml` (kit addresses, no certbot) |
| `start`: **What kind of kit is this? 1 or 2** (kits only) | 1 / 2 (Enter = 2 on a PC, 1 on a Pi) | **1, messaging only** (the screen says "USB stick only"): public and served-agency forms (which of the two is the next question); messages leave on a Message Transfer USB to a radio laptop; no Pat, library, File Browser, translator (adds `docker-compose.usbonly.yml`). **2, full kit:** messaging plus the library, File Browser, translator, and Pat so a radio operator can connect |
| `start`: **What is this station for? 1, 2 or 3** | 1 public messages / 2 served agency / 3 both (Enter keeps the current choice) | 1 closes the agency sign-in and forms to visitors; 2 closes the public family form. The front page shows only what is offered. Change it later on the Manager's System > **Features** card |
| `start`: **Manager admin username** / **password** (first run) | e.g. `admin`, 8 or more characters, twice | stored as a hash. Settings come from `~/kit-settings-*.tar.gz` (an install stick brings one; made on a working station with `bash setup/make-kit-settings.sh`: website, theme, plugins, info pages, forms library; **never** messages, certificates, passwords, Pat or File Browser accounts). Then it loads and starts the programs and runs the health check, with no more questions |
| `network`: **This computer has its own Wi-Fi (…). How should it be used? 1, 2 or 3** (computers with Wi-Fi) | 1 / 2 / 3 | 1 Wi-Fi for phones with the cable left on your router; 2 this computer is the whole network (kits on Ubuntu 26.04); 3 leave the network as it is |
| `network`: **Use this computer's own Wi-Fi for phones?**, **Which Wi-Fi access point will the kit use?** | as planned for the site | with an access point, answer **n** to the computer's own Wi-Fi. Then UniFi, Omada, another make with VLANs, a basic one, or **no Wi-Fi** (wired laptops only); UniFi/Omada then ask whether to run their controller here. Setting the switch and access point up: User Guide, *Set up the kit's switch and access point in the field* |
| `network`: **Make this the network now?** | yes / no (a one-port computer: yes) | laptops and the access point on LAN 2 (a one-port computer: its one port) get their addresses from this server: netplan, dnsmasq, firewall and systemd files, old settings kept. **Check the LAN 1 and LAN 2 lines above it first: they must name two different ports.** After yes it says it is applying the settings, then the screen can stay **still for up to about 2 minutes**: don't press keys |
| `host`: **Install the helpers now?** | yes | USB sticks, Safely remove, the stick names, Restart and Shut down, the kit clock (chrony), time watch, and the update helper (**Install now** on the Manager's Updates card). Asks for your password once |

The communications plan is no longer asked here (since 13 Nov 2026): show or hide it on the Manager's System > **Features** card, and edit it on the Shelter Feed tab.

**Check it any time:** `bash setup/health-check.sh` (containers, pages, drives, temperature, memory, clock, kit network: OK / WARN / FAIL lines; reads only).

At the end it prints a **connection card** (server name, username, addresses, SSH fingerprints) and saves it as `data/connection-card.txt`.

Answers are saved in `.env` next to `docker-compose.yml` (private, never in the repository). The full list of planned questions is in [INSTALL-SETTINGS.md](INSTALL-SETTINGS.md). The kit's own build record is in [KIT-BUILD.md](KIT-BUILD.md).

---

## G. Critical steps and power cuts

Most steps can simply be run again. These are the ones to slow down for. **Use mains power or a charged battery for the whole install**; the kit's 12 V battery works like a UPS while it holds charge.

### Steps that can't be undone

| Step | The risk | How to stay safe |
|---|---|---|
| B. Writing the USB stick | erases the device picked in Rufus | unplug every other USB drive; check the size in brackets |
| D6–D8. Installer storage | erases the drive in the red box, including Windows | with two drives the installer picks the **biggest** (gobox: the 4 TB): change it to the small one; read the drive name in the red box before **Continue** |
| F. `storage` stage | formats the drive you type `ERASE` for | it never suggests the system drive or a USB drive, and it reuses a drive already labelled `kitdata`; still, read the size and model it prints |
| Firmware updates (`fwupdmgr`, "1 firmware update" on the welcome screen) | **a power cut during a firmware update can leave the mini PC unable to start** | setup never runs these. Only install them on mains power, never on a low battery, and they are optional |
| BIOS changes | a wrong setting can stop it starting | change only what the guide names; **load defaults** (usually F9 in the BIOS) puts everything back |

### If the power cuts out at each step

| When | What happens | What to do |
|---|---|---|
| Writing the USB stick | the stick is half written | write it again |
| In the BIOS | nothing saved | start again |
| Ubuntu installer, before the red confirm box | nothing written | start again |
| Ubuntu installer, after **Continue** | Ubuntu half installed; it won't start | start part D again from step 1; a second (library) drive is not touched |
| First start (cloud-init lines) | usually finishes at the next start | power on, wait 3 minutes, sign in |
| Updates (`internet` stage, or `apt full-upgrade`) | some packages half installed | sign in: setup finishes them by itself (`sudo dpkg --configure -a`). If it won't start at all: at the black GRUB menu (tap **Esc** at power-on) pick **Advanced options** and the older kernel, then run setup again |
| `storage` stage, while formatting | the drive is half formatted (it was empty anyway) | run `bash setup/setup.sh storage` again and type `ERASE` again. `/etc/fstab` is backed up first as `/etc/fstab.before-kitdata` |
| `docker` stage | Docker half installed | sign in; setup carries on with `docker` |
| `content` stage (the copy) | some files copied | sign in; setup carries on. The copy only fetches what is missing, then checks every file. The seed drive is opened read-only, so it can't be damaged. A copy made with the Manager's Copy card carries on when you press **Copy** again; a code that ran out needs a new one |
| Server running (normal use) | the drives check themselves at the next start (ext4 journal); the server's services start by themselves | power on and give it 2-3 minutes. Forms already sent are kept; one being typed at that moment may need typing again |
| While a Data backup is being written to a USB drive | that backup is incomplete | run Data backup again; use **Safely remove** before unplugging |

### Restarting by itself when power comes back

Out of the box, the mini PC stays **off** when power returns after a cut, and someone has to press the button. For a kit left running at a shelter, change one BIOS setting by hand. On AMI Aptio it is usually under **Chipset** (or **Advanced -> Power**) and called **Restore AC Power Loss** or **State After G3**: set it to **Power On** (or **Last State**). Then **F10** saves. Check it once by pulling the plug while it is running, then plugging it back in.

### If the system drive itself fails

The library, files and Recovery Kit are on the 4 TB data drive, not the system drive. Install Ubuntu again (parts B–E), run the one-line start in part F, and the `storage` stage finds the `kitdata` drive and reuses it. The `content` stage then only checks it. Keep the **installer USB stick** and the **seed drive** with the kit, so it can be rebuilt with no internet (about 1 1/4 hours: 25 minutes for Ubuntu, 10 for setup and 35 for a full copy from a USB SSD; less when the data drive survived).

**Known gap:** if the data drive is missing at start-up (unplugged or failed), the server still starts, but with an empty library, and new files land on the system drive. The sign is an empty library page. Fix the drive first (`lsblk`, `sudo mount /srv/data`), then restart. A start-up guard for this is on the to-do list.

### Copying over the network: how long, and who may

| From | 1.5 TB takes about |
|---|---|
| USB seed drive: a USB 3 SSD (first kit: SanDisk Extreme, 1.69 TB, 15,755 files) | **34 minutes** (830 MB/s; measured 20 Oct 2026) |
| USB seed drive: a USB 3 hard disk | about 3 - 4 hours (100-150 MB/s) |
| Another station, wired gigabit | 4 hours |
| Another station, over Wi-Fi | most of a day or more |

Only a server holding a code from the station's Manager can copy, and the station's admin sees each code's last use (time and address) and can **Stop** it at once. Codes work for 1, 3 or 7 days. The station's copies of its own Docker images are never handed out. The new server must be on the station's own network or cable; the shelter Wi-Fi can't reach the file list.

## H. An Intel Mac as the server (being tested, 22 Nov 2026)

An Intel Mac can be the server: Ubuntu Server goes on it, then everything is the same as on a mini PC. **Not tested as a server yet.** What we know: the project's own Ubuntu 26.04 system ran on a **MacBook Pro 13-inch 2017 (MacBookPro14,2)** from a boot stick, keyboard, trackpad and screen working. Tell the project team what you used and how it went.

**Which Macs.** The same list as the boot stick (BOOT-STICK.md, "Apple Macs"):

| Mac | As a server |
|---|---|
| MacBook Pro 13-inch 2017 (MacBookPro14,2) | **Tested as a boot stick laptop**; first one to try as a server |
| Other Intel Macs from 2012 to 2017 (MacBook Pro, MacBook Air, MacBook, Mac mini, iMac) | Expected to work |
| 2018 to 2020 Macs with the T2 chip | Untested; they need the **T2 kernel** (setup installs it from the Recovery Kit) and a change in macOS Recovery first (*Startup Security Utility* › *No Security* and *Allow booting from external media*) |
| Older than 2012 | Untested; may be too slow |
| Apple chip (M1 and later) | **Will not work** as a server here (Ubuntu doesn't install on it the normal way). UTM can run it in a window; not covered here |

**You need, besides part A's stick:**
- For a 2016 or later MacBook: **USB-C adapters**, one for the USB stick and one for a **network cable** (a USB-C to Ethernet adapter). Its Wi-Fi often doesn't work under Ubuntu (a Broadcom chip), so plan on the cable.
- **To keep macOS:** an **external SSD** (256 GB or more) for Ubuntu, and back up the Mac first. **To use the whole Mac:** nothing more, but macOS and everything on the Mac is erased.
- The Mac's charger. A MacBook's battery carries it through a short power cut; keep it plugged in.

**Steps** (the rest is parts D to F):
1. Shut the Mac down. Plug in the stick (and the external SSD, and the network adapter with its cable).
2. Press the power button and **at once hold the Option (⌥) key** until icons of drives appear. A long black screen first is normal.
3. Pick the orange **EFI Boot** icon (the stick) and press Enter. The Ubuntu installer starts: from here it is part D.
4. **D6, ⚠ CRITICAL: which drive.** The Mac's own drive is called **APPLE SSD**. To keep macOS, change the drive to the **external SSD** (check its size and name twice). Only pick APPLE SSD to erase the Mac on purpose.
5. **D14:** when it says *Reboot Now*, pull out the stick. If the Mac starts macOS or shows a folder with a question mark, hold **Option** at power-on and pick **EFI Boot** (now the drive Ubuntu is on). Whether it then starts Ubuntu by itself each time is one of the things being tested: write down what it does.
6. Install the server as usual (*Install with a join code*, or the PC install stick). At the step **Server helpers on Ubuntu itself**, setup sees the Mac and asks **Make the Mac changes now?** Press Enter (yes). It:
   - keeps a MacBook running with the lid closed, never asleep;
   - installs **mbpfan**, so the fans follow the temperature (without it a Mac runs hot under Ubuntu);
   - on a T2 Mac, installs the T2 kernel from the Recovery Kit;
   - says whether the Mac's Wi-Fi works and whether the network cable is seen.
7. Check at any time (changes nothing): `bash ~/docker/auxcomm/setup/mac-server.sh --check`. Undo: `sudo bash ~/docker/auxcomm/setup/mac-server.sh --undo`.

**What to report from a test:** the Mac's model (`cat /sys/class/dmi/id/product_name`), what `mac-server.sh --check` says, whether it starts Ubuntu by itself after a restart and after the charger is pulled and put back, the temperature in the Manager's System tab after an hour, and whether USB sticks open by themselves (USB card).

---

## I. Path 2: no internet, from a running station

**When:** in the field, with no internet, a station is already running (the go box, the Trailer, a Pi) and you need another server. The running station gives the new one everything: Ubuntu, Rufus, Docker, the helpers and the server itself. Nothing is downloaded from the internet.

**Before you leave (at the QTH, with internet).** None of this can be made in the field:

1. Check the install files are ready on the station you take: Manager, System, **Install sticks** shows the **PC install stick** and the **Pi install stick** with their size and fingerprint, for the version that station runs (2026.12.24 or later: update it first). Every station makes them by itself while it has internet, after each update (since 2026.12.13.1): the PC and Pi install files, Docker and the helpers for each kind of computer, and the Ubuntu installer files. Nothing to type. It takes about 1 to 3 hours on a PC and several hours on a Raspberry Pi; **Get it now** on the card starts it at once. It needs at least **40 GB free on the system drive** while it works (on a Pi, an SSD rather than a small card).
2. A station that couldn't make them gets them with **Copy from another station** (Manager, Offline Resources, Recovery Kit ticked) from one that has them.
3. Pack: spare USB sticks of 32 GB or more formatted **exFAT** (FAT32 can't hold the big files), one stick of 8 GB or more for the Ubuntu installer, a laptop (Windows, for Rufus; or a Mac with balenaEtcher), and a phone to read the time from.

**What the new computer needs:** Intel or AMD with 4 GB of memory or more (8 GB for a full kit), a wired network port, and a screen and keyboard. Or a Raspberry Pi 5 with its card and the official 27 W power supply (step I6).

### I1. Make the Ubuntu installer stick from the station's Recovery Kit

1. Plug the laptop into the running station's network (its own Wi-Fi or a cable on the kit's switch).
2. In the laptop's browser, open the station's Manager, **Offline Resources**, card **Download Ready Operating Systems** (the picture in part A): download **two files into the laptop's Downloads folder**: **Ubuntu Server (LTS)** (the `.iso`) and **Rufus** (the portable file, ending in `p.exe`: part A says why). The station's address works with no internet. This is a different card from **Install sticks** (step I3): that one writes straight onto a stick at the station; this one is for the laptop.
3. Plug the **second** stick (8 GB or more; not the KJ6TTN install stick) into the laptop and make the Ubuntu installer with Rufus exactly as in part B.

### I2. Install Ubuntu on the new computer

Parts C, D and E, following each **No internet** note. The two that matter:

- **Network screen:** choose **Continue without network** (part D4).
- **Mirror and snaps:** carry on past the warnings (parts D5 and D12).

When you can sign in (part E), go on: **Way 1** (I3, the install stick) is the safest, because the stick carries everything. **Way 2** (I4, a cable to the running station) needs no second stick.

### I3. Way 1: from an install stick

Two sticks, two jobs: the **Ubuntu installer** (made on the laptop, step I1) and the **KJ6TTN install stick** (made at the station, here). Label them.

**At the running station** (an admin, signed in to the Manager):

1. Plug a spare exFAT stick of 32 GB or more into the station.
2. **System** tab, card **Install sticks (new server, no internet)**: press **Make the PC install stick** (Intel or AMD) or **Make the Pi install stick** beside that stick. The files go straight onto the stick; nothing goes to the laptop.
3. Wait. The stick is named KJ6TTN, copied, then **every file is read back** from it. It's done when the card says "every file was read back from the stick and matches". If the card doesn't move on by itself, reload the page (Shift+F5). Then remove the stick safely (USB card).

![The Install sticks card](images/install/35-install-sticks-card.svg)

If the card says this station has no install files yet, it hasn't made them (it makes them by itself while it has internet; the card says what it is waiting for), or it never had internet: see step 1 of "Before you leave". A laptop can also take the same folder from the station's Recovery Kit page (`9-rebuild-this-server/Install_on_each_device/`) and copy it onto a stick.

**At the new computer** (signed in, the install stick plugged in), type the two lines:

```
sudo mount -L KJ6TTN /mnt
bash /mnt/KJ6TTN-PC-INSTALL/install.sh
```

If it says `can't find LABEL=KJ6TTN`, wait about 5 seconds (the stick may not be ready yet) and type the first line again. Still not found: type `lsblk`, find the stick by its size, and use `sudo mount /dev/sdX1 /mnt` (often `/dev/sdb1`). It works through seven steps, each with a moving line and a time:

| Step | What it does |
|---|---|
| 1 | Checks this computer: Intel or AMD, the Ubuntu version, disk space and memory. Then it shows the clock and asks **Is that the time now?** Look at a phone: **Enter** if it's right, or type the phone's time (like `20:12`) |
| 2 | Checks every file on the stick against its fingerprint list, before changing anything, and shows **this stick's fingerprint** |
| 3 | Installs Docker and the helpers (Wi-Fi for phones, the clock keeper, find-by-name) from the stick only |
| 4 | Puts the server's files in `docker/auxcomm` in your home folder (an older copy is kept beside it) |
| 5 | Copies the programs |
| 6 | Power: a laptop asks whether to keep running with the lid closed (Enter = yes) |
| 7 | Starts setup's questions (step I5) |

![install.sh from the stick, with its fingerprint](images/install/36-install-stick-terminal.svg)

**If it stops at step 1 with "The clock is wrong":** the computer's clock is earlier than the day the stick was made. (A clock only some hours off doesn't stop it: it asks for the time instead.) It shows the one line to type with the right time: read the time from a phone, type the line, then the install line again.

### I4. Way 2: over a cable from the running station

1. Plug the new computer into the running station's **kit network** (the kit's switch), or into the same home network, so it is handed an address. A computer with only Ubuntu on it has no link address yet, so a cable straight to the running station's internet port isn't enough here. (Once it is set up, later copies between the two use their link addresses: User Guide, "Connecting two stations".)
2. At the running station's Manager: **System**, card **Share with a new server**, choose what it **Shares** (*Shelter-friendly only* is enough to build the server; *Everything* also lets it copy the Recovery Kit and install sticks afterwards), then **Make a code**. Books are chosen later, on the new server's Copy card.
3. At the new computer, type (with the running station's address in place of `<address>`: on its kit network a kit station answers at `192.168.208.83`; on a home network, the address in your router's list):

```
curl -kfsSL https://<address>/recovery/9-rebuild-this-server/Install_a_new_server/get-server.sh -o get-server.sh
bash get-server.sh --from <address>
```

4. When it asks for the code, type the share code from step 2. It copies the server and starts setup's questions.
5. At the **Docker** step, setup can't reach Docker's website and asks for **Other station's address**: press **Enter** to keep the station you copied from. Docker and the helpers come from that station's Recovery Kit. After the admin account, setup copies the server's programs from it too (about 5 GB; with no change on the screen for up to a few minutes while that station checks them).
6. Before you answer **y** to **Make this the network now?**, unplug the new computer from the running station's kit network.

![Setup asks for the other station's address](images/install/37-setup-other-station.svg)

If it says the station has no install packages for this computer, it hasn't made its install files yet: use Way 1 with a stick made elsewhere, or let that station make them while it has internet (its Install sticks card).

### I5. Setup's answers with no internet

In the order setup asks (every question and what it does: part F).

| When it asks | Answer |
|---|---|
| Type I AGREE to continue | `I AGREE` |
| Is this computer on unmetered internet right now? | **n**. Ubuntu updates, the hub and the website's real certificate are skipped. |
| Time zone | The station's, for example `America/Los_Angeles` |
| Station call sign / Website title | The call sign of the ham responsible for this station (it goes on every message as the station of origin) / the title visitors see |
| Turn on find-by-name? | **y**. From an install stick it says **Already on** (no internet needed). |
| Storage: Type ERASE … | A new, empty second drive: `ERASE` (it wipes only that drive). Anything on it you need: Enter, and copy it off first. |
| Content: Where from? | **Enter** (skip), then copy with the Manager's **Copy from another station** card. Or **1** for a seed drive. |
| Is a weather station connected? | **n** (unless one is) |
| Is this a portable kit? | **y** for a shelter kit. **n** only for a main station joining a network that is already there. |
| What kind of kit is this? | **1** messaging only, on screen "USB stick only" (small or old computer, 4 GB), **2** full kit (8 GB or more) |
| What is this station for? | **3** both (or 1 / 2) |
| Manager admin username / password | e.g. `admin`, 8 or more characters, twice: write it down |
| This computer has its own Wi-Fi … 1, 2 or 3 | As planned for the site; **2** makes this computer the kit's network, **3** (neither) leaves the network as it is |
| Use this computer's own Wi-Fi for phones? / Which Wi-Fi access point? | With an access point: **n**, then the access point you have |
| Make this the network now? | First check the **LAN 1** and **LAN 2** lines above it name two **different** ports; if not, answer **n** and see the User Guide's field-build table. **y** makes this computer the network for the kit: plug laptops, a plain switch and the access point into it, **never a home router**. Only one kit network per switch: a second server on the same switch should answer **n**. The screen may stand still for up to about 2 minutes afterwards. |
| Install the helpers now? | **y** |

When setup says it's finished: on a laptop on the kit's own network open `http://kj6ttn.com`; on LAN 1's side open `https://<server name>.local/forms/login` or the server's link address (169.254…). Browsers warn once about the certificate (with no internet the server makes its own): press **Advanced**, then go on.

### I6. A Raspberry Pi instead

1. On the laptop, take the Pi files from the running station's Recovery Kit: `9-rebuild-this-server/Install_on_each_device/Raspberry Pi 5/`.
2. Write the card from `1 - Write to SD card` with **Raspberry Pi Imager** (in the Recovery Kit), then add the files from `2 - Add contents to SD card` (the Pi install guide has pictures of each Imager screen).
3. At the running station, make the **Pi install stick** (step I3).
4. Start the Pi with the card, answer its first questions (the date and time from a phone, your own user), sign in, plug in the Pi install stick and type `install-server`. It finds the stick by itself, works through six steps like those in I3, and shows the stick's fingerprint.
5. Setup's answers: step I5.

### I7. Check it works, and where it can get stuck

- Phones join the new station's Wi-Fi and get the welcome page; `<server name>.local` answers; a test message files and hands off to a Message Transfer USB.
- The clock keeper runs (Manager, System, the time card).

| It says, or you see | Why | Do this |
|---|---|---|
| The clock is wrong (it stops) | the clock is earlier than the day the stick was made | Type the line it shows with the time from a phone, then run it again. |
| "No image copies here and no unmetered internet" (Way 2) | the programs didn't come from the other station | Check the cable, make a new code, and type `SHARE_CODE=<the code> bash setup/setup.sh start` in `~/docker/auxcomm`. |
| Station ... has no install packages for this computer | the station hasn't made its install files yet, or the Recovery Kit copy is older | Use an install stick, or let that station make them while it has internet (Install sticks card, Get it now). |
| this stick is for an Intel or AMD computer | the computer is a Pi | Make the **Pi install stick** instead (same card). |
| FAT32 ... cannot hold files over 4 GB | the stick is FAT32 | Format it exFAT on a laptop, plug it in again. |
| The Wi-Fi needs hostapd ... could not install them | the helpers are missing (a cable install from a station with no install files yet) | Use a separate access point for now, or run `bash setup/setup.sh network` again once an install stick is made. |
| The browser warns about the certificate | offline, the server makes its own | Expected. Press **Advanced**, then go on. |
| No translator voices | they weren't copied yet | On the new station's **Copy from another station** card: **Look**, tick **Translator voices and models**, **Copy**. |
| Two stations, phones get confused | two kit networks on one switch | Only one station answers **y** to the kit's own network. |

---

## J. Path 3: from a sealed kit (cyber attack)

**Draft, not yet tested end to end (7 Dec 2026).** It follows the lockdown procedure being written for the project team and uses the install sticks from Path 2. Use it when the trouble is a cyber attack and you can't tell which computers are safe.

**The rule when nothing can be trusted yet:** don't debate which computer is clean. Start from things that couldn't be changed remotely (sealed sticks and a printed card) and build **one** station you can prove is good. Replace beats repair. Until then, run on paper forms and voice radio: that is a success, not a failure.

### J1. What a sealed kit holds

A tamper-evident bag with a **numbered seal** (the number is also written in the kit log), holding:

- the **Ubuntu installer stick** (written with Rufus, part B);
- a **PC install stick** and a **Pi install stick** (Install sticks card, step I3), plus a written Pi card if the kit has a Pi;
- a **boot stick** for kiosk laptops (one with a write-protect switch, if you have it);
- new, still-sealed USB sticks for moving messages one way between machines;
- paper intake forms, ICS-213 and ICS-214;
- the printed **kit card** (below).

### J2. Making and sealing the kit (beforehand, on a station you trust)

1. Update the station to the newest signed release.
2. Make the Ubuntu installer stick (part B) and the install sticks (step I3). Check each one finished with "every file was read back".
3. Fill in the **kit card** by hand: the seal number, the date and your call sign, the server version, and the **fingerprint** of each install stick exactly as the Install sticks card shows it (four groups of four, such as `A876-C11B-3A7E-E5FB`). Add the first and last 8 characters of the Ubuntu image's SHA-256 (part A, "Check the download"). Never write passwords on it.
4. Put everything in the bag, seal it, and write the seal number in the kit log.
5. Re-make the kit when a new release is installed, so the kit and the stations stay on one version.

![The printed kit card](images/install/38-kit-card.svg)

### J3. At the attack: before opening the kit

1. **One person calls the lockdown** and writes the time on paper (ICS-214). From then on, that person decides what is trusted. Everyone else asks them.
2. **Unplug every computer from every network:** internet cables, outside mesh links, the venue's network. Leave them powered on and alone.
3. **Go to paper and voice** right away, so messages keep moving while you rebuild.
4. **Check the seal:** intact, and its number matches the kit log and the card. If not, don't use the kit (step J6).

### J4. Build one trusted (GREEN) station

1. Choose a computer that is **not** plugged into anything: ideally a spare that has been off the network, or one you will wipe completely. Nothing else is connected to it: no router, no internet, no other computer.
2. Install Ubuntu from the kit's installer stick: parts C, D and E with the **No internet** notes (**Continue without network**). This erases the computer's drive, which is what you want.
3. Plug in the kit's install stick and type the two lines from step I3 (`sudo mount -L KJ6TTN /mnt`, then `bash /mnt/KJ6TTN-PC-INSTALL/install.sh`).
4. **At step 2, compare the fingerprint** it shows with the kit card, all 16 characters. **If it differs by even one character, stop**: don't use this stick (step J6).
5. Answer setup as in step I5, with internet **n**. Leave Wi-Fi for phones off until the lead decides the public can safely use it.
6. When it's running, tag it **GREEN** with the time. It stays off every outside network.

### J5. Keep it clean while you work

- **No updates and no new programs** during the lockdown, even if a "new version" appears.
- Messages move between machines only on **new sticks, one way**: from the intake side to the radio side, never back. Bag and label each one after use.
- Old messages (Server Message Backup USB, hand-off sticks) are **data**: copy them onto the GREEN station only after it is running, and never run anything from a stick.
- Every other computer stays unplugged and tagged: **YELLOW** if it was online during the attack, **RED** if it shows anything odd (clock jumps, accounts or programs nobody made, unexpected update prompts, missing or renamed files). Each is rebuilt from a signed release in its turn, never "checked and declared clean".
- Send traffic by radio from a GREEN radio laptop, or by voice and paper ICS-213 until one exists. Tell the served agency and the stations you hand traffic to, by radio, that you are on lockdown.

### J6. If the seal is broken or a fingerprint doesn't match

Stay on paper and voice. Get a clean kit from somewhere the attack didn't reach: another station (go box, Trailer or QTH, whichever wasn't exposed), or a trusted ham who downloads the signed release on a different network and brings new sticks. Different places are less likely to be hit the same way.

### J7. What this path still needs (project team)

- A drill of this path on real hardware, start to finish.
- A golden image on a cold spare drive (planned, not built), so a server can come back without installing.
- Copies of the network devices' settings in the kit.
- The lockdown procedure's open questions (who can call a lockdown, who keeps the seal log) settled and written on the card.
