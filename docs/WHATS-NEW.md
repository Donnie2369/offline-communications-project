# What's new and fixed

The Manager's Updates card shows the lines under each version newer than the station's own. One short line each,
in plain words, newest version first. The version heading must match `winlink_forms/VERSION` exactly.

## 2026.12.27.6
- Research and development: everything in Field Test 2026.12.27.5, plus the mail features still being tried (the Post Office, agency mail, and replies carried in on an approved stick).

## 2026.12.27.5
- Fixed: the To address typed in a served agency form stays in the form. The server wrote its own pickup address (FORMSERVER) over it, so the radio operator could not see where to forward the message. The message itself still waits for the operator under FORMSERVER.

## 2026.12.27.4
- Research and development: everything in Field Test 2026.12.27.3, plus the mail features still being tried (the Post Office, agency mail, and replies carried in on an approved stick).

## 2026.12.27.3
- Fixed: served agency forms can be sent again. Versions from 24 November up to 2026.12.27.2 refused every one ("Error saving check-in to server"), and nothing was saved. Correcting a waiting agency form in the Manager was refused too. Public messages were not affected.
- Fixed: the served agency sign-in goes on to the forms, not to the website's front page.
- Changed: if a form can't be saved, the page says plainly that nothing was sent and what was typed is still there.
- Changed: the Winlink (Pat) card says when the call sign from setup is already in use.
- Fixed: with two Manager tabs open, the unused one could sign the person out of both. It now asks the server first.
- Fixed: pressing a button after being signed out led to "Method Not Allowed" after signing in again. The Manager opens now, and says the button has to be pressed again.
- Fixed: 37 pictures in the Manager's User Guide did not show (the wiring drawings and the Raspberry Pi screens).
- Fixed: the Backup card no longer offers a laptop backup helper that isn't on the server, and an old rule no longer refuses some library pages and File Browser folders.
- Fixed: Open Pat's mailbox (General, Winlink card) opens Pat's page again, with its messages. It ended at "Page not found".
- Fixed: after an update, File Browser's page could answer "404" until the server was restarted. The health check puts it right by itself and now looks at File Browser's page. Messages were not affected.

## 2026.12.27.2
- Research and development: everything in Field Test 2026.12.27.1, plus the mail features still being tried (the Post Office, agency mail, and replies carried in on an approved stick).

## 2026.12.27.1
- Fixed: messages reach Pat again. Pat 1.1.0 (6 December) changed how it takes a form and refused every public and served-agency message from stations that send by Pat. USB stick stations were not affected.
- New: the health check hands Pat a test form and says if Pat refuses it.
- Changed: Pat, the library reader, File Browser, the translator, the certificate tool and the UniFi controller now come at a fixed version, the ones running on one of our stations, not whatever is newest that day. The first update downloads any of them that are missing.
- New: no join code is needed for Stable or Field Test, to install or to update. Choose between them on the Updates card. R&D still needs a code; anyone can ask for one on the sign-up page.
- Changed: a station with no call sign files messages as NOCALL, as setup says. It could file them as KJ6TTN. If your Call sign box (General, Winlink card) is empty, type yours after this update.
- Changed: sending by Pat (radio) needs a call sign before it can be saved.
- Changed: when Pat refuses a message, Sent Messages and Message numbers show Pat's own reason.
- Changed: a new station starts with a communications plan that is not filled in, and plain names for its website and Wi-Fi. A station's own plan no longer goes to another station with its settings. Your station keeps what it has.
- Changed: the World clock uses the time zone of the device showing it, with sunrise and sunset for a large city in that zone.
- New: temperatures of SATA drives too, after the helpers have updated themselves.
- New: minisign in the Recovery Kit, to check a signed file by hand with no internet.
- New: the website over an AREDN mesh has its own installer (tried on one station). Its menu leaves out what mesh visitors can't open.
- Fixed: a restart asked for after an update says so when it can't happen. The line about the helpers updating goes away by itself.
- Fixed: the staff sign-in page no longer calls a cable Wi-Fi, and says which port to use.

## 2026.12.25.2
- Research and development: everything in Field Test 2026.12.25.1, plus the mail features still being tried. They are the Post Office, where the public reads a reply to a message they sent; agency mail; and replies carried in on an approved stick.
- Changed: the Post Office asks for the first and last name the way the message was signed, with an example. Middle names, order, capitals and accents don't matter; a surname alone no longer works.
- Changed: the receipt says exactly what to type to check for a reply. When nothing is found, the page says to check the receipt, or to ask staff if it is lost.

## 2026.12.25.1
- New: End this event (Shelter Feed tab) takes the event name, its posts and the Shelter info box off the website in one press. A copy of each post is kept. With no event set, the front page shows a welcome.
- New: a new station never starts with another station's event or posts.
- New: the first install checks the project's signature before it installs anything, with no internet needed. A changed or unsigned copy is refused, with the reason.
- New: temperatures of the processor and each drive on the System health card, with the highest today and each part's own limit; also in the health check, in reports, and on the Copy card during a copy.
- New: the guide has a page to plan a station's network, with tables to fill in. Install sticks carry the full install guide.
- Changed: the install files for a new server start as soon as an update is done, with a progress bar. The Updates card says what the station does next and how long it takes.
- Changed: network device backups are sorted by what the device does (switch, access point, router, phone), and need a name so two switches stay apart. Files already kept stay where they are.
- Changed: setup says which access points can't work without internet. A one-name access point can be set up for operators or, on a managed switch port, for the public (not tried on a kit yet). The TP-Link Omada controller is version 6.4 (not tried on hardware yet).
- Changed: the Network ports card says which networks LAN 1 can be plugged into.
- Fixed: the restart screen could stay up although the server was back. Try now loads the page again, and the screen shows the station's number.
- Fixed: Copy from another station takes a file that changed on the other station since Look, and Everything not here yet stays ticked after another Look.
- Fixed: a library shelf with no books waits for its first book instead of stopping and starting over and over. The Manager shows one line for empty shelves instead of up to twenty.
- Fixed: Add a document works on a new station that has no document sections yet.

