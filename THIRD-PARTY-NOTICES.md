# Third-party notices

This server is built on the work of many other projects. Each one keeps its own licence. Our licence (GNU AGPL-3.0; [LICENSE.md](LICENSE.md)) covers only the code written for this project; it does not change the licence of anything listed here. Thank you to everyone who made these.

Most programs below are not stored in this repository: the installer downloads them from their makers (as Docker images or packages). Where we keep a copy with changes, it says so.

## Programs that run on the server

| Program | What it does here | Licence |
|---|---|---|
| [Kiwix](https://kiwix.org) (kiwix-serve, libzim, python-libzim) | Serves the offline library | GPL-3.0 |
| [kiwix-zim-updater](https://github.com/jojo2357/kiwix-zim-updater) | Checks for newer library files. **Copy kept here, with changes** (`kiwix-zim-updater/`) | GPL-2.0-only |
| [WeeWX](https://weewx.com) | Weather station | GPL-3.0 |
| [Pat](https://getpat.io) | Winlink client | MIT |
| [File Browser](https://github.com/filebrowser/filebrowser) | Shared files | Apache-2.0 |
| [nginx](https://nginx.org) | Web server | BSD-2-Clause |
| [Certbot](https://certbot.eff.org) | Certificates | Apache-2.0 |
| [LibreTranslate](https://libretranslate.com) and Argos Translate models | Translation | AGPL-3.0 (models have their own licences) |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and Whisper models | Speech to text | MIT |
| [Piper](https://github.com/OHF-Voice/piper1-gpl) | Text to speech | GPL-3.0-or-later |
| [FFmpeg](https://ffmpeg.org) | Audio and video conversion | LGPL-2.1+ / GPL (depends on build) |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Video downloads for the library | Unlicense |
| [zimit](https://github.com/openzim/zimit), [youtube2zim](https://github.com/openzim/youtube) | Make library files | GPL-3.0 |
| [chrony](https://chrony-project.org) | Clock | GPL-2.0 |
| [rtl-sdr](https://osmocom.org/projects/rtl-sdr) | NOAA weather radio receiver | GPL-2.0 |
| [Docker Engine](https://www.docker.com) | Runs the services | Apache-2.0 |
| [Python](https://www.python.org) | Language | PSF License |
| [Flask](https://flask.palletsprojects.com), Werkzeug | Manager app | BSD-3-Clause |
| [gunicorn](https://gunicorn.org) | Manager app server | MIT |
| [Pillow](https://python-pillow.org) | Pictures | MIT-CMU (HPND) |
| [pillow-heif](https://github.com/bigcat88/pillow_heif) | Phone photos | BSD-3-Clause (includes libheif, LGPL) |
| [pypdf](https://github.com/py-pdf/pypdf) | PDF forms | BSD-3-Clause |
| [QR Code generator library](https://www.nayuki.io/page/qr-code-generator-library) (Project Nayuki, 1.8.0) | Wi-Fi sign QR codes. **Copy kept here, unchanged** (`winlink_forms/qrcodegen.py`) | MIT |
| python-dotenv | Settings | BSD-3-Clause |
| tzdata | Time zones | Apache-2.0 |
| [MongoDB](https://www.mongodb.com) | Database for the Wi-Fi controller | SSPL (used unchanged) |
| UniFi Network Application (Ubiquiti), Omada Controller (TP-Link) | Wi-Fi controllers | Proprietary. Downloaded from the maker; not part of this project |

## Fonts (`site/info/look/fonts/`)

| Font | Used for | Licence |
|---|---|---|
| [Open Sans](https://fonts.google.com/specimen/Open+Sans) | Text on every public page | SIL Open Font License 1.1 |
| [Roboto Slab](https://fonts.google.com/specimen/Roboto+Slab) | Headings and the menu | SIL Open Font License 1.1 |

The station's look (colours, layout) follows the Editorial theme for Grav by Pedro Moreno (MIT), itself based on Editorial by HTML5 UP (CC BY 3.0).

## Voices (Piper text to speech)

Each voice is downloaded from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) and comes with its own MODEL_CARD. Since 5 Nov 2026 the server uses only voices that are free for any use: trained from scratch, not built on a voice whose recordings are for non-commercial research only.

| Voice | Recordings | Licence of the recordings |
|---|---|---|
| en_US kristin (female) | LibriVox; trained from scratch | Public domain |
| en_US ljspeech (female, if kristin is missing) | LJ Speech (LibriVox); trained from scratch | Public domain |
| en_US norman (male) | LibriVox; trained from scratch | Public domain |
| en_US john (male, if norman is missing) | LibriVox; built on kristin | Public domain |

Other languages use the phone's own voice. The voices used before (amy, lessac, ryan, joe, hfc_male, and the Spanish, Chinese, Russian, French, Arabic, Farsi and Vietnamese voices) were set aside because their recordings, or the voice they were built on, are licensed for non-commercial use only, or their terms are unclear.

## Games (`site/info/games/`)

| Game | Made by | Licence |
|---|---|---|
| Portable Puzzle Collection (38 games) | Simon Tatham and others. **Changed** for phones | MIT |
| Chess engine (js-chess-engine) | Josef Jadrny | MIT |
| Hextris | Logan Engstrom, Garrett Finucane, Noah Moroze, Michael Yang. **Changed**: works offline, no ads or tracking | GPL-3.0 |
| A Dark Room | Michael Townsend and contributors (Doublespeak Games). **Changed**: works offline, plays on phones | MPL-2.0 |
| Poker, Falling Blocks, Solitaire, 2048, Sudoku, Minesweeper, Four in a Row, Tic-tac-toe, Memory, Snake | Made for this project | Project licence |

The game credits page on each server (`/info/games/credits.html`) shows the same list, with each licence text.

## Library content

Library files (ZIMs) and videos are downloaded by each station and are not part of this repository. Each keeps its publisher's licence and credits, shown inside the library:

- Wikipedia, Wikivoyage, Stack Exchange: CC BY-SA
- PhET simulations: CC BY 4.0
- Project Gutenberg: public domain in the US
- NOAA, FEMA and other US government material: public domain
- iFixit, wikiHow, Khan Academy: CC BY-NC-SA (non-commercial)
- TED: CC BY-NC-ND (non-commercial, no changes)
- Videos: the copyright of each creator. Kept for the station's own offline use only.

## Recovery Kit

The Recovery Kit is a list of links. Each station downloads the programs straight from their makers, under the makers' own licences (free software such as Ubuntu, Debian, Rufus, Ventoy, KeePassXC, PuTTY, LibreOffice and VLC, and proprietary software such as Windows, macOS, MikroTik and vendor drivers). Nothing in it is part of this project.

## Winlink

Winlink Express, VARA, the Winlink Standard Forms and the RRI Batch Creator belong to their owners and are used under their terms. Winlink is a service of the Amateur Radio Safety Foundation.
