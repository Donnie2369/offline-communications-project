# Offline Communications Project

**A shelter message and information server that keeps working when the internet and phones don't.**

After a disaster, a shelter fills with people who can't reach their families, and there may be one radio operator for the whole building. This project closes that gap. People type their own short "I'm safe" message on a phone or a shared laptop, and an amateur radio operator sends the messages on over [Winlink](https://winlink.org), a worldwide radio email system.

![The public home page of a station](docs/images/guide/home-page.png)

**Built on other people's work.** This project brings together many free and open source programs, made by people who shared them with everyone. The offline library runs on [Kiwix](https://kiwix.org), the station's own Winlink mailbox is [Pat](https://getpat.io), and there are many more. We didn't make those. What we added is the part that ties them together for a shelter. [See who made what](THIRD-PARTY-NOTICES.md).

## What each person gets

- **People in the shelter** join the Wi-Fi or walk up to a laptop. No app, no account. They can send a short welfare message, and read health, government and practical information, maps, books, games and a translator.
- **Served agencies** (such as a relief organization, a CERT team or city staff) fill out the standard Winlink forms, for example the ICS-213.
- **Radio operators** see every waiting message in one place, the **Manager**. They collect the messages with Winlink Express, or carry them to another radio operator on a USB stick. The station keeps the log.

## Your own offline library: you choose what's in it

A shelter isn't only about messages. People wait, sometimes for days, with worried children and nothing to look at. So a station can also carry a library that works with no internet at all, on most phones, tablets and laptops that join its Wi-Fi. You pick only the parts you want, in the Manager, while you still have internet.

| Add this | For example |
|---|---|
| **Answers to almost anything** | All of English Wikipedia, with pictures; a dictionary; a travel guide |
| **Maps** | A map of the whole world that zooms in to your own streets |
| **Health and first aid** | MedlinePlus, emergency medicine references, Ready.gov and disaster advice |
| **Fixing and making do** | iFixit repair guides, wikiHow, cooking, water and practical skills |
| **Something to read** | Tens of thousands of classic books from Project Gutenberg, and picture books for children |
| **Something to watch** | TED Talks and Crash Course lessons |
| **School when school is closed** | Khan Academy, open textbooks and PhET science simulations |
| **For radio operators and computer people** | Ham radio questions and answers, Stack Overflow, and a Recovery Kit of tools to rebuild a computer |
| **Your own things** | Evacuation maps, shelter plans, radio manuals, or an offline copy of a website you may copy |

**Already built in:** games, a translator, a world clock, a calculator, and a page for NOAA Weather Radio (add a small USB radio receiver to hear it with no internet).

**Good to know:**
- The library isn't part of the download. Each station gets its books from the people who publish them, mostly through [Kiwix](https://kiwix.org), under their own licenses.
- Start small and add more later. The Manager shows the size of each title before you download it. All of Wikipedia with pictures is about 130 GB, and a very full library is more than 1 TB.
- One station can copy its library to the next one over a network cable, with no internet.

## How a message gets out

1. Someone fills in the form and gets a message number.
2. The message waits on the station until a radio operator collects it.
3. The operator collects it, over a cable, Wi-Fi or an AREDN mesh, or on a USB stick.
4. The operator sends it by Winlink over HF or VHF/UHF radio, or over any internet that still works.

## What you can run it on

| Setup | What it is | Good for |
|---|---|---|
| **Portable kit** | A mini PC that makes its own network, plus a Wi-Fi access point | A shelter or an emergency operations center |
| **Station server** | A PC on a network you already have | A permanent site or a radio operator's home |
| **Raspberry Pi 5** | A small, low-power message station. Messages leave on a USB stick | A small site with little power |
| **Boot stick** | A USB stick that turns most laptops into a message kiosk for a while. Nothing on the laptop is changed | No server on hand, or extra kiosks |
| **Personal edition** | The library and information pages on one Windows, Mac or Linux computer | Your own use at home |

Each setup in pictures: [the setups PDF](https://raw.githubusercontent.com/Donnie2369/offline-communications-project/stable/docs/KJ6TTN-shelter-server-setups.pdf) (2.7 MB; pages marked "Planned" are ideas, not finished features).

## Please know before you use it

- **It does not replace 911, official alerts or emergency services**, and it is not a life-safety system.
- **No message is guaranteed** to be sent, delivered or answered.
- **Messages sent over amateur radio are not private.** Anyone can listen, so keep medical and other sensitive details out of them.
- **You need a licensed amateur radio operator** with a Winlink account to send messages by radio.
- **Stations report to the project when they have internet:** version, health, problems and message counts, never what a message says or who it is about. A Stable station that hasn't joined the project can turn this off in the Manager. The Hub card shows what is sent.
- **It is new.** It was built around the first stations, KJ6TTN's, and some names still show it: every station answers as `kj6ttn.com` on its own network for now. Try your own station out before you count on it.

The full terms are in [docs/TERMS.md](docs/TERMS.md).

## Get started

1. **See what it does:** [the user guide](docs/GUIDE.md), starting with "The idea in one minute".
2. **Install it.** No code is needed.
   - **On a Raspberry Pi 5:** [the user guide, "Install over the internet"](docs/GUIDE.md#install-over-the-internet-raspberry-pi-or-pc), step by step with pictures.
   - **On a PC:** [docs/INSTALL-UBUNTU.md](docs/INSTALL-UBUNTU.md), step by step with pictures. You need a computer that can be erased and Ubuntu Server 26.04.
   - **With no internet:** from a station that is already running.
3. **Get updates:** when a newer version is out, the Manager says so, and installs it when an admin presses the button. No code is needed for Stable or Field Test.
4. **Tell us who you are, if you like:** [sign up](https://hub.hamradiocomms.org/signup) and the project team knows your station by name and can help you. R&D needs this step.

### Which version should I download?

**Choose Stable, unless you want to help test.** All three are the same server at different stages. Each one has everything in the one before it.

| | **Stable** | **Field Test** | **R&D** (research and development) |
|---|---|---|---|
| **What it is** | The most tested of the three | The next Stable, being tried in real use | New ideas, still being built |
| **Choose it if** | You are setting up a station for a shelter, an agency or your group | You run drills and can tell us what went wrong | You like trying unfinished things on a spare computer |
| **What to expect** | Few changes, mostly important fixes. It can still have problems, like any software | New features first, and some problems | Parts may break, change or be removed |
| **Use it in a real event?** | Your decision, after you have tried your own station. Keep a backup plan | Not recommended. Test it yourself first, and keep a backup plan | **No** |
| **Only here** | | Features waiting to become Stable | Return mail: replies that come back to the shelter |
| **How to get it** | Download it here. No code needed | Download it here. No code needed | [Sign up](https://hub.hamradiocomms.org/signup) and choose R&D. The code comes by email |

**Changing later:** switch on the Manager's System tab, **Updates** card (R&D asks for a join code). Moving up to Field Test or R&D happens at the next update. Moving back down doesn't put an older version on: the station keeps what it has until the version you chose catches up.

**Version numbers are dates.** 2026.12.25 was built on 25 December 2026, and 2026.12.25.1 is a second one from the same day.

Each release is signed. Before a station installs an update, it checks the signature and every file.

## Help and ideas

- **Problems and ideas:** open an issue. Please never include real messages, names or passwords.
- **Security problems:** report them privately. See [SECURITY.md](SECURITY.md).
- **Want to help?** Testing at a drill is one of the most useful things you can do. See [CONTRIBUTING.md](CONTRIBUTING.md).

**Please bring improvements back here**, where one fix helps every shelter.

## Support the project

This is volunteer work, and it is free for everyone. If it helps you or your group, a donation keeps the project going:

- [Ko-fi](https://ko-fi.com/kj6ttn) (card or PayPal)
- [GitHub Sponsors](https://github.com/sponsors/Donnie2369)

Nothing is held back for people who donate, and nobody is expected to.

## Free software

Free to use, change and share under the GNU AGPL-3.0: [LICENSE.md](LICENSE.md) in plain words, [LICENSE](LICENSE) in full. It is built on many other projects, listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). This is an independent volunteer project. Winlink, the American Red Cross, ARRL, AREDN and the other groups and products named here don't run or endorse it.

---

# For people working on the code

## Documents

| Read this | For |
|---|---|
| [docs/WELLBEING-GUIDE.md](docs/WELLBEING-GUIDE.md) | **Guides every design decision.** How people react when the internet is down, by age, and the rules and checklist that follow (family contact and trusted information first) |
| [docs/GUIDE.md](docs/GUIDE.md) | Every part of the site: what it's for, how to use it, pictures; how many people it serves; the QTH and go-box builds with wiring diagrams |
| [docs/INSTALL-UBUNTU.md](docs/INSTALL-UBUNTU.md) | Installing a new server step by step with pictures (Windows, Mac and Linux for the USB stick), critical steps and power cuts |
| [docs/KIT-NETWORK.md](docs/KIT-NETWORK.md) | The go-box's own network and Wi-Fi (VLANs, the U7 Pro Outdoor, Wi-Fi names) |
| [docs/KIT-BUILD.md](docs/KIT-BUILD.md) | The first go-box build log, step by step |
| [docs/HEAT-AND-PERFORMANCE.md](docs/HEAT-AND-PERFORMANCE.md) | Temperatures, capacity, what to upgrade |
| [docs/TECHNICAL.md](docs/TECHNICAL.md) | Code-level notes: services, data, request paths, tests, packages |
| [docs/INSTALL-SETTINGS.md](docs/INSTALL-SETTINGS.md) | Settings that differ per station |
| [docs/ap/](docs/ap/) | Setting up each kind of Wi-Fi access point (UniFi, Omada, other makes) |

**Installing in short:** install Ubuntu Server ([docs/INSTALL-UBUNTU.md](docs/INSTALL-UBUNTU.md)), then the one-line `get-server.sh`, which runs `setup/setup.sh`. Its stages: updates, time zone, find-by-name, data drive, Docker, content (a seed drive; copying from another station comes later, in the Manager), weather station, **start** (settings, own certificate and passwords, programs) **network** (a kit's own network on LAN 2) and **host** (USB drives, Safely remove, kit clock). Check with `bash setup/health-check.sh`. Trouble? `bash setup/setup.sh report` makes one file (no passwords) to send to a helper.

## What is in it

| Folder | What it is |
|---|---|
| `winlink_forms/` | The Manager (operator web app): forms, public messages, Waiting to Send, Sent Messages and ICS-309, Shelter Feed, Users, System health, backups, library, ZIM maker, NOAA weather radio, kit clock, USB hand-off. It also runs the captive pop-up, shelter DNS, library helper, ZIM maker and certificate helper. |
| `winlink_forms_public/` | An older public copy of the forms app (to be retired) |
| `backup/` | Backup helper: system backups, data backups to USB drives, `RESTORE.txt` and `restore.sh` |
| `usb_handoff/` | Writes waiting messages to an approved USB stick for a radio operator elsewhere |
| `hub/` | The check-in hub on Cloudflare (hub.hamradiocomms.org): stations report version, health and errors once a day. See [hub/README.md](hub/README.md) |
| `recovery_kit/` | Keeps an offline recovery kit (software and packages to rebuild with no internet) |
| `noaa/` | NOAA Weather Radio, from a radio dongle or an internet stream |
| `media/` | Video feed and captions |
| `netwatch/` | Monitor: services, pages, disk, temperature, network |
| `kiwix-zim-updater/` | Checks for newer library (ZIM) files ([upstream project](https://github.com/jojo2357/kiwix-zim-updater), GPL-2.0, kept with its own licence) |
| `nginx/` | Web front door: one site name, guest rules, certificate |
| `site/info/` | The offline info pages (front page, World Clock, games, manuals, map, weather radio) |
| `site/grav-user/` | The website's pages and settings, drawn by the forms program (the folder keeps the name of Grav, which is no longer used) |
| `setup/` | The installer: `get-server.sh` (fetch), `setup.sh` (the stages), `health-check.sh`, data copying (`import-data.sh`, `pull-data.py`), `save-images.sh`, `make-kit-settings.sh`, the kit network (`kit_network.py`), and `tests/test_setup.sh` (a dry run of every stage) |
| `personal/` | The personal edition: one program for Windows, Mac and Linux (library, info pages, Recovery Kit on 127.0.0.1), its double-click files, and `make-personal.sh` to build the zip |
| `host/` | Pieces that run on the server itself, outside Docker: kit clock (chrony with NTS) and time watch, USB drive rules and "Safely remove", the Ubuntu firewall rules, the security check, WeeWX for a Davis Vantage. Installed by `setup.sh host` (the QTH's were put in by hand; the firewall rules and security check are still QTH-only, by hand) |
| `docs/` | The guide, install, kit network and build, heat and capacity, technical notes, settings per station, the Winlink gateway SOP |
| `docker-compose*.yml` | How the services run |

## Settings files on a server
- `.env` (next to `docker-compose.yml`): the install answers `setup.sh` writes (kit or station, time zone, weather, kit network, UniFi database passwords).
- `winlink_forms/.env`: the Manager's secret key and admin account (as a hash). `.env.example` lists every setting it can hold.

Both are private (mode 600) and never in this repository.

## Not in this repository (on purpose)
Passwords, keys and certificates; `.env`; Pat's mailbox and account; message records and logs; the library (ZIM files, often over 1 TB); File Browser files; device backups (UniFi, AREDN, phones, Winlink gateway PC); the VARA licence. These stay on each station, and its System backup carries them.

## Credits

This project was started by KJ6TTN, an amateur radio operator in Ventura County, California.

**What this project made:** the message forms and the Manager, the shelter pages, the installer and updates, the portable kit's network setup, and the boot stick.

**What others made, and we are grateful for:**
- **The offline library:** Kiwix and openZIM, and everyone who writes and publishes what's in it, including Wikipedia, Project Gutenberg, iFixit, Khan Academy and TED
- **Radio and weather:** Pat, WeeWX and rtl-sdr
- **Translation and speech:** LibreTranslate, Argos Translate, whisper.cpp and Piper
- **Games:** Simon Tatham's Puzzle Collection, Hextris, A Dark Room and others
- **What it all runs on:** Ubuntu, Docker, nginx, Python and Flask

Winlink and Winlink Express belong to their own makers. This project works with them but isn't part of them. None of the groups named here run or endorse this project.

The full list, with every license, is in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). If we missed you or got something wrong, please tell us and we'll fix it.