## 2026.12.25
- The first release open to everyone. It has everything the test releases had up to 24 December 2026.
- Changed: version numbers are now just the date the release was built, with no -test on the end. A station on an older version updates the usual way.
- Changed: a station that hasn't joined the project sends only the basic daily report, and can turn it off on the Hub card.
- Changed: installing from GitHub no longer asks for an access token.
- Changed (security): the project has a new SPARE signing key, 92E80D902C6CF2A0. Releases are still signed with MAIN, and a station learns the new key with this update.
- Fixed: the Shelter info box (Shelter Feed tab) showed its code on the public front page instead of the box.

## 2026.12.24-test
- New: building a new station from another one with no internet. The Copy card works on a station that has only its link address (it timed out before). When both stations run the same version, the copy brings the install sticks too, so the new station can make sticks for the next one.
- New: update from another station, with no hub and no internet. When the station the Copy card looked at runs a newer version, the Updates card offers Update from that station. Its release file is checked against the project owner's signature with this station's own keys; its programs are taken only with an Everything code and must match that station's fingerprints. If anything fails, the old version is put back by itself.
- New: the Network ports card (System tab, on a kit). It says in plain words when a network port has dropped off the computer, when LAN 1 is plugged into another kit or the QTH's own network, when the internet cable is in the kit's port, or when LAN 1 gets no address. Apply the kit network again writes the kit network once more with the same answers, nothing typed.
- Fixed: on a kit, LAN 1 asks for an address from whatever internet it is plugged into (a home router, Starlink, an EOC). An offline install left it without, so a Starlink cable gave no internet. Each port is now tied to its name by its hardware address. A kit set up before this gets both by itself after the update, and setup never rebuilds the kit network while a port is missing.
- Fixed: joining the hub from the Manager saved the station's key so that Install now couldn't read it. The station now puts this right by itself, also on a station that already joined.
- Fixed: on a stick-built station, the data folder could stay on the system drive. Setup now moves it onto the data drive by itself (copy, check, switch) and removes the old copy after a good health check.
- Fixed: a kit kept the web server settings it started with, so its own .local name could be refused. A kit now makes them again from its version, once, after the update (the old copy is kept; checked first). A kit answers only its own .local name. Another kit's name gets a page saying a laptop is connected to two kits.
- Fixed: a new computer's clock could be hours fast after an offline install (the Trailer's was 7 hours ahead). The install stick shows the time and asks to check it against a phone, then sets it. The station's own certificate is dated back, so setting the clock later doesn't break sign-in.
- Changed (security): on a kit, Pat's P2P port (8774) is on the network only behind the full kit firewall; a kit without it (Wi-Fi only, or before its network stage) keeps Pat on the computer itself.
- Fixed: building a new server over a cable from another station, with no internet, stopped at "No image copies here" (2026.12.23 only). Setup copies the programs from that station again, with the same share code, and removes the code once the server runs.
- Changed: the user guide and the install guides cover the whole offline build in one pass, step by step: the clock question, setup's answers, copying the library and the install sticks, and what to do when a step gets stuck. The instructions on the install sticks match.
- Changed: a station made from another one can ask for its own join code on the Hub card, and the Updates card says plainly what to do when the station hasn't joined. The device folder takes the portable Rufus, as the guides say.

## 2026.12.23-test
- Changed (security): evacuee records (welfare and served-agency) are kept owner-only, and the message folders are no longer world-writable. An existing station tightens itself on this update.
- Changed (security): Pat's P2P telnet (8774) listens on localhost by default. A station that needs operators to connect P2P over the network sets PAT_P2P_BIND=0.0.0.0 in its .env (and should firewall 8774 or set a Pat telnet password first).
- Changed (security): File Browser's database (the login hashes) is created owner-only.
- Changed: on a kit station (go box, Trailer), operators' Winlink Express can reach Pat over P2P again from the Ops Wi-Fi and the wired ops and devices ports, with nothing to set. The kit firewall keeps the public Info and Calls networks out and now refuses Pat's port from LAN 1 (Starlink, EOC or house network); a kit set up before this version gets that rule by running `bash setup/setup.sh network` once more. The main station keeps Pat on the server only unless PAT_P2P_BIND=0.0.0.0 is set.
- Fixed: building a new server with no internet cable, setup could pick the same network port for LAN 1 and LAN 2 (seen on the Trailer). It now never picks the same port twice, says which port takes the internet cable, and refuses to go on if both are named the same.
- Fixed: a new station built from an install stick got another station's web server settings, so its own .local name was refused and Staff sign-in jumped to kj6ttn.com. New stations now start from the release's own settings. (A station already built keeps its copy for now: sign in by its number.)
- Fixed: on a station with no internet, the Recovery Kit card showed nearly every item as "A problem in the Recovery Kit program itself". Items it can't check now show a grey "Can't check now", and the copies already in the kit are kept.
- Fixed: after setting a clock that had run ahead, the red "clock went back" banner stayed for hours. Setting or accepting the time on the Kit clock card now clears it.
- Fixed: the Install sticks and Copy from another station cards refresh by themselves right after Make or Look, instead of showing the old state until the page is reloaded.
- Fixed: on a new station with no library books yet, the health check shows one WARN ("library: no books yet") instead of a FAIL for every empty shelf; the radios line shows once.
- Changed: setup no longer copies from another station over the network: the library, files and Recovery Kit come with the Manager's Copy from another station card (choose what to copy, see the progress, stop and carry on). Setup keeps the seed drive (1), and Enter now always means skip (it used to mean "seed drive" whenever any USB stick was plugged in, the install stick too).
- Changed: the user guide covers the first offline field build (the Trailer, 22-23 Dec): the two USB sticks and which card makes each, which Rufus and why, the Beelink's F7, setup's questions in order with what each means, connecting two stations and checking the copy, setting up a managed PoE switch and a UniFi access point offline, and a list of commands to copy and paste for troubleshooting.

## 2026.12.17-test
- Fixed: critical: Copy from another station and the library download could write the same book at the same time and damage it (on the go box, Gutenberg came out 22.9 GB too big and its shelf kept restarting). The copy now uses its own temporary file, leaves alone any book the station is downloading itself (the card says so under "Left alone", with what to do), and the download checks a book already on the shelf against Kiwix's checksum before calling it installed.
- Fixed: the other station no longer offers files it can't send (its own program images and settings, kept locked on purpose). The Copy card lists them under "Kept on <station>" with why, instead of the copy failing on them partway.
- Changed: "Everything not here yet" leaves out each station's own folders (9-rebuild-this-server, boot-sticks, the Recovery Kit's loose files) when this station already has its own; they can still be ticked one by one.
- Changed: a copy that ends "partly" names the files that didn't arrive, on the card and in Earlier looks and copies; Copy again copies only those. The copy helper now logs each file as it arrives.
- Changed: a book this station already has in a newer edition shows "newer here" and is not copied.
- Changed: right after an update, the station brings new helpers on Ubuntu (such as the station link) within minutes instead of within the hour.
- Fixed: updates no longer leave a stopped certbot container behind; the nightly certificate renewal works as before.
- Fixed: website pages one level down (Information Resources > Software) showed a bare "Not Found" since 6 Nov; the placeholder Software link is gone from new stations' Information Resources page.
- New: "Is the station clean?" A read-only check that compares the station's program files with its signed release and lists anything changed, missing or added: `cd ~/docker/auxcomm && python3 setup/release_verify.py installed .` (user guide, Security).
- Changed: the guide's "Connecting two stations" has three diagrams (one cable, a dumb switch, one home network), the one-network rule and a ping check; copy times measured on real stations (about 2 minutes to Look, about 2.5 hours per TB on gigabit); a new Troubleshooting section with every problem met in the first real copy and how each was fixed.

## 2026.12.13.2-test
- New: every station has a link address of its own (169.254 and two numbers), so stations reach each other with no internet: connect the two stations' LAN 1 (internet) ports with a cable, a plain switch or the home network. The Share card shows it ("Other stations reach this one at ..."); type it on the other station's Copy from another station card. Nothing to type to set it up: it comes in with the helpers within the hour after this update.
- Fixed: a kit station (the go box) couldn't copy from another station at home. Every kit station uses the QTH's address for its own website, so that address reached the kit station itself and its own share card said "refused the code". The Copy card now says when an address is this station itself, and asks for the link address.
- Fixed: install sticks and install folders carried files from an earlier version beside the new ones. Each run now takes off anything it didn't write and says how many.
- Changed: the Install sticks card says when its files were made by hand or for an older version, offers Get it now, and notices a run that starts by itself.
- Changed: the guide has the room and sizes each part needs (40 GB free on the system drive while making install files; a 32 GB exFAT install stick; the boot stick image is about 1.6 GB), a new Install sticks section and "Connecting two stations".

## 2026.12.13.1-test
- New: every station makes its own install files (the PC and Raspberry Pi install sticks) by itself while it has internet, after each update and whenever they are missing: the PC and Pi sets of programs, Docker for a new server, and the install folders. No more line to type. The Install sticks card shows each step, with Get it now and Stop. It takes about 1 to 3 hours on a PC and several hours on a Raspberry Pi, in the background.
- New: after an update that changes the helpers on Ubuntu itself (USB sticks, Restart, the clock, boot sticks), the station brings them up to date by itself, from a copy of its program checked against the release signature. Type the helpers line once more after this update (the Updates card shows it); after that, never again.
- Changed: building a new server with no internet now works from the go box or any station with its install files, over a cable as well as with a stick (Docker for the new server comes from them).
- Changed: an update ready to install is shown in yellow on the Updates card, and the green "Back up on ..." line steps aside while another update waits.
- Fixed: the Boot sticks card said "no image" after the image had downloaded, until someone pressed Look for sticks. It now notices by itself, and no longer offers a stick list from weeks ago as if the sticks were still plugged in.
- Fixed: the Recovery Kit card's download progress stayed frozen until the page was reloaded; it now moves by itself.

## 2026.12.13-test
- New: a boot stick image for this version, so Make a boot stick works again on stations that update (none was made for 2026.12.7 or 2026.12.12). Its Mac choice carries the newest T2 Mac kernel (7.3.8).
- Fixed: "Install a new server" is made on stations whose Recovery Kit is on its own drive (the go box): it said "a problem in the Recovery Kit program itself" (Invalid cross-device link).
- Fixed: the Recovery Kit's T2 Mac kernel: its makers publish only one kind of release since 7 Dec 2026, with new file names; those are taken now.
- Changed: Install sticks card: the install files can be made on any station while it has internet, or come with Copy from another station.

## 2026.12.12-test
- Fixed: Manager pages no longer take a minute or show "504 Gateway Time-out" on a busy station. The USB card's check of whether the Server Message Backup USB holds every message went round in a circle, about 7 seconds each time it was asked; it now reads the stick list once.
- New: every station makes the Recovery Kit's "Install a new server" folder itself, for its own version, after each update and on its first start, from its own signed files, with no internet. Install sticks, cable builds and Copy from another station always hand out the version the station runs. It refuses to use a file changed by hand since the release, and says which.
- New: every full station gets Zimit and the YouTube copier (Make a ZIM) by itself: from the Recovery Kit's saved programs with no internet, otherwise from their makers. The Recovery Kit now saves both, so stations built offline get them too. No more "docker pull" to type.
- Changed: Restart and Shut down: the notice works with the server off, shows a timer, and when the server is back takes a shared computer to the sign-in page and a station computer back to the same place. "Taking longer than usual" after 6 minutes, with Try now. After Shut down it says when you can unplug. Stations that make the network warn that phones drop off. Fixed: it said "Shut down asked" after Restart.
- Changed: other open Manager pages show "The server isn't answering right now (it may be restarting)" and reconnect by themselves, instead of half-updated cards.
- Fixed (Recovery Kit): the T2 Mac kernel takes the newest release that has the right files (the makers added a second kind of release); the Ubuntu downloads take long-term (LTS) versions only and step past an empty folder made early (27.04); FlexRadio manuals follow their new address; the yellow badge says "Waiting" with the reason, not always "for disk space".
- Changed (in 2026.12.7, missed from its notes): YouTube copies wait at least 5 seconds between every request to YouTube, not only before each video download.

## 2026.12.7-test
- New: Install sticks card (System tab, admins): make a PC or Raspberry Pi install stick from this station, with no internet. It names the stick KJ6TTN, copies the install files, reads every file back, and carries on where it stopped if the stick is pulled. It shows the stick's fingerprint to write on a sealed kit's card.
- New: build a new server in the field with no internet. When Docker's own site can't be reached, setup gets Docker (and the Wi-Fi programs) from another station: type its address when asked. Install sticks now carry the Wi-Fi programs too.
- New: install sticks check every file and show a fingerprint at step 2. From a sealed kit, it must match the printed card; if it doesn't, stop.
- Changed: Share with a new server: each code shares "Shelter-friendly only" (the usual choice) or "Everything (our own stations)". Shelter-friendly gives the shelter shelves of the library (Reference, Learning, Books, Music & Games, Health & Medicine, Government), the programs and the translator voices, and can still build a new server over a cable. Codes made before this update count as shelter-friendly. Make an Everything code for a full copy of one of our own stations.
- Changed: Copy from another station: nothing starts ticked. Setup's network copy no longer copies library books; choose them on the card.
- Guide: the Ubuntu install guide now covers any Intel or AMD computer, says what each stage does and why, which download to choose, with pictures of the downloads and Rufus's questions, the short join line and how to paste it over ssh. Three ways to build a server: with internet, with no internet from a running station, and from a sealed kit (draft). New section: "Build a new server in the field (no internet)".
- Fixed: the Recovery Kit takes Winlink's programs as .exe or .zip (RMS Relay came as .exe and was missed), keeping the newest.
- Fixed: a failed YouTube copy's log keeps its first lines (DOWNLOADER UPDATED, FORMAT CHANGED) above its end.

## 2026.12.1-test
- Fixed: an update no longer stops half way with "Permission denied" when some of the server's folders belong to another account (root, left by an older install done with sudo). It checks every folder it must write in before changing anything; if one is in the way it changes nothing and names the folders and the one line to type at the server: cd ~/docker/auxcomm && bash setup/setup.sh owners. That gives only the server's own program files back to the server's user (never data, settings or backups); then press Install now again. bash setup/setup.sh host does the same check every time it runs. Guide: "An update says it can't write in the server's folders" (Troubleshooting).

## 2026.11.30-test
- YouTube copies are gentler so YouTube doesn't take the station for a robot ("Sign in to confirm you're not a bot"): at most one channel starts a day (the Manager says when the next can start; Retry starts it now), one video at a time with a 5-20 second pause, and the downloader brings itself up to date as each copy starts. If YouTube still says "not a bot", the copy stops at once, says so plainly, and YouTube copies rest for 24 hours. The guide has a "YouTube says not a bot" box.
- Fixed: a YouTube channel typed as an @name (for example @mikehaduck) now copies; the station looks up the channel behind the name first.
- Calls + Info Wi-Fi: phones on the Calls network now get the welcome pop-up too, with Wi-Fi Calling steps and a 911 note ("tell them where you are: over Wi-Fi your phone may send your home address").
- Translator card: once the voices are here, the button reads "Check for missing or updated voices" instead of "Download them".
- New: Food and water storage calculator on the Information page (/info/food/). Enter who lives with you and for how long (3 days to a year); it lists what to store by food group, with a Have column, a print button, the water each person and pet needs, and what the list does not cover. Nothing typed leaves the phone.
- New: Recovery Kit: "Which program for my radio?" Find the make, then the model, or type the model in the search box: each one says which program to open, the cable and driver, and links to the files. Every radio CHIRP programs is listed (90 makes), and the same chart is saved as a README in the ham radio folder for USB copies.
- New: Recovery Kit: more radio programming software. Downloaded by themselves: qdmr (DMR radios, Linux and Mac) and Hamlib (memories on HF radios over the CAT cable). Added by hand, with where to get them: dmrconfig, editcp (TYT MD-380/390), Icom CS-705, Kenwood MCP-2A/6A/D74 and Uniden Sentinel.
- New: Recovery Kit: SDR programs download by themselves (SDRangel, SDR++, SDR#, the rtl-sdr tools, Zadig, OpenCPN, Virtual Radar Server); dump1090 for Windows is added by hand.
- New: Guide: "Setting up a station during a cyber attack" (Security): a trusted terminal, a plain switch with trusted computers only, and full air gap, with a checklist for laptops' Wi-Fi, Bluetooth and SIM cards.
- Guide: "The station switched itself off" (Troubleshooting): how to read why from the station's own log. The kit build guide adds the go box's 12 V regulator and a field note on running from about 14 V.

## 2026.11.24-test
- Guide: new section "Adding data by hand at the server (offline)" — bringing extra library books, File Browser files or programs over on a USB drive and making the Docker containers serve them.
- Clearer restart/shut down: pressing Restart or Shut down now shows a full-screen notice so no one misses that the server is going away, and after a Restart the page reconnects on its own when the server is back (admins, System tab).
- New: Copy from another station (Offline Resources, admins). Type another station's address and a code from its Share card, press Look, and choose what to copy: a tick at the top of a section takes it all, or pick single books and folders; show them by section or largest first. The chosen total is held against the room on this drive, so a smaller drive takes only what fits. It shows the usual progress line, carries on after a stop, and later tops up with what the other station added. During an install, a drive too small for everything now gets everything but the library, then you choose the library on this card. New guide section: Copying the library and files to another server.
- New: Wi-Fi signs can read the Wi-Fi names from a UniFi controller (admins, System tab). It only reads: to rename a Wi-Fi, change it in UniFi, then press Look again. Use a new View Only UniFi account; the controller's certificate is trusted once and checked every time after. Once a day it looks again, and a yellow line says when UniFi's names no longer match your printed signs.
- After updating, type this once at the server so the new helpers are installed (USB sticks): cd ~/docker/auxcomm && bash setup/setup.sh host. The Updates card now has a Copy button and a step-by-step "How do I do this?" for the command line.
- Security: every Manager button now carries a safety code, so a page someone else made can't press your buttons while you are signed in. If a button ever says "Nothing was changed", go back, reload the page and press it again.
- Security: downloading a waiting form is a button press, never a plain link, so a link in an email can't take forms out of the outbox.
- Security: USB sticks in the Linux ext4 format are no longer opened by themselves. The USB card says so and asks for exFAT. Backup drives already in ext4 keep working once setup.sh host has run.
- New: every download and copy shows the same progress line: a bar, how much of how much, speed, time left and "last activity". If nothing moves for a few minutes it turns yellow ("No progress for 7 minutes"), so a stuck download no longer looks alive. The Translator voices say "getting the list of voices" instead of a bare "downloading".
- Boot sticks card: shows the image's real size and percent, and "looked" is when the station last looked for the image.
- Library copies: "already waiting or running" now says where the copy is ("is already waiting, number 3" or "is copying now") and jumps to its card.
- Recovery Kit manuals: manual names with special characters (like Roman numerals) download; one bad file is skipped and counted instead of failing the whole maker; a site that refuses automatic downloads is said plainly, never "the website changed". The Baofeng UV-5R manuals from Miklor are now added by hand (their site refuses downloaders), with the three links on the card.
- Recovery Kit: a problem with no plain explanation shows one plain line, with the program's own message under "more".
- New: your group's logo and name at the top left of the public pages (General tab, admins). PNG, JPG and most picture files are taken and converted; drawing files (SVG, PDF, Illustrator, EPS) are refused because they can hide code.
- New: a blue "New" pill on Manager tabs and cards after an update, until you look.
- Get help: add up to 3 screenshots, photos or text logs (drag them in, choose them, or paste a screenshot with Ctrl+V). The limits are on the card; pictures lose their location and camera details before they leave, and drawing files, Office files, zips and programs are refused. Also: a Reply to email, what kind of problem, "Is this stopping you right now?", a character counter, the text kept if the page reloads, and whether the internet is there right now. Download gives a zip with the files.
- Wi-Fi signs: the list and the operators' password say plainly that they only make signs and never change the Wi-Fi itself.
- System health: the Pi build tool, stopped after a build on purpose, is no longer listed as "not running".
- New (being tested): a Mac can run the regular server. Setup checks the Mac, and the install guide has the steps (part H).

## 2026.11.22.5-test
- After updating, type this once at the server so the new helpers are installed (Wi-Fi switch, Shut down timer): cd ~/docker/auxcomm && bash setup/setup.sh host
- New: boot sticks start Intel Macs. Tested on a MacBook Pro 13-inch 2017; 2012-2017 Intel Macs are expected to work; Apple-chip Macs can't start from a USB stick. A long black screen while it starts is normal. The guide and the stick's README list which Macs work.
- New: Wi-Fi for phones on or off from the Manager (System tab, admins). It stays that way after a restart; the network cable is never touched.
- New: shelter news can be switched off (Features card). With no news, the home page opens the send page, the agency forms list, or a welcome with the station's name.
- New: every page shows the station's short name at the foot (boot stick laptops show the laptop's name). A boot stick last used in another laptop says so on its start screen.
- New: the Library log says how long each book took to download, how fast it came and how many retries. The same numbers go to the project hub with the daily report.
- New: one YouTube copy and one website copy run side by side. After two YouTube copies fail in a row, YouTube copies wait 6 hours (Retry starts them again), and a failure shows the copier's own reason.
- Fixed: the library downloader could sit stuck until someone restarted it. It now restarts itself after 10 minutes of doing nothing, and a book that fails 3 times in a row moves to the end of the list.
- Every Manager button shows "Working..." as soon as it is pressed, so a slow one doesn't look frozen.
- Restart and Shut down: the card says what is happening after the press. A 30-second timer also picks up the request, and a request from before the last start is never acted on.
- Updates card: says when it last checked, and why the last try failed.
- USB security: a stick is used only when its tag carries this station's own ID. Old sticks set up before October ask once and keep their number.
- Waiting to Send: the badge counts messages waiting for a USB stick. With only the Server Message Backup USB in, the USB card says the message is safe on the backup and waiting for a Message Transfer USB.
- Boot stick Check the time: type the time any usual way (7:56 PM, 7:56pm, 19:56, 1956).
- Recovery Kit: UTM for Apple-chip Macs (to run the boot stick system there) and the T2 Mac kernel.

## 2026.11.22.4-test
- Fixed: on iPhones and iPads the welcome pop-up's window put the cursor in the message form's first box by itself, opening the keyboard and scrolling past the introduction. The page now opens at the top with the keyboard closed until the visitor taps a box.

## 2026.11.22.3-test
- Fixed: after the welcome pop-up's button, the home page (for example the message form) opened scrolled down past its introduction on iPhones. Visitor pages now always open at the top.

## 2026.11.22.2-test
- New: Wi-Fi signs with QR codes (System tab). Print a door sign or eight hand-out cards for each of the station's Wi-Fi names: one QR code joins the Wi-Fi, a second opens the station's pages. Made on the server, no internet needed. The operators' Wi-Fi sign is admin-only and its password is never saved.
- Welcome pop-up: the project's name on top, this station's own name as the big heading (the website title from setup or the Manager's General tab), the Wi-Fi the phone joined under it, and one button, Go to the shelter page, that opens the station's home page straight away.
- Welcome pop-up: the list of what works names only what this station has, at most three lines (the library only once a book is installed; a USB-stick kit no longer promises news pages or the library). Under the button: how to come back later.
- User guide: a new part on USB sticks and boot sticks (what each holds if lost, everyday habits, signs of tampering). SECURITY.md lists the USB path for outside testers.

## 2026.11.22-test
- New (being tested): phones on the Pi's own Wi-Fi, no access point. Setup's network step asks how to use the Wi-Fi: 1 for phones while the network cable stays on a router (home, EOC or shelter network; works on Ubuntu, Debian 13 and Raspberry Pi OS), or 2 the Pi is the whole network (Ubuntu). Phones get the welcome page and can send a message (about 8 at once). After Install now, turn it on once at the Pi: cd ~/docker/auxcomm && bash setup/setup.sh network.
- Fixed: on a kit, iPhones and iPads showed no welcome pop-up (they asked a secure address the kit's own certificate can't answer). Kits now leave that hint out; Samsung phones open http://kj6ttn.com.
- Fixed: the kit's name service never started once the Pi was the network (it needed the internet to build); phones joined but pages didn't load. It now starts from the forms' own image, and the health check reports it.
- After a restart the Pi's Wi-Fi comes on only once the welcome page is ready, so the first phones always get it. The pop-up shows the Wi-Fi's real name.
- Fixed: Restart and Shut down on the Manager did nothing (the "Please check" box sent the wrong thing; the page jumped to Public Messages). The same fix brings back Stop download on the library, Start a new event on Message numbers, Clear on the Shelter Feed headings and Turn off on a boot-stick laptop.
- New: the Updates card says when the server's helpers on Ubuntu itself (USB sticks, Restart and Shut down, the clock, Make a boot stick) are older than the program, with the one line to type at the server. Install now can't change them because they need the password.
- Boot sticks card: a message stick says how many messages it holds and whose it is; an admin can erase it anyway after ticking a box that names the stick and its message count (written down). Old results show with their time; the stick list says when it was made.
- New (looking only): a stick from another server or a kiosk laptop says how many message files it holds that no server has taken yet, and their numbers. Taking them onto the server comes later.
- Boot stick laptops: the public form no longer says "the message stick is not plugged in" when every message is safe on the backup stick (the boot stick left in); the page header shows the site name typed at the start screen; choosing the boot stick as the backup says what that means.
- "Staff sign-in" on the public Wi-Fi now says where staff sign in, instead of going back to the home page (new installs; existing stations keep their web server settings).
- User guide: the example setup pictures redrawn as one set (also as a printable PDF).

## 2026.11.19.1-test
- New: the boot stick stays in. Once the laptop runs from memory it opens the boot stick again: left in, it keeps the laptop's log and is offered first as the backup stick. A second boot stick can be the Message Transfer USB. A boot stick is never renamed, so it always starts a laptop.
- New: log on the boot stick, by channel. Sticks made on an R&D station keep the fullest log, Field Test a lighter one, Stable none (the Boot sticks card says which). No message contents.
- New: plug a boot stick into any station and it collects the stick's logs and sends them to the project hub at the next check-in. Each stick carries a sync record of every station that collected from it, so a stick that turns up elsewhere shows where it has been.
- Boot sticks card: a boot stick whose logs are not collected yet waits a minute before it can be made into a new boot stick.
- New: a test message filler for load tests (host/loadtest), the copying tools USBImager and Win32 Disk Imager in the Recovery Kit, and guide sections on copying a boot stick (offline only) and sharing a laptop's Wi-Fi to the Pi.

## 2026.11.17.3-test
- Fixed: the Manager on a boot stick refused every password. A leftover test account was built into the 2026.11.17, 17.1 and 17.2 boot stick images and replaced the password typed at the start screen. Boot sticks are now built only from the release's own files, and the build stops if any account or message file would go onto the stick. Make any boot stick from 17 or 18 Nov again.
- Boot sticks card: once the image has downloaded, it says so (instead of "no image yet"); the line about stations that don't download it by themselves no longer names USB-only kits (they do).

## 2026.11.17.2-test
- Fixed: single radiograms now match Winlink's own RRI Welfare Radiogram form exactly, as if typed into it: the text five groups to a line, the form's clean-up of names, emails and ZIP codes, and its length limits. A test runs the real form beside the server on every release.
- New: "Winlink file" on Waiting to Send and "For Winlink Express" on Sent Messages and the View page: the file to LOAD in the RRI Welfare Radiogram form in Winlink Express, named by number, form, time and signature.
- Changed: the plain radiogram text is now "Text", named "00024 - Radiogram text - read or paste - not for LOAD"; file names are no longer cut short by the browser.
- New: switching from Batch back to Single says how many messages are still queued for a batch file, and how to send them.
- Boot sticks: with no Message Transfer USB in, the public form asks people to tell a volunteer, and the Manager warns that messages are only in the laptop's memory.
- Boot sticks card: the Please check box names Locked or Unlocked; Done says the stick can be pulled straight out.
- New: every station joined to the hub keeps the boot stick image for its own version ready offline: it downloads it by itself while it has internet (about 1.3 GB, resumes if the internet drops), checks the project's signature, and keeps 10 GB free. Shown on the Boot sticks card, with Get it now and an off switch.

## 2026.11.17.1-test
- Fixed: an update to a release with a new public page (the speed test) failed its health check and went back to the old version. The health check now adds the new page's files to the live website (nothing already there is replaced).

## 2026.11.17-test
- New: Make a boot stick, on the Manager's System tab (admins only). It writes this server's own signed boot stick image onto a spare USB stick, reads it back to check it, and adds the Winlink forms. Message sticks, backup drives and small sticks are greyed out with the reason. It first says when a newer release is waiting, so the stick gets every fix. The writer arrives with setup's helpers step: bash setup/setup.sh host.
- New: where batching is unlocked, a boot stick can be made Locked (the default) or Unlocked for the test group.
- New: Forgot password? on the sign-in page: an admin account gets a new password with the station's recovery code (made on the Users tab, shown once). Using it makes a new code.
- New: Station record on the System tab: a one-page sheet with the station's name, serial and type, and lines for the passwords, the recovery code and the Wi-Fi details written by hand (never printed by the Manager). A blank sheet too.
- New: sudo reset-admin at the server sets a new Manager password (it arrives with bash setup/setup.sh host).
- Changed: changing your own password always needs your current one, admins included. When an admin sets a new password for someone else, that person is signed out and told who changed it.
- Changed: batch files are checked against the RRI Welfare Radiogram Batch File Creator on every release, so the server builds them the same way the form does. The form itself now writes email addresses in capitals, QC on a Quebec address line, and names and places without hyphens or apostrophes.
- New: the testers' Wi-Fi speed test page, with QR codes for the speed test and the two Wi-Fi networks.
- Fixed: on the shelter Wi-Fi the information pages show their full side menu again.
- New: the Translate page says up front when the microphone can't work (the phone's sign-in window), with an Open in your browser button.
- Changed: questions that ask "are you sure" now show in a box on the page instead of the browser's pop-up.
- Changed: the public form is not offered when the Winlink forms are missing (USB stick hand-off on); it says to tell a radio operator.
- Changed: the sign-in page shows "Signing in..." after Login is pressed.
- Changed: boot stick: the start menu waits 30 seconds; stick naming and Safely remove work; a backup stick missing the laptop's id is offered and claimed; the guide has photos of starting a laptop from the stick and a Num Lock check.
- Changed: the kit build guide covers vehicle power (12 V regulated, a 10 A fuse at the socket).
- New: a Features card on the Manager's System tab (admins only): choose what the station takes (public messages only, served agency only, or both) and show or hide the communications plan on the website, without running setup again. Off means hidden from visitors, never deleted; message numbers carry on.
- Changed: setup's one feature question is now "What is this station for?" (1 public messages, 2 served agency, 3 both); the communications plan question is gone (shown by default, switched on the Features card). Running setup again keeps the Manager's choice.
- New: the user guide has "Choosing a computer and system": which computer and operating system for which kind of station, and when a bigger processor pays off (early guidance until stations report real numbers).
- New: the health check reports the computer's own radios ("no Wi-Fi or Bluetooth hardware"), and warns if a radio appears on a computer that had none. The go-box build guide has a step to take the Wi-Fi/Bluetooth card out.
- Changed: the user guide describes the update progress bar, "Restart when the update finishes" and the greyed-out Restart during an update.

## 2026.11.13.4-test
- Changed: the release rules for the project team are written down (R&D carries everything Field Test has; every copy of the program comes from a signed release; no restart during an update).

## 2026.11.13.3-test
- New: while an update installs, the Updates card shows a progress bar with its five steps (Checking, Downloading, Copying, Starting programs, Health check) and the time so far; the update button at the top of every page shows the step too.
- New: when Ubuntu's own updates are waiting for a restart, Install now offers "Restart when the update finishes": the server restarts by itself once the update has finished cleanly, the card counts down, and then says "Back up" with the new version.
- New: Restart and Shut down are greyed out while an update is installing, and the server itself refuses a restart or shut down until the update has ended, so an update is never cut off halfway.
- New: Install now waits if a restart or shut down was just asked.
- The server-side parts (the restart refusal and the restart after an update) need setup's helpers step run once after this update: bash setup/setup.sh host.

## 2026.11.13.2-test
- New: the USB stick also carries the station's Winlink forms (one zip, named with its version), so the radio operator has the exact forms that made the files.
- Changed: in each welfare file on the stick, the boxes that carry the message come first, so the message still fills in if the operator's forms version differs.
- Fixed: a public welfare message written to a USB stick now fills the RRI Welfare Radiogram form when the radio operator presses Load (before, the form stayed empty after the message number and precedence).
- Fixed: messages already waiting when this update installs get corrected files on the USB stick by themselves; the old file is kept, named "REPLACED".
- Changed: the Manager's Download of a single public message is named "radiogram-N - text only, not for Load", because it is the finished radiogram text, not the file for the form's Load button.
- New: the system's own log is kept on the drive (at most 200 MB, oldest deleted first), so if a station drops off there is a record of why. New installs get it; on a station already set up, run setup's helpers step once (bash setup/setup.sh host).
- New: System health has a "system log" line saying whether that log is kept on the drive.
- New: System health shows grey "starting up" during the first minutes after a start or an update, instead of problems.
- Fixed: the Wi-Fi monitor line is hidden on stations where it was never set up.
- New: laptops run from a boot stick leave a short report on the USB stick; a server that sees it keeps it and counts it in its check-in.
- New: user guide part "Troubleshooting: the station can't be reached".

## 2026.11.11-test
- Fixed: "Disk nearly full" uses the same rule as the Manager, so a Raspberry Pi's 64 GB card is no longer shown as nearly full with plenty of room.
- Fixed: the shelter name service is checked only on a station that runs one; a station plugged into a router no longer shows it as not answering.
- Fixed: for the first 10 minutes after a start or an update, programs still starting are not counted as problems, so a station is not reported red while it starts.
- New: the web server, the forms or the USB stick helper set up but never started is now reported.
- Fixed: the Wi-Fi monitor line appears only on stations with an access point controller set up.
- Fixed: switching setup from the full kit to USB stick only stops the full kit's programs and keeps them off.
- Fixed: setup says the Winlink forms are needed for every message, and where to install them.
- New: setup names the system it found. Ubuntu 26.04 is fully supported; Raspberry Pi OS and Debian 13 are being tested (Docker comes from Docker's Debian packages; making the computer the network is not offered there yet).
- New: check-ins include the system's name, so the project team can see which systems testers run.
- New: the security check says plainly when no firewall is installed, and the firewall step installs it when missing.

## 2026.11.09.2-test
- Fixed: on a station that sends by USB stick, a batch file built with Build now goes to the stick at once, and the stick never shows "OK to pull" while a new batch file is still on its way to it.
- Fixed: a server with no Winlink forms yet now offers to install them (it said "Up to date"), and says once, in plain words, that the safety copy waits for the forms, instead of an error for every message.
- Fixed: on a station that sends by USB stick, the trip line counts messages and batch files, the red line says batch files, and Waiting to Send and the Batch console say batch files go on the USB stick.
- Fixed: after writing to a USB stick, everything is pushed out to the stick before it shows "OK to pull", so a stick pulled then keeps whole files.
- Changed: a batch file's message body now reads exactly as RRI's Batch Loader writes it ("10 radiogram(s) attached in batch file: ...").

## 2026.11.09.1-test
- New: in Batch mode, a station that sends by USB stick now builds batches: each batch file goes on the Message Transfer USB in a "Batch files" folder (before, each message went on the stick on its own).
- New: the stick's README tells the radio operator how to send a batch file: attach it to one Winlink message with the subject and body it lists, or use RRI's Batch Loader.
- New: the hand-off slip, ICS-309, Mark sent and the operator's ICS-309 read-back count every message inside a batch file.
- New: a warning if a batch was downloaded by hand just before it was written to the stick, so it is sent only once.
- Fixed: the Public Messages tab no longer says Batch puts each message on the stick.
- New: the Recovery Kit has a place for FreeSCAN (Uniden scanner programming).

## 2026.11.08.1-test
- New: three kinds of updates on the Updates card: Stable (recommended), Field Test (the next release, for testers) and R&D (ideas being built: may be broken, not for a real event).
- New: R&D stations show a red bar on Manager pages; Field Test stations a yellow one.
- New: the Restart card says when Ubuntu's own updates are waiting for a restart, and what was updated.
- New: the health check warns when a restart is waiting, or when Ubuntu's regular updates are switched off (it shows the fix).
- New: a Raspberry Pi's first start turns on Ubuntu's regular updates when its image left them off.
- Fixed: the update progress line names the new version from the start and says the step once.
- Fixed: the health check reads the processor's own temperature, and a stopped Pi program builder or certbot is no longer a problem.

## 2026.11.08-test
- Fixed: updates check every file against the signed list before changing anything, refuse links and any file name outside the server folder, and never install an older version by themselves.
- Fixed: the update helper never writes through links, and its request folders are private.
- Fixed: the event day recorder on kits is boxed in and never follows links.
- Fixed: adding a helper no longer shows the terms again when this station has already accepted them.
- Fixed: password hints say your typing may show as stars, or not at all.
- Fixed: browsers no longer remember the move to the secure sign-in page, so with several stations on one network each opens its own.
- Fixed: the Pi program builder is stopped when the build ends.
- New: the security check looks at the update folders and the event day recorder.

## 2026.11.07.1-test
- Fixed: Install now, and installing with a join code, stopped with "the download is not the version the hub offered" because GitHub changed how it names the download's folder.

## 2026.11.07-test
- New: stations understand version numbers made from the release date, with .1, .2 for a second release the same day.
- New: a joined station's Hub card has "Contact for this station", so the project team can reach you about security fixes. It is sent with the next check-in.
- New: Change contact email on the Hub card: change the contact at any time; the new one is sent with the next check-in.
- New: a Get help card on the System tab (admins and operators). Say what is wrong, include the station's report if you like, and press Send to the project team.
- New: with no internet, or on a server that has not joined the hub, the help request is saved and goes at the next check-in. Download gives it as a file to email or carry on a USB stick.
- New: admins see each help request sent from the station, with Sent or Waiting to send, and when the project team has seen it.
- New: the problems a station sends now say which are failures and which are only warnings, so the project team hears about failures at once.
- New: the System tab shows the station serial, with a Copy button, to read out when the project team asks which station it is.
- New: a new station remembers how it was installed (from the hub, from another station, from a USB or Pi install stick) and which station it was made from. The Hub card shows it, and it goes to the project team with the next check-in.
- New: a station made from another starts its contact, or its sign-up for a join code, with that station's affiliation and group.
- New: a copy of a station's SD card or disk is noticed by the project hub and given its own serial; its Hub card says so.
- New: notices from the project team show inside the Manager: a line at the top for admins (Dismiss hides it) and a Notices list on the Hub card.
- New: a notice is shown only when its signature checks out: security notices are signed with the project's release key, news with the hub's own key.
- New: when the project team stops offering a release, the Update button goes away at the station's next check.
- New: a copied SD card or disk asks for its own join code on its Hub card, then joins with it as its own station, keeping its serial.

- New: the Updates card lets an admin choose which updates the station takes: Stable (recommended, the default) or Test (the newest changes first, to help the project test them).
- New: a station can take an update from a release file as well as from the project hub, with the same signature check.
- New: files a release no longer needs are removed during the update (kept in the backup, put back by undo); nothing made on the station is touched.
- New: `setup.sh updatehelper` installs only the Install now helper, changing nothing else on the computer.
- New: Message history › ICS-309 opens Winlink's own ICS 309 form, filled in, 30 lines a page (the server's own copy if the station has no ICS 309 form).
- Fixed: an update no longer removes helper programs that aren't in the program list.
- Fixed: messages that said "your helper" now say "the project team".
- Removed: 11 files nothing used any more.

## 2026.11.6-test
- New: an Update button at the top right of the Manager when a newer version is out (admins only). It opens the Updates card on the System tab.
- New: Install now updates the station from the project hub. It backs up first, checks after, and puts the old version back by itself if anything goes wrong.
- New: updates are signed by the project owner; a station installs only a signed update whose files all match.
- New: sign-in time limits for computers shared with the public. A shared computer asks "Are you still there?" after 15 minutes with no one using it, then signs out; a station-only computer asks for the password again every 4 hours. Both are settings on the Users tab.
- New: a Log out button at the top right of every Manager page.
- New: the installer installs the server helpers unless you say no (USB sticks, Restart and Shut down, the kit clock, Install now), and says plainly what they change.
- Fixed: the automatic daily check-in with the project hub never started; only Check in now worked.
- Fixed: a station whose user name isn't kj6ttn now keeps its messages, forms and backups in the right folder.
- Fixed: running the install line again no longer loses the public forms' settings or the web sign-in file.
- Fixed: program logs are capped at 30 MB each, so they can't fill a Raspberry Pi's card.
- Fixed: the USB helper and the Manager now write the same ICS-309 on the sticks.
