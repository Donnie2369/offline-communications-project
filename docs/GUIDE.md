# User guide

This guide is for the people who run a station: operators, admins and whoever sets one up. It is written as
steps in order, in plain words, with the reason for each choice. Where the station works by itself it says
**what happens now and how long**.

**How to read it:**
- **Lines in grey boxes** can be copied and pasted as they are. They use one example station all the way through:
  a Raspberry Pi called `simi-eoc-pi`, at the number `192.168.209.125` on its network, with the user name
  `n0call`. Put in your own station's name, number and user name where those appear.
- **Tested** means the project team has done it on a real station, with the date. **Not tested** means it is
  our best judgement so far: tell the project team how it went.
- **The pictures** are the real pages, photographed on a test copy with made-up data (no real messages,
  names or passwords). They are remade with `docs/tools/make-screens.py`. Each picture comes right after the
  step it belongs to.
- **Under the hood** notes at the end of a part are for whoever looks after the computer; you can skip them.
  The full technical detail is in [TECHNICAL.md](TECHNICAL.md).

**Contents**
- [The idea in one minute](#the-idea-in-one-minute)
- [Quick how-to](#quick-how-to)
- Running a station, in order:
  - [Get a new station ready](#get-a-new-station-ready) (after the install, before the first event)
  - [Running an event](#running-an-event) (start of a shift, messages, the end)
  - [For the radio operator (Winlink Express)](#for-the-radio-operator-winlink-express)
  - [Keeping the station up to date](#keeping-the-station-up-to-date)
  - [Backups, and putting a station back](#backups-and-putting-a-station-back)
  - [Copying the library and files to another server](#copying-the-library-and-files-to-another-server) (choose what fits a smaller drive)
  - [Adding data by hand at the server (offline)](#adding-data-by-hand-at-the-server-offline) (USB drive, and making the containers serve it)
- Public parts:
  - [Home page](#home-page)
  - [Information pages](#information-pages)
  - [Search everything](#search-everything)
  - [Calculator and measuring](#calculator-and-measuring)
  - [Games](#games)
  - [Send a message](#send-a-message-public)
  - [Library](#library)
  - [Weather radio](#weather-radio)
  - [Translator](#translator)
  - [Welcome pop-up](#the-welcome-pop-up-wi-fi)
- Served agencies: [Agency forms](#served-agency-forms)
- Operators and admins: [The Manager](#the-manager), tab by tab
- Tools for operators:
  - [Recovery Kit](#recovery-kit)
  - [File Browser](#file-browser)
  - [Pat (Winlink)](#pat-winlink)
- [Accounts and passwords](#accounts-and-passwords) (A1-A7: what each one is for)
- [Security: keeping the station safe](#security-keeping-the-station-safe) (habits, the clock, warning signs, what to do)
- [How many people it can serve](#how-many-people-it-can-serve)
- Builds:
  - [QTH station](#build-qth-station)
  - [Go-box kit](#build-go-box-kit)
  - [Raspberry Pi](#build-raspberry-pi)
  - [Personal edition](#build-personal-edition-one-computer) (one computer, its own browser)
- [Installing](#installing) (over the internet, step by step)
- [Troubleshooting](#troubleshooting) (the station can't be reached; copying between stations)
- Appendix:
  - [A: What gets installed, in order](#appendix-a-what-gets-installed-in-order)
  - [B: The last stage (start), line by line](#appendix-b-the-last-stage-start-line-by-line)
  - [C: What happens at power-on](#appendix-c-what-happens-at-power-on)

---

## The idea in one minute

A server that keeps working when the internet doesn't. Phones and laptops nearby join its Wi-Fi and get:
- **information**: a library of books and Wikipedia, manuals, maps, weather radio and local news;
- **a way to send a short welfare message** ("I'm safe") that ham radio operators relay over Winlink.

Served agencies (Red Cross, CERT, the city) get their ICS forms. Operators run everything from one staff page, the **Manager**.

There are three kinds of user:

| Who | Uses | Signs in? |
|---|---|---|
| The public (evacuees, visitors) | home page, information, Send a message | no |
| Served agencies | agency forms | a short agency sign-in (name, agency, ID number) |
| Operators and admins | the Manager, Pat, File Browser | yes: Manager accounts (operator or admin) |

## Quick how-to

The addresses below use the example station `simi-eoc-pi`; type your own station's name (it is on the
connection card printed at the end of setup).

| I want to... | Do this |
|---|---|
| Send a welfare message (public) | Open `http://simi-eoc-pi.local` → **Send a message** → who it's for, the message (25 words or fewer), your name → **Send message** |
| Read about first aid | Home page → **Information** → **Health & Medicine**, or type in the search box |
| Sign in as an operator | Open `https://simi-eoc-pi.local/forms/login` → your Manager user name and password |
| Get waiting messages on the air | Manager → **Waiting to Send** → send through Pat or on a USB stick ([Running an event](#running-an-event)) |
| Post news for the public | Manager → **Shelter Feed** → type it → **Post** |
| Back up the server | Manager → **System** → **Backups** → **System backup** ([Backups](#backups-and-putting-a-station-back)) |
| Let a new server copy this one | Manager → **System** → **Share with a new server** → **Make a code** |
| Make an Ubuntu install stick | Manager → **Offline Resources** → Recovery Kit → Ubuntu Server → **Download**, then [INSTALL-UBUNTU.md](INSTALL-UBUNTU.md) |
| Check the server is healthy | Manager → **System** → System health, or at the server: `bash setup/health-check.sh` |

---

## Get a new station ready

Do these once, in this order, after the install has finished ([Installing](#installing)) and before the first
event or drill. **About 20 minutes.** Each step says why it matters.

**1. Sign in to the Manager.** The Manager is where everything else is set.
1. On a laptop on the same network as the station, open the browser and type into the **address bar**:
    ```
    https://simi-eoc-pi.local/forms/login
    ```
    If the name doesn't open, use the number from the connection card: `https://192.168.209.125/forms/login`.
2. The first time, the browser warns "Your connection isn't private": **Advanced**, then **Continue**. It is
    the station's own certificate, made at install; it isn't from a public authority, so browsers warn once.
3. Type the admin user name and password you chose during setup, then **Login**.

![Manager sign-in](images/guide/login.png)

**2. Set where this station is (General tab › This site).** **Do this first:** the public message form stays
closed ("Not open yet") until a location is set, because every radiogram must say where it came from.
1. **Location:** the town and state, like `SIMI VALLEY CA` (25 letters at most).
2. **Site name** (optional): the shelter, like `RANCHO SIMI PARK SHELTER`. It goes on each radiogram's Op Note
    and the ICS-309, so the receiving end knows which shelter sent it.
3. **Save.** The badge at the top right turns green: "Open: SIMI VALLEY CA".

**3. Call sign (General tab › Winlink (Pat) card, or Call sign card on a USB-stick-only kit).** Put the call
sign of the ham responsible for this station, like `KJ6TTN`. **No ham here? Leave it empty:** messages then
say NOCALL, and the radio operator who sends them puts in their own. **Save.**

**4. Choose how messages leave (General tab › Send messages by).**
- **Pat (radio)** when a radio operator works at this station.
- **USB stick** when there is no radio operator on site: messages are written to a stick that someone carries
  to one. (A USB-stick-only kit is always set to USB stick.)

Then **Save**. Why it matters: a message goes one way only, so it is never sent twice.

![Send messages by card](images/guide/card-send-by.png)

**5. Mark every message as a test (Public Messages tab › Precedence).** Leave it on **TEST W** until a real
event. Every message is then marked TEST, so a drill can never be mistaken for real traffic. Leave **Single
message** chosen (Batch is for approved testers only; see [Public Messages](#public-messages)).

**6. Make an account for each person (Users tab › Add a person).** One account each, with their name and call
sign, so the records show who did what. Choose **Operator** for day-to-day work, **Admin** only for people who
change settings. Type the password twice and press **Add**. Tell each person their password by phone or in
person, not in a group message.

![Add a person card](images/guide/card-add-person.png)

**7. Plug in a Server Message Backup USB stick (General tab › USB sticks).** It keeps a copy of every
message off the server, in case the server fails.
1. Plug a stick into the server. **What happens now:** within about 20 seconds the card shows "A new stick:
    what is it for?".
2. Choose **Server Message Backup USB: stays in this server**. The station names it (for example
    `GOBOX-BAK`) and copies every message to it, by itself.
3. Leave it in for the whole event.

**8. Send one test message, end to end.** This proves the form, the Manager and your way of sending work
together.
1. On a phone on the station's Wi-Fi, open `http://simi-eoc-pi.local` → **Send a message**, and fill it in
    with made-up details.
2. On the Manager, **Waiting to Send** shows it within a minute (the tab refreshes itself).
3. Send it the way you chose in step 4 ([Running an event](#running-an-event)).

**9. Make a system backup and keep it private (System tab › Backups › System backup).** It holds the settings
and accounts, so a broken station can be put back. **What happens now:** a file of a few hundred MB is made in
a minute or two; press **Download** and keep the file on a laptop and keep it where only you can get at it (it holds passwords).

**10. Keep the connection card with the kit.** It was shown at the end of setup (name, number, addresses). A
printed copy lets anyone on your team reach the station. To fetch it again from a Windows laptop, open
PowerShell and type:
```
ssh n0call@simi-eoc-pi.local "cat docker/auxcomm/data/connection-card.txt" > connection-card.txt
```
then open `connection-card.txt` (in your PowerShell folder, often `C:\Users\you`) and print it.

## Running an event

### Start of a shift

1. **Sign in to the Manager** (`https://simi-eoc-pi.local/forms/login`).
2. **System tab › the Problems list** at the top. Anything there needs you; **Go there** opens it. Why: a full
    disk, a stopped program or a wrong clock is easier to fix before messages pile up.
3. **Waiting to Send › "New messages are filed as …"** (top right). **Amber** means test traffic (TEST W);
    **red** means real traffic (W, P …). Make sure it is what you expect before anyone files a message.
4. **The clock:** if the Manager shows a red banner "the clock went back" (a Raspberry Pi after a power cut,
    with no clock battery and no internet), set it on **System › Kit clock** from your own phone first (see
    [The clock](#the-clock-why-it-matters-and-setting-it-safely)). Every message time comes from it.

### Messages arrive

People fill in **Send a message** on their phones; agencies fill in their forms. Each one appears on
**Waiting to Send** within a minute. It turns **yellow after 15 minutes** and **red after 30**, and the list is
already in sending order (EMERGENCY, P, W, R, then tests), so **send from the top down**.

- **Check a message:** **View**. **Fix a mistake:** **Edit** (the original is kept, and who changed it is
  written down).
- **A red "Held: the address needs checking" list:** the station couldn't tell which region a message goes
  to. Type the state and ZIP and press **Route**.

### Sending through Pat (a radio operator is here)

**What happens by itself:** each public message is placed in Pat's outbox, addressed to FORMSERVER, as soon as
it is filed. Nobody has to press anything on the Manager.
1. The radio operator connects to Pat over Winlink peer-to-peer (P2P) from Winlink Express, as usual. Pat hands
    over everything in its outbox.

    **Where Winlink Express can reach Pat (P2P, port 8774), since 2026.12.23:**
    - **A kit station** (go box, Trailer): from the **Ops** Wi-Fi and the wired ops and devices ports, with nothing to
      set. The kit's own firewall keeps everyone else out: the public **Info** and **Calls** Wi-Fi (and kiosk
      laptops on them) reach only the website and the welcome pop-up, and port 8774 is refused from **LAN 1**
      (Starlink, an EOC or house network). A kit that already had its network set up before this version gets
      the LAN 1 rule by running `bash setup/setup.sh network` once more (the health check says so until then).
      In Wi-Fi-only mode (the computer's own Wi-Fi for phones, the cable on a router), Pat is reachable from the
      router's network, where the operators are.
    - **The main station (QTH)**: on the server itself only, unless its `.env` says `PAT_P2P_BIND=0.0.0.0`
      (then `docker compose up -d pat`). Its own network gear (the gateway's firewall) decides who reaches it,
      for example only the AREDN node.
    - A boot stick has no Pat at all.
2. **What happens now:** each collected message moves to **Sent Messages**, with the collecting operator's call
    sign and the time (when the Winlink (Pat) card's badge is green, "pickups logged").
3. The radio operator forwards each one from Winlink Express ([For the radio operator](#for-the-radio-operator-winlink-express)).

### Sending on a USB stick (no radio operator here)

1. Plug in a stick. On **General › USB sticks**, choose **Message Transfer USB: goes to the radio operator**
    the first time. **What happens now:** the station names it (for example `GOBOX-1`) and writes every waiting
    message to it, with a hand-off slip and an ICS-309, usually within seconds (a long list takes longer). The line says **writing: don't pull**
    while it works.
2. When the line says **OK to pull**, press **Safely remove**, then pull the stick out. Why: pulling a stick
    while it is written can lose files.
3. Print the **Hand-off slip** (Sent Messages › Trips by USB stick) or send it on screen with the stick. It
    lists the message numbers on the stick, so nothing is lost between people.
4. When the stick or its signed slip comes back, plug the stick in. **What happens now:** if the radio operator
    saved their own ICS-309 on it, the station reads it by itself and marks each message **sent by radio** with
    their time. Otherwise press **Mark sent** on the trip and type their call sign and the time.

The trips are listed on the Sent Messages tab ([Trips by USB stick](#trips-by-usb-stick)).

**Example setup: no Winlink operator on site, with wired kiosks.** A dumb switch between the server and the
Wi-Fi access point gives kiosk laptops a wired place, so evacuees without a phone can send a message too. The
Message Transfer USB stick still goes in the server and is carried to the off-site station.

![Example setup: no Winlink operator on site, Wi-Fi and wired kiosks on a dumb switch, and a USB stick carried off site](images/guide/setup-no-operator-kiosks.png)

### Posting news for the shelter

Manager › **Shelter Feed** › type the news (meal times, buses, a nurse's hours) › add up to 4 photos or PDFs if
useful › **Post**. It shows at once on the home page and on Information › Shelter news. Tick **pin** to keep it
at the top; set **Show until** to take it down by itself.

### At the end of an event or drill

1. **Keep the record:** General › USB sticks › **Download the full copy (zip)** (every message, the whole
    event's ICS-309 and a times list). Why: it is the after-action record, and the next step may clear the list.
2. **After a drill only:** System › Clear out old records › **Clear Waiting to Send…** takes the test
    messages that never left out of the list. You see the full list before anything is deleted, and each one is
    logged with your name and reason.

    ![Clear out old records card](images/guide/card-clear-out.png)
3. **Wipe the Server Message Backup USB** once the event is closed out: it holds every name and number.
4. **Disable** temporary operator accounts (Users tab) and change any password that was shared.
5. **Shut down properly** before unplugging: System › Restart or shut down the server › tick "No one is in the
    middle of a message or a backup" › **Shut down**. **What happens now:** every program stops properly; wait
    until the server is off (on a Raspberry Pi the green light goes out and the red one stays on).

## For the radio operator (Winlink Express)

This part is for the ham who sends the station's messages from their own computer with Winlink Express. The
same steps are in the README.txt on every stick. **Not tested yet:** loading many files at once, or a whole
folder, into Winlink Express (the project team is checking this).

**Example setup: a Winlink operator on site.** The radio operator's laptop runs Winlink Express
with a UHF/VHF or HF radio and antenna. It is cabled to the station's network and opens a Winlink peer-to-peer (Telnet P2P)
session with Pat Winlink (the Winlink program on the server), which hands over every waiting message; Winlink Express then sends them by radio, or by Telnet over Starlink when the internet is up.
With no network link, a Message Transfer USB stick carries them instead
([USB sticks and message copies](#usb-sticks-and-message-copies)).

![Example setup: server, Wi-Fi for the public, and a Winlink operator on site collecting by P2P](images/guide/setup-hf-winlink-station.png)

**What is on a Message Transfer USB stick:** a folder `KJ6TTN-handoff` with one dated folder per trip, holding:
- **HAND-OFF SLIP.html**: open it in a web browser, print it, sign it;
- one **.txt file per message**, named by message number, form and time filed;
- **ICS-309 page 1 of 1.txt** (and more pages for a long trip) and **Message list.csv**.

**To send each message:**
1. In Winlink Express: **Message › New Message › Select Template › Standard Templates**, then the form named at
    the start of the file's name (for example the RRI Welfare Radiogram). Why the same form: the file fills the
    form's boxes by name.
2. In the form, press **LOAD** (load data from file) and pick the .txt file from the stick. Check the boxes; the
    date and time keep what was filed. (The Manager's **Download** of a single public message is the finished
    radiogram text, named "radiogram-N - text only, not for Load": for reading or pasting, not for this button.)
    The stick also carries the station's own Winlink forms ("Winlink Standard Forms <version>.zip"). If a form does
    not fill, the ham's Winlink Express may have a different forms version: unzip that file into a new folder in
    Winlink Express's Global Folders\Templates folder and open the form from there (**not tested** in Express yet).
    **Tested 13 Nov 2026** in a browser with the real RRI Welfare Radiogram form (forms 1.1.22.0); not yet in
    Winlink Express itself.
3. Press **SUBMIT** and **Post to Outbox**, to the SEND TO address in the README (public radiograms) or the
    address on the form (served-agency forms). Then send as usual.

**Afterwards, save your own ICS-309 back onto the stick** (please; it tells the station what went out, with no
typing):
1. **Message › Generate Form 309 Communications Log.**
2. Tick the mailbox you sent from (Sent, or your own folder for the event), and tick **Limit start date/time**
    and **Limit end date/time** around this trip, so your other mail stays off the stick.
3. Fill in **Operator name** and **Station ID** (your call sign).
4. **Generate CSV File** (best) or **Generate 309 PDF**, and save it into the stick's `KJ6TTN-handoff` folder,
    any name. **Tested** 31 Oct 2026 on a real 60-line log: CSV and PDF give the same result.
5. **Delete the message files** from the stick once every one is sent: they hold names, phone numbers and
    addresses. Leave your ICS-309 file for the station.

**Batch files (when the station is set to Batch):** each dated folder may also hold a **Batch files** folder. Each
.txt file in it is one RRI batch of public welfare radiograms (several messages in one file). It is **not** loaded
into a form:
1. In Winlink Express: **Message › New Message** (a plain message, no template).
2. **To:** the RRI hub or tactical address for batch traffic in your comm plan.
3. **Subject** and **body:** type them exactly as the README lists for that file (for example `QTC 10 1 W`).
4. **Attach** the batch .txt file from the stick, unchanged, then **Post to Outbox** and send. One message per
    batch file.

Or, if your station has RRI's Radiogram Batch Loader in its Global Templates, load the file there: it builds the
same subject and body. Please let the hub know batches are on the way. Your ICS-309 has one line per batch file;
the station reads it back as it does for single messages and marks every message in that batch sent.

**A Server Message Backup USB** (the stick that stays in the server) has a `KJ6TTN-messages` folder: a safety
copy of every message. **Don't send from it** unless the station has failed; then the same LOAD steps send any
message from any computer.

## Keeping the station up to date

There are three kinds of update, and they are separate on purpose, so one can't break another.

**1. The station's software.**
- **A Raspberry Pi or PC installed from a USB stick:** with a newer install stick from the project team plugged
  in, sign in at the station and type:
  ```
  update-server
  ```
  **What happens now:** five steps, no questions, about 5 to 10 minutes; a line always shows what it is doing. Your answers, accounts, location and messages stay.
  The old files are kept, with an UNDO.txt that says how to go back. (On a Pi set up before 31 Oct 2026, type
  `sudo mount /dev/sda1 /mnt` and then `bash /mnt/KJ6TTN-PI-INSTALL/update.sh` instead.)
- **A station with internet:** no join code is needed for Stable or Field Test updates; only R&D asks for one. When a
  newer version is out, an admin sees an
  **Update** button at the top right of every Manager page. It opens the **Updates** card on the System tab.
  - The card names the update (for example **Update ready: 2026.12.25**). Tap **What's new and fixed** to see
    the list; it stays folded until you tap it.
  - **Version numbers are the date the release was built:** 2026.12.25 was built on 25 December 2026; another release the same day is 2026.12.25.1. A release keeps its number if it moves from R&D to Field Test to Stable, so the same number always means the same software. The channel is shown beside the number. (Versions before 2026.12.25 end in **-test**.)
  - **Install now** starts it. **Remind me tomorrow** hides the top button until tomorrow; the card still offers it.
  - **What happens now and how long:** five steps, no questions, about 5 to 15 minutes. The card shows a progress
    bar with the five steps (Checking, Downloading, Copying, Starting programs, Health check) and the time so far; the
    **Update** button at the top shows the step too. The Manager and website are away for a few minutes while the
    programs restart, then the page comes back by itself. Your answers, accounts, location and messages stay. The old
    files are kept, and if the station isn't healthy afterwards the old version is put back by itself; the card says so.
  - **Don't restart during an update.** While an update installs, **Restart** and **Shut down** are greyed out, and the
    server itself refuses to restart or shut down until the update has ended.
  - **Restart when the update finishes:** when Ubuntu's own updates are waiting for a restart, a box beside
    **Install now** offers this (ticked). The server restarts by itself once the update has finished cleanly; the card
    counts down, then says **Back up** with the new version. Untick it to restart later yourself.
  - **Stations set up before 13 Nov 2026:** the server's own part of this (the refusal, and the restart after an
    update) arrives by typing this once at the server after updating (it asks for your password):
    ```
    cd ~/docker/auxcomm && bash setup/setup.sh host
    ```
  - **Which updates:** on the Updates card, choose one and press **Save**:
    - **Stable** (recommended, the default): releases that testers have run for real first.
    - **Field Test:** the next release, before it is called Stable, to help the project test it in real use. It changes rarely: a Field Test release stays put until the project team calls it ready. The station sends the project a fuller daily log.
    - **R&D:** ideas being built. **Parts may be broken, change without notice or be removed. Not for a real event.** Also sends the fuller daily log.
    A release always moves the same way: R&D, then Field Test, then Stable.
  - **Only signed updates install.** Every release is signed by the project owner, and the station checks the signature and every file against the keys it already has before it changes anything. A download that was changed anywhere on the way is refused, and the card says why.
  - **Never back to an older version by itself.** An update older than the version installed is refused (an older one may have problems that were since fixed); the same version stops with "Already on this version". To go back on purpose, sign in at the station and type the line with `--allow-older` on the end (it works only typed there, never from the Manager):
    ```
    bash /home/n0call/docker/auxcomm/setup/hub-update.sh --allow-older
    ```
  - Nothing installs by itself: only an admin's **Install now** starts an update. The station asks the hub whether
    a newer version is out when it checks in (once a day when it has internet); **Check now** asks at once.
  - **A release taken back:** if the project team stops offering a release (a problem was found), the **Update** button goes away at the station's next check, or the card offers the release before it. Nothing changes on a station that already installed it; a fixed version follows.
  - If the card shows a line to type instead of **Install now**, the station's helpers aren't installed yet. Sign in
    at the station and type the line it shows, for example:
    ```
    bash /home/n0call/docker/auxcomm/setup/hub-update.sh
    ```
    Or install the update helper once (it changes nothing else on the computer), and from then on **Install now** works:
    ```
    cd ~/docker/auxcomm && bash setup/setup.sh updatehelper
    ```
- **A station with no internet, from the station it was made from (since 2026.12.24):** no hub and nothing
  typed. Connect the two stations' **LAN 1** ports (one cable or a plain switch, as for a copy), get a code from the
  newer station (**Share with a new server**), and press **Look** on this station's **Copy from another station**
  card. When the other station runs a newer version, the **Updates** card offers **Update from <that station>**.
  **What happens now:** its signed release file and its programs for this kind of computer are fetched (a few GB,
  a few minutes over a cable), checked against the project owner's signature with this station's own keys, and
  installed with the same five steps as **Install now**; the programs are loaded rather than built (no internet is
  needed). If anything fails, the old files and programs are put back by themselves. A station that hasn't joined
  the hub can update this way too.
- **The home station and the go box:** updated by the project team with tested packages (the home station
  first, the go box about a week later).

**2. The Winlink forms** (General tab › Winlink standard forms). The station checks once a day when it has
internet. When a newer set is found, an admin presses **Install** and tries the changed forms; the older set is
kept and **Use this version** goes back to it. See [Winlink standard forms](#winlink-standard-forms).

**3. The library** (Offline Resources tab). **Check for updates** only fetches a small list, so it is safe on
metered internet; downloading books needs unmetered internet. See [Library](#library).

## Backups, and putting a station back

**What each backup is for:**

| Backup | What it holds | Size and time | Where to keep it |
|---|---|---|---|
| **System backup** | settings, accounts, messages, Pat, the website pages and the program files | a few hundred MB, a minute or two | downloaded to a laptop you trust; **it holds passwords** |
| **Data backup** | the library, File Browser's files and the Recovery Kit | up to about 1.5 TB; hours | one or more USB drives added on the Backups card |
| **Server Message Backup USB** | a copy of every message, kept up to date by itself | small | stays in the server during an event |

Backups are made when you press the button; nothing makes them on a timer yet. Make one before any big change.

**To make a system backup:** System tab › **Backups** › **System backup**. **What happens now:** "Making a backup" shows for a minute or two; when the newest one says **Complete**, press **Download**.

![Backups card](images/guide/backups-card.png)

**To put a station back on a new computer** (from a system backup; **not yet tried end to end on a Raspberry
Pi**):
1. Install Ubuntu Server 26.04 on the new computer ([INSTALL-UBUNTU.md](INSTALL-UBUNTU.md)), with SSH on. Any
    user name is fine.
2. Copy the backup file to your home folder on it (WinSCP), then unpack it. For a backup made at 09:00 UTC on
    7 Nov 2026:
    ```
    tar xzf system-backup-20261107-0900Z.tar.gz
    ```
3. **Look first** (this changes nothing and lists what it would do):
    ```
    sudo bash system-backup-*/restore.sh
    ```
4. **Then do it.** It asks before each step and never deletes anything (files it replaces are kept with
    `.before-restore` on the end):
    ```
    sudo bash system-backup-*/restore.sh --do
    ```
    With the data backup drive plugged in, add where it is, for example
    `--data /media/backupdrive/kj6ttn-data`.
5. Do the **"Left to do by hand"** list it prints at the end (usually: the network address, and the BIOS
    setting to power on after a power cut).
6. **Put the station's helpers back.** From the server folder, run:
    ```
    bash setup/setup.sh host
    ```
    It asks for your password once. Without this step the USB sticks don't open by themselves, and the
    Turn off, Restart, Install now and Make a boot stick buttons do nothing (see below).

A practice restore on a spare computer is the only way to know a backup works. The full notes are in the
backup's own RESTORE.txt.

### What a system backup brings back, and what it leaves out

A restore brings the station back as **the same station**: the same name and settings, Manager accounts and
passwords, website pages, Pat, certificates, the message counter, and its place on the project hub (it checks in
as itself, with no new join code). It also brings back the main Ubuntu settings: time zone, firewall, Samba,
SSH, scheduled jobs and package sources.

These are left out, on purpose or for now:

| Left out | Why | What to do after a restore |
|---|---|---|
| **The station's helpers on Ubuntu itself** (USB sticks opening by themselves, Safely remove, the Turn off / Restart / Install now buttons, Make a boot stick, the kit clock) | They are part of the program, not settings, so they are installed by setup rather than copied. The restore script doesn't install them yet. | Step 6 above: `bash setup/setup.sh host`. |
| **Network address, disks, host name and SSH settings** | They belong to the old computer. Copying them onto a new one can cut it off the network. They are kept for reading in `/root/restore-reference`, not applied. | Set them again (the "Left to do by hand" list). |
| **The Cloudflare token** (renews the web certificate) | It can change the domain's settings, and backups often sit on USB drives anyone can read. | Enter it again (RESTORE.txt). |
| **The library, File Browser's files and the Recovery Kit** | Too big (up to about 1.5 TB). The backup lists them by name instead. | Copy them back from the data backup drive, or download them again. |
| **Messages filed after the backup was made** | A backup is a snapshot. Messages since then are on the Server Message Backup USB, not in the backup. | Plug in the Server Message Backup USB. |

**Message numbers after a restore.** The message counter comes back as it was when the backup was made. If
messages were sent after that, their numbers could be used again. The restore doesn't take care of this yet,
and the Manager has no setting for it. Until it does, write down the last number sent (Winlink Express Sent
items, or the newest message on the Server Message Backup USB) and check the first new message's number
against it; if it repeats one, tell the project team before sending more.

**Boot stick laptops** have no system backup: they run from memory and keep nothing when turned off. Their
answers (site name, laptop name and so on) are saved on the sticks instead, one record per laptop.

---

## Copying the library and files to another server

A station can hand its **library** (the Kiwix books), **File Browser's files**, **Recovery Kit**, **programs**
(Docker images) and the **translator's voices** to another station on the same network, so the other one needs no
internet and no hours of downloading. Settings, accounts and messages are never copied this way: each station keeps
its own.

**The three ways:**

| Way | Best for | Can it choose? |
|---|---|---|
| **Copy from another station** (a Manager card on the station that receives) | a server that is already running: a smaller drive, or topping up with what the other station added since | **Yes:** tick whole sections or single books and folders, to fit the drive |
| **During the install** (setup's "content" step, choice 2, with a share code) | a brand-new server | No: everything the code shares except the library. Library books are then chosen on the card |
| **Seed drive** (a USB drive holding a Data backup, setup's "content" step, choice 1) | fastest (1.7 TB in 34 minutes from a USB 3 SSD); no network needed | No: everything must fit. For a smaller drive, use the card |

All three only ever **read** the other station, and only copy what is missing here. A copy that stops carries on
from what arrived.

### Connecting two stations (no internet needed)

Since 2026.12.13.2, every station has a **link address** of its own: `169.254.` and two
numbers, shown on its **Share with a new server** card ("Other stations reach this one at ..."). It is worked out
from that computer, so no two stations share one, and it needs no internet, no router and nothing handing out
addresses. Use it whenever one station copies from another.

**The one rule: both stations on the same network.** A link address never crosses a router. Use each station's
**LAN 1 (internet) port**, the port the internet cable normally goes into (on a Raspberry Pi, its only network
port). Not over **Wi-Fi**, and not into a kit's **kit network** port (the side the phones and the shelter use).

| Your setup | What to do | Tested |
|---|---|---|
| **Field, two stations, nothing else** | One cable straight between the two LAN 1 ports | Not yet (planned: go box to a new server) |
| **A plain (dumb) switch** | Both LAN 1 ports on one switch: on its own, or hanging off one router port | **Yes, 13-14 Dec 2026**, switch on one UniFi LAN port (QTH to go box); **on its own: yes, 22-23 Dec 2026** (go box to the new Trailer, 3.0 TB in about 9 hours, with the operator's laptop on the same switch) |
| **Home with one network** (a modem or router with Wi-Fi) | Leave both where they are, on the home network | Not yet |
| **Home split into separate networks** (VLANs, like the QTH) | For the copy, put both on **one** network: for example a dumb switch on one router port with both stations on it. Put the cables back afterwards | **Yes, 13-14 Dec 2026** |

![One cable between two stations](images/builds/link-direct.svg)

![Two stations on a plain switch](images/builds/link-switch.svg)

![Two stations on one simple home network](images/builds/link-home.svg)

**How we did it on 22-23 Dec (go box to the Trailer).** A small dumb switch on its own, with nothing else on it: the go box's **LAN 1**, the Trailer's **LAN 1** and the operator's laptop. No router, no internet, no kit ports. Each station already had its link address (go box 169.254.235.207, Trailer 169.254.55.112); the laptop gave itself a 169.254 address after about a minute (Windows does this by itself when nothing hands out addresses). On the Beelink Mini S the two network ports are side by side; LAN 1 is `enp1s0` (to tell which socket is which: plug one cable in and type `ip -br link`; the port that says UP has the cable).

**Other computers.** What matters is that the two stations' **internet-side (LAN 1) ports** are on the same plain wire: one cable straight between them, or any unmanaged switch. **One port only** (a Raspberry Pi, some mini PCs): that port is LAN 1; use it. **Ports labelled differently** (WAN/LAN, ETH0/ETH1, 1/2, another maker): the station's own Share card says which port it uses ("Other stations reach this one at 169.254… on enp1s0"); match that, and use `ip -br link` to see which socket is which.

**Check the link before you press Look.** At the station that wants the files (at its screen or over SSH), ping the
other station's link address:

    ping -c 3 169.254.100.193

(with the other station's own link address from its Share card). **Three replies** (about half a millisecond each)
means the two can reach each other. **"Destination Host Unreachable"** means they're on different networks: move one
cable until they share one, and ping again.

**Never plug a kit station** (the go box, a Pi kit) **into the QTH's own server network.** Every kit station also
gives itself `192.168.208.83` for its own website, so there it could answer in place of the QTH. Never plug one
kit's LAN 1 into another kit's switch either, and never give a laptop cables to two kits at once: every kit uses the
same numbers, so the laptop (or the kit) reaches the wrong one. The Manager's **Network ports** card says so if it
happens. **Afterwards nothing needs switching back:** unplug the copy cable and each station runs on its own.

**Reaching the Manager while the cables are moved.** A station on a separate switch is off the house network, so
its usual address won't answer from home. To press **Look** and **Copy**, open the receiving station's Manager from
a laptop on the same switch or network, or (on a kit) from its **Ops** Wi-Fi at `https://192.168.208.83/forms/manager`,
which on a kit is the kit itself.

**When the copy is done, check it worked.** On the receiving station's Copy card (reload with Shift+F5): the result must be **green** ("Copied … from …"), and every section shows **already here** except `9-rebuild-this-server` when it was left out. If it ended yellow ("N files didn't arrive"), open **Which file**: if a file was retried and kept getting a *different size* than listed, the other station changed that file after you pressed Look: press **Look** again (a fresh list), then **Copy**; it fetches only what's missing. Then run the health check (library shelves OK, no "keeps restarting"), open the library and a few books, and compare the free space on the room line with what you expected.

**Then stop sharing.** On the **sending** station: Manager → System → **Share with a new server** → **Stop**. The card then says "No code in use".

**Afterwards, put every cable back** where it was, and check each station answers at its usual address (ping it, or
open its Manager). Forgetting this is easy: on 14 Dec 2026 the QTH stayed on the copy switch and its pages "took too
long to respond" from the house the next evening.

**Working on the new station alone afterwards** (for example to set up its switch and access point): plug the laptop's cable **straight into the new station's LAN 1** (or the same dumb switch with nothing else on it). The laptop takes a 169.254 address after about a minute. Open `https://<its link address>/forms/login` (type the `https://`) and sign in to PuTTY as `<your user>@<its link address>`. In 2026.12.22-test the `.local` name doesn't work for signing in on a station built from an install stick (see the field build table).

**Why not 192.168.208.83?** Every kit station uses the QTH's addresses for its own website on purpose, so phones
see the same address everywhere. That means `192.168.208.83` typed on a kit station reaches the kit station itself.
The Copy card says so if you try, and asks for the link address instead.

**A brand-new computer with only Ubuntu on it** (`get-server.sh --from`) has no link address yet: use the install
stick (no network needed), or plug it into the running server's kit network or the home network, where it is handed
an address, and use the address the Share card gives for that.

### Copy from another station, step by step

1. **On the station that has the files** (admin): System tab › **Share with a new server** › choose 1, 3 or 7 days
   and what it **Shares** (*Shelter-friendly only*, the usual choice, or *Everything* for your own stations) ›
   **Make a code**. Write the 12-letter code down; it is shown once. The same card shows the station's **link
   address** (`169.254...`): note it too. Connect the two stations as in
   [Connecting two stations](#connecting-two-stations-no-internet-needed), and check the link with `ping` (three
   replies) before going on.
2. **On the station that wants them** (admin): Offline Resources tab › **Copy from another station**. Type the other
   station's **link address** and the code, then press **Look**. It asks the other station what it has (a few seconds; up to
   a few minutes the first time, while that station checks its programs). Nothing is copied yet.
3. **Choose.** Everything the other station offers is listed with its size:
    - **Sections:** each library shelf (Library: Health & Medicine, Library: Reference ...), File Browser, Recovery
      Kit, This server's programs, and Translator voices and models. The tick at the top of a section ticks
      everything in it; it shows part-ticked when only some are.
    - **Single items:** each library book, each File Browser or Recovery Kit folder. Tick or untick any of them.
    - **Everything not here yet** ticks the lot.
    - **Show:** *by section and type* (grouped, as above) or *largest first* (one list, biggest at the top, each line
      saying its section). Largest first is the quickest way to see what to untick on a small drive. The card
      remembers your choice.
    - Anything this station already has says **already here** and can't be ticked. A book part-copied before says
      how much is left.
    - A book this station already has in a **newer edition** says **newer here** (with its date) and can't be ticked,
      so a copy never brings back an older edition.
    - **Install sticks and boot sticks** (`9-rebuild-this-server` and `boot-sticks` in the Recovery Kit): since 2026.12.24
      *Everything not here yet* brings them when both stations run the **same version** and the other one's set is complete
      (green note on the row), so this station can make sticks for the next one with no internet. When this station has its
      own complete set, the versions differ, or the other set isn't complete, the row has a grey note saying so and is left
      out; you can still tick it yourself. They need an **Everything** code. *Loose files at the top* are always left out:
      each station makes its own.
    - **A book this station is still downloading** (Offline Resources, library list) is **left alone** by the copy,
      and the card says so under "Left alone": two programs writing one book damage it (see
      [Copying between stations: problems seen on real hardware](#copying-between-stations-problems-seen-on-real-hardware)).
      To copy it from the other station instead, cancel the download (the Downloading card's **Cancel** takes the whole
      list off), then press **Copy** again; or let the download finish.
4. **Check the room line** under the list: **Chosen ... of ... that fits on this drive**, with how much is free and
   how much is kept for messages. If the choice is too big it turns red, says **Too much: untick some**, and
   **Copy** stays off until it fits.
5. Press **Copy**. The card shows the usual progress line (how much of how much, speed, time left, last activity)
   and which file is coming. You can leave the page; it carries on. **Stop** ends it after the current block; what
   arrived is kept and **Copy** carries on from there.
6. When it's done, the card says so. New library books are on show within about a minute (their shelf restarts by
   itself). The code is forgotten once everything arrived. **Forget this station** drops the address, code and
   list at any time; nothing copied is removed.
7. **Stop the code** on the other station (Share card, **Stop**) once you're finished.
8. **Put the cables back** if you moved any, and check both stations answer at their usual addresses.
9. **Check the result.** A green line ("Copied ... from ...") means everything arrived. A yellow one ("... files didn't
   arrive") means some didn't: press **Copy** again once; if the same files fail again, see
   [Copying between stations: problems seen on real hardware](#copying-between-stations-problems-seen-on-real-hardware).
   After a big copy, look at the System tab: no shelf should be "restarting".

**What starts ticked.** Nothing. Tick what this station should have; the room line keeps the choice within the
drive. Good first picks: the programs and the translator voices (small, and they let a station run with no
internet), then the shelves the shelter needs most.

**What is offered** depends on the other station's code. A **Shelter-friendly** code offers only: the library shelves
Reference (Wikipedia and other reference books), Learning, Books, Music & Games (the Gutenberg books), Health &
Medicine and Government, plus the programs and translator voices. An **Everything** code also offers the other
shelves, File Browser and the Recovery Kit; use one to make a full copy of one of our own stations.

**Topping up later.** Press **Look** again (with a new code if the old one ran out): only what is new or changed
on the other station shows as something to copy.

### Things to know

- **Same network only.** Both stations must be on the station's own network or joined by a cable. A station on the
  shelter's public Wi-Fi can't reach another one, by design.
- **Which address:** the other station's **link address** (`169.254...`, from its Share card). Not its home network
  number and not `kj6ttn.com`: on a kit station both can point to the station you are on.
- **How long** (measured 13-14 Dec 2026, QTH to go box through a gigabit switch): about **2 minutes** for the first
  **Look**, then about **2½ hours per TB** (1.2 TB in 2 h 37 min; one 198 GB book in 28 minutes, 116 MB/s). A USB
  SSD seed drive is much faster: about **20 minutes per TB** (1.7 TB in 34 minutes).
- **The code** works as often as needed for the days chosen (1, 3 or 7), and can be stopped at any time on the
  station that made it. It never shows on the receiving card after it is typed. Ten wrong codes from one address are refused for 10
  minutes.
- **Space for messages** is always kept free (the larger of 5% of the drive or 50 GB, at most a tenth of the
  drive), so a copy never fills the drive.
- **A Raspberry Pi** takes the Pi set of programs, a PC the PC set: the card only offers the right one. A
  USB-stick-only Pi kit has no library, so the card isn't shown there.
- **To check without copying** (at the server, from the server folder):
  `python3 setup/pull-data.py --from 192.168.208.83 --check` lists what is missing and copies nothing.

**If something goes wrong:**

| The card says | What to do |
|---|---|
| "refused the code (wrong, run out or stopped)" | Make a new code on the other station and press **Look** again. |
| "couldn't reach the other station" | Check both are on the station's own network or a cable (not the shelter Wi-Fi), and the address. |
| "The copy helper isn't running" | At the server, from the server folder, run the command the card shows once. |
| "Too much: untick some" | Untick the largest items (Show: largest first) until the line is no longer red. |
| "... files didn't arrive" | Press **Copy** again; it carries on. If the code ran out, make a new one first. If the same files fail every time, the other station can't read them: see [Copying between stations: problems seen on real hardware](#copying-between-stations-problems-seen-on-real-hardware). |
| The first **Look** right after an update times out | The link address comes with the update's helpers, within a few minutes (up to an hour before the release after 2026.12.13.2). Check the Share card on **both** stations shows "Other stations reach this one at 169.254..."; if one doesn't, wait, or at that server run `cd ~/docker/auxcomm && bash setup/setup.sh host`. |
| "couldn't reach the other station" and ping says "Destination Host Unreachable" | The two stations are on different networks (a router splitting the house). Put both on one network or a plain switch: [Connecting two stations](#connecting-two-stations-no-internet-needed). |

---

## Adding data by hand at the server (offline)

When there's no second station to copy from and no seed drive, you can bring extra data over on a plain USB drive
and drop it in at the server. The trick is the second half — making the program that serves it (its Docker
container) actually pick it up. This is an **admin at the keyboard of the server** job.

Two of the easier routes first, in case they fit:
- **Another station on the network:** *Copy from another station* (Offline Resources tab) — pick what you want, no
  terminal needed. See [Copying the library and files to another server](#copying-the-library-and-files-to-another-server).
- **A seed drive** (a USB drive holding a Data backup): setup's "content" step, choice 1.

The rest of this section is the **by-hand** route for a single server.

### Where each kind of data lives

Everything a station builds up lives under **`~/docker/auxcomm/data/`** on the server. The folders that matter here:

| Data | Folder on the server | Served by |
|---|---|---|
| **Library books** (Kiwix `.zim` files) | `data/kiwix/<shelf>/` — one folder per shelf: `government`, `medical`, `self-reliance`, `reference`, `learning`, `entertainment`, `videos`, `faith`, `tech`, `stackoverflow` | one Kiwix container per shelf |
| **File Browser files** (maps, manuals, music, documents) | `data/filebrowser/data/` (make subfolders as you like) | File Browser |
| **Programs** (Docker images, for a new/updated service) | not a folder — loaded into Docker (below) | Docker |

### Which folder is the "right folder"?

It depends only on **what kind of file it is**:

- **A library book** — a file whose name ends in **`.zim`** — goes in **`data/kiwix/<shelf>/`**, where `<shelf>` is
  the category it belongs to. There is one folder per shelf; pick the one that fits the book's subject (it only
  decides which category the book shows under, so if you're unsure, choose the closest):

  | Shelf folder | Shows on the home page as | What goes there |
  |---|---|---|
  | `government` | Government | FEMA, Ready.gov, laws, official guidance |
  | `medical` | Health & Medicine | first aid, medical references, WikiMed |
  | `self-reliance` | Practical Skills | repair, food, water, off-grid, how-to |
  | `reference` | Reference | Wikipedia, dictionaries, encyclopedias |
  | `learning` | Learning | courses, school subjects, languages |
  | `entertainment` | Books, Music & Games | books, stories, games, fun |
  | `videos` | Videos | video ZIMs (TED, lectures, how-to video) |
  | `faith` | Faith & Spirituality | religious texts and material |
  | `tech` | Computers & Tech | computing, electronics, radio |
  | `stackoverflow` | Stack Overflow | Stack Exchange / Stack Overflow dumps |

  So a Wikipedia book goes in `data/kiwix/reference/`, a first-aid book in `data/kiwix/medical/`, and so on. The
  book's title on the shelf comes from inside the `.zim` file, not its file name, so you don't need to rename it.

- **Anything else a person just opens or downloads** — maps (PDF/JPG), manuals, music, photos, documents — is **not**
  a library book. It goes in **`data/filebrowser/data/`** (make subfolders like `Maps` or `Manuals` if you like),
  and shows up under **File Browser**.

- **A program** (a Docker image, for adding or updating a service) is not copied into a folder at all — it's loaded
  into Docker (Step 2).

If you're ever unsure whether something is a "library book" or a "File Browser file": a `.zim` file is always a
library book and goes in a `kiwix` shelf folder; everything else goes in File Browser.

### Step 1 — get the files onto the server

1. Plug the USB drive into the server. On the desktop it usually mounts by itself under `/media/<you>/<DRIVE>`
   (`<you>` is the name you log in with at the server; `<DRIVE>` is the USB drive's name); if not, mount it by hand.
2. Copy the files into the folder you chose above (`~` is the home folder of the user you log in as at the server).
   Examples (run from the server):
   ```
   # a library book onto the Reference shelf
   cp "/media/you/DRIVE/wikipedia_en_all_maxi_2026-01.zim" ~/docker/auxcomm/data/kiwix/reference/

   # maps and manuals into File Browser
   cp -r "/media/you/DRIVE/Maps" ~/docker/auxcomm/data/filebrowser/data/
   ```
3. **Check there's room first** — keep the space the server sets aside for messages. `df -h ~/docker/auxcomm/data`
   shows the free space; a 1.6 TB library needs a 2 TB drive.
4. **Save them with the right permissions.** The program that serves a file (its container) runs as its own user, so
   every file must be **readable by everyone**. Files copied from a Windows-formatted drive are usually fine; files
   from some Linux/Mac drives can come in readable only by you.
   - **Files:** `644` (`-rw-r--r--`) — owner can change it, everyone can read it.
   - **Folders:** `755` (`drwxr-xr-x`) — everyone can open the folder.
   - One command sets both for a whole folder (read for all, open-the-folder for all, nothing made runnable):
     ```
     chmod -R a+rX ~/docker/auxcomm/data/kiwix/reference/
     ```
     Use the folder you copied into (`.../data/filebrowser/data/` for File Browser files).
   - **Don't** make data files writable by everyone (no `chmod 777`, no `-w` for others) — the containers only need
     to **read** library books and File Browser files, and world-writable files are a security hole. Leave the owner
     as the user you log in with; you don't need to change ownership, because "readable by everyone" already lets the
     container read them.
   - Check a file with `ls -l`: you want `-rw-r--r--` on `.zim` books and the files in File Browser.

### Step 2 — make the container serve it

- **Library books (the important one):** a Kiwix shelf reads its `.zim` files **when its container starts**, so a
  newly dropped book is not shown until that shelf restarts. The easy way: open the Manager's **Library** tab. It
  notices the new file; if **Restart a shelf by itself** is on it restarts that shelf for you, otherwise press
  **Restart now** on the shelf. The book appears within about a minute. (At the terminal, the same thing is
  `cd ~/docker/auxcomm && docker compose restart kiwix-shelf-reference`.) The book's title on the shelf comes from
  inside the `.zim` file, not its file name.
- **File Browser files:** nothing to restart — File Browser shows new files as soon as they're in
  `data/filebrowser/data/`. Refresh the page.
- **A whole new or updated program (Docker image):** load the image, then start its service. From a saved image file:
  ```
  cd ~/docker/auxcomm
  docker load -i "/media/you/DRIVE/some-program.tar"
  docker compose up -d <service-name>
  ```
  Adding a brand-new program by hand is an advanced step and is usually done through the **Recovery Kit** rebuild,
  which keeps every program's image for exactly this; see [Recovery Kit](#recovery-kit).

### Check it worked

- Library: open the shelf from the shelter home page (or `resources/<shelf>/`) and look for the new title; the
  **Kiwix ZIMs installed** card on the Library tab also lists it.
- File Browser: open File Browser and find the files.
- A program: the Manager page loads and the service does its job; at the terminal,
  `cd ~/docker/auxcomm && docker compose ps` shows it **running**.

### If it doesn't show

- **A book doesn't appear:** it almost always means the shelf hasn't restarted yet — press **Restart now** on the
  Library tab, or restart the server. Check the file really ends in `.zim` and is in the right shelf folder.
- **"Permission denied" in a shelf's log:** the file isn't readable; run the `chmod` above.
- **The shelf won't start:** a damaged or half-copied `.zim` can stop it. Remove that file and restart the shelf;
  copy the book again (check the size matches the source).
- **No room:** free some space or use a bigger drive; never fill the drive past the message reserve.

---

## Home page

**Purpose:** the front door. Phones on the public Wi-Fi land here (through the welcome pop-up).

**How to open it:** type `http://simi-eoc-pi.local` into a browser on the station's network (or `http://` and
the station's number).

![Home page: the Current Event page](images/guide/home-page.png)

**One look everywhere:** every public page (the home page, Send a message, the agency sign-in, Shelter information and its pages) has the same menu on the left, the same header (the badge, "Communication Center" and the website title) and the same colours, whichever parts this station has. The menu shows only what is installed, in this order: Current event, Send a message now, Check the Post Office, Information resources, Weather, Communication plan, Served agency forms, Staff sign-in. A USB-stick-only kit (the Pi) shows just its message forms and Staff sign-in. On a phone the menu is behind the **☰** button.

**What the home page shows:**

| This station has | The home page |
|---|---|
| The Shelter Feed (news on) | The **Current Event** page: the Shelter Feed's posts, newest first (pinned first). Always, whatever forms are offered. |
| No Shelter Feed, or news switched off, public messages only | Opens **Send a message** straight away. |
| No Shelter Feed, or news switched off, served agency forms only | Opens the **served agency forms list** straight away. |
| No Shelter Feed, or news switched off, both | **Welcome to** the station's name (the website title), and "Choose what you need from the menu on the left" (on a phone: "Tap ☰ Menu at the top"). |

A full station can switch its news off on the System tab's **Features** card (**Shelter news on the website**). Then there is no Current event page or menu item, the welcome pop-up no longer offers news, and the home page follows the rows above. The posts are kept and come back when news is switched on again.

**Changing the words:** all from the Manager: posts on the Shelter Feed tab, the Communications Plan card, the other pages on the **Website pages** card (Shelter Feed tab), the website title on the General tab.

**Under the hood:** the forms program draws the website's pages in the station look (`winlink_forms/site_pages.py`, menu in `station_look.py`, look in `site/info/look/station.css`). It reads the page files in `data/grav/user/pages` (the folder keeps its old name). If the forms program is not answering, the web server shows a plain front page instead (`kit-front.html`). The old website program (Grav) and its editor at `/admin` were removed on 6 Nov 2026; `/admin` now leads to the staff sign-in.

## Information pages

**Purpose:** everything useful offline, in plain language: topics (Health, Government help, Practical skills, Manuals & repair, Reference, Learning, Books, music & games, Faith, Computers & tech), one search box across books, manuals, music and games, and quick buttons (Send a message, Map, Weather radio, Shelter news).

**How to use:**
1. Home page menu › **Information resources** (or type `http://simi-eoc-pi.local/info/`).
2. Tap a topic, or type in the search box.

![Information front page](images/guide/info-front.png)

A "basic" version for very old phones: `http://simi-eoc-pi.local/info/basic.html`.

| On this page | What it is | When to use it |
|---|---|---|
| **Send a message** (amber button) | The welfare message form ([Send a message](#send-a-message-public)). | To tell family you are safe. |
| **Map** | Street maps of anywhere, with no internet. | Finding a place, a road, a hospital. |
| **Weather radio** | The live NOAA broadcast ([Weather radio](#weather-radio)). | Forecasts and warnings. |
| **Shelter news** | The posts operators put on the Shelter Feed. | Meals, showers, buses, what is happening here. |
| **Search everything** | One box across every book, page, manual, song and game ([Search everything](#search-everything)). | When you know what you want. |
| The topics (Health & Medicine, Government, Practical Skills ...) | The library's shelves, each with its books and pages. | Browsing a subject. |

| Page | What it is |
|---|---|
| `/info/` | the front page above |
| `/info/map/` | street maps, anywhere (offline) |
| `/info/clock/` | world clock and day/night map, set from the kit's own clock |
| `/info/manuals/` | repair manuals and local manuals (from File Browser's Manuals sections) |
| `/info/noaa/` | NOAA weather radio, live |
| `/info/translate/` | the translator |

The world clock (`/info/clock/`) shows the time and the day/night map from the station's own clock:

![World clock](images/guide/info-clock.png)

The clock uses the time zone of the device showing it. Sunrise and sunset are for a large city in that zone (Los Angeles, Denver, Chicago, New York and others), so they can be a few minutes off where you are. In a zone it has no city for, it shows the time only.

**Under the hood:** plain pages served by nginx from `data/info` (repository copy `site/info`). Lists such as the manuals and music indexes are rebuilt every 10 minutes by the library helper. → [TECHNICAL.md#information-pages](TECHNICAL.md#information-pages)

## Search everything

**Purpose:** one search box on the Information page that looks through every book title, page, manual, song and game on the server as you type.

**How to use:** on the Information page, type two letters or more. Results appear as you type, grouped; tap one to open it.

![Search everything, typing "chess"](images/guide/info-search.png)

| On this page | What it is | When to use it |
|---|---|---|
| The search box | Results appear as you type (2 letters or more). The **×** clears it. | Any time you know a word in what you want. |
| Results by group (Pages, Books, Wikipedia, Manuals, Music, Games ...) | Each group lists what has your word **in its title**. Tap one to open it. | Pick the group that fits: a game, a manual, a Wikipedia article. |
| **Search inside the books on a shelf** | Searches the words *inside* the books of one shelf (slower, more thorough). | When the title search finds nothing, for example a symptom inside a medical book. |

**Under the hood:** the page reads the manuals and music lists (`/info/data/*.json`, rebuilt every 10 minutes by the library helper) and asks each shelf's `kiwix-serve` for title suggestions, a few at a time so it stays light on the server.

## Calculator and measuring

**Purpose:** a calculator, a unit converter, ways to measure with no tools, and what the units mean, all with no internet.

**How to open it:** Information › **Calculator & Measuring** (or `http://simi-eoc-pi.local/info/tools/`).

![Calculator & Measuring page](images/guide/info-tools.png)

| On this page | What it is | When to use it |
|---|---|---|
| **Calculator**: Simple / Scientific | A normal calculator; Scientific adds powers, roots, sine and so on. Type on a keyboard too: Enter for =, Escape to clear. % means "percent of": 200 × 15% = 30. | Everyday sums (Simple); radio and engineering sums (Scientific). |
| Statistics (under the calculator) | Average, middle value and spread of a list of numbers. | Counting supplies, head counts over a day. |
| **Convert units** | 14 kinds: length, weight, volume, cooking, temperature, speed, fuel economy, pressure, old trade units and more. | Recipes, fuel, medicine labels in other units. |
| Radio and electrical (in Convert units) | Frequency to wavelength and antenna lengths, dBm and watts, Ohm's law, battery run time, number bases. | Setting up an antenna or a battery. |
| **Measure without tools** | Your body as a ruler (thumb, hand, span, pace), things of known size (a dollar bill, printer paper, a card, coins), and methods such as a square corner (3-4-5) and a building's height from its shadow. | When there is no tape measure. |
| **Units explained** | What each unit means, in plain words. | When a label or a manual uses a unit you don't know. |

## Food and water storage calculator

**Purpose:** tells a household how much food and water to keep at home, for 3 days up to a year, with no internet. Good to show evacuees before they go home, and at preparedness talks.

**How to open it:** Information › **Food & water storage calculator** (or `http://simi-eoc-pi.local/info/food/`).

| On this page | What it is |
|---|---|
| **Who is in your household?** | Numbers by age group, babies, dogs and cats, and how long. Children count as part of an adult (1–3 half, 4–6 0.7, 7–10 0.9). Babies and pets count for water only; a baby shows a note about formula. The tick box doubles people's water for heat, pregnancy, nursing or sickness. |
| **What to store** | The list by food group (water, grains, protein, milk, oil, sugar, fruit and vegetables, vitamin C, basics). Type what you already have in **Have** to see what is still needed. **Print this list** prints it without the menu. |
| Calorie check | About 2,800 calories a day per adult portion, so the list is enough food energy. |
| **What the list does not cover** | Vitamins, special diets, pet food, cooking fuel and a can opener, and water past two weeks. |

**Under the hood:** one page with its own sums; nothing is sent to the server. The phone keeps what was typed (in the browser) for the next visit. The amounts are the basic one-year supply for one adult (grains 400 lb, beans 60 lb, dry milk 16 lb, oil 10 qt, sugar 60 lb, salt 8 lb), with fruit, vegetables, peanut butter, canned meat and vitamin C added because the basics alone run short of vitamins. Water is 1 gallon per person per day (Ready.gov / CDC). Sources are listed at the bottom of the page.

## Games

**Purpose:** games for people waiting at the shelter, all with no internet.

**How to open it:** Information › **Books, music & games** › **Games**.

![Games](images/guide/info-games.png)

| On this page | What it is | When to use it |
|---|---|---|
| Puzzles (38) | Sudoku, Mines, Bridges, Loopy and 34 more (Simon Tatham's collection); a new puzzle every time. | Quiet time, any age that reads. |
| Poker, Chess, Solitaire | Card games and chess against the computer (chess has five levels). | Adults and teens. |
| Falling Blocks, Hextris, 2048, Snake, Minesweeper | Quick arcade-style games. | Short waits. |
| A Dark Room | A story game that grows as you play. | Best on a tablet or laptop; for a long stay. |
| Four in a Row, Tic-tac-toe, Memory, Sudoku | Simple games against the computer. | Younger children. |
| **Who made these games** | The authors and licences. | |

**Under the hood:** plain pages in `site/info/games` (about 9 MB); the big ones (puzzles, A Dark Room, Hextris) were changed to work offline and on phones.

## Send a message (public)

**Purpose:** a person tells family outside the area they are safe. The form follows the official **RRI Welfare Radiogram** (Winlink's form), so operators send exactly what Winlink expects.

**How to use:**
1. Home page menu › **Send a message now**.
2. Who it's for: name, city and state (required), plus a phone, email or street address.
3. The message: 25 words or fewer.
4. Your full name (the signature).
5. **Send message.** The page gives a message number: keep it; operators can find the message by it.

![The public welfare message form](images/guide/send-form.png)

The message waits for an operator; there is no guarantee of delivery or of a reply. If a reply does come back, the sender can read it at the **Post Office** (**Check the Post Office** on the menu) by entering this message number and the name they signed with — see [Replies](#replies). (Not on a USB-stick-only kit or a boot stick: they have no Pat mailbox, so their messages stay one-way and the receipt says so.)

| On this page | What it means | What to put |
|---|---|---|
| **Their full name** \* | Who the message is for. | Their real name, as family know it. |
| Street address, City or town \*, State or province \*, ZIP | Where they live. City and state are needed; the rest helps delivery. | ZIP: leave blank if unsure. |
| Their phone number, Their email address | How a volunteer reaches them. **Give at least one** of street address, phone or email. | 10 digits for a phone. Leave blank rather than guess. |
| The message | What you want them to know: 25 words or fewer. | Short and clear: "Safe at Rancho Simi shelter. Phone dead. Will call." |
| Note for delivery (optional) | A short note from a list, for the volunteer who delivers it. | Only if one fits; leave it blank otherwise. |
| **Your full name** \* (the signature) | Who it is from. | Your name as they know it. |
| **Send message** | Hands the message to the station's operators. | When you have checked it. |

If the page says **Not open yet**, the station has not set its location yet; ask at the radio desk.

**What operators control** (Manager → [Public Messages](#public-messages)): single messages or batches (for NTS), the precedence (TEST W, W, P, EMERGENCY ...), or Off.

**Under the hood:** the forms program (`forms` container, Flask), routes `/forms/send`. Messages are saved as records in `data/forms/submissions`, and never leave the server except through an operator. → [TECHNICAL.md#forms-program](TECHNICAL.md#forms-program)

## Library

**Purpose:** books to read offline: Wikipedia, medical references, practical skills, government guides, Stack Overflow, videos and more. They are stored as ZIM files on 10 "shelves".

**How to use:** from Information, pick a topic; inside a book, use its search. A Home button on every book page goes back.

**What admins control:** Manager → **Offline Resources**: add books, **Check for updates** (safe on metered internet: it only fetches a small list; downloading needs unmetered internet), and make a book from a website or YouTube channel.

**Under the hood:** ten `kiwix-serve` containers (one per shelf, for example `data/kiwix/medical`, served at `/resources/medical/`). The library helper keeps the lists and restarts a shelf when a book finishes downloading. → [TECHNICAL.md#library-kiwix](TECHNICAL.md#library-kiwix)

## Weather radio

**Purpose:** live National Weather Service broadcasts for everyone on the network.

**How to use:** Information › **Weather radio** (or `http://simi-eoc-pi.local/info/noaa/`) › **Listen**.

![NOAA weather radio page](images/guide/info-noaa.png)

An operator turns it on and chooses the source (Manager → Offline Resources → NOAA Weather Radio):
- a radio dongle on the server: no internet needed (the default; use this in the field);
- an internet stream. When it is set to the internet, a yellow line at the top of the card says so: it stops if the internet goes down.

**Under the hood:** the `noaa` container (rtl_fm for the dongle, or a stream), one copy shared by every listener. → [TECHNICAL.md#weather-radio](TECHNICAL.md#weather-radio)

## Translator

**Purpose:** type something to translate between English and 9 languages, or let someone speak (speech to text) and see it in English.

**How to use:**
1. Information › **Translate** (or `http://simi-eoc-pi.local/info/translate/`).
2. Choose the two languages, type, and press **Translate**. It runs on the station with no internet.

![Translator page](images/guide/info-translate.png)

| On this page | What it means | When to use it |
|---|---|---|
| **Type to translate** | Type in one language, read it in another (English and 9 languages). | Talking with someone across a table. |
| **Say it out loud** | Reads the translation aloud; if the text or languages changed, it translates first (one tap). English uses the server's own voices (**Female** or **Male**). Every other language uses the phone's own voice, picking a female or male one where the phone has both, and the page says which voice it used. (Since 5 Nov 2026 the server keeps only voices that are free for any use; the others were set aside.) | When the other person can't read, or can't read small print. |
| **Listen and translate to English** | Hold the phone near the person speaking or the radio's speaker; every few seconds the server writes what it heard, in English. It understands about 99 languages, including Tagalog and Armenian. Nothing is recorded or kept. | A spoken conversation, or a foreign-language radio station. |
| Also show it in (their own language) | Shows the words in the speaker's own language too. | So the speaker can check they were understood. |

**Limits:** it uses a lot of processor power. Fine for a few people at once; see [How many people](#how-many-people-it-can-serve).

**Use a phone or a separate computer, not the radio computer (recommended).** Listening and "Say it out loud" use the device's microphone and speaker. On the computer that runs Winlink Express, VARA or other radio programs, the radio's sound card may be the default microphone or speaker: the page could then transmit the spoken translation over the air, or change sound settings the radio programs depend on, and a session in progress could fail. Keep the radio computer for radio only, and open the Translate page on a phone, tablet or another computer. To hear a radio station in another language, hold that phone near the radio's speaker.

**Under the hood:** `translate` (the page's service) and `libretranslate` (the language models), plus whisper for speech. → [TECHNICAL.md#translator](TECHNICAL.md#translator)

## The welcome pop-up (Wi-Fi)

**Purpose:** when a phone joins the public information Wi-Fi, it opens the welcome page by itself, like a hotel Wi-Fi. One button continues to the home page.

**What it shows** (the same page on every station; from 2026.11.22.4):
- At the top, the project's name, the same on every station. (The line above it, "Log in to ...", is drawn by the phone from the Wi-Fi's name; no page can change it.) On a Calls + Info Wi-Fi it adds "Calls + Info Wi-Fi".
- The big heading: **this station's name**, the website title from setup or the Manager's **General** tab (with no name set: "Shelter Information").
- Under it, **the Wi-Fi the phone joined**: the Pi's own Wi-Fi name from setup, or the matching name on the [Wi-Fi signs](#wi-fi-signs-qr-codes) list (the public information or the Calls + Info Wi-Fi; the operators' Wi-Fi is never shown). With no Wi-Fi name known, "Shelter Information".
- The "No internet is expected" note, and a list of what works **at this station only**: the family message line only where the public message form is offered, news only on a full kit, and the library only once at least one book is installed (a USB-stick kit has neither). At most three lines: the home page's menu has the rest.
- **On the Calls + Info Wi-Fi only** (26 Nov 2026): where to turn on Wi-Fi Calling (iPhone: Settings › Phone › Wi-Fi Calling; Android: Settings › Connections or Network › Wi-Fi Calling), and a **911 note**: tell the dispatcher where you are, because over Wi-Fi the phone may send the home address saved with the carrier, not the shelter. The "you are connected" page repeats the 911 note.
- One button, **Go to the shelter page**: it tells the phone the Wi-Fi is fine and opens the station's home page, whose menu offers everything else. Under it: "Later, open your browser and type kj6ttn.com" (on an iPhone the pop-up window closes with **Done**).

**Choose the name with care:** anyone near the Wi-Fi sees it, even without joining. For a shelter whose location is kept quiet, use a plain name (or none).

**How it works:**
- The information Wi-Fi's name service answers every name with the server's address.
- The phone's "is there internet?" check therefore lands on the server, which shows the welcome page.
- After the button, the phone is left alone for 12 hours.
- The operators' network never sees it. The **Calls + Info** Wi-Fi (192.168.216.0/22, the same numbers on the QTH and the kits) shows it too, from 26 Nov 2026; there a tap lasts 72 hours. That network lets Wi-Fi calling out, so the phone's own internet check can pass. Newer phones (iOS 14 and later, Android 11 and later) ask the station instead, and the station tells them to show the page. **Tested:** iPhone on the go box. **Not tested yet:** Android on the Calls + Info Wi-Fi. The pop-up only chooses which page the phone sees; it never blocks calls.

**What admins control:** the station's name (Manager **General** tab, website title) and what the station offers (Features card). The other words and how long a phone is left alone (12 hours) are set on the server by the project team.

**Under the hood:** `captive` (the page), plus the every-name service: `shelter-dns` on the QTH, `kit-dns` on the kit. → [TECHNICAL.md#welcome-pop-up](TECHNICAL.md#welcome-pop-up)

## Served agency forms

**Purpose:** served agencies fill in ICS and other Winlink forms (ICS-213, ICS-309, damage assessment ...) and send them through the station.

**How to use:**
1. Home page → **Served agency forms**.
2. A short sign-in: name, agency, ID number. It lasts 12 hours, so a shift signs in once.

    ![Agency sign-in](images/guide/agency-signin.png)
3. Pick a form, fill it in, **Submit**.

The station's operators send it.

**Mail for your agency** (research and development): if the station has turned it on, a **Mail** button at the top
of the forms list shows the messages the radio operators received for your agency, with a count of new ones. Everyone
signed in for your agency sees the same list. A message for you by name is marked **You**. If there is no Mail
button, ask a radio operator for any messages.

**Example setup: a served agency desk.** Agency laptops on a dumb switch sign in and fill out their own Winlink
forms (ICS-213 and others), while evacuees use the Wi-Fi; the radio operator collects every message from the server.

![Example setup: a Winlink operator on site, a served agency desk on a dumb switch, and Wi-Fi for evacuees](images/guide/setup-agency-desk.png)

**What admins control:** which forms are offered (Manager → [Served Agency Messages](#served-agency-messages)).

**Under the hood:** the Winlink standard forms library (`data/forms/Standard_Templates`), shown and filled by the forms program. The form's own HTML is used, so it goes out exactly as Winlink Express would send it. → [TECHNICAL.md#forms-program](TECHNICAL.md#forms-program)

---

## The Manager

The Manager is the operators' and admins' page. Open `https://simi-eoc-pi.local/forms/login` (your station's name, or its number) and sign in; the steps and a picture are in [Get a new station ready](#get-a-new-station-ready). Two roles:
- **operator:** the day-to-day work (messages, the feed);
- **admin:** also settings, backups, users and sharing.

Accounts are on the **Users** tab.

**Example setup: no Winlink operator on site.** The Manager is a web page on the server, so message handlers
can work while evacuees are on the Wi-Fi. Open it on the server's own keyboard and monitor, or on a laptop on
the network (by cable or Wi-Fi). Only message handlers have the Manager password; the public can't see anyone
else's messages. The server copies the waiting messages to a **Message Transfer USB stick plugged into the
server** (a web browser can't write to a stick); when the Manager says **OK to pull**, a message handler carries
it to the designated off-site Winlink station, which sends them by UHF/VHF or HF radio, or by Telnet over Starlink.

![Example setup: no Winlink operator on site: the server, Wi-Fi for evacuees, a message handler's laptop on the Manager, and a USB stick carried to an off-site Winlink station](images/guide/setup-staff-and-public.png)

A Raspberry Pi can also be the Wi-Fi itself, with no access point, for a small shelter (being tested):
[The Pi's own Wi-Fi for phones](#usb-stick-only-kit-raspberry-pi).

The picture is simplified: a small server such as the OptiPlex Micro has one network port, which the Wi-Fi
access point uses, so the laptop's cable goes into a spare port on the access point or a small switch.

The tabs, in order: General, Public Messages, Served Agency Messages, Waiting to Send, Sent Messages, Shelter Feed, then System, Offline Resources, Users.

### General

Manager › **General** tab:

![Manager: General tab](images/guide/manager-general.png)

Cards that wait on something (USB sticks, event recorder, NOAA) **refresh by themselves**. They show a moving "working" line with the usual time, so nothing looks frozen, and pause while you type.

#### This site

![This site card](images/guide/card-this-site.png)

The top card says where this station is. Every outgoing message uses it. Each box is used to fill in the places listed.

| On this card | This field is used to fill in | What to put |
|---|---|---|
| **Location** (needed) | Every radiogram, as the **place of origin**; the ICS-309 **Task Name** (when there is no site name); the hand-off slip and the stick's README. Public messages can't be sent until it is set. | Like `SIMI VALLEY CA`, up to 25 letters and spaces. Commas and dots are taken out as you type. |
| Site name (optional) | Radiograms: the **Op Note** field, "FROM RANCHO SIMI PARK SHELTER", added after any other op notes; the ICS-309 **Task Name**; the hand-off slip. | Up to 30 letters, numbers and spaces, like `RANCHO SIMI PARK SHELTER`. |
| The badge (top right) | Green "Open: SIMI VALLEY CA" when set; **red** with no location. With no location, Waiting to Send warns and the public form says "Not open yet". | Set the location first thing at a new site. |
| The grey line at the bottom | What messages filed right now will carry. | Check it after saving. |

Messages already filed keep the location they were filed under. The call sign is on the Winlink (Pat) card, below.

#### Send messages by

The second card on General, in big letters: **Messages leave by: Pat (radio)** or **Messages leave by: USB stick**. It covers public and served-agency messages alike, never both ways.

| On this card | What it means | When to use it |
|---|---|---|
| **Pat (radio)** | A radio operator collects the messages from Pat and sends them by Winlink. **It needs a call sign:** without one it can't be saved, and a red note says so. Type it on the Winlink (Pat) card, just below. | When a radio operator is here. |
| **USB stick** | Messages are written to an approved stick for someone to carry to a radio operator (see USB sticks, below). The line turns red if a message is not on any stick. | When there is no radio operator on site. |
| The yellow box before switching | How many messages are waiting, and how many are already in Pat's outbox (those would go both ways unless deleted in Pat first). Tick the box and press **Save** again. | Only when switching to USB stick. |

Only an admin can change it.

#### Winlink (Pat) card

Pat holds outgoing messages until a radio operator collects them over a Winlink peer-to-peer (P2P) connection.

The badge at the top right says how Pat is doing, in one glance:
- green **Pat running · pickups logged**: all good; each pickup shows in Sent Messages with the collecting operator's call sign;
- amber **Pat running · pickups not logged**: messages still go, but Sent Messages won't show who collected them;
- red **Pat not running**: nothing can be placed in the Winlink outbox until Pat is back;
- grey **Pat not used (sending by USB stick)**: messages leave by stick, so Pat is not needed now.

**Open Pat's mailbox** opens Pat's own page.

| On this card | This field is used to fill in | What to put |
|---|---|---|
| **Call sign** | Every radiogram, as the **station of origin**; the whole-event ICS-309's **From**, **Operator Name** and **Station ID**; the stick's README. A gray call sign in the box is the one given at setup, and is used as it is. With none there either, radiograms say **NOCALL** (the default until the NTS says otherwise) and the radio operator who sends them puts in their own. Under it: the call sign Pat itself sends as (set in Pat's own settings). | 3 to 8 letters and numbers, no spaces; add / and up to 4 more for portable (like `KJ6TTN/P`). 13 at most. |
| Tactical call (admin) | A functional Winlink address set up for this shelter (like `SHELTER1`), rather than an individual's account. Pat collects mail sent to it, so a radio operator can connect under that name. Saving it restarts Pat (about 15 seconds). Under it: where public messages and batch files are addressed (FORMSERVER). | 3 to 12 letters and numbers, no spaces; a hyphen is allowed in the middle (like `SIMI-SHELTER`). Optional. |

Each card saves only its own boxes: saving This site never changes the call sign, and saving this card never changes the location.

#### Call sign

Shown instead of the Winlink (Pat) card on a USB-stick-only kit (no Pat there). It keeps the one box messages still need.

| On this card | This field is used to fill in | What to put |
|---|---|---|
| **Call sign** | Every radiogram, as the **station of origin**; the whole-event ICS-309's **From**, **Operator Name** and **Station ID**; the stick's README. A gray call sign in the box is the one given at setup, and is used as it is. With none there either, radiograms say **NOCALL** and the radio operator who sends them puts in their own. | 3 to 8 letters and numbers, no spaces; add / and up to 4 more for portable (like `KJ6TTN/P`). 13 at most. |
| **Save** | Saves the call sign. Messages already filed keep the call sign they were filed under. | After typing it. |

There is no tactical call and no Pat badge on this kit: messages leave by USB stick.

#### USB sticks and message copies

![USB sticks card](images/guide/card-usb-sticks.png)

One card for every copy of the messages (since 30 Oct 2026; the copy of every message used to be its own card):
- at the top, the **full copy on this server** (see [The copy of every message](#the-copy-of-every-message) below);
- a **Message Transfer USB** carries messages to a radio operator (for a site with no radio operator here);
- a **Server Message Backup USB** stays in this server and keeps a copy of every message, in case the server fails.

Both kinds of stick can be in at the same time. A stick for something else (storing files, backing up the server) can be left alone.

**Which sticks the server opens:** sticks formatted **exFAT** (best) or **FAT32**, the way Windows and Macs format them. A stick in the Linux **ext4** format, or any other format, is **not opened**: the card shows a yellow line, "A stick plugged in … was not opened: it uses the Linux ext4 format", and the fix is to format it as exFAT on a laptop. (Opening a stick makes the server read a layout someone else built, and ext4's is the most complicated, so a doctored one is the riskiest. Since 2026.11.24.) Backup drives already used in ext4 keep working: `setup.sh host` lists them (only ones carrying the backup set's tag) the first time it runs after this update. A drive set up in `/etc/fstab`, such as a kit's data drive, is not affected.

| On this card | What it means | When to use it |
|---|---|---|
| One line per Message Transfer USB | Its name, which port, and its state: **OK to pull**, **writing: don't pull**, or **being named: don't pull**, with **Safely remove**. Under it: space left. | Before you pull a stick out. |
| The small picture | Only while a stick is in: lights the port each stick is in (transfer sticks yellow, the backup green). | To find the right stick. |
| **Server Message Backup USB** (right of the picture) | Its name, port, "stays in", how many messages are on it (like 198 of 198) and when it was last checked (**Check now**). With none in: "None in: messages are kept on this server only", shown in amber here and in System problems. | Leave it in for the whole event; Safely remove only at the end. |
| **A new stick: what is it for?** | **Message Transfer USB: goes to the radio operator**, **Server Message Backup USB: stays in this server**, or **Leave it alone** (not for messages). A transfer or backup stick gets its name, which also shows on other computers. A stick left alone is never written to; it shows as one grey line with **Use it** (to choose after all) and **Safely remove**. A stick is only used when its tag carries this station's own id, so a hand-made or copied tag is never trusted; a very old stick set up before stick roles (October 2026) asks again, and keeps its number. | The first time a stick is plugged in. |
| **A stick from another server** | "belongs to another server" with that server's name and place: it is not written to. It also says how many message files it holds that no server has taken yet, and their numbers (it only looks; taking them onto this server comes in a later update). An admin can **Take it over for this server**; anyone can **Leave it alone**. | A stick brought from another station, or a kiosk laptop's stick. |
| **Stick settings** (folded) | A safety copy on a Message Transfer USB (admin; that copy leaves the site), the short name for stick names, Flip the picture, Forget which port is which, and which USB stick to buy. | Once, at a new station. |
| **Safely remove** | Closes a stick so it can be pulled out without losing anything. | Every time, before pulling a stick. |

**Stick names** start with the last part of the server's name: the QTH (kj6ttn-auxcomm) gives **AUXCOM**, the gobox (kj6ttn-gobox) **GOBOX**. Transfer sticks are GOBOX-1, GOBOX-2; the backup is **GOBOX-BAK**. A name holds 11 characters at most. An admin can change the short name (1 to 6) in Stick settings; sticks with an older name get the new one the next time they are plugged in.

After a server failure, the backup's files open in Winlink Express on any computer, just like a transfer stick's. The backup holds every name and number: wipe it when the event is closed out.

The card starts folded when messages leave by Pat and no stick is in. It updates itself: every 10 seconds while no stick is in (a stick plugged in shows within about 20 seconds), every 30 seconds while sticks are in.

##### The copy of every message

Every message, public and served-agency, is kept on this server, one file per message, ready to Load in Winlink Express. It is the top part of the card; the card's header also shows **On this server:** and the count.

| On the card | What it means | When to use it |
|---|---|---|
| **Full copy on this server** | How many messages are kept. **Download the full copy (zip)**: every message by place and day, the whole event's ICS-309 and a times list. | At the end of an event, or for the after-action report. |
| **Whole event ICS-309** | One page picker, then **View**, **Download** (for Winlink Express) or **Print**. | The event's message log. |

The copy is always on; there is no switch. A **Server Message Backup USB** keeps it off the server too. Old copies are cleared by **Clear out old records** (System), with everything else, once their messages have left the server.

#### New after an update

After the server is updated, a card that is new or has changed shows a blue **New** pill in its title and a line saying what's new, and its tab shows **New** too (**New 2** for two cards). Click anywhere in the card and the pill and line go away, for you only: everyone sees them once, on whichever computer they use. A tab's pill goes when every new card on it has been looked at. They stop showing by themselves 45 days after the update. A brand-new server shows nothing as new. For the full list of changes, see **What's new and fixed** on the Updates card.

#### Website title

Admins only. The big heading on the home page and the browser tab: your station's or shelter's name (40 characters fit on a phone). Type it and press **Save**; setup asks for it too. Not shown on a USB-stick-only kit.

#### Website logo and group name

Admins only. Your group's logo and name at the top left of every public page, in place of the badge and "Communication Center" (for example the St. George logo with **St. George Emergency Communications**), with the website title on the right. The logo also shows above the station's name on the Wi-Fi welcome pop-up.

**Group name beside the logo:** type it (up to 60 characters) and press **Save**; leave it empty for "Communication Center".

**The logo**, two ways:
- **Use one of the project's icons** (a radio tower, a shelter with a heart, a message on the air): one press.
- **Upload your group's logo** (ACS, ARES, CERT, a club or an agency). Drag the file onto the box (or click it to choose the file) and press **Upload**. Nothing changes on the website yet: the card shows it beside your title, as on a computer and as on a phone, with any notes. If it looks right, press **Use this logo**; if not, **Don't use it**.

What the server does to an upload, so it looks right:
- Turns a phone photo the right way up, and cuts off empty or plain borders (a logo with lots of padding would otherwise come out tiny).
- Shrinks a big file to a sensible size; never enlarges a small one. A file under about 112 pixels tall (once its border is cut) is taken, but the card says it will look soft and asks for one at least 224 pixels tall.
- Notes very wide or tall logos (they show small; a square or stacked version reads better).
- In dark mode puts the logo on a small white plate, so a logo drawn for a white page still shows; a mostly white logo always gets a dark plate.
- **Takes almost any picture and turns it into a PNG:** PNG (best, with a see-through background), JPEG, iPhone photos (HEIC), GIF, WebP, AVIF, BMP, TIFF, ICO, Photoshop (PSD) and JPEG 2000; and a **Word, PowerPoint, Excel or OpenDocument** file with the logo in it (the biggest picture inside is used).
- **Not accepted: SVG, PDF, Illustrator (.ai) and EPS.** They are drawing files that can contain hidden code, so for the safety of the people using the website they aren't taken. The card says so as soon as one is chosen or dropped, before anything is sent. Open the logo and save or export it as PNG.

**Group logos aren't included with the project.** ARES and the ARRL diamond belong to the ARRL, CERT to FEMA, and the Red Cross emblem is protected by law; most only let their own members or programs use them. Upload the logo your group already uses, with its permission. **No logo** takes it off (the file is kept).

#### Winlink standard forms

The Winlink forms library on this server: its version and the versions kept so you can go back. The server checks once a day when it has internet; an admin can press **Check now**. When a newer set is found, an admin presses **Install** (the button names the new version). Afterwards, try the new and changed forms, then press **I have tested these forms**. To go back, press **Use this version** on an older one. If the check found problems with a new set it is not installed; **Install anyway** is there for an admin who has checked it.

**No forms yet** (a new Raspberry Pi kit, for example): the card says **Installed version: none yet**. Give the server internet, press **Check now**, then **Install** with the version it names. Served-agency forms, single welfare messages and the safety copy of each message need the forms; batch files do not. Until then the server says so once in its log instead of failing on every message.

After an update it lists the forms added, changed or removed, and warns in red when:
- the RRI region table changed;
- a field this server fills got shorter than what the server may put in it (radiogram place of origin, Op Note, station of origin; ICS-309 Task Name, Operator Name, Station ID, From). If you see this, tell the project team: our boxes must be made shorter to match.

#### Replies

Marked **Research and development**: new, and still being tried out. A person who sent a message can come back to the **Post Office** (**Check the Post Office** on the public menu) and read a reply, like a mailbox on the shelter Wi-Fi. They enter the message number from their receipt (zeros in front don't matter) and their **first and last name, the way they signed it**. The receipt shows both, on one line: "To check for a reply: message number 42, name John Smith". Both are needed, because message numbers run in order and the name keeps one person from reading another's reply on a shared screen. Capitals, accents, middle names and the order don't matter; a single name works only if the message was signed with one. When nothing is found, the page always gives the same answer, so it never says which numbers exist. It tells them to check the receipt, or to ask a radio operator or shelter staff if it is lost. To help someone, look the message up on the Manager; there is no public list of names, on purpose. There is no password; mail still travels in the clear over the radio. The Post Office appears only on stations that run Pat; a USB-stick-only kit and a boot stick have no Pat mailbox, so it is hidden there.

A reply is matched to the message it answers by its message number (the welfare radiogram carries the number on its first line, so a reply that quotes it is found) or by the same subject. The Post Office only reads Pat's inbox; it never changes it.

**How a reply reaches the shelter.** A radio operator collects the replies addressed to the station (its call, or a tactical call for the site) and carries them in on an approved hand-off stick, in a folder named `KJ6TTN-incoming`; they are added to Pat the next time the stick is plugged in (it only adds replies, and never changes or removes anything already in Pat). The stick is the way replies are meant to come in. Pat's P2P port is reachable only from a kit's Ops and devices networks (and on the main station only from the server itself unless `PAT_P2P_BIND` is set; see *Sending through Pat*), so the public Wi-Fi and the internet side carry no mail into the server.

### Public Messages

Manager › **Public Messages** tab:

![Manager: Public Messages tab](images/guide/manager-public.png)

Two cards: how public messages are filed, and where RRI forwards them.

#### Public Health and Welfare Forms

How every public welfare message is filed. **Admins only** can change it: an operator sees the settings greyed out and "Only an admin can change these settings." Choose, then press **Save**.

| On this card | What it means | When to pick it |
|---|---|---|
| **Precedence** | How urgent every public message is marked. The public never chooses it. Only the choices the installed RRI Welfare Radiogram offers are listed. It goes on every message filed from now on; messages already filed keep theirs. The card says who last set it, and when. | **TEST W** for drills and all testing. **W** (welfare) in a real event: the normal choice. **P** only when the served agency or net asks (deadlines, news of a death or serious injury). **EMERGENCY** almost never for public messages. **R** is everyday traffic, handled last in a disaster. **C** is not for public messages. |
| **Single message** | Each message goes to Pat's outbox on its own, addressed to FORMSERVER, and leaves at the next Winlink connection. A green line says **Pat is answering**; a red one says single messages would fail right now. | A small shelter, or when messages should go out one by one. |
| **Batch** | Messages are packed into batch files, one precedence per file, for the radio operator to collect. A full file is built at once; a part-filled one when you press Build. **Batch size** 5 to 100 (10 is usual). **For testing only. Not an approved method:** locked and greyed out on every station unless it was unlocked for testing. An approved tester gets an **unlock code made for their station** (it works on that station only, once, within 7 days; the station must be joined to the hub, and needs internet once to check it). An admin presses **I have an unlock code**, types it, **Unlock**; the card then says "Unlocked for testing on this station." **Lock again** greys it out again (not while Batch is in use); the project team can also lock it from the hub, which takes effect at the next check-in. A server with `BATCHING_TEST=yes` in its `.env` (the home station and the go box) is unlocked by that setting. A red line means the batch folder is missing, or that built batch files are not yet in the Winlink outbox (they are retried every minute). | Testing only, by approved testers. |
| **Off** | The public form says it is closed and asks people to speak to an operator. | When the station is not taking public messages. |
| **In use** | The green (or grey, for Off) badge marks the choice in use now. | Look only. |

**What do these mean?** explains the precedences. **Open the public form** shows the form as the public sees it. If Batch is already in use when testing ends, it stays available.

On a USB-stick-only kit, nothing goes to Pat: Single puts each message on the next stick as its own file, Batch puts each batch file on the stick. If the station takes served agency messages only, a blue box says the public form is not offered; an admin changes that under **Messages this station takes** on the System tab's **Features** card.

#### RRI regions and liaison addresses

Radio Relay International (RRI) utilizes tactical addresses mapped to geographical regions. Each public message is forwarded to the liaison address for the addressee's state. Look only.

- The table starts folded: **Show the 14 regions** opens it (region, liaison address, states and areas).
- It is read from the installed RRI Welfare Radiogram form, so it changes when a forms update changes it.
- A yellow line appears only if that form could not be read and the built-in table is shown.
- Quebec is written PQ in the forms. A state not listed has no liaison station: forward it the way your traffic net directs.

### Served Agency Messages

Manager › **Served Agency Messages** tab:

![Manager: Served Agency Messages tab](images/guide/manager-agency.png)

#### Served agency forms card

Which Winlink forms served agency staff see on their forms list. **Admins only:** an operator sees "Only an admin can choose which forms are shown."

| On this card | What it means | When to use it |
|---|---|---|
| The tick boxes, by group | Ticked forms are shown to agencies. The box on a group's heading ticks or clears the whole group; the number shows how many forms it has. | When setting up for an agency. |
| **Filter forms** | Finds a form by name. | A long list. |
| **Select all** / **Clear all** | Tick or untick every form. | Starting over. |
| **Preview Form** | Opens the form to look at. It cannot be filled in or sent from there. | Before ticking one. |
| The printer button | Prints a blank copy of the form. | Paper backup. |
| **Save** | Saves the ticks. | After any change. |

If the station doesn't take served agency messages, the card says so (you, signed in, can still fill a form). To offer them, an admin chooses **Served agency only** or **Both** under **Messages this station takes** on the System tab's **Features** card. To update the Winlink forms library itself, use the **Winlink standard forms** card on the General tab.

#### Agency mail card

Marked **Research and development**: new, and still being tried out. Mail the station received through Winlink,
and which served agency each message is for. Mail for the public is not handled here: an evacuee may have moved on.

**How mail gets here.** The radio operator uses whatever Winlink addresses suit the event (the station call, one
tactical, or several) and passes the station's mail to it over Winlink, the same way forms are collected. Anything
that reaches the station's Pat inbox shows on this card. The card only reads Pat's inbox; it never changes it.

**How it decides who a message is for.** It tries these in order and stops at the first that gives exactly one answer:
1. **A reply to a form sent from here:** the subject, without "RE:" or "FW:", is the subject of a served-agency form
   this station sent. It goes to the person who filed that form.
2. **A message number** of such a form, written in the subject or text ("MSG 123", "message #123").
3. **The name of someone who signed in** here and filed or opened forms ("JANE DOE" or "DOE, JANE").
4. **An agency's name** from the agency list ("Red Cross" finds American Red Cross; "EOC" finds a name ending in "(EOC)").

If two answers fit, it doesn't guess. Those messages show as **Not matched** (yellow) for you to sort.

| On this card | What it means | When to use it |
|---|---|---|
| The list | Every message in Pat's inbox: when it came, from whom, its subject, and who it is for (and how that was decided). | Checking incoming traffic. |
| **Open** | Reads the message and its attachments. At the bottom, **Give to** chooses an agency (and a person, if you like), **Not agency mail** hides it from agencies, and **Automatic** goes back to the card's own choice. Your choice always wins and goes in the message log. | A message that is not matched, or matched wrong. |
| **Let agency staff read their mail** | **Admins only.** Adds a **Mail** button to the forms list for signed-in agency staff. Each agency sees only its own mail. Everyone signed in for an agency sees all of that agency's mail, so the next shift sees it too. | When agency staff should read their own mail instead of you passing it on. |
| **Turn off agency reading** | Takes the Mail button away again. Nothing is deleted. | At the end of an event, or if the wrong people could choose an agency. |

The agency sign-in has no password, so anyone who chooses an agency when they sign in can read that agency's mail.
Until agency reading is on, you pass messages on yourself.


### Waiting to Send

Manager › **Waiting to Send** tab:

![Manager: Waiting to Send tab](images/guide/manager-waiting.png)

Messages from the public and agencies, waiting for an operator. Yellow after 15 minutes, red after 30. The tab refreshes itself every minute and waits while you are typing.

| On this tab | What it means | When to use it |
|---|---|---|
| The **Precedence** column | Each message's own precedence, from when it was filed. Tests show in an amber pill. The list is in sending order: EMERGENCY, P, W, R, then tests last; the longest wait first within each. | Send from the top down. |
| **The columns** | No. · Precedence · Form · Last name · Agency · ID # · For · Saved · Waiting · Winlink outbox · Actions. (The Held list has its own: No. · Prec. · From → For · Waiting · Action.) Public messages show Agency "Public"; an agency form shows its own urgency if it has one, otherwise "—". Click a heading to sort. | Any time. |
| **Message numbers** and **Where is every number?** | The station's message numbers so far: how many have gone out and how many wait. The button shows each number's whereabouts. | When checking nothing is missing. |
| **Messages from Served Agency link** | Agency forms; each is also in the Winlink outbox (on a USB-stick kit, each goes on the next stick). Downloading one by hand moves it to Sent Messages. A yellow box lists anything in the Winlink outbox that matches no waiting form: it will still go, but there is nothing here to View, Edit or Delete, so check Pat's outbox. | When Winlink can't get through and a form must go another way. |
| **Messages from Public Health and Welfare Link** | Public messages waiting, single or in batches (see below). | While messages are coming in. |
| **Pat not running** (red, in a card's header) | Pat is not answering, so the Winlink outbox can't be listed or added to right now. See the Winlink (Pat) card on General. | Start Pat, or send another way. |
| A red ⚠ | Something needs a fix; the line says what. | Read it and fix it first. |
| **Advanced: Batch console** | The batch files themselves. | For an experienced operator. |
| **View**, **Edit**, the trash can | Open a message, change it, or delete it. Deleting asks why; it is logged. | To check or correct one message. |
| **Drop**, **Download all**, **Choose several** (agency forms) | Take a form off the list, or download forms by hand. | When forms must go another way. |
| **I have dealt with these** (problems box) | Clears the problem list once you have fixed them. | After fixing each one. |

When messages have been changed, an **Edits** card is shown at the bottom of this tab too (see [Edits](#edits)).

#### Messages from Public Health and Welfare Link

Every public message that has not left the server. The title counts the messages, plus any batch files. "No public messages waiting." when there are none.

| On this card | What it means | When to use it |
|---|---|---|
| **New messages are filed as …** (top right) | The precedence new public messages get: amber for a test (TEST W, TEST P), red for real traffic (W, P …). An indicator only: it is set on Public Messages. Beside it, "N need a fix" in red. | Before anyone files a message, and before any test. |
| **Held: the address needs checking** (red) | The server could not tell where to send these. Type the state and ZIP and press **Route**. | Whenever it appears. |
| **Queued for batch: W** (and so on) | Messages waiting to fill a batch file of that precedence: how many of the batch size, and their RRI regions. **Build now** builds the file at once. | When messages have waited too long. |
| **Waiting for a USB stick** | USB hand-off is on: these go to the stick, not to Pat. | Next stick. |
| **In the Winlink outbox, one at a time** | Single messages, handed over at the next pickup by the station answering as FORMSERVER. | Nothing to press. |
| **Batch file in the Winlink outbox** / **in the batch folder** | A built batch file and its messages. **Batch console** downloads one from the folder. | For the radio operator. |
| **Winlink file** | The message as a file to **LOAD** in Winlink Express: open **Standard Forms › Radiogram & RRI Forms › RRI Welfare Radiogram**, press **LOAD**, pick the file. Named `00024 - RRI Welfare Radiogram v. 2.7 - <date time> - <signature>.txt`. A copy: the message stays here, and the copy is logged with your login. | When an operator sends one message by hand. For a message queued for a batch, it is a record copy: the batch sends it, so don't send the copy too. |
| **Drop** (Held list) | Shown instead of the trash can when there is no saved form. The message will not be sent. | A message that can't be routed. |
| A yellow line at the bottom | Older messages in Pat's mailbox under a call sign Pat no longer uses: they will not be handed over. | Deal with them in Pat. |

**How to send:**
- **Single messages:** each shows where it will be forwarded (RRI region). Send it through Pat. Pat addresses it to FORMSERVER; the operator forwards it from Winlink Express.
- **Served agency forms:** Pat addresses them to FORMSERVER too, so the operator can collect them. The address the person typed stays in the form's own To box: forward the form there.
- **Batch:** a batch file is built when one precedence reaches the batch size (5 to 100, set on Public Messages). Press **Build now** to send a part-filled batch at once, for example when messages have waited too long.
- **Switching from Batch back to Single** only changes messages filed from then on. Messages already queued for a batch stay there, and saving says how many: send them with **Build now** (then the RRI Batch Loader in Winlink Express).
- **Every single radiogram matches Winlink's own RRI Welfare Radiogram form exactly**, as if an operator had typed the same answers into it: the form's own clean-up of each box, its length limits, and the text set out five groups to a line. A test runs the real form next to the server on every release.
- **No Winlink here?** Send by USB stick: messages go to an approved stick for another operator (General › Send messages by). Before switching to sticks, the Manager says how many are waiting and how many are already in Pat's outbox (those would go both ways unless deleted in Pat first).

**Where the batch files are kept** (not shown on the screen): `~/docker/auxcomm/data/forms/submissions/rri/outbox` on the server (on the QTH, `/home/kj6ttn/docker/auxcomm/data/forms/submissions/rri/outbox`). Each one also goes into Pat's outbox as an attachment, addressed to FORMSERVER.

### Sent Messages

Manager › **Sent Messages** tab:

![Manager: Sent Messages tab](images/guide/manager-sent.png)

What was sent, when and by whom (the message log, ICS-309 style), and who collected messages by USB.

#### Trips by USB stick

Shown when messages have gone out on a stick. One line per trip: the stick, how many messages (their numbers), when, and **Sent by KJ6TTN** (the radio operator's call) once marked.

| On each line | What it does | When to use it |
|---|---|---|
| **Hand-off slip** | The slip that goes with the stick, for the radio operator to sign. | When the stick leaves. |
| **ICS-309** (and the download arrow) | The trip's message log, as the Winlink form or a file for Winlink Express. | For the records. |
| **Mark sent** | Opens boxes for the radio operator's call sign, name and time. | When the stick or its signed slip comes back. |
| *Radio operator's ICS-309* | Shown under the trip when the stick came back with the operator's own log on it: how many of the trip's messages it shows as sent by radio, by whom, and **details** (each message: when, by whom, to whom; or "not in the operator's log"). Those times go into Sent Messages and our ICS-309 by themselves. | Nothing to press. Use Mark sent only for what it didn't show. |
| **Mark confirmed** | Opens boxes for which numbers were delivered (blank = all), when, and a note. | When delivery is reported. |

**The radio operator's own ICS-309** (31 Oct 2026). The stick's README and slip ask the operator, after sending, to make Winlink Express's own log, with no typing: **Message › Generate Form 309 Communications Log**, tick the mailbox they sent from (Sent, or their own folder for the event), tick **Limit start/end date** around the trip so their other mail stays off the stick, fill in Operator name and Station ID, press **Generate CSV File** (or Generate 309 PDF) and save it into the stick's KJ6TTN-handoff folder, any name. When the stick comes back the server finds that file by what is inside it and:

- keeps it exactly as it was, with its fingerprint, as evidence (it goes into backups with the rest);
- reads its dates in any format Winlink Express offers (mm/dd/yy, dd/mm/yy, yyyy-mm-dd, local time or UTC). If a date could be read two ways, the reading inside the trip's dates wins; if that still doesn't decide, it says so and uses none of them;
- marks a message **sent by radio** when a line sent to anyone other than this server has the message's own subject (with or without "FW:"). Batch files match by their unique name. Two messages with the same subject are matched in time order and marked **probably**;
- shows only the lines for this trip's messages; the rest of the operator's mailbox is never shown;
- changes nothing when there is no such file (Mark sent works as before).

PDF and CSV give the same result (checked 31 Oct on a real 60-line log); CSV is preferred.

#### Message history

Every message, newest activity first, and where it is now. "Nothing has been logged yet." until the first one.

| On this card | What it means | When to use it |
|---|---|---|
| **All**, **Sent**, **Waiting**, **Deleted**, **Problems** | Show only those, with how many of each. Sent: collected over Winlink, downloaded by hand, or copied to a USB stick. Waiting: not sent yet. Deleted: deleted or dropped by an operator. Problems: the last thing that happened went wrong (red). | Finding one kind. |
| **Find by number, name, call sign** | Searches every step of every message. | Finding one message. |
| The arrow on a row | Opens every step, with the time and who did it. A step that went wrong is red. | Tracing a message. |
| **N copies** (badge) | That message was downloaded again; open the row to see who. | Look only. |
| **View** | Opens the message in its form. | Checking one. |
| **For Winlink Express** | The file to **LOAD** in the same Winlink form (public radiograms: **RRI Welfare Radiogram**; agency forms: their own form). Logged with your login. | Resending one by hand. |
| **Text** (public radiograms) | The radiogram as plain text, named `00024 - Radiogram text - read or paste - not for LOAD.txt`: to read on a voice or CW net, paste, or keep on paper, never for LOAD. Logged with your login. | A voice or CW net. |
| A red line at the top | Pat's record of Winlink sessions is not connected, so pickups over Winlink are not being logged. | Ask whoever set up the server. |

**ICS-309** (top right): choose the period, incident name and radio operator, then **Show**. It opens Winlink's own **ICS 309** form from the station's forms library, filled in: time, from, to and subject for each line, 30 lines a page ("page 1 of 2"). The page links move between pages; **Print this page** prints one page. **Spreadsheet** downloads the same log as a file, as before. If the station has no Winlink forms library, or no ICS 309 form in it, the page says so in one line and shows the server's own copy of the log instead.

#### Edits

**Edits (N)**: who changed which message and what, before it left, newest first. The original is kept. Shown only when there are edits, on both Waiting to Send and Sent Messages.

- Each line: when, who, the message, and each box changed (old → new).
- A red line, **Not made:** the change could not be made; the line says why.
- **View** opens the message as it is now.

### Shelter Feed

Manager › **Shelter Feed** tab:

![Manager: Shelter Feed tab](images/guide/manager-feed.png)

Post news and notices for the public (text, photos, PDFs, short videos). They appear on the home page's Current Events and on Information → Shelter news.

The cards, in order: Shelter Feed, Website pages (admins), Communications plan, Video and live.

#### Shelter Feed card

The main card on the tab, titled **Shelter Feed**. **Open Current Events** (top right) shows the public page.

| On this card | What it means | When to use it |
|---|---|---|
| **Current event** (top) | The heading at the top of Current Events, like "Current Event - 6.7 Northridge Earthquake". **Save** puts it up; **Clear** takes it off. With no event set, the website's front page says "Welcome to" and the station's name, with any posts below. The line under the box shows what the website reads now. | At the start of an event. |
| **End this event…** | One press takes the event name, every post and the Shelter info box off the website (asks first). A copy of each post is kept on the server. Messages people sent are not touched. | At the end of an event, and before a station goes home or to another site. |
| **Update** and **Post** | The post box. Posted at once, newest first, with the date and time; readers see how old it is ("posted 2 hours ago"). | For news and notices. |
| **Photos or PDFs** | Up to 4 per post, 15 MB each. Photos are made smaller and their location data removed. A Word file: save it as a PDF first. | When a picture or a flyer helps. |
| **Show until** | The post comes down by itself at that time (a copy is kept). Empty keeps it up. | For things that stop being true ("Lunch until 1:30"). |
| **Pin to the top of Current Events** | Keeps the post above the others. | For the most important notice. |
| **Posted (N)** | The latest post on one line with **Pin** / **Unpin**, **Edit** and **Remove**; **Show all posted (N)** opens the rest (pinned first, then newest). **Edit** changes the text, Show until, or replaces the photos/PDFs. | To fix or take down a post. |
| **Remove all** | Takes every post off Current Events at once (asks first; a copy of each is kept). | At the end of an event. |
| **Shelter info** (folded, at the bottom) | The standing box at the top of Current Events: meal times, showers, quiet hours, one item per line. Folded, it shows its first line. **Save** puts it up; **Remove box** takes it off. | Things that stay true for a while. |
| Red **Can't post right now** (header) | The website isn't connected to the Manager, so nothing can be posted, changed or taken down. **Post** is greyed out. | Tell the project team. |

#### Website pages

Admins only. The words on the website's other pages: Send a Message Now, Information Resources, Weather and Served Agency ICS Message. Each page shows a green **On the website** or grey **Hidden** badge, and **Open the page** shows it as the public does.

Open a page, change its **Title** or **Text** (a blank line starts a new paragraph; `**bold**`; `[link text](/address)`; `* ` starts a list line), tick or untick **Show on the website**, then **Save**. A page needs a title. Every save keeps the page as it was beside it. Others can read the pages here but not change them.

#### Communications plan

A new station starts with a plan that is not filled in. A plan never travels to another station with its settings: it holds the station's call sign, position and channels.

The website's **Communications Plan** page is the **ICS-205 form** (Incident Radio Communications Plan), filled in from this card; it prints on one landscape page. It is shown on the website from the start; an admin hides or shows it on the System tab's **Features** card (the plan itself is kept either way). The card is on the Shelter Feed tab; any operator or admin can use it.

| Part | What it does |
|---|---|
| **On the website / Hidden** | Whether the public can see the page. **Open the page** shows it as they do. |
| **Show on the website** | Untick and Save to hide the page (the plan is kept); tick to show it again. |
| **Page title** | The heading above the form. |
| **1-3** | Incident name, date/time prepared, operational period (dates and times, from and to). |
| **4. Basic radio channel use** | One row per channel: zone/group, channel #, function, channel name, assignment, RX and TX frequency and tone, mode (A analog, D digital, M mixed), remarks. **Add a row** adds one; **×** takes one out. Empty rows are left out. |
| **5. Special instructions** | Anything else: the station call sign, location, notes. |
| **6. Prepared by** | Name, position and date/time. |
| **Save** | Puts the form on the website. The plan and page as they were are kept first; who changed it is written down. |
| **Earlier versions** | The newest 10 kept plans. **Put back** restores one (the current one is kept too). The page from before the form is kept as well. Nothing is ever deleted. |

The first time, the card fills the rows from the old page's text (each line under its bold heading; frequencies and channel numbers picked out; call sign, location and notes into Special instructions). Check them, fill in what's missing, and Save.

#### Video and live

Short videos and live video for Current Events. Any operator or admin can use it.

| On this card | What it means | When to use it |
|---|---|---|
| **Add a video** and **Send** | Upload a video (or sound only) from a phone, tablet or computer on the Ops Wi-Fi. Any phone video works: the server makes a copy every phone can play. The card lists the file types and the largest size. If the Wi-Fi drops, press **Send** again and it carries on. Tick **Add captions** and **Pin to the top of Current Events** if wanted. | A briefing or a notice worth seeing. |
| **Go live** | Starts a live video on Current Events, from this device's camera (opens a camera page) or a USB camera plugged into the server. Every live is recorded: viewers see **LIVE** while it is on and **Recorded earlier** afterwards. On the shelter Wi-Fi it shows about 10 seconds behind. Only one live at a time. | A live briefing. |
| Red **LIVE now** (header) and the red box | A live is on. **Camera page** opens the page that sends the picture; **Stop** ends it. | To end a live. |
| **Captions** | Green "ready" when the captions model is on this server (no internet needed). If it is not here yet, videos still post and get captions once it is; **Download it now** fetches it (about 150 MB, needs internet once). | Once, at a new station. |
| **Recent videos** (folded) | Each video's state: ready, converting (with %), waiting, or "not converted" (red) with the reason. **Open** plays it. | To check a video went up. |
| Red **Video service not running** (header) | Videos wait until the video service is back; the card shows how to start it again. | Tell the project team if it stays. |

### System

Manager › **System** tab:

![Manager: System tab](images/guide/manager-system.png)

| On this tab | What it means | When to use it |
|---|---|---|
| **Problems list** (top of the tab) | Anything that needs you, with **Go there**. The **Software version** and **Station serial** lines are under it. | When you start: anything listed needs you. Read out the station serial (or press **Copy**) when the project team asks which station it is. |
| **System health and Wi-Fi** | Each service and page, checked every minute: OK, WARN or FAIL. A crash report explains the cause and the fix. | When something seems slow or broken; a red number on the tab means something to look at. |
| **Event recorder** | Counts devices, use and temperature during an event (no names). | **Start** at the start of an event, add notes, **Stop** at the end, then open or download the report. |
| **Kit clock** | Whether the server's clock is trustworthy. | When message times look wrong. |
| **Features** | Admins only. **Messages this station takes** (public messages only, served agency only, or both), whether the website shows **shelter news** (the Current Event page) and whether it shows the **communications plan**. Off means hidden from visitors, never deleted; signed-in operators can still fill any form, and message numbers carry on. The weather station and whether this computer makes the network are shown here but changed in setup. | When the station's job changes (for example a shelter that now only takes agency traffic). |
| **Updates** | Admins only. The version this server runs, and a newer one when the project hub has it: **What's new and fixed**, **Install now** (with **Restart when the update finishes** when Ubuntu is waiting for a restart), **Remind me tomorrow**. While it installs: a progress bar with the five steps. The **Update** button at the top right of every page opens it. | When the **Update** button shows. See [Keeping the station up to date](#keeping-the-station-up-to-date). |
| **Restart or shut down the server** | Admins only. Tick "No one is in the middle of a message or a backup", then **Restart** or **Shut down**. Greyed out while an update installs. | Shut down before unplugging; Restart when something is stuck. |
| **Boot sticks** | Admins only. Makes a boot stick (a USB stick that turns almost any laptop into a message kiosk) from this server's own version. It first says whether a newer release is waiting (update the server first, so the stick gets every fix). **Look for sticks**, then **Use this stick** on a spare stick (16 GB or larger, **everything on it is erased**); message sticks, backup drives and small sticks are greyed out with the reason. A message stick says how many message files it holds and whose it is; to use it anyway (for example a boot stick that was a laptop's backup stick), an admin ticks the box naming the stick and its message count, then **Erase it and make a boot stick** (written down with who did it; backup drives never). Old results show with their time. Where batching is unlocked, choose **Locked** (the default) or **Unlocked** for your test group. The server checks the image's signature, writes the stick, reads it back, and adds the Winlink forms. See [Make a boot stick](#make-a-boot-stick). | When a shelter needs more laptops as kiosks. |
| **Station record** | Admins only. A one-page sheet for this station: name, serial, type, date set up and version filled in; lines for the passwords, the recovery code and the Wi-Fi details written **by hand** (the Manager never prints a password). **Blank sheet** for a station still to be set up. See [Station Record](#station-record). | When a station is set up, and whenever a password or the recovery code changes. |
| **Network admin pages** | This server's own list of network equipment (access point, switch, router) with links to their setup pages. | To set up or check the equipment. Admins change the list under "Change this server's list". |
| **Wi-Fi signs (QR codes)** | This station's Wi-Fi names, each with **Door sign** (one big sign) and **8 cards** (to cut out and hand out). Each sign's QR code joins the Wi-Fi; a second one opens the station's pages. Admins keep the list and print the operators' Wi-Fi (its password is typed each time, never saved). See [Wi-Fi signs (QR codes)](#wi-fi-signs-qr-codes). | When setting up a shelter, and after a Wi-Fi name changes. |
| **Website certificate** | Days left on the sign-in pages' certificate. | **Renew now** with internet when it runs low. |
| **Backups** | System backup (settings, a few hundred MB, holds passwords: keep it private) and Data backup (the library, to USB drives). | Before any big change. |
| **Hub: checking in with the project team** | Whether this station has joined the hub, which updates it takes (Stable, Field Test or R&D), and its last daily check-in. | Only if you want R&D updates, or want the project team to know the station by name. Stable and Field Test updates need no code. |
| **Get help** | Admins and operators. Say what is wrong, tick **Include the station's report**, press **Send to the project team**. It waits for the next check-in when there is no internet. Admins see every request and its state. | When something is broken and you want the project team to look. See [Get help](#get-help). |
| **Share with a new server** | A code that lets a new server copy this one. | Setting up a new kit. |
| **Clear out old records** | An optional purge of records older than a set time, approved by an admin, including the server's old message copies (copies on a Server Message Backup USB stay on the stick). Also **Clear Waiting to Send**: deletes everything still waiting, after a drill. | Purge: only when your records policy says so. Clear Waiting to Send: after a drill or test. |

Each card is described below, in the order it appears on the tab. A boot-stick laptop shows only some of them.

#### System health and Wi-Fi

**What it shows:** each service and page, checked every minute. A crash report explains the cause and the fix. It also shows the temperature chart, **Recent incidents** and **Daily reports**.

| On this card | What it means | When to use it |
|---|---|---|
| Badge: **All well**, **N problems**, **Monitor not reporting**, **Not reporting yet** | The state now. "Not reporting" means the monitor itself may be stopped. | Look at it first when something seems wrong. |
| **Problems now** (red box) | Each open problem, with the time it started. | Fix these first; **Recent incidents** gives the likely cause and the fix. |
| **What's working** | One line per thing people use: green tick, red cross, or grey (still starting). The heading counts the programs running and the pages answering. | Hover over a line for details. |
| **Hottest part over time** | The warmest temperature sensor, one point a minute. **2 hours** or **24 hours**. The dashed red line is where a problem is raised (about 85 °C, 185 °F). | When the server runs hot (sun, closed box). |
| **Part / Now / Highest today / Its limit** (under the graph) | The processor and each drive, with what the part itself says is too hot. A drive past its own warning is listed as a problem. The highest starts again at midnight UTC. | To see which part is hot, for example during a long copy. Not every computer reports its drives. |
| **°C / °F** and **UTC / Local** | How temperatures and times are shown on the whole Manager, for everyone. | Once, to suit your team. |
| **Make a Report** | Admins only. Collects logs and checks into one file, then a **Download** button for it. | When the project team asks for it, or with a help request. |

- For the first 10 minutes after the station starts (or takes an update), programs still starting are not counted as problems.
- **Disk nearly full** means less free space than the larger of 5% of the disk or 50 GB, but never more than a tenth of the disk (a 64 GB card keeps about 6 GB). Messages are always allowed to use it.
- **The shelter name service** is checked only on a station that runs one (the station is the network); a station plugged into a router doesn't.
- The Wi-Fi monitor appears only once an access point controller (UniFi) is set up for it.
- Internet **down** is shown in yellow: the shelter still works without it.
- Phones are counted only by make; no names, addresses or web pages are kept.

#### Kit clock

**What it shows:** the server is the kit's trusted clock. It warns if the time is uncertain. The badge says **On time**, **On GPS time**, **Check** (yellow), **Needs attention** (red) or **Not reporting yet**. **World clock** opens a clock page.

It also compares the server with the phone or laptop you are using: if they differ by more than a minute (a Raspberry Pi kit after a power cut, with no clock battery and no internet), an admin ticks "I checked this device's time" and presses **Set the server clock to this device's time** (use the admin's own phone, with cell signal and automatic time on). With no phone signal, open **Set the time by hand**: type a time a little ahead (UTC if it comes from WWV), and press **Set** exactly as that second arrives. The change is listed under Recent clock events.

- **Check now** (admins and operators): checks the clock against its time sources again.
- **GPS:** with a GPS receiver the card says **On GPS time**. **Stop using GPS** / **Use GPS again** switch it (admins). If the clock jumped, tick "I checked…" and press **Accept the new time** (admins). The clock refuses any correction bigger than 5 seconds by itself, so a faked time source can't move it; that is why a big change needs an admin.
- **If the clock banner turns red:** the card says what to do; usually set the time from your phone as above.
- **Time sources** and **Recent clock events** fold open for the details.

#### Features

Admins only. What this station offers visitors. Turning something off hides it from visitors; messages, forms and pages are kept, and come back when you turn it on again.

- **Messages this station takes:** **Public messages only**, **Served agency only** or **Both**. This changes the website's front page and the forms visitors can open. Signed-in operators can still fill any form, messages already waiting stay in Waiting to Send, and message numbers carry on.
- **Shelter news on the website:** on or off (full stations; a USB-stick-only kit has no news). On, the home page is the Current Event page with the Shelter Feed's posts. Off, there is no news page: the home page goes straight to the send page (public messages only), the served agency forms list (served agency only), or a welcome with the menu (both). Posts are kept and come back when switched on.
- **Communications plan on the website:** on or off. The plan stays on the server when hidden; edit it on the Shelter Feed tab.
- **Weather station** and **This computer makes the network** are shown but not changed here: run setup again to change them (a wrong network change would cut you off from this page).
- Press **Save**. The card shows when the messages choice was last changed, and by whom.

#### Updates

Admins only. Not on a boot-stick laptop. The **Update** button at the top right of every page opens this card.

| On this card | What it means | When to use it |
|---|---|---|
| **Update ready** (yellow) / **Up to date** (green) / **Updating** | Whether a newer version is waiting, none is, or one is installing now. While an update waits, the yellow **Update ready** box comes first and the older green "Back up on ..." line steps aside. | Look when the **Update** button shows. |
| **What's new and fixed (N)** | The list of changes in the waiting version. | Before you install. |
| **Install now** | Downloads and installs it (about 5 to 15 minutes; the Manager and website are away for a few minutes). Messages, settings and accounts are kept. If anything goes wrong, the old version is put back by itself. | When no one is in the middle of a message. |
| **Restart when the update finishes** | Shown when Ubuntu's own updates are waiting for a restart: the server restarts by itself after the update. | Leave it ticked unless people are using the station. |
| **Remind me tomorrow** | Hides the **Update** button until tomorrow. | When now is a bad time. |
| **Which updates this station takes** | **Stable** (recommended), **Field Test** or **R&D** (may be broken: not for a real event). Press **Save**. | Joined stations only. |
| **Check now** | Asks the project hub now whether a newer version is out. | With internet, before making a boot stick. |
| **The server's helpers are bringing themselves up to date** (blue) | Since 2026.12.13.1: an update that changes one of the small helpers on Ubuntu itself (USB sticks, Restart and Shut down, the clock, Make a boot stick, upkeep, the station link) is finished by the station within a few minutes (since 2026.12.17; within about an hour before). It first checks every program file against the release signature, with the keys it already holds, and refuses anything that doesn't match. Nothing to type. | Nothing to do. |
| **The server's helpers need updating** (yellow) | The station can't bring them up to date itself: either it doesn't have the upkeep helper yet (a station on a version before 2026.12.13.1 types the line **once**, and never again), or its own try failed (the note says why). The card shows the one line to type at the server: `cd ~/docker/auxcomm && bash setup/setup.sh host` (answer Enter to its questions), with **Copy** and **How do I do this?** (see [Running the helpers update](#running-the-helpers-update-command-line)). It goes away once they match. | When it shows. |

| **The update can't write in N of the server's folders** (yellow) | Some of the server's own program folders belong to another account (usually root, left by an older install done with `sudo`), so the update stopped before changing anything. The note names the folders and the one line to type at the server: `cd ~/docker/auxcomm && bash setup/setup.sh owners`. It gives only the server's own program files back to the server's user (never data, settings or old backups) and asks for the server's password once. Then press **Install now** again. Typing it is the same as [Running the helpers update](#running-the-helpers-update-command-line), with `owners` in place of `host`. | When it shows. |

While it installs, a progress bar shows five steps: Checking, Downloading, Copying, Starting programs, Health check. Don't turn the server off; the page comes back by itself. A yellow note after an update means it did not finish and the old version was put back (nothing lost), or that the restart after it did not happen (restart from the card below). Updates are offered only to stations that have joined the hub. See [Keeping the station up to date](#keeping-the-station-up-to-date).

#### Running the helpers update (command line)

When the Updates card shows the yellow **The server's helpers need updating**, one line has to be typed at the server. It takes about a minute. Since 2026.12.13.1 this is needed only **once** per station: after that, the station's upkeep helper brings the helpers up to date by itself after each update, from a copy of the program it has checked against the release signature. The line is still the fallback if that ever fails (the card says why).

**1. Open a command line on the server.** Pick whichever is easiest:
- **At the server's own keyboard and screen (Ubuntu with a desktop):** press **Ctrl+Alt+T**, or open **Activities**, type `Terminal` and press Enter. A window with a blinking cursor opens.
- **At the server's own keyboard and screen (no desktop, just text):** sign in with the server's user name and password. You are at the command line already.
- **From a Windows laptop on the same network:** open **Windows Terminal** or **PowerShell** (Start menu, type `PowerShell`). Type `ssh`, a space, the name you sign in to the server with, `@`, and the server's address (the same numbers you type in the browser to open the Manager). For example:

      ssh n0call@192.168.1.50

  The first time, it asks **Are you sure you want to continue connecting (yes/no/[fingerprint])?** That is the laptop meeting this server for the first time: type `yes` and press Enter. Then type the server's password. **Nothing shows while you type the password** (no dots, no stars): that is normal. Press Enter.
- **On a Mac:** open **Terminal** (Cmd+Space, type `Terminal`) and use the same `ssh` line as Windows.
- **On a Raspberry Pi:** the same as a server: its own keyboard and screen, or `ssh` from a laptop.

**2. Paste this line and press Enter.** (On the Updates card, **Copy** puts it on the clipboard. In Windows Terminal or PowerShell, right-click pastes; in Ubuntu's Terminal, Ctrl+Shift+V.)

    cd ~/docker/auxcomm && bash setup/setup.sh host

**3. Answer its questions.** It lists what it will install and asks **Install the helpers now? [Y/n]**: press Enter. It then asks for the server's password once (again, nothing shows as you type).

**What a good finish looks like:** after about a minute it lists each helper with **OK** and ends without the word **NOT INSTALLED**. Reload the Manager: the yellow note on the Updates card is gone.

**If it says something else:**
- **No such file or directory:** the server's program folder is somewhere else. Type `ls ~/docker` to see the folder's name, and use that name in place of `auxcomm`.
- **Permission denied** or **Sorry, try again** after the password: the password was typed wrong. Run the line again.
- **ssh: connect to host … Connection timed out** (from a laptop): the laptop isn't on the server's network, or the address is wrong. Use the address from the browser's address bar when the Manager is open.
- Anything else: press **Get help** on the System tab and paste what it said, or take a photo of the screen.

#### Restart or shut down the server

Admins only. On a boot-stick laptop the same card is titled **Turn off this laptop** (see below).

Tick "No one is in the middle of a message or a backup", press **Restart** or **Shut down**, and confirm. Every program stops properly first. A restart takes 2 to 4 minutes; the page comes back by itself. After **Shut down**, wait until the server is off before unplugging it. On a Raspberry Pi the green light stops and the red light stays on: that is normal ("power, but off"); unplug and plug back in to start it again. A request is only acted on within 10 minutes, so a server never restarts by itself later (for example after a power cut). Each one is written down with who asked. If the card says the helper isn't installed, run `bash setup/setup.sh host` at the server.

- **A restart is needed** (yellow, with a **Restart needed** badge): Ubuntu, the system under the server, has installed its own updates (for example a new Linux kernel) and they finish only after a restart. **What was updated** lists them. Restart when no one is in the middle of a message. The note goes away by itself after the restart. The health check says the same.
- **An update is installing:** **Restart** and **Shut down** are greyed out until it finishes, so the server is not left half updated.
- **After you press it,** a full-screen notice covers the page so no one misses that the server is going away. It works with the server off and shows a timer ("1:12 so far"). It says what is happening: **Waiting for the server to start it** (a few seconds), then **Shutting down** or **Restarting** once the server stops answering, as it should. On a **Restart** the notice stays up and the page **comes back by itself** when the server is back (usually 2 to 4 minutes): on a **shared computer** (one the public or a served agency also uses) you are signed out and land on the sign-in page; on a **station computer** you return to the same place, still signed in. After 4 minutes it says the server may be back already, with a **Try now** button that loads the page again; after 6 minutes, **Taking longer than usual**: look at the server's screen or lights. It also shows the station's **number** (its address): if the page doesn't come back, open the station by that. After **Shut down** it says **The server is off: you can unplug it now**. On a station that makes the network (the go box, a Pi kit), phones on its Wi-Fi drop off while it restarts and may need to rejoin.
- **Other open Manager pages** (a phone, a second laptop) show a yellow bar: **The server isn't answering right now (it may be restarting)**, with a timer, and reconnect by themselves when it is back. If the server hasn't started after 30 seconds, it says **Not started yet** in red: close the notice, press the button again, and if still nothing happens, use the server's own power button or type `sudo poweroff` at the server. If the server refused (for example, an update started), it says why.

**Turn off this laptop** (boot-stick laptop): the laptop forgets everything when it is off; messages are kept only on the sticks. The card says **Every message is on a stick**, or in red how many messages are only in the laptop's memory: plug in the Message Transfer USB or the backup stick and wait a few seconds first (or tick **Turn off anyway**, and those messages are lost). Press **Turn off**; when the screen goes dark, take out the sticks. There is no restart on a boot-stick laptop.

#### Wi-Fi for phones on or off

Admins only. Only on a station set up with **Wi-Fi for phones** (setup's network step, choice 1: the cable stays on a router and this computer's own Wi-Fi is the public's). The card says **On** or **Off**; **Turn off** (after a Please check box) stops the Wi-Fi and drops the phones on it, and it stays off after a restart until someone presses **Turn on**. It changes within about 30 seconds. The network cable, the router, the internet and the Manager by cable are never touched, so you can always turn it back on from a laptop on the router. Each change is written down with who did it. If the card says the helper isn't running, run `cd ~/docker/auxcomm && bash setup/setup.sh host` at the server once.

#### Boot sticks

Admins only. Not on a boot-stick laptop. Makes a boot stick (a USB stick that turns almost any laptop into a message kiosk, with nothing installed on the laptop) from this server's own version. Full steps: [Make a boot stick](#make-a-boot-stick).

- **Is this server up to date?** Yellow **A newer release is ready** means update the server first (**Update this server first** opens the Updates card), so the stick gets every fix. Green means the stick will carry every fix. Grey means the server hasn't checked yet.
- **The image:** the card says whether the signed boot stick image for this version is on the server. Without it, the station downloads it by itself while it has internet (about 1.6 GB to download, 2 GB once unpacked): **Get it now**, **Switch the download off** (for slow or paid-by-the-gigabyte internet) and **Switch the download back on**. While it waits for the image or downloads it, the card updates itself (every 20 seconds); when the image arrives it changes to **is on this server and signed** without a reload.
- **Look for sticks**, then **Use this stick** on a spare stick (16 GB or larger, **everything on it is erased**). Sticks that can't be used say **Can't use this one**; press it for the reason.
- **A message stick** (for example a boot stick that was a laptop's backup stick) says how many message files it holds and whose it is. Take them to a radio operator first, or tick the box that names the stick and its message count and press **Erase it and make a boot stick** (written down with who did it). Backup drives are never erased. The stick list says when it was made; press **Look for sticks** again after changing sticks. A list older than 30 minutes isn't offered: the card says when it last looked and asks you to look again (the sticks may have changed).
- Where batching is unlocked on this station, choose **Batching: Locked** (the default) or **Batching: Unlocked (test group only)**.
- While it works: a progress bar. Don't pull the stick. When it says it is finished (with the time) you can pull it out; no Safely remove needed. An older result shows as one plain line with its time. **Last try stopped** says what went wrong and what to do.
- **Logs collected from boot sticks** and **Boot sticks made here** fold open for the history.

#### Install sticks

Admins only. Makes a spare USB stick that turns another computer into a server like this one, with no internet: a **PC install stick** (Intel or AMD computer with Ubuntu Server) or a **Pi install stick** (Raspberry Pi 5 with Ubuntu Server on its card). Full steps: [Build a new server in the field (no internet)](#build-a-new-server-in-the-field-no-internet).

- **The install files.** Since 2026.12.13.1 every station makes them **by itself** while it has internet, after each update and whenever they are missing: the PC set of programs, the Raspberry Pi set, Docker and the helpers for each kind of computer, this station's site settings (no passwords), and the Ubuntu installer files. Nothing to type. Each kind shows its number of files, size, date and **fingerprint** (for a sealed kit's printed card).
- **While it works** the card shows the step (1 of 4), its name and its latest line, and a bar with how far it is, with **Stop** (what is made so far is kept; it starts again by itself later). After an update it starts as soon as the update and the Recovery Kit are done, usually within half an hour, and the **Updates** card says so. It updates itself every 20 seconds. The station keeps working meanwhile, at low priority.
- **How long:** from a few minutes, when little has changed, to about 3 hours on a PC (the Pi set is built by emulation). **On a Raspberry Pi it takes several hours**, mostly the PC set; the card says so before you press anything. **Get it now** starts at once.
- **Room it needs:** at least **40 GB free on the system drive** (the drive Ubuntu is on, not the library drive) while each set of programs is built; the card stops on step 1 and says so if there is less. On a Pi that means an SSD, not a small card. The finished files live in the Recovery Kit: about 5.5 GB for the PC install files and about 4.6 GB for the Pi ones (go box, 13 Dec 2026), plus the Pi set of programs.
- **Each run holds exactly this version:** files an earlier run left in the install folders (or on a reused stick) are taken off, and the run says how many.
- **Files made by hand, or for an older version,** are shown as such ("not for this station's version"), with **Get it now**; the card looks again about every minute, so a run that starts by itself shows without a reload.
- **If a try fails** the card gives the reason and the station tries again by itself within 6 hours while there is internet. **With no internet**, the files come with **Copy from another station** (Recovery Kit ticked) from a station that has them.
- **The stick:** a spare stick of **32 GB or more**, formatted **exFAT** (FAT32 can't hold the big files). It is named KJ6TTN; nothing else on it is changed. The station copies the files, reads every one back and shows the stick's fingerprint. Right after **Make the PC install stick** (or Pi), the card may keep showing the earlier state until the USB helper starts: reload the page (Shift+F5) to see the progress (2026.12.22-test; later versions refresh by themselves).

#### Station record card

Admins only. A one-page sheet for this station: its name, serial and type, with lines to write the passwords, the recovery code and the Wi-Fi details **by hand** (the Manager never fills in or prints a password). **Open the Station Record** opens the filled-in sheet; **Blank sheet** is for a station still to be set up. No printer? A phone photo of the page is readable, or save it as a PDF from the print box. Keep the sheet somewhere safe, away from the station. See [Station Record](#station-record).

#### Website certificate

Not on a boot-stick laptop or the USB-stick-only Pi kit.

**What it shows:** the days left on the website's security certificate (the padlock on the sign-in pages), and the date it is good until. The badge is green, yellow under 30 days, red under 10 days, or **Not checked yet**.

It renews by itself: each night at 03:00 the server asks for a new one once fewer than 30 days are left (needs internet). Phones and laptops only warn after it runs out.

- **Renew now** (admins): gets a new certificate now, so the full 90 days start today. Use it while there is internet, before an outage. It works once a day at most.
- Greyed out with a note: renewed recently, the certificate helper is not running, or there is no internet now.
- After a renew the card says whether it worked; **certbot output** folds open for the details.

#### Tamper check: program files

This card is not shown at present. The tamper check (which listed program files changed since the last approved check) was taken off the Manager on 29 Oct 2026. Its program is kept, so it can come back.

#### Hub: checking in with the project team

Added 5 Nov 2026; every install reports since 6 Nov. Not on a boot-stick laptop. A station that is not joined yet looks like this (the ID is made up):

![Hub card, not joined](images/guide/card-hub.png)

The hub is where the project team sees each station's version and health, so problems get fixed and updates reach you. **Every station reports by itself**, joined or not; see *Privacy: what your station sends us* below.

The badge says **Checking in**, **TEST station**, **Last check-in failed**, "reporting, not joined" or **Reporting off**.

- **Station serial:** the top line of the card (and of the System tab) shows the station's **serial**, its installation ID (in_ and 16 letters and numbers, made when it was installed), how it was installed, and the serial of the station it was made from. See [Station serial](#station-serial).
- **Not joined:** the card shows its last daily report. It sends only the basics and has **Turn reporting off** (and **Turn reporting back on**). **Joining is a choice:** Stable and Field Test updates need no code. **Ask for one on the project hub** opens the sign-up page for a join code.
- **Join (admins, needs internet once):** type the **Join code** (from the sign-up email: once, within 24 hours; or one the project team made for you: once, within 7 days), a **Name for this station** and whether it is a **Stable**, **Field Test** or **R&D** station, then press **Join**. Its **Kind** (home station, go box, Raspberry Pi kit or laptop) is worked out by the station itself and shown on the card; nobody has to pick it. The card then shows the station ID and the first check-in. A joined station sends the most detail, so the project team can help you; it cannot turn reporting off (leave the hub instead).
- **Every day by itself:** when the server has internet it reports once a day; with no internet it simply waits and tries again within the hour after the internet comes back. **Check in now** sends one at once (joined stations).
- **Contact for this station (joined stations, admins):** your name, email, call sign (needed for ACS, ARES, RACES, radio clubs and ham operators), affiliation, group or agency, state, and a tick for project news. Press **Save contact**. It is kept on the server and goes with the next check-in (**Check in now** sends it at once), so it works with no internet now. The project team uses it to reach you about security fixes. A station without one shows a yellow note asking once; **Not now** hides it, and the station keeps working either way.
- **Change contact email:** once a contact is saved, the line reads **Contact for this station: name (email)**, then **Saved. Goes to the project team with the next check-in** (not sent yet) or **Sent**. Press **Change contact email** on that line, type the new email (or change any other detail) and press **Save changes**. The new one goes with the next check-in, the same way as the first; the project team keeps the old one in their records.
- **Moved to a new owner:** if the project team moves this station to a new owner, the new owner's contact shows here after the next check-in, with a line saying so.
- **Notices from the project team:** news and security notices, newest first (security ones on top). See [Notices from the project team](#notices-from-the-project-team).
- **What is sent, and what never is** folds open with the full list.
- **Show what's sent:** opens exactly what the station sent last time, word for word.
- **Field Test stations** show a yellow **FIELD TEST VERSION** bar on every Manager page, and **R&D stations** a red **R&D VERSION** bar (never on the public pages). Change which updates the station takes with **Change** (or on the Updates card).
- **Leave the hub:** type LEAVE and press **Leave the hub**. The station stops checking in as a named station; its old key is kept on the server. Ask the project team to cancel the key on the hub (for a lost or stolen server they can do that without you).

#### Station serial

**Purpose:** one number that names this station for the project team, joined to the hub or not. It is the installation ID, made when the station was installed (for example `in_3f9a0c1b2d4e5f60`).

**Where:** System tab, under **Software version**: **Station serial** with a **Copy** button. The Hub card shows it too.

**How a station made from another is listed:** the installer writes down how the station was installed and, when it was made from another station, that station's serial:
- **downloaded from the project hub** (the join line);
- **copied from another station** (Share with a new server, `get-server.sh --from`);
- **from a USB install stick** or **from a Pi install stick** (the stick carries the serial of the station that made it);
- **a copied card or disk** (see below).

The Hub card says it in one line: "Installed 2026-11-08: from a Pi install stick, made from the station with serial in_...". It goes to the project team with the next check-in or report, even weeks later with no internet now. The project team sees each station under the one it was made from (serials and station names only, never places). A new station with no contact yet starts its contact (or its sign-up for a join code) with the affiliation and group of the station it was made from; change them if yours are different.

**A station that has not joined yet** is listed by its serial in the project team's daily summary (how it was installed, the station it was made from, when it was first and last seen), so they can tell which installs still need a join code.

**A copied card or disk:** a whole copy of a station's SD card or disk carries its serial too. The project hub notices the same serial on two machines (each station sends a scrambled fingerprint of its own board or computer, never its serial number). The machine the hub saw first keeps the serial; the other makes its own at its next check-in, lists the first as the one it was made from, and its Hub card says so in yellow.

**A copy signs up for its own join code** (admins): the Hub card, and a line at the top of the pages, say "This station is a copy of ... It needs its own sign-up so it can take updates and be reached on its own."
1. On the Hub card, fill in the short form: your name, email (the code is sent there), call sign, affiliation, group, state and the news tick. Affiliation and group start as those of the station it was copied from; its name and email are never filled in.
2. Press **Request a join code**. It waits for the project team's approval; then the code is emailed to you. With no internet now, it is saved and goes at the next check-in.
3. When the email comes, type the code under **I have my join code** (the letters show as you type), a name for this station, and press **Join**. The station joins as its own station with its own hub key; it keeps its serial and the record of the station it was copied from. The old shared key and the other station's contact are set aside on the server (kept, not deleted).

#### Notices from the project team

**Purpose:** the project team can reach every station from inside the Manager, so email is never the only way: a security fix to install, or project news.

**What you see:**
- **Admins:** one line at the top of every Manager page: red for a **Security notice**, blue for **News**, with **Read it** (opens the Hub card) and **Dismiss** (hides the line; the notice stays on the card).
- **Everyone signed in:** the **Notices from the project team** list on the Hub card (System tab), with each notice's title, date and text.

**Where they come from:** with each check-in or report (once a day when the station has internet; **Check in now** asks at once). A station that has not joined the hub gets them too.

**Safe by design:** a notice is shown only when its signature checks out. A security notice is signed by the project owner with the same key as the software releases; news is signed by the project hub with its own key, which the station keeps from the first time it hears it. Anything else is not shown; admins see how many failed the check under **Not shown (failed the check)** on the card.

#### Get help

**Purpose:** tell the project team something is wrong, from the station itself. They see which station it is, its version and its contact (from the Hub card), and reply by email.

**Sending needs an internet connection.** The card says **Online now** (green) or **No internet right now: it will wait** (yellow). With no internet the request is saved on the server and goes by itself the next time the server is online, files and all; or press **Download** and email the file.

**How to use (admins and operators):**
1. System tab, **Get help** card. Type what is wrong in the box: what you did, what you expected, what happened instead. A counter shows how much of the 5,000 characters is used. What you type is kept if the page reloads or a send is refused.
2. Optional: **What kind of problem?** (Something broke / How do I...? / Idea or request / Other) and **Is this stopping you right now?** (**Yes, urgent** puts "URGENT" at the start of the email to the project team).
3. Optional: **Reply to**: the email the project team should answer. It starts as the station's contact (Hub card); change it, or leave it empty.
4. Optional: **Pictures or logs**, up to **3 files, 1.5 MB each after the server shrinks them**: drag them onto the box, click the box to choose them, or press **Ctrl+V** to paste a screenshot ([how to take one](#taking-a-screenshot)).
   - **Taken:** screenshots and photos (PNG, JPG, WebP, GIF, iPhone HEIC) and text logs (.txt, .log, .csv). A photo of up to 15 MB is fine: the server shrinks it.
   - **Not taken:** SVG, PDF and other drawing files, Office files, zips, programs and scripts. The box says so as soon as you add one, and the server checks again by what the file really is, not just its name.
   - Each picture shows as a small picture with an **×** to remove it. **Check your pictures don't show people's names, messages or passwords.**
   - Before anything leaves, the server re-saves every picture from its pixels, which drops anything hidden in the file and the photo's location and camera details (a phone photo can carry the shelter's exact location). Text logs get the same blanking as the report.
5. Leave **Include the station's report** ticked (it helps a lot). The report is the same kind as **Make a Report**: the problems on the System tab, the system monitor's health report, the tamper check and the hub state. It has no passwords, and phone numbers and email addresses are blanked.
6. Press **Send to the project team**.
   - **Sent. The project team replies by email, usually within a few days:** it went at once (a joined station with internet).
   - **Saved: it goes at the next check-in:** no internet now, or this server has not joined the hub yet. It is kept on the server and sent by itself at the next check-in (within the hour once the internet is back). A server that has not joined sends it once it joins.
   - **Not sent: "name" isn't taken:** remove that file and press Send again (what you typed is still there).
7. **Download** beside a request gives it as a text file, or as a zip with its files, to email it to the project team or carry it on a USB stick to a computer with internet.

#### Taking a screenshot

A picture of what the screen shows often explains a problem faster than words. Then add it on the **Get help** card (drag it on, or paste it with **Ctrl+V**).

- **Windows:** press **Windows key + Shift + S**, drag over the part of the screen you want, then press **Ctrl+V** on the Get help card. (Or **Print Screen** for the whole screen.)
- **Mac:** **Cmd + Shift + 4** and drag; the picture lands on the desktop: drag it onto the box. (**Cmd + Shift + Ctrl + 4** puts it on the clipboard instead, to paste with **Cmd+V**.)
- **iPhone:** press the side button and volume up together. The picture is in Photos.
- **Android:** press power and volume down together. The picture is in the gallery.
- **Before you send it:** check it doesn't show people's names, messages or passwords. Crop it if it does.

**What you see afterwards:** admins see every request sent from this station; an operator sees the ones they sent. Each says **Sent** or **Waiting to send**, and, after the next check-in, **seen by the project team** or **done**.

Please don't type passwords or the names of people at the shelter in the box.

#### Event recorder

Admins and operators. For an event or drill: one line a minute of **counts only** (devices on each Wi-Fi, pop-ups, page visits, response times, data, temperature, internet, access point load). No names, addresses or form contents. Times are the server's clock.

- **Stop by itself at:** choose when it ends (up to 3 days; a time earlier than now means tomorrow), then press **Start recording**.
- While recording (red **Recording** badge): the last minute's figures, **Add note** (for example "generator on"), and **Stop and make the report**.
- **Reports:** when a recording stops, a report with charts appears here: **open** or **download** it. The newest reports are kept.
- **Working…** means the recorder is picking up your request (within a minute); the buttons come back by themselves. **Not reporting** means its timer may be stopped. **Not installed** means the recorder is not on this server.

#### Network admin pages

Not on a boot-stick laptop. This server's own list of network equipment (access point, switch, router), with a link to each one's setup page. Each opens in a new tab and asks for its own login. A page with a security warning uses its own certificate: choose Advanced, then Continue. After changing a device's settings, save them to the Backups card (**Network device settings**).

Each server keeps its own list (a Pi or a kit does not show the main station's devices). An admin opens **Change this server's list**, types each device's name, its address (what you type into a browser to set it up, e.g. https://192.168.223.2) and where it can be reached from, and presses **Save**. **Add a row** adds a device; the × takes one out. A note can be shown above the list. The list before each save is kept. Pat's own page is listed by itself when Pat sends this server's messages.

#### Wi-Fi signs (QR codes)

Not on a boot-stick laptop. Signs that get people onto the right Wi-Fi without typing: a phone's camera reads the QR code and joins. Made by the server itself, with no internet.

- **The list:** the Wi-Fi names this station has. A Pi using its own Wi-Fi shows the name from setup (marked **from setup**). Names set in an access point's own app aren't known to the server: an admin types them once under **Change the Wi-Fi list**, exactly as a phone shows them (capitals and spaces count), and picks the kind: **Public information Wi-Fi**, **Calls + Info Wi-Fi** or **Operators' Wi-Fi**. Up to 6.
- **This list only makes signs.** Saving a name, or typing the operators' password to print a sign, never renames or changes any Wi-Fi. A Wi-Fi's name and password are changed in the access point's own app (for example UniFi); then update this list to match and print again.
- **Door sign:** one page with the project's name, this station's name, a big QR code to join, the Wi-Fi name in large letters, "No internet here: that's expected", and a second QR code (and the address, kj6ttn.com) that opens the station's pages.
- **8 cards:** the same on eight small cards, to cut along the dashed lines and hand out at the door.
- The sign opens in a new tab: press **Print**. Scan one QR code with a phone before printing many.
- **Operators' Wi-Fi (admins only):** the server asks for the password each time and never saves it. The sign carries it in the QR code and in writing, so keep it at the operators' table, out of public view, and shred it after the event. Never post it where the public can photograph it.
- Any signed-in staff member can print the public and Calls + Info signs.

**Read the Wi-Fi names from UniFi (admins).** If the station's Wi-Fi comes from UniFi access points, the card can read the names from the UniFi controller instead of you typing them. Not shown on a Pi that makes its own Wi-Fi, a USB-stick-only kit or a boot-stick laptop.

- **This only reads the names.** Nothing here can rename or change anything in UniFi. To rename a Wi-Fi, change it in UniFi, then press **Look again**.
- **First, in UniFi, make a new local account with the View Only role, just for this.** Never use your own admin login. (UniFi: Settings › Admins & Users › add a local admin, role View Only, no remote access.)
- Open **Read the Wi-Fi names from UniFi** › **Set up the controller**. Type the controller's address on this network (for example `https://192.168.1.1`), the View Only user name and its password, and press **Save and look**. The password is kept on this server only (in a private file), never shown again, and used only to read the names.
- **Or an API key:** UniFi Settings › Integrations makes one. A key has the rights of the account that made it, so make it while signed in to UniFi as the View Only account. Choose **API key** and paste it.
- **Trust the controller once.** UniFi controllers use their own certificate, so the card shows its fingerprint (a long line of letters and numbers). Open the controller's address in a browser, look at its certificate (the padlock, then the certificate, SHA-256), and check that it matches; then press **Trust this controller**. From then on any other certificate is refused.
- **Found on UniFi and not in your list yet:** tick the ones you want, pick each one's kind (a Wi-Fi with a password is guessed as the operators' one), and press **Add to the list**. Hidden and turned-off Wi-Fi are listed but not offered.
- **Once a day** the server reads the names again. If UniFi's names no longer match your signs, a yellow line says so on this card and in System problems ("UniFi now calls it …; your signs say …"). Press **Use … in the list** (or fix the list), then reprint the signs.
- **"Certificate changed"** means the controller now shows a different certificate. If you replaced or reset the controller, check the new fingerprint and press **Trust** again; if not, someone may be pretending to be it: don't trust it, and ask for help.
- Only addresses on this station's own network are used (like 192.168.x.x, 10.x.x.x, or a name ending in .local). Wi-Fi passwords that UniFi sends are thrown away at once, never kept or shown.
- **Remove UniFi reading** forgets the controller and its password or key. The Wi-Fi list stays as it is.

#### Backups

Admins only (backups hold passwords). Not on a boot-stick laptop. The badge shows **Last:** and the date of the newest backup, **Making a backup**, or **No backup yet**.

- **System backup:** settings, messages, Pat, the website pages and the code, a few hundred MB. Download it and keep it private: it holds passwords. The last 5 are kept on the server, each with **Download**.
- **Data backup:** the library, File Browser's files and the Recovery Kit, to one or more USB drives. The card updates itself while a backup runs; **Stop the data backup** ends it.
- **Full backup (system + data):** both at once.
- **Backup drives:** each USB drive plugged in, with **Add to the backup as drive N**, **Safely remove**, **Take out**, **Print drive labels** and **Check again**. A "Not enough room" warning means the drives are too small for the data.
- **Network device settings:** **Add file** keeps each network box's saved settings with the backup. Choose what the box does (**Network switch or PoE switch**, **Wi-Fi access point or controller**, **Router or gateway**, AREDN node, phone, Winlink gateway PC, other), and put its make and place in the **Name** ("Trailer Linovision switch"). Files are kept as they are, never opened or run; programs and scripts are refused. A yellow "save again" badge means a box's saved settings are old.
- A red "The last try failed" box says why; a yellow note means the backup helper has not started or may be stopped.

How to make one and how to put a station back: [Backups, and putting a station back](#backups-and-putting-a-station-back).

#### Share with a new server

![Share with a new server](images/guide/share-card.png)

**Purpose:** lets another station on this network copy this station's library, File Browser files, Recovery Kit, programs (Docker images) and the translator's voices and listening models (what each code shares is chosen when it is made, below), instead of downloading them or bringing a USB drive. Voices set aside for their licence are never handed on. This card is the **giving** side; the station that receives uses its own **Copy from another station** card (Offline Resources), or setup's "content" step during an install.

**How to use:**
1. Admin: choose 1, 3 or 7 days and what it **Shares**, then press **Make a code**.
   - **Shelter-friendly only** (the usual choice, and the one already chosen): the library shelves Reference (Wikipedia), Learning, Books, Music & Games (Gutenberg), Health & Medicine and Government, plus the programs and translator voices. It can also build a new server over a cable (`get-server.sh --from`): that one folder of the Recovery Kit is handed out, nothing else in it. Nothing else is listed or handed out, even to someone who guesses a file's name.
   - **Everything (our own stations):** also the other shelves, File Browser and the whole Recovery Kit. Choose this to make a full copy of one of our own stations.
   The table of codes shows what each one shares. It is shown once: write it down, along with this station's **link address**, shown on this card ("Other stations reach this one at 169.254..."). See [Connecting two stations](#connecting-two-stations-no-internet-needed) for the cable.
2. On the other station: **Copy from another station** (Offline Resources tab) to choose what to copy, which suits a smaller drive. (Setup no longer copies over the network; do it on the Manager afterwards.) Starting from a bare Ubuntu: the `get-server.sh --from` line shown on the card.
3. Watch **Last used**. **Stop** ends a code at once; press it when the copy is done.

**Safe by design:**
- nothing on this station is changed;
- without a code nothing is handed out, and a phone on the shelter Wi-Fi can't use one;
- 10 wrong codes from one address are refused for 10 minutes;
- each program image is checked for private files before it is offered.

**How long** (measured 13-14 Dec 2026, gigabit): about 2½ hours per TB over a cable or plain switch (1.2 TB in 2 h 37 min). A USB SSD seed drive did 1.7 TB in 34 minutes.

All the ways, step by step: [Copying the library and files to another server](#copying-the-library-and-files-to-another-server).

**Under the hood:** `share_view.py`, `image_scan.py`, nginx `/share/`, `setup/pull-data.py`. → [TECHNICAL.md#share-with-a-new-server](TECHNICAL.md#share-with-a-new-server)

#### Clear out old records

Only an admin can change this card. Sent messages, sent batch files and log lines older than the time you set are deleted once a day. The badge says **On**, **Waiting for your OK** or **Off**. Save or print the ICS-309 for the period first if you need a record.

Turn on **Clear out automatically**, choose **Older than** (days or months) and press **Save**. Then press **Show what would be cleared**, read the list, and press **Yes, clear these now** (or **Approve** if nothing is old enough yet). Until you approve, the card says **Waiting for your OK** and nothing is cleared. Messages still waiting and Shelter Feed posts are never touched. The card shows when it last ran and what it cleared.

- **Clear Waiting to Send** (admin, under the purge): for test clutter after a drill. Type a reason (filled in as "Test messages cleared"), press **Clear Waiting to Send…**, read the list of every message that would go, then **Yes, delete these**. Only messages still waiting are deleted, public and served-agency; nothing already sent, collected or on a USB stick trip. Each one is taken back out of Pat or its batch and logged with your name and reason, on Sent Messages and as a DELETED line in the ICS-309. A message that arrives after the list was shown is kept. This cannot be undone.

### Offline Resources

Manager › **Offline Resources** tab:

![Manager: Offline Resources tab](images/guide/manager-resources.png)

The library behind Information Resources: books, updates, "make a book from a website or YouTube", documents, the translator's extra files, the weather radio and the Recovery Kit. Things to act on come first; the list of what is installed comes last. Tap a card's title to fold it away.

#### Downloads now

One line for every download on the server: **Library** (books), **ZIM copies** (websites and YouTube channels being copied) and **Operating systems** (the Recovery Kit). Each says what it is doing, for example "downloading ...", "3 waiting" or "nothing to download".

- **Pause all downloads** (admins and operators): pauses library books, ZIM copies and the Recovery Kit at once, for example before using a metered connection. The bar turns yellow and says **All downloads are paused**, since when and by whom. Nothing downloads until you resume.
- **Resume all downloads**: carries on with all of them.
- After a press the button says "Pausing…" or "Resuming…" and the tab redraws by itself. If it says **That did not go through yet**, press the button again; if it still does not change, the helper may be stopped.

#### Library overview

The card at the top of the library, with no title. It shows the **Hard Drive Size**, how much is **in Zim Files**, how much is **in File Browser**, and how much is **free on the disk**.

- **Check for updates** (admins only, needs internet): asks the Kiwix library for newer copies of the books on this server. It only fetches Kiwix's list of titles (a few megabytes), so it is safe on a metered connection. Downloading is not. The card says when it was last checked; **The last check did not work** gives the reason.
- **Add new titles** (admins only; works once a check has been done): books Kiwix publishes that you don't have. Each line says what the file is: **Complete** (the whole collection) or a **Section** (one part, such as Project Gutenberg's philosophy books or Wikipedia's medicine pages), its language, and with or without pictures. A collection that comes in sections shows as one line; press it to see them. Sections your complete copy already holds are marked **Already in your library** and can't be ticked, since they would only take the disk twice. If you have only a small copy of something, the complete one is offered as its bigger version, and the library list says one exists. A collection with many titles (such as DevDocs programming manuals) has **Tick all** and one shelf box for all of them. Each new title starts on the shelf that fits: the shelf already holding that collection, else the one for its kind (programming manuals on Computers & Tech, Gutenberg on Books, Music & Games); check it before downloading. **Every collection** filters by Kiwix's own categories.
- A red **The download helper is not running** above this card means nothing can be checked or downloaded until that program is started again on the server; what you see is as it was when it last reported.

#### Downloading

Shown only while library books are downloading, waiting, or paused (the title then reads **Download paused**). It shows the file coming in, how much has arrived, the speed and the time left ("checking the download" at the end), and the list of files still to come: shelf, size, and which old copy each **Replaces** ("new title" if none).

- **Pause** / **Resume** (admins and operators): pauses the library download and carries on later.
- **Cancel** (admins and operators): clears the download list. A file part-way through keeps what has arrived, so choosing it again carries on.
- Files come one at a time. The copy in service stays until its replacement has been checked.
- **Data limit for this run** shows when a limit was set before downloading; the download pauses when it has used that much and waits for **Resume**. A yellow note under the title says why it paused. A grey note means it is waiting (for example for the internet) and will keep trying on its own.

#### Restart needed

Shown only when shelves have new files that are not on show yet. A library shelf only reads its folder when it starts, so it must restart to show new books. Anyone reading that shelf loses it for a few seconds.

- Normally the helper restarts a shelf by itself; a shelf listed here is one it could not restart, and it will try again. A red line under it gives the reason.
- **Restart now** (admins only): restarts that shelf so it shows its new books.
- "No server is set up for this folder" means no shelf serves those files.
- If the card says the helper has not been given control of Docker, it cannot restart shelves itself: run the command shown on the server, in PuTTY. If automatic restart is switched off (under [How updates are handled](#how-updates-are-handled)), the shelves wait for **Restart now**.

#### Copy from another station

Admins only; not on a USB-stick-only kit or a boot stick. Copies library books, File Browser folders, the Recovery Kit, programs and translator voices from another station on this network, with a code from that station's **Share with a new server** card.

- **Look:** type the other station's **link address** (from its Share card) and its code. Nothing is copied yet. Typing this station's own address, or `192.168.208.83` on a kit station, is refused with the reason: that address is this station itself.
- **Can't reach it?** Both stations' LAN 1 (internet) ports must be on **one** network: a cable, a plain switch, or a home network that isn't split into separate networks; not Wi-Fi and not the kit network. Check with `ping` to the link address ([Connecting two stations](#connecting-two-stations-no-internet-needed)).
- **Choose:** a tick at the top of each section ticks all of it, or tick single books and folders. **Show** lists them *by section and type* or *largest first*. "already here" items can't be ticked.
- The **room line** holds the choice against the free space (keeping the space for messages); **Copy** stays off while it is too big.
- **Copy** shows the progress line; **Stop** keeps what arrived, and **Copy** carries on. New books are on show within a minute.
- **Everything not here yet** stays ticked if you press Look again, until you take it off.
- **A file that changed on the other station after Look** is copied as it is now; if it has grown past the room here, it is left out and listed.
- **Temperature:** the card shows the highest temperature this station's processor and drives reached during the copy, and the log keeps the start, highest and end.
- **Which card does what:** this card receives; **Share with a new server** (System tab) sends. Each has a link to the other.
- **Forget this station** drops the address, code and list; nothing copied is removed.
- **The card still shows the last result after Look** (an old "timed out" or the old time): reload the page (Shift+F5) after a few seconds (2026.12.22-test; later versions refresh by themselves).
- **A new station with no internet times out although `ping` works** (2026.12.23 and older; fixed in 2026.12.24): it has only its link address, and the copy couldn't use it. Update the station, or copy from the station's own command line instead: `python3 setup/pull-data.py --from <the other station's link address> --parts library,filebrowser,recovery-kit` in `~/docker/auxcomm` (it asks for the code; it carries on where it stopped).

Step by step, what starts ticked, and what the messages mean: [Copying the library and files to another server](#copying-the-library-and-files-to-another-server).

#### Make a ZIM from a website or YouTube channel

Copies a website, or a YouTube channel's videos, into a ZIM file so it can be read or watched offline in the library. The badge says **Ready**, **Not ready** (the copier program isn't here yet, or has no control of Docker) or **Copier not running**. Every full station gets the two copier programs (Zimit for websites, the YouTube copier) by itself: from the Recovery Kit's saved programs when there is no internet, otherwise from their makers (about 1 to 2 GB each). The card says which, or why it isn't here yet; there is nothing to type. It looks again every few hours. The **i** button opens the rules: internet is needed while it runs, only copy sites you may copy, keep it small, and what does not come across.

- **Start a copy** (admins only): choose **A website** or **A YouTube channel or playlist**, type the address, a **Title in the library** and the **Shelf**, then press **Start** (or **Add to the list** while another copy runs). One YouTube copy and one website copy run at a time, side by side; others wait their turn, and **YouTube copies start at most one a day** (see the warning below). Two YouTube copies never run together, because YouTube refuses a station that pulls too much. After 2 YouTube copies fail in a row, YouTube copies wait 6 hours, or **24 hours** when YouTube says "not a bot" (see the warning below); website copies carry on. **Retry** on one starts them again.
  - Website: **Stay within** (**This section only** is recommended), **How deep to follow links** (2 suits most sites) and **At most** so many pages. The copy stops at whichever comes first.
  - YouTube: **Which videos** (the last 2 years is recommended) and **Smaller video files**. It needs a YouTube key set once on the server; a yellow note says so if it is missing.
- **Pause**, **Resume** and **Cancel** (admins and operators): Pause is good for minutes up to about an hour. A copy cannot be resumed after the server or Docker restarts. Cancel throws away what was copied so far. The arrows move waiting copies up or down.
- **Having trouble**, **Not downloading** or **Stopped working** on a running copy means it is not really getting anywhere; the line says why.
- **Recent copies** (the last 5): done, failed (with **What Zimit said**) or cancelled. **Retry** (admins) starts a failed or cancelled copy again with the same settings. **Clear all** and the **x** only clear the list; the books stay. A finished book goes on its shelf, which restarts for a moment; open it once to check it.

> **⚠ YouTube says "not a bot" (common: read this before copying several channels)**
>
> YouTube watches for internet addresses that download a lot. After a few channels in a day or two it may refuse the station with **"Sign in to confirm you're not a bot"**. Every video then fails, the copy ends with **"Too much videos failed to download"**, and *every further try makes the block last longer*. A new downloader does not help: it is the station's internet address that is refused, not the program. (Found on the QTH, 28 Nov 2026, after five channels in two days.)
>
> **What the station does by itself (from 2026.11.28):**
> - **one YouTube channel or playlist starts a day.** Put as many on the list as you like: the station works through them 24 hours apart, and each waiting one shows when it will start. The YouTube part of the card says when the next can start. Website copies are not limited;
> - it fetches **one video at a time**, with a pause of 5–20 seconds between videos and at least 5 seconds between its questions to YouTube, so a video YouTube refuses isn't followed straight away by the next (from 2026.12);
> - it brings the copy's downloader (yt-dlp) up to date as each copy starts (the log says **DOWNLOADER UPDATED**);
> - when YouTube refuses 3 videos in a row, it **stops the copy at once**, marks it **"YouTube is refusing this server"**, and **rests all YouTube copies for 24 hours**. Waiting YouTube copies do not start during the rest; website copies carry on.
>
> **What you do:**
> 1. Put the smallest channels first, and prefer **the last 2 years** and **Smaller video files**.
> 2. After a refusal, **don't press Retry** until the 24 hours are up. Then Retry **one** channel. **Retry starts a YouTube copy straight away**: it ends the rest and skips the one-a-day wait. So only press it when you mean to try now.
> 3. **If it keeps happening**, there are two ways round it:
>    - **A different connection.** The block is on the internet address, so a station on Starlink or a phone hotspot is a fresh start. A kit plugged into the home network shares the home address.
>    - **A spare YouTube account's cookies.** This usually works at once. **Use a spare Google account made for this, never your own:** YouTube can suspend an account used for bulk downloads. In a browser signed in to that spare account, export the cookies for youtube.com as a **cookies.txt** file (a "Get cookies.txt" browser add-on does it). Copy the file to the server and run `sudo docker exec -i zim-maker python zim_maker.py set-youtube-cookies < cookies.txt`, then delete the file. Each YouTube copy then says **signed in with the saved YouTube cookies** in its log. To remove them: `sudo docker exec zim-maker python zim_maker.py set-youtube-cookies clear`. Cookies stop working after a while (weeks or months); export them again when "not a bot" comes back. **Not tested yet** on a station.
>
> Settings for the project team (docker-compose.yml, zim-maker): `ZIM_YT_SPACING_HOURS` (default 24; 0 turns the one-a-day limit off), `ZIM_YT_CONCURRENCY` (default 1), `ZIM_YT_SLEEP` (default `5:20` seconds; empty for none), `ZIM_YT_UPDATE` (default 1; 0 keeps the downloader in the image).

#### Add a document

Adds a manual, map or picture for evacuees to the **Manuals & Repair** page (admins and operators): PDF, text (.txt), .jpg or .png. It appears there within 10 minutes and can be renamed or moved later in File Browser.

- Choose **Where it goes** (a section or folder, or **New section…**, which makes a new tab on the Manuals page and a new folder in File Browser). Optionally a **New folder inside it** and a **Title** (suggested from the PDF itself or the file name; used only for a single file). Choose up to 4 files and press **Add document**.
- A document that is already here, even under another name, is refused. The **i** button explains which copy is kept when two are alike.
- **Recently** lists each document as **Added**, **Not added** (with the reason, and the file it clashes with) or **Removed**. **View** opens it; **Delete** takes it off the Manuals page (a copy is kept on the server).
- A red **Can't add documents right now** badge means the document folders are not connected to the Manager. Tell the project team. On a new station with no document sections yet, choose **New section…** to make the first one (releases before 2026.12.25.1 showed the red badge there until files were copied).

#### Every download's progress line

Since 2026.11.24 every download and copy on the Manager shows the same line (library books, website and YouTube copies, the Translator files, the captions model, the Recovery Kit, the boot stick image, the data backup):

- a bar, the percent, and how much of how much (for example **612 MB of 1.5 GB**; a running count when the total isn't known yet);
- the speed and the time left;
- **last activity**: how long since anything arrived.

When nothing has moved for a few minutes (5 for most downloads; 20 for website and YouTube copies, which pause while they work), the bar and a note turn yellow: **No progress for 7 minutes**. It is usually a slow or lost internet connection, and it carries on by itself when the connection comes back; if it stays yellow, stop the download and start it again. A paused download says **paused** instead.

#### Translator: listening and voices

Optional extra files for the Translate page. It works without them; these make it better. The badge says **On this server**, **Downloading** or **Optional: not all on this server**.

- **"More accurate" listening:** a larger listening model (about 470 MB), better for radio and accents, about 3 times slower. **Download it** fetches it (needs internet once). When it is ready, people can choose it on the Translate page.
- While either downloads, the card updates itself every 10 seconds with the [progress line](#every-downloads-progress-line); the voices first say **getting the list of voices**.
- **"Say it out loud" voices:** a female and a male English voice (about 130 MB, English only; other languages use the phone's own voice). **Download them** fetches them (needs internet once); Once they are here the button reads **Check for missing or updated voices**: it fetches only a voice that is missing or has a newer version, and never downloads the ones already here again. "check by ear" beside a voice means listen to it once to be sure it sounds right.
- A server that had the older voices sets them aside by itself into a "retired" folder; press **Download them** again to get the new English voices.
- "Last try:" after a failed download gives the reason.

#### NOAA Weather Radio

Live National Weather Service forecasts and warnings for everyone on the network, at /info/noaa/ (also linked from Information Resources). The sound is only fetched while someone is listening, and all listeners share one copy.

| On this card | What it means | When to use it |
|---|---|---|
| Badge | **Off**, **Starting**, **On, waiting for a listener**, **Playing to N phones**, **Problem** (the reason shows in red) or **Radio service not running** (the card gives the command to start it). | Glance at it to see if people can hear it. |
| **Weather radio on**, **Save** | Admins only. Turns it on or off. | When the shelter opens. |
| **Radio dongle on the server** | No internet needed. Pick the **State**, the **County** (stations covering it are listed first) and the **Radio station**; **Radio gain** and **Tuning correction (ppm)** if it is hissy. **Setting up the radio dongle** explains it. | In an emergency. |
| **Internet stream** | Volunteer streams, not run by NOAA. A yellow note says it stops if the internet goes down. **Add your own stream addresses** for a station not in the list. **Test the internet streams** checks each one. | Testing, or when there is no dongle. |
| **Check for station list updates** | Looks for changes to NOAA's station list (needs internet). A new list is only used if it downloads completely. | Now and then. |
| **Listen** | Opens the weather radio page. | To check it plays. |

Everyone else sees the status only; only an admin can turn it on or change the station.

#### Download Ready Operating Systems

The Recovery Kit card: operating systems, rescue tools, firmware, drivers, manuals and software mirrors, to rebuild computers and networks with no internet. Everyone on every network can open it, read only, at /recovery/. It shows how many items are **in the kit**, **with a problem** and **to add by hand**, the kit size and the free space. With no internet, an item whose check couldn't reach the maker's site shows a grey **Can't check now** instead of a problem: the copy already in the kit is kept and can still be downloaded (since the release after 2026.12.22-test).

- While something downloads, the card updates itself every 10 seconds (no reload needed to see the bar move).
- **Open the kit** opens the Recovery Kit page. **Download** beside an item gives its file.
- **Pause** / **Resume** (admins and operators): files part-way through are kept and carry on where they stopped. **Cancel this download** stops the one in progress; it is tried again at its next check.
- **Check for updates now** (admins only, needs internet) looks for newer versions of everything; **Check** beside an item checks just that one.
- A red **problem** badge on a group: the item's red line says what went wrong in plain words. **What the problem messages mean** lists the codes. The last good version stays and can still be downloaded; failed items are tried again within a day.
- A yellow **Waiting** badge: the line under the item says what it is waiting for (for example, no boot stick image has been published for this version yet, or not enough room on the drive).
- "The helper has not reported" means the Recovery Kit program may be stopped. See [Recovery Kit](#recovery-kit).

#### Older copies taking up space

Shown only when older releases of books are still on a shelf beside a newer one. Old copies are never kept now; these are left from before. The card lists each file, its shelf and size.

- **Remove these N older copies** (admins only): deletes them to free disk space. The newest copy of each title is never touched. Shelves restart afterwards.

#### Kiwix ZIMs installed

Every book on the server, one line per shelf, closed at first. Tap a shelf to see its books; **open** opens the shelf itself. **Find a book on any shelf…** finds a book by its title or file name.

- Each book's **Newest** column says **up to date**, the date of a newer release, "no longer in Kiwix's list", "not checked yet" (press **Check for updates**), "not a Kiwix file name", or "copied from a website here". **made here** on a shelf counts its copied websites and channels.
- A blue badge counts the updates waiting, with their size.
- **Download ticked…** (admins only): tick books, a whole shelf, or **All updates**, then press it. The next page shows the size and time; tick that the server is not on a metered connection, optionally set **Stop after** so many GB for this run, and press **Start download**. When a newer release is installed, the one it replaces is removed.

#### How updates are handled

Admins only. Folded at first.

- **Restart a shelf's library server by itself when its new files are in place**: done once, after the last new file for that shelf (or after an hour at most), so a long run of updates does not keep taking the shelf off line. Anyone reading that shelf loses it for a few seconds. Press **Save**.
- A red note means the helper has no control of Docker on the server, so it cannot restart shelves yet (see [Restart needed](#restart-needed)).
- When a newer release is installed, the one it replaces is always removed, to save disk space.

#### Library log

Folded at first. What the library helper did, each line with its time. Lines in red are things that went wrong. "Nothing yet." means it has not done anything.

Each **Installed** line also says how long the book took from start to finish, how much of that was spent downloading (the rest is waiting after a dropped connection, or paused), the average speed, and how many times it had to retry. For example: "took 31 h 40 min (downloading 28 h 5 min), average 1.8 MB/s, 4 retries". The same numbers go to the project hub with the daily report, so we can see how long a library takes on real connections.

### Users

Manager › **Users** tab:

![Manager: Users tab](images/guide/manager-users.png)

Manager accounts: add, turn off, reset, and set the role (operator or admin). An account that is turned off is signed out at its next click.

#### Manager users

Everyone who can sign in to the Manager. Served-agency staff sign in separately (no password) and are not listed here. **Admin:** everything. **Operator:** messages and forms, no settings.

| On this card | What it means | When to use it |
|---|---|---|
| **you**, **built in**, **disabled** (badges) | Your own account; an account set when the server was built; an account turned off. | Look only. |
| **Password** column | When each password was set and by whom ("from .env" for a built-in one never changed). Passwords are stored scrambled, so no one can read them back. | Checking who changed what. |
| **Last sign-in** | When the account last signed in, or "never". | Finding unused accounts. |
| The key button | Sets a password. Everyone has it for their own account; admins for every account. | Forgotten or new password. |
| The pencil, the switch, the trash can | Change details; **Disable Account** / **Enable Account**; **Delete Account**. Admins only. | Changing an account. |

- **One account per person**, with their name and call sign, so Sent Messages and the edit history show who did what. There is no shared "operator" login; an older server may still list one (built in) until its update removes it.
- **Change an account:** the pencil button changes name, call sign, note and role; the key button sets a password (at least 8 characters). Changing **your own** password always needs your current one, admins included. When an admin sets a new password for **someone else**, that person is signed out everywhere and, at their next sign-in, told who changed it. An account can be **disabled** (and turned back on) or **deleted**; a built-in account can only be disabled, and keeps its role. **Recent changes to accounts** (folded, below the cards) lists who changed what.
- **Recovery code** (admins): **Make a recovery code** shows a code once, like `ABCD-EFGH-JKLM-NPQR`. Write it on the Station Record sheet and keep that away from the station. Making a new code cancels the old one. The card says when the last one was made, or "none made yet". At the server itself, an admin password can also be reset with `sudo reset-admin`. See [Lost password](#lost-password).
- **Not Shelter Friendly** (operators only, off by default): lets that person open the File Browser folder **Admin Only - Not Shelter Friendly**. Admins always can. Every change of this permission is written down with who made it.

#### Add a person

Admins only. Fill in **User name** (2 to 32 letters, numbers, dot, dash or underscore), **Name**, **Call sign**, **Role** (Operator is chosen at first), **Password** and **Type it again** (at least 8 characters), and an optional **Note** such as "night shift". Tick the **Admin Only - Not Shelter Friendly** box only for an operator who needs that folder. Press **Add**.

#### Served agency sign-in

In the folded **Served agency list** on this tab. Agency staff open the forms from any Wi-Fi or the internet and sign in with name, agency and ID number (no password; it lasts 12 hours). It opens only the forms, not the Manager. After signing in they land on the forms list, or on the form they asked for. When a form is sent, a box says **Your form is saved**; if it says **NOT SAVED**, nothing was sent and what they typed is still on the page.

- **Agencies in the list:** the agencies people pick at the agency sign-in, one per line. "Other" with a box is always added. Admins change it and press **Save list**; operators see the list only. Most sites keep the standard list.
- **Latest sign-ins:** the last sign-ins, with time, name, agency and ID number. "None yet." until the first.

#### Sign-in time limits

Admins only. So a computer left signed in can't be used by the next person.

- The first time someone signs in on a computer, the sign-in page asks: **"Does the public or a served agency also use this computer to enter messages?"** The computer remembers the answer.
- **Yes:** after **15 minutes** with no one using it, a box asks **"Are you still there?"** with a one-minute countdown and **Stay signed in**. No answer: it signs out. The Waiting to Send tab refreshing itself does not count as someone using it.
- **No** (only the station uses it, for example a laptop watching for messages all day): it stays signed in. Every **4 hours** (one shift) a box asks for the password again over the page, so nothing typed is lost. If no one types it within 15 minutes, it signs out. **Someone else? Sign out** lets the next operator sign in as themselves.
- Change the two numbers on this card (**Shared computers: minutes**, 5 to 240; **Station computers: hours**, 1 to 24), then **Save**. **This computer** shows the answer for the computer you are on, and two buttons change it: **The public or an agency also uses it** and **Only the station uses it**.
- On the public Wi-Fi networks a computer is always treated as shared.
- **Log out** is always at the top right of every Manager page.

### USB-stick-only kit (Raspberry Pi)

A kit with no radio, often a Raspberry Pi; any computer can be one (setup asks "What kind of kit is this?": **1** USB stick only). Messages leave only on a Message Transfer USB stick, so the Manager shows only what that kit really has:

- **No Pat:** the Winlink (Pat) card becomes a plain **Call sign** card (radiograms, the ICS-309 and the stick's README still need it). No Pat badges, warnings or links.
- **Not on this kit, so not shown:** the Shelter Feed tab, the website title, the library and Make a ZIM, documents, translator voices, video, weather radio and the website certificate. Offline Resources keeps the Recovery Kit.
- **System** does not list those missing programs as problems.
- Everything else is the same: USB sticks, Waiting to Send, Sent Messages, message numbers, ICS-309, backups, users, This site, Kit clock.
- **Send messages by** shows Pat greyed ("not on this kit") with USB stick chosen, so staff can see why there is no choice. Nothing is ever sent to Pat.
- **Single message or Batch (Public Messages tab):** Single puts each message on the stick as its own file. Batch (only where it has been unlocked for testing) puts each batch file on the stick, in a **Batch files** folder, for the radio operator to attach to one Winlink message ([For the radio operator](#for-the-radio-operator-winlink-express)).
- **What the station is for (any server):** setup asks *What is this station for?* **1** public messages only, **2** served agency only, **3** both (Enter). With 1, the front page has only **Send a message to family** and visitors who reach the agency pages are told they are not offered here; with 2, only **Served agency forms**, and the family form tells visitors it is not taken at this station. The Public Messages or Served Agency Messages tab says so; operators signed in to the Manager can still open everything. To change it later: the Manager's System tab, **Features** card (admins).
- **Updating a Pi:** with a newer Pi stick in, sign in and type `update-server` (on a Pi set up before 31 Oct: `sudo mount /dev/sda1 /mnt`, then `bash /mnt/KJ6TTN-PI-INSTALL/update.sh`). No questions; answers, accounts, location and messages stay; old files are kept with an UNDO list.
- **The clock:** a Pi with no clock battery goes back to an old date when it loses power. The Manager then shows a red banner on every tab (the clock went back); set it on System › Kit clock (by hand, or from your phone).
- **The Pi's own Wi-Fi for phones (being tested; first real test passed 22 Nov 2026):** a small shelter can skip the
  access point. The Pi's built-in Wi-Fi becomes an open Wi-Fi, **Shelter Info (no internet)**: phones join it, get
  the welcome page and can send a message (about 8 phones at once; one room). USB sticks work as before.
  Turn it on at the Pi's own keyboard: `cd ~/docker/auxcomm && bash setup/setup.sh network`. It asks how to use it:
  - **1 Wi-Fi for phones, cable to a router** (most people; Ubuntu, Debian 13 and Raspberry Pi OS): the network cable
    stays on the home, EOC or shelter router, so internet, updates and check-ins keep working. Laptops and kiosks use
    that router's network.
  - **2 The Pi is the whole network** (Ubuntu only): the cable goes to a plain switch for laptops and kiosks; the Pi
    gives them their addresses. Unplug the cable from any router first.
  It needs the small programs hostapd and dnsmasq (internet once through the cable, or a Pi install stick made after
  21 Nov 2026). A Pi updated with **Install now** gets the new files; the Wi-Fi itself is turned on once with the
  command above (it needs your password). After a restart the Wi-Fi comes on once the welcome page is ready (about a
  minute). If the page doesn't pop up on a phone: forget the Wi-Fi on the phone and join again; Samsung phones open
  http://kj6ttn.com instead (a kit can't give them the pop-up). **With a laptop on two networks** (home and the Pi),
  open the Pi by number, https://192.168.223.1/forms/login: kj6ttn.com is the same name on the QTH and the Pi.
  **"Staff sign-in" on the public Wi-Fi** opens a page saying where staff sign in (the Manager can't be opened from
  the phones' Wi-Fi). Steps, checks and what to do if phones don't see it: [docs/ap/6-builtin.md](ap/6-builtin.md).

### Privacy: what your station sends us

When it has internet, every station sends the project team a short report once a day. It helps us find problems (an update that fails, a service that keeps stopping, messages that get stuck) and learn how the station is used, so we can fix things for every shelter. Only the project team sees the reports. Detail is kept 90 days; daily totals 2 years. **Show what's sent** on the Hub card (System tab) shows the last report exactly as it went out.

| | Stable release | Test release | Joined with a code |
|---|---|---|---|
| Installation ID (the station serial: random, made at install), software version, how it was installed and the serial of the station it was made from | yes | yes | yes |
| A scrambled fingerprint of the board or computer (a hash: its serial number never leaves the station), so a copied card or disk is noticed | yes | yes | yes |
| Kind of computer and system, disk, memory, temperature | yes | yes | yes |
| Health: checks OK, warning, failing; each problem on the System tab, with its details | yes | yes | yes |
| Which parts are switched on | yes | yes | yes |
| Library books finished since the last report: the book's name, size, how long it took, average speed, how many retries | yes | yes | yes |
| Messages today: how many filed, sent, failed, still waiting, and the oldest wait | totals only | yes | yes |
| Shelter (site) name and place, the station's call sign, tactical call and Pat's call sign | no | yes | yes |
| A fuller daily log (programs running, problems and how they were fixed) | no | yes | yes, the most detail |
| Each message's steps by its **message number**: filed, placed in Winlink, collected, copied to USB, failed, with the time of each step, the form type and precedence | no | yes | yes |
| Can be turned off | yes (Hub card) | no: test releases are testing with us | no: leave the hub instead |

**Never sent, at any level:** what any message says; names of anyone at the shelter or in a message; addresses or places in messages; phone numbers; email addresses; passwords; files; what is in the library. Phone numbers and email addresses are blanked out of logs before they leave.

**Get help (only when someone sends one):** the message typed on the Get help card, and the station's report if ticked (no passwords; phone numbers and email addresses blanked). See [Get help](#get-help).

**Why a message number is fine to send:** it is the number the station already gives each message (the one the person filing it is told to keep). On its own it says nothing about the message or the people; it only lets us follow where a message got stuck, so an operator can say "445 is stuck" and we can see why.

**Turning it off (stable release):** System tab, Hub card, **Turn reporting off**. Nothing more is sent. The card thanks you and mentions donating, once; reporting stays off either way. **Turn reporting back on** starts again at the next minute.

---

### Make a boot stick

**Example setup: boot stick kiosk, no server.** Pre-made boot sticks wait in storage (the club or group decides
how many, based on shelter size and number of shelters). At the shelter any laptop that can start from USB
becomes a kiosk; evacuees or served agencies take turns filling out a form. A message handler carries the
Message Transfer stick to the designated off-site Winlink station.

![Boot stick kiosk, no server: sticks in storage, a laptop kiosk at the shelter, a stick carried by hand to an off-site Winlink station](images/guide/setup-boot-stick-kiosk.png)

1. **Update this server first** if the Boot sticks card says a newer release is ready (top right of the Manager: **Update**, then **Install now**). A boot stick carries only the fixes this server has.
2. The signed image must be on the server: the Recovery Kit folder `boot-sticks/<version>/` holds `kj6ttn-bootstick-<version>.img`, `SHA256SUMS` and `SHA256SUMS.minisig`. **Every station fetches it by itself while it has internet** (an R&D version only when the station joined with a code) (the Recovery Kit helper, after each update and once a day): about 1.3 GB, carrying on where it stopped if the internet drops. The project's signature and every fingerprint are checked before it is kept, so boot sticks can then be made with no internet. It keeps 10 GB (or 10% of the drive, whichever is larger) free, not the Recovery Kit's 50 GB, so a 64 GB Raspberry Pi card can keep one. The card shows how the download is going, with **Get it now** and **Switch the download off** (for slow or paid-by-the-gigabyte internet). With no internet, copy the three files in by hand. (USB-only kits fetch it too: they run the Recovery Kit helper.)
3. Plug in a **spare** stick (16 GB or larger). Manager › System › **Boot sticks** › **Look for sticks**.
4. On the spare stick: choose **Batching: Locked** or **Unlocked** (only offered where batching is unlocked; unlocked sticks are for your test group only), press **Use this stick**, and check the **Please check** box: it names the stick, the version and the batching choice.
5. Wait for **Done ... OK to pull** (about 5 to 15 minutes). Don't pull the stick before then. **When it says Done, you can pull the stick straight out**: it is finished and closed, no Safely remove needed. The card lists every boot stick made here.

**Log on the stick (19 Nov 2026).** The card shows which log a new stick gets: it follows this station's channel. An **R&D** station's sticks keep the fullest log, **Field Test** a lighter one, **Stable** none. The level is written into the stick's record, so the image stays the same signed image for everyone. On a stick written with Rufus (no record), a file `LOGGING-FULL.txt` or `LOGGING-LIGHT.txt` in its top folder turns the log on (`LOGGING-OFF.txt` turns it off). Logs hold what the programs did (pages opened, sticks plugged in, errors), never message contents.

**The boot stick stays in (19 Nov 2026).** Once the laptop runs from memory, the boot stick opens again like any other stick. Left in, it keeps the laptop's log and is offered first as the laptop's **backup stick**. A second boot stick works as the Message Transfer USB, and any approved stick still works too (approving a stick needs the Manager password; it is never erased). Pulling a boot stick out does not stop the laptop, but a laptop can only restart with a boot stick in. A boot stick is never renamed (laptops find it by its name, KJ6TTNBOOT); its KJ6TTN name is kept on the stick only. In the low-memory choice the laptop runs from the stick itself, so the stick is not used for messages or logs.

**Collecting boot stick logs.** Plug a boot stick into any station: within a minute it copies the stick's new logs (Boot sticks card › **Logs collected from boot sticks**) and sends them to the project hub at its next check-in (System › Hub › **Check in now** to send them at once). It also adds one line to the stick's **sync record** (`KJ6TTN-boot-stick/sync.txt`): which station, when, how many logs, whether they reached the hub, how many message files the stick holds. Lines are only added; each has a short check value, so a changed line shows as **damaged**. Another station that gets the stick shows "Before here: ..." from those lines. A boot stick whose logs are not collected yet can't be made into a new boot stick until they are (leave it plugged in a minute). A Stable station sends only a summary of each log to the hub.

**On a laptop started from a boot stick, keep a Message Transfer USB in.** The laptop runs from memory: until a message is on a stick, it is only in the laptop's memory, and a restart or a power cut loses it. With no Message Transfer USB in, the public form asks people to tell a volunteer first, and the Manager's red banner says so.

If it stops, the card says what went wrong and what to do. The first time on a server, the writer arrives with `bash setup/setup.sh host` (run once after an update). **A stick that holds messages** (a boot stick used as a laptop's backup stick) is greyed with how many message files it holds; take them to a radio operator first, or tick the box that names the stick and its messages to erase it anyway. Starting a laptop from the stick: [BOOT-STICK.md](BOOT-STICK.md).

**Apple Macs (22 Nov 2026).** The same boot stick starts Intel Macs: hold **Option** while the Mac starts and choose the yellow **EFI Boot** disk. **Tested and working:** MacBook Pro 13-inch 2017, four Thunderbolt 3 ports (MacBookPro14,2), with its own keyboard and trackpad. **Expected to work, not tested yet:** other 2016-2017 MacBook Pros, the 12-inch MacBook 2015-2017, and Intel MacBook Pro, MacBook Air, iMac and Mac mini from 2012-2015. **Untested:** Intel Macs from 2007-2011, 32-bit-firmware Macs from 2006-2007, and Macs with the T2 chip (2018-2020; the owner changes one security setting first, and the stick starts choice 6 for their keyboard and trackpad by itself). **Will not work:** Macs with an Apple chip (M1 and newer) cannot start from any USB stick; a way to run the kiosk inside them is planned. On a Mac the KJ6TTN menu may not show (choice 1 starts after 30 seconds), and a long blank screen after the Ubuntu logo is normal. Check the clock on the start questions: the tested Mac was 8 hours fast (**Fix** sets it). Steps for every kind of Mac: the stick's README.txt and [BOOT-STICK.md](BOOT-STICK.md#apple-macs). Tell the project team which Mac you tried.

#### Copying a boot stick (offline only)

**The right way is always Make a boot stick on a station.** With internet, the station fetches the newest signed image from the project's releases by itself and checks its signature; it adds the station's current Winlink forms and the right batching setting, and lists the stick under "Boot sticks made here".

Copying a stick you already have is only for when there is **no station and no internet**. It is a whole-disk copy, not a file copy (dragging the files in File Explorer does not make a stick that starts).

**Tools** (in the Recovery Kit, Rescue and USB tools):
- **USBImager** (Windows, Linux, Mac, Raspberry Pi; no install): **Read** the boot stick into an image file, then **Write** that file to the new stick with **Verify** ticked.
- **Win32 Disk Imager** (Windows): **Read** the boot stick into an image file, then **Write** it to the new stick.
- **Linux:** GNOME Disks (the stick's menu: **Create Disk Image**, then **Restore Disk Image** on the new stick), or `dd`.

The image file is as large as the stick (a 32 GB stick makes a 32 GB file). The new stick must be the same size or larger, and **everything on it is erased**.

**Before you copy, know what a copy carries:**
- **The same version as the stick it came from.** Every fix made since is missing. For example, sticks made on 17 and 18 Nov 2026 before 2026.11.17.3 rejected the Manager password; a copy of one has the same fault.
- **The same Winlink forms**, however old they are on that stick.
- **The same batching setting.** A copy of an unlocked test stick is unlocked too.
- **No signature check.** A damaged or altered stick passes its problem on.
- **No record on any station.** It is not in "Boot sticks made here", and it shares the Stick ID of the stick it came from.

Label each copy with its version and the date, and replace it with a fresh stick from a station as soon as one is in reach.

## Recovery Kit

**Purpose:** everything needed to rebuild or repair computers and the network with no internet:
- operating systems (Ubuntu, Debian, Raspberry Pi OS, Windows/macOS installers);
- USB writers (Rufus, balenaEtcher, Raspberry Pi Imager: Windows, Mac and Linux versions);
- rescue tools;
- router and AREDN firmware, drivers, utilities;
- ham radio software and manuals;
- package mirrors (so `apt install` works offline);
- **Install a new server:** START-HERE, the install guide as one offline page, `get-server.sh` and this station's program files. Every station makes this folder itself, for its own version, after each update and on its first start, from its own signed files (no internet needed). If one of its files was changed by hand since the release, it keeps its last good copy and the card says which file.

**How to use:** Manager → Offline Resources → **Download Ready Operating Systems** (the Recovery Kit card) → **Open the kit**, then **Download** next to an item. Or type `https://simi-eoc-pi.local/recovery/` into the address bar. Downloads resume if interrupted.

**Building a server? Start here:** the Recovery Kit page opens with a link to **Which files for which computer, and what each program is for** (`/recovery/9-rebuild-this-server/START-HERE-by-device.txt`): how to tell an Intel/AMD mini PC from a Raspberry Pi, the files to take for each, in order, and when to choose each program (Ubuntu Server or Raspberry Pi OS, Rufus or balenaEtcher or Raspberry Pi Imager, PuTTY, WinSCP...). Each kind of computer gets its own saved programs (the Raspberry Pi set is in `This_server_s_Docker_images/Raspberry_Pi_arm64`); the installer picks the right set by itself.

**What admins control:** check for updates (with internet), pause or cancel downloads, and add items by hand.

**Under the hood:** `recovery_helper` keeps `data/recovery-kit` up to date from `recovery_kit/manifest.json`. nginx serves it read-only. This server's own Docker images are never on the open pages. → [TECHNICAL.md#recovery-kit](TECHNICAL.md#recovery-kit)

## File Browser

**Purpose:** the station's shared files: manuals, documents, music, the admin-only folder for material that isn't shelter-friendly. Folders with a `.shelter-section` tag become Manuals sections on the info pages.

**How to use:**
1. Open `https://simi-eoc-pi.local/filebrowser/` and sign in with File Browser's own account (Guide A4; it is separate from the Manager's).
2. Upload, rename and share links. A folder holding a `.shelter-section` file shows as a Manuals section on the information pages within 10 minutes.

**Under the hood:** the `filebrowser` container, `data/filebrowser/data`.

## Pat (Winlink)

**Purpose:** the Winlink client on the server. The forms program hands messages to Pat, which keeps them in its outbox for the operator.

**How to use:** Manager › General › Winlink (Pat) card › **Open Pat's mailbox**, or open `https://simi-eoc-pi.local/pat/`. It asks for the Manager sign-in first, so only staff can reach it.

**Under the hood:** the `pat` container, `data/pat` (holds the Winlink password: private). → [TECHNICAL.md#pat](TECHNICAL.md#pat)

---

## Accounts and passwords

Every sign-in on a server, and what it's for. The install questions point here by number (for example "see Guide A2"). Each server has its **own** accounts: none are copied from another station or onto a kit. Write them on the kit's card or in a password manager. The server keeps only a scrambled copy (a hash), so a lost password can be reset but never read back.

| # | Account | Made when | What it's for |
|---|---|---|---|
| **A1** | **This computer's user** (`kj6ttn`) and its password | When Ubuntu is installed | PuTTY and WinSCP sign-in. It is also the password `[sudo]` asks for during setup and updates (changes to the computer itself). |
| **A2** | **Manager admin** | `setup.sh start` | The Manager (`/forms/login`): messages, settings, backups, users, share codes. Admins add operator accounts on the Manager's [Users](#users) tab. |
| **A3** | (retired 6 Nov 2026) | | The website editor (Grav) was removed: the website's pages are changed on the Manager (Website pages card). |
| **A4** | **File Browser admin** | First start: Docker prints a first password (`docker logs filebrowser 2>&1 \| grep -i password`) | The shared files at `/filebrowser/`. Change it at the first sign-in. |
| **A5** | **UniFi controller admin** (kit) | The first visit to `https://192.168.223.1:8443` (choose advanced, skip the cloud sign-in) | Adopting and setting up the kit's access point and Wi-Fi names. Its database password is made by setup and kept in `.env`; nobody types it. |
| **A6** | **Winlink password** (your call sign's) | Set in Pat's settings | Pat signs in to Winlink with it to send and receive. It is never copied to a kit or into a backup that leaves the station. |
| **A7** | **Share codes** (not passwords) | Manager → System → Share with a new server | Let another station copy what the code shares (shelter-friendly shelves, programs and voices; or everything, for your own stations), chosen on its Copy from another station card. 12 characters, shown once, valid 1-7 days, stoppable at any time. |

Agency sign-in (name, agency, ID number) is not a password: it only labels the forms an agency sends ([Served agency forms](#served-agency-forms)).

### Station Record

One sheet per station, kept in a folder away from the station. The same layout for every station, with every part always there, so a part added later (for example Wi-Fi) has room. Manager › System › **Station record** › **Open the Station Record** fills in the facts that are not secret; **Blank sheet** prints it empty. Print it, save it as a PDF from the print box, or take a phone photo of the screen.

The sheet has:
- **The station:** name, serial, type (home station, go box, Raspberry Pi or boot stick), date set up, software version, the Manager's address, and the site or home location (left blank for a portable kit that goes wherever it's needed).
- **Computer login** (A1): for PuTTY, WinSCP and `sudo reset-admin`.
- **Manager:** the main admin's user name and password, the **recovery code**, a second admin (recommended), and the other users (name, user name and role only; each person keeps their own password).
- **Wi-Fi, three lines in this order:** 1. Public: messages and information; 2. Public: Wi-Fi calling + messages and information; 3. Ops: trusted volunteers and operators. Each has the Wi-Fi name, an **Open (no password)** tick box and the password.
- **Network admin** (if the station has its own router or access point controller).
- **If a password is lost:** the three ways back in, below.
- Filled in by, and the date.

Parts not set up on this station are shaded "Not set up on this station when printed (date)", with their lines kept.

### Lost password

Three ways back into the Manager, in the order to try them:

1. **Another admin** sets a new password on the [Users](#users) tab (the key button).
2. **At the server itself** (its own keyboard and screen, or PuTTY): type `sudo reset-admin` and the computer's password (A1). Press **Enter** for the main admin, or type another account's name, then type the new password twice (nothing shows as you type). That account is signed out everywhere, and its next sign-in says the password was reset at the server. The command arrives with `bash setup/setup.sh host` (run once after an update).
3. **The recovery code** from the Station Record sheet: on the sign-in page press **Forgot password?**, type the admin user name, the code and a new password twice. It works for admin accounts only. Using it makes a **new** code, shown once: write it on the sheet in place of the old one. After 5 wrong tries it waits an hour.

No email or security questions are used, and the project team can't reset a password from outside.

### More than one server

When you have more than one server (a station and a go-box kit, for example), each one has its **own** accounts and sign-ins. Nothing is shared between them.

- **Your browser keeps one sign-in for each web address.** If two servers answer to the same name (for example `kj6ttn.com`), the browser treats them as one. You land on whichever server that name leads to on the network you are on, already signed in if you signed in there before.
- **At home, the name usually leads to the home station.** A kit answers to that name only on its own Wi-Fi, out in the field.
- **To reach a particular server, use its number:** the number on its connection card, for example `https://192.168.209.125/forms/manager`. Your browser may warn that the certificate doesn't match the address; that is expected for a number, so continue. It then asks you to sign in, because it is a different address.
- **To check which server you are on:** the Manager's General tab, [USB sticks and message copies](#usb-sticks-and-message-copies) card. Each server names its sticks after itself (for example `AUXCOM-1` on the station, `GOBOX-1` on the kit).

---

## Security: keeping the station safe

A shelter server holds people's names, their families' details and their messages. Most trouble is ordinary (a lost stick, a shared password, a wrong clock), but treat anything odd seriously. This part covers the everyday habits, the clock, the warning signs, what to do if you think someone is attacking the station, and how to set the station up cut off from the internet during a wider cyber attack.

### Everyday habits

- **One account per person.** Never share a sign-in, and press **Log out** (top right) on a shared laptop; the [sign-in time limits](#users) are the backstop. When someone leaves, disable their account on the [Users](#users) tab (don't delete it: the record of who did what stays).
- **"Nothing was changed" after pressing a button** means the page was open from before a restart or update, or the press came from somewhere other than this station's own page. Go back, reload the page and press it again. It is a safety check on every Manager button (since 2026.11.24): a page someone else made can't press your buttons while you are signed in. If it happens on a page you just opened, tell the project team with **Get help**.
- **Passwords stay private.** Keep them in a password manager (KeePassXC) or on a printed list kept locked away, never on a note at the table. Nobody from the project team, an agency or Winlink will ever ask you for a password.
- **The server stays in a staffed or locked spot.** Only operators plug anything into it. Keep the screen locked when no one is at it.
- **Only the station's own USB sticks.** A stick from anywhere else gets **Leave it alone** (it is never written to). Never plug an unknown stick into the server or into the Winlink laptop; never open files from one.
- **The operators' Wi-Fi password goes to operators only.** The public Wi-Fi reaches only the web pages, not the Manager's computer settings. Change the operators' password after every event.
- **Updates come only from the project** (the hub, or a package from the project team). Never run a command or install a file that someone sends you unless you can check where it came from, for example by calling the person back on a number you already know.
- **Share codes** ([Share with a new server](#share-with-a-new-server)) are only for your own new servers. Press **Stop** as soon as the copy is done.

### The clock: why it matters, and setting it safely

The server's clock stamps every message, the ICS-309 log, every sign-in and every record of who changed what. It also decides whether the padlock (the certificate) on the sign-in pages is accepted. A wrong time makes records misleading and can make the padlock fail. Someone trying to cause trouble can try to feed the server a false time, so **only trust a time you have checked**.

**Where a good time comes from, best first:**
1. **The internet:** with internet, the server sets itself from four independent time servers that prove who they are. Nothing to do.
2. **A GPS receiver** on the server (System › [Kit clock](#system) says **On GPS time**).
3. **The admin's own phone**, with cell signal and automatic time switched on: **Set the server clock to this device's time**.
4. **By hand from radio time** (WWV or WWVH on 5, 10 or 15 MHz, in UTC) or a radio-controlled clock: **Set the time by hand**.

**Cautions:**
- **Only use a device you own and trust.** Never a visitor's phone, a borrowed laptop or a computer you don't know. Phones and laptops that join the server's networks never change its clock by themselves: only an admin's Set does. The kit's own devices take their time *from* the server, not the other way round.
- **Check against a second source before pressing Set.** Compare your phone with WWV, a GPS, or another operator's phone. If they don't agree, don't set.
- **Be suspicious of a big change.** A few seconds or minutes is normal drift. Hours, days or years are only normal right after a power cut on a kit with no clock battery (the Manager then shows a red "the clock went back" banner on every tab). Anything else: stop and ask. The server refuses a change of more than 20 years; everything smaller is up to you.
- **Never move the clock to "fix" message times.** That hides what really happened. If messages were filed with a wrong time, add a note in the event recorder and in the ICS-309 remarks instead.
- **After any change,** check **Recent clock events** on the Kit clock card (it lists who changed it, when and by how much) and add a note in the event recorder.

### USB sticks and boot sticks

USB sticks are the one thing that goes in and out of the station by hand, all day, through many hands. That makes them the easiest way for people's details to leave the shelter, and the easiest way for someone to slip something in. The server is careful with them: it opens every stick so that nothing on it can run, it only opens sticks in the everyday exFAT and FAT formats (not Linux ext4), it never writes to a stick from another station, and it only counts the files on a stick it doesn't know (it doesn't open them). The rest is up to the people handling the sticks.

**What each stick holds, if it is lost:**

| Stick | What is on it |
|---|---|
| Message Transfer stick (KJ6TTN-1, -2...) | The messages waiting to be sent: names, family contacts, message text. A copy of every message too, if "also keep a safety copy on this stick" is on. |
| Server Message Backup stick (keep stick) | Every message of the event, including ones marked not sent. |
| Boot stick | The laptop's backup copy of what was typed on it, and the laptop's log. |
| Install, update and Recovery Kit sticks | The server's programs and installers: no messages, but a swapped one could put bad software on a server or a laptop. |

**Habits:**
- **Count sticks out and in on every shift:** which number, who has it, when it came back. A missing stick is reported to the shift lead at once, like a lost key, and noted in the event recorder (System › **Add note**).
- **Station sticks only,** labelled and numbered. Keep spare sticks and boot sticks locked away when they're not in use. Never plug in a stick someone hands you, finds or brings from home, and never open files from one.
- **The server's USB ports stay in a staffed or locked spot.** At public events, cover the spare ports (USB port blockers are cheap), or keep the server in a locked case. A "stick" can really be a tiny keyboard that types commands, so a strange device in a port is treated as tampering (see "If the server itself may have been tampered with" below).
- **A boot stick that comes back is written again by the server before it goes out again.** Don't just top it up. Writing it again from the server undoes anything someone may have changed on it in between. If you use numbered tamper stickers over the stick's cap or seam, a broken sticker means: write it again.
- **Winlink forms come only from the station** (the forms library in the Manager) or from the project. Don't copy a forms zip someone gives you onto a boot stick or into a **KJ6TTN-forms** folder.
- **On the Winlink laptop (Windows):** turn on file extensions in File Explorer (View › Show › File name extensions), open only the files the stick's README names, and never run a program (.exe, .bat, .lnk, .ps1) from a message stick: the server never puts one there. Let Windows Security scan the stick when it asks.
- **Moving sticks between stations or events:** first make sure every message is on the server and on its backup, then write the boot sticks again and wipe the message sticks before they leave. A stick from another station shows here as **from another station**. Choose **Leave it alone** unless its owner asked you to take it over.
- **After the event:** the backup stick goes to the person the shelter manager or served agency names, or it is wiped. Message sticks are wiped once the messages are confirmed sent.

**Labelling sticks:** a label lets anyone see at a glance whose stick it is and where it goes, even in a hurry.
- **What to write:** the shelter name and, for a boot stick, the kiosk it belongs to (for example **SIMI EOC · 5HHV2M**). The kiosk's name is at the foot of every page on it: **Laptop 5HHV2M** on a boot-stick laptop (its start screen's Laptop name, made from the serial number), **Station GOBOX** on a server (its short name, set in Stick settings). A message stick gets its name as the server shows it (for example **KJ6TTN-1**).
- **A boot stick in a different laptop** still works, with nothing to stop or slow it. Its start screen says which laptop it was last used in, and the laptop's log notes the swap, so a mix-up can be found later.
- **How:** masking tape or a label and a fine Sharpie on the body of the stick, not the cap (caps get lost and swapped). On SanDisk sticks with a hole or loop at the end, a small tag on a ring or zip tie through the hole works well and lasts longer than tape.
- **Label the kiosk laptop too** with the same number, so a stick and its laptop can be matched without plugging anything in.
- A stick in the wrong kiosk still works: nothing stops or slows down. Note the mix-up on the shift sheet and swap the sticks at a quiet moment.

**Signs a stick may have been tampered with:** a boot stick that starts differently than usual, asks unusual questions, or shows a different version; a forms page that looks different or asks for things it never did; a message stick with files the README doesn't list; a stick the server doesn't recognise but someone says is "one of ours". Take it out of use, keep it (don't wipe it yet), note it, and tell the project team.

### Signs something may be wrong

- An account you don't recognise, or a line in **Recent changes to accounts** that nobody made.
- A message changed (the **Edits** card on Sent Messages) or deleted (a **DELETED** line) that no operator remembers.
- The clock jumped, or the red clock banner appears, without a power cut.
- Website pages changed that nobody edited, or the public pages look different.
- A browser warning about the certificate on a server that normally shows the padlock, at its usual name.
- **Last used** on a share code from an address you don't know, or a share code you didn't make.
- **System health and Wi-Fi** shows new failures, services restarting over and over, or the disk filling fast.
- A strange cable, USB device or open case on the server or network boxes.
- Someone, in person, by phone or by message, asking for a password, a share code or a hub join code, or pressing you to install something "urgently".

### If you think the station is under attack

Stay calm and work through these in order. The shelter's messages come first.

1. **Don't switch the server off and don't wipe anything.** The messages and the evidence are on it. Keep serving the shelter if it still works.
2. **Write it down:** the time (from a clock you trust), what you saw, and who was there. Add a note in the event recorder (System › **Add note**).
3. **Cut outside access:** unplug the internet cable (LAN 1) or switch off Starlink. The server keeps working with no internet.
4. **Make sure the messages are safe:** keep the **Server Message Backup USB** in, and download the full copy (**Download the full copy (zip)** on the USB sticks card) to a laptop you trust.
5. **Lock down accounts,** from a device you trust: change the admin password, **disable** any account you don't recognise (don't delete it), and **Stop** any share codes.
6. **Change the operators' Wi-Fi password** if someone outside may know it.
7. **Report it:** press **Make a Report** on the System health and Wi-Fi card and send it, with your notes, to the project team.
8. **Wait for a checked fix.** Don't install anything or run commands from anyone you can't verify. Fixes come through the hub or from the project team. To see whether the program files were changed, use the read-only check in [Is the station clean?](#is-the-station-clean-check-its-program-files-against-the-signed-release).
9. **Tell the shelter manager or served agency** if messages or people's details may be affected; they decide who else must be told.

**If the server itself may have been tampered with** (a strange device plugged in, the case opened, a USB stick nobody owns): photograph it, don't unplug or open anything further, and stop using that server for messages. Switch to paper message forms (or another station) until the project team has checked it.

### Installing: the signature check

Since 2026.12.25.1 the installer checks the project's signature before it installs anything, whichever way the files came (join code, GitHub, a cable, a file or an install stick). It needs no internet and doesn't look at the clock. It says **Signed by the project; every file matches**, or stops, says why, and installs nothing. Then get a fresh copy: download again, or make the stick again on a station you trust.

In a real emergency with nothing else to install from, an admin at the computer can type `INSTALL UNCHECKED`. The Manager then shows a red **Unchecked copy** line until the station is updated. Don't do this because it is quicker: a changed copy could read every message.

### Is the station clean? Check its program files against the signed release

Every release carries a list of every program file with its fingerprint, signed by the project owner. This check
compares the running station with that list and says whether any program file was **changed**, is **missing**, or
was **added**. It only reads; it changes nothing and takes a few seconds. Use it when you think a station may have
been tampered with, after a rebuild, or whenever you want to be sure. At the server, from the server folder:

    cd ~/docker/auxcomm && python3 setup/release_verify.py installed .

- **RESULT: MATCHES**: every program file is the one the project signed for that version.
- **RESULT: DIFFERENT**: the files listed under **CHANGED** or **MISSING** are not the signed ones. Don't change or
  delete anything yet: write the list down (event recorder, ICS-214) and tell the project team.
- **NOT VERIFIED**: the signed list itself is missing or doesn't check out (for example a station that has never
  been updated through the hub). That is not a clean result.
- **For information**: program-like files the release doesn't hold. A few are expected (the station's own
  settings); look at any you don't recognise.
- **COULD NOT READ**: run the line again with `sudo` in front.

**Check the key.** The report names the key that signed the release. It must be one of the project's two keys:
**MAIN A9FAD5A94D5912CD** or **SPARE 92E80D902C6CF2A0**. Anything else means the list was signed by someone else.

**Check a signed file by hand.** The Recovery Kit has **minisign**, a small program that does the same check on a laptop, with
no internet (group *Rescue and USB tools*; Windows, Mac and Linux). For example, a boot stick image you downloaded:
1. Unpack minisign. Put the program, `SHA256SUMS` and `SHA256SUMS.minisig` in one folder.
2. Open a command line in that folder and type:
   `minisign -Vm SHA256SUMS -P RWTNEllNqdX6qYl+hI1Eg3K/F7/P5b/5AONZPUMDH8mfBKzZ+zfJPUVu`
3. It must say **Signature and comment signature verified**. Anything else: don't use the file.
4. Then compare the image's own fingerprint with the line in `SHA256SUMS` (Windows: `certutil -hashfile <file> SHA256`).

The program only checks. No signing key is in the Recovery Kit.

**For a station you suspect, don't trust its own copy of the check.** Someone who changed the station could also
change the checking program and the station's list of keys. Bring both on a USB stick from a station you trust (its
`setup/release_verify.py` and `setup/release-keys.pub`), and run the stick's copy:

    python3 <stick folder>/release_verify.py installed ~/docker/auxcomm --keys <stick folder>/release-keys.pub

**What it doesn't cover:** settings, accounts and passwords, messages, the library, the Docker images the station
runs, and Ubuntu itself. A **MATCHES** says the program files weren't changed; it doesn't by itself prove the whole
station is clean. *Added 15 Dec 2026; not yet run on a real station.*

### Setting up a station during a cyber attack

When the threat is a cyber attack (on the internet, the phone network, a city or an agency), set the station up **cut off from the internet** (an "air gap"): no cable, radio or phone link from anything in the station to the outside world. Messages leave by **radio** (Winlink over the air) or on the **station's own USB sticks**, and nothing else crosses. Every network you add is one more way in, so start as small as the job allows and only step up when you need to.

**Pick the smallest setup that does the job:**

| Level | What you set up | Risk | Use it when |
|---|---|---|---|
| **1. One trusted terminal** | The server and its own screen and keyboard, or one trusted laptop on a single cable to the server. No Wi-Fi, no switch. | Lowest | A few operators type the messages for people (from paper forms). |
| **2. A plain switch, trusted computers only** | Level 1 plus a small **unmanaged ("dumb") switch** with cables to a few known computers: the radio operator's Winlink laptop, a second operator laptop, boot-stick kiosks. Still no Wi-Fi and nothing on LAN 1. | Low | More people need to type, or the radio operator works beside the server. |
| **3. Wi-Fi for the public** | Level 2 plus the access point, so evacuees use their own phones. | Higher: you can't check the phones | Only once the attack is understood and the shelter needs it. Keep LAN 1 unplugged. |

Boot-stick kiosk laptops (see [Make a boot stick](#make-a-boot-stick)) need no network at all: they run from the stick and hand messages over on a Message Transfer USB, so they fit level 1.

**Level 1: one trusted terminal**
1. **Unplug LAN 1** (the internet port) and switch Starlink **off** (not just put away). Leave the port empty and tape over it, labelled "NO INTERNET".
2. Turn off **Wi-Fi for phones** if this station uses it (System › [Wi-Fi for phones on or off](#system)), and unplug the access point.
3. Use the **server's own screen and keyboard**, or one trusted laptop on one cable to the server's LAN 2 port. *Not tested yet:* a laptop on a single cable straight to LAN 2 should get an address the same way it does through the switch; try it before you need it.
4. Check the clock from a source that needs no internet (GPS or WWV, see [The clock](#the-clock-why-it-matters-and-setting-it-safely)).

**Level 2: a plain switch with trusted computers**
- Use a plain **unmanaged switch** that you own and that has been stored with the kit. It has no settings and no way to be reached over the network. Don't borrow the venue's switch or plug into a wall socket: you can't know where those cables go.
- Plug in **only computers on your list.** Write the list down (which laptop, its label, who uses it) and check every cable in the switch against it at the start of each shift. A spare switch port gets a port blocker or tape.
- **Nothing on the switch goes to the outside:** no venue network, no router, no Starlink, no AREDN node (a mesh can have its own internet links), no network printer.

**What makes a computer "trusted":**
- It belongs to the station or a named operator, it was set up from the station's own media (the [Recovery Kit](#recovery-kit) or a boot stick), and it **has not been on the internet since the attack started**. A laptop that was online at home this morning is not trusted.
- **Better still:** a boot-stick laptop (it starts fresh from the stick every time), or a laptop rebuilt from the Recovery Kit.
- Never a visitor's laptop, a borrowed one, or the venue's computers.

**Check every computer before it joins (the air-gap checklist; print it and tick each line):**
- **Wi-Fi off.** Best: the Wi-Fi card taken out, as on the go-box build (the health check then says "radios: no Wi-Fi or Bluetooth hardware" and warns if one appears). Otherwise switch it off in the BIOS. Airplane mode alone is the weakest choice: anyone at the keyboard can turn it back on.
- **Bluetooth off,** the same way (it is usually on the same card as the Wi-Fi). Bluetooth keyboards and mice don't belong in the station: use wired ones.
- **No SIM card, no cell modem.** Many business laptops have a SIM slot (often under the battery or behind a small door) or a built-in eSIM. Take the SIM out and turn **Cellular** off (Windows: Settings › Network & internet › Cellular). A laptop with an eSIM that can't be turned off doesn't join the station.
- **No phone tethering or hotspots.** Phones don't plug into station computers, not even to charge: a phone on a USB cable can hand the computer an internet connection. Charge phones from a power bank or wall charger.
- **No USB network adapters or "dongles"** (4G sticks, Wi-Fi sticks) left in any port.
- **Remote management off in the BIOS** on business laptops (often called Intel vPro, AMT or "Management Engine"): it can be reached over the network even when the laptop looks switched off.
- **No "smart" devices** on the station's power or network: smart plugs, smart TVs, Wi-Fi printers. A printer joins only on a USB cable, with its own Wi-Fi and "Wi-Fi Direct" turned off.
- **On the Winlink laptop,** use **radio** sessions only (VARA, packet or ARDOP), never the **Telnet** (internet) session. If the Winlink system itself is down, use radio-to-radio (peer-to-peer) sessions or the radio-only network.

**While you run like this:**
- **No updates.** Don't install anything while the attack is going on, from anyone. Updates wait until the project team has a checked release and it is safe to connect again.
- **USB sticks are now the only way in,** so the [USB stick habits](#usb-sticks-and-boot-sticks) matter more than ever: station sticks only, counted out and in.
- **The public uses paper forms or a boot-stick kiosk** until you step up to level 3.
- **Note each change** in the event recorder (System › **Add note**): when you went to level 1, 2 or 3, which computers were added, who checked them.

**Coming back online:** reconnect only when the shelter manager or served agency says it's safe. Go one step at a time: plug LAN 1 back in, update through the hub, check **System health and Wi-Fi** and the [signs something may be wrong](#signs-something-may-be-wrong), then turn the public Wi-Fi back on. Any laptop that was online during the attack is checked or rebuilt before it rejoins.

### After an event

- Disable temporary operator accounts and change any password that was shared.
- Change the operators' Wi-Fi password.
- Wipe the **Server Message Backup USB** once the event is closed out: it holds every name and number.
- Clear out old records as your records policy says (System › **Clear out old records**).
- Note anything odd for the project team, even if it turned out to be nothing.

---

## Choosing a computer and system

**Early guidance.** This comes from published specs and the few stations running so far, not yet from measured
events. It will be replaced with real numbers as stations report them. Choose by what the station is for; the owner
decides what fits their mission.

### What the work really is
- **Most of the time, very light:** visitors open small pages, fill in forms and read the library. A small, quiet
  computer does this for many people at once. With a crowd, **the Wi-Fi access point runs out of room long before the
  processor does** (see [How many people it can serve](#how-many-people-it-can-serve)).
- **Now and then, heavy:** a few jobs use the processor hard for a while. A bigger processor only pays off if the
  station does these often or needs them fast:
  - copying websites and YouTube channels into the library (Make a ZIM);
  - the translator, and searching the whole library;
  - installing an update (programs are rebuilt);
  - later: radio monitoring (Recce) and speech to text.

### Which computer for which job
| Station is for | Suggested | Why | Watch for |
|---|---|---|---|
| Forms and messages carried by USB stick, no website (USB-stick-only kit) | **Raspberry Pi 5, 8 GB** | Small, low power, runs on a battery | Needs its cooler, the official power supply and a clock battery; see [Build: Raspberry Pi](#build-raspberry-pi) |
| A shelter or field site: website, forms, library, Wi-Fi for visitors | **A small mini PC with an Intel N150 and 16 GB** (the go-box build) | Plenty for serving pages to a crowd; sips power; the tested build | Buy one where the memory can be upgraded; a version with memory soldered in can never grow |
| Several of the same kind | **The same model for all of them** | One tested install, one boot stick, and a spare that swaps in without surprises | Mixing models means each one is tested on its own |
| Copying websites and video often, the translator in daily use, or taking work off other stations | **A mid-range mini PC (for example 8 cores, AMD Ryzen 7 class) with 24–32 GB** | Heavy jobs finish several times faster | Draws several times the power of an N150; tested once before relying on it |
| A home or EOC station that is plugged in all the time | **Any of the above, or a small business desktop** (the QTH build) | Power isn't a worry | Heat in a closed cupboard; see [HEAT-AND-PERFORMANCE.md](HEAT-AND-PERFORMANCE.md) |

**Rules of thumb:**
- **Memory before processor:** 16 GB covers everything today. More memory helps more than a faster chip if you run
  the translator and copy websites at the same time.
- **Storage is set by the library:** the programs need little, but a full library (Wikipedia, maps, videos) needs
  hundreds of GB. Start with 500 GB; 1–2 TB if the library will be large.
- **Power at the site decides a lot:** on battery or solar, the smallest computer that does the job lasts longest.
- **Two network ports** are worth having when the station makes its own network and also connects to the internet;
  see [Two network ports: one in, one out](#two-network-ports-one-in-one-out).
- **The top-end chips** (large AI-class processors) cost much more and draw much more power for no gain here.

### Plan your station's network (when you have your own router)

For a station on a router you run yourself. A kit that is its own network has all this set up already; a small station with one access point needs only steps 1, 2 and 6. Fill in your own numbers, and keep the filled-in copy private.

**1. Give each kind of user a network of their own.** Leave room to add more later.

| Purpose | Your network | VLAN | Who may be on it |
|---|---|---|---|
| Server | ________ | ____ | the server only |
| Switch and management | ________ | ____ | the switch, access points and admins: the only network that reaches the server's command line (SSH) and the devices' own pages |
| Staff / Ops | ________ | ____ | operators' computers: the Manager and the internet |
| Shelter / public | ________ | ____ | everyone: the station's pages only |
| Wi-Fi calling (optional) | ________ | ____ | phones: calls through the internet, and the station's pages |

**2. Keep the public on the station's pages.** On your router, let the shelter network reach the server on ports **80, 443 and 53 only**, and block everything else, the internet included. Check it from a phone on that network: the station's pages open; SSH, file sharing and the router's page don't.

**3. Write down each switch port:** what is plugged in, its untagged VLAN (PVID), its tagged VLANs, and whether it gives power (PoE). A port for a shelter table is untagged on the shelter network and nothing else. An access point's port carries every Wi-Fi name's VLAN tagged. Label any port that must not be changed, such as one giving 24 V to an antenna.

**4. Staff computers go on Staff / Ops,** not on the management network.

**5. More sockets:** a plain (unmanaged) switch takes on the one network of the port it hangs from, so plug it into a shelter port for more shelter tables, or a staff port for more staff. Never mix the two on one plain switch. It gives no power. Two stations or devices that must find each other directly have to be on the same network: their link addresses don't cross a router.

**6. Save it.** Change every default password, and keep each device's settings file on Manager › Backups › **Network device settings** whenever you change it.

**Phones (optional).** Desk phones, or a free softphone program on a laptop, can call each other through a local phone system (PBX) with no internet. A cell phone's own **Wi-Fi Calling** is different: it needs the internet and the phone company.

### Two network ports: one in, one out
A computer with **two network (Ethernet) ports** can keep the two sides of the station apart:

- **LAN 1, in:** the internet, when there is any: Starlink, the EOC's network, or the house router. Nothing on it is
  needed for the station to work. When it's unplugged, the station carries on offline.
- **LAN 2, out:** the network this station gives to people. The access point and switch plug in here, and the station
  hands out the addresses itself, on separate networks for operators, the public Info Wi-Fi and the Calls + Info
  Wi-Fi (see [Build: go-box kit](#build-go-box-kit)).

**Why it helps:**
- **The station is the gatekeeper.** Everything between the public's Wi-Fi and the internet passes through the
  server's firewall. The Info Wi-Fi has no internet at all. Visitors can't reach the Starlink dish's or the EOC
  network's own setup pages, or the other computers there.
- **Internet can come and go.** Starlink dropping out, or the cable being moved to another building, doesn't change
  anything on LAN 2. Phones keep their addresses and the pages keep working.
- **No fight with someone else's router.** The station hands out addresses only on LAN 2. On one port, a station that
  is the network would also hand them out on the EOC's or house network and fight its router (that's why
  [The station can't be reached](#the-station-cant-be-reached) warns never to plug a kit that is the network into a home router).
  With two ports, LAN 1 just asks for an address like any other computer.
- **Each side gets the whole port.** Internet traffic and the visitors' traffic aren't squeezed through one cable.
- **Easy for volunteers.** Label the ports: "LAN 1: INTERNET IN (optional)" and "LAN 2: TO THE SWITCH". Swapping them
  is the one mistake to guard against.

**When one port is enough:**
- The station sits on a network that already does all this: the QTH, where a UniFi gateway runs the Wi-Fi
  networks and the firewall, or an EOC network with its own access points.
- A USB-stick-only kit (Raspberry Pi), plugged into a router or switch. Making the Pi itself the network isn't
  offered yet.
- A Pi or mini PC using **Wi-Fi for phones** (setup's network step, choice 1): the cable stays on the router and the
  computer's own Wi-Fi is the public's.

**Getting a second port:**
- Buy one with two built in: the go-box build's mini PC (Beelink S13) has two, and many small "firewall" mini PCs have
  2 to 4.
- Most used business mini PCs (for example the OptiPlex Micro) and the Raspberry Pi have one. A **USB 3 gigabit
  network adapter** adds the second (use a blue USB 3 port). Use it as LAN 1, the internet side, and keep the built-in
  port for LAN 2, the side the station can't do without. It hasn't been tested yet as a kit's second port: test it
  before an event.
- The computer's own Wi-Fi is not a second port for this. On the go-box build it's taken out on purpose (see
  [Build: go-box kit](#build-go-box-kit)).

### Already have a computer?
Check it against the table above before buying anything:
1. **Memory:** 16 GB or more is enough for everything today; 8 GB suits a USB-stick-only kit.
2. **Storage:** 500 GB or more, or room to add a drive for the library. The system drive (where Ubuntu is) also needs **40 GB free** while the station makes its install files for a new server (see [Install sticks](#install-sticks)); on a Pi, use an SSD rather than a small card.
3. **Network ports:** count the network sockets on the back. Two, if the station will be the network and also have
   internet; one is fine on an existing network (see above), or add a USB adapter.
4. **Power:** what the site has. On battery or solar, a mini PC that takes 12 V (the go-box build) or a Pi lasts
   longest. A business mini PC usually needs a 19.5 V supply (a 12 V to 19.5 V converter in the field).
5. **System:** it must run one of the systems below. Ubuntu 26.04 LTS is the default.

### Which operating system
| System | Status | Choose it when |
|---|---|---|
| **Ubuntu 26.04 LTS** (Server or Desktop) | **Fully supported**; what the project's own stations run | Any mini PC or desktop. The default choice. |
| **Raspberry Pi OS / Debian 13, 64-bit** | **Being tested** | A Raspberry Pi, or when your group already standardizes on Debian. 32-bit systems won't work. |
| **Windows** | Not a server system here | Fine on the radio operator's laptop (Winlink Express) and for reading the station from a browser. The station itself runs Ubuntu or Debian. |

Setup names the system it found and says whether it is fully supported or being tested.

---

## How many people it can serve

Short version (the details, measurements and sources are in [HEAT-AND-PERFORMANCE.md](HEAT-AND-PERFORMANCE.md)):

| | Go-box kit (Intel N150, 1 access point) | QTH (Intel i5-6500T, 1–2 access points) |
|---|---|---|
| Reading pages and sending messages comfortably | **50–100 people** | **100–200 people** |
| Connected at once (many idle) | 200–300 | 400+ |
| Translating at the same moment | 2–4 | a few |

**What runs out first:**
1. **Wi-Fi airtime** on the access point: by far the first.
2. The translator and library search (processor).
3. Memory (16 GB is enough for everything today).

The drive (830 MB/s measured) and the web server are not the limit.

**To serve more:**
1. Add a **second access point** (biggest gain).
2. Use **wired places** for kiosks and agencies.
3. Keep **video off the public Wi-Fi** at busy events.
4. A **faster processor** (Intel N305 or Core i5/i7) only helps translating, search and speech to text.

**Example setup: a Winlink operator on site and wired kiosks.** A dumb switch (a plain, unmanaged one) cabled
to the station's network gives kiosk laptops a wired place: each opens the shelter page in its web browser, so
evacuees without a phone can fill out a form and press Send, and the kiosks take no Wi-Fi airtime.

![Example setup: a Winlink operator on site, Wi-Fi for the public, and wired kiosk laptops on a dumb switch](images/guide/setup-wired-kiosks.png)

The picture is simplified: on a server with one network port, the switch and the Wi-Fi access point both plug
into the station's router or a switch, not the server itself.

**Planned setups (not tested yet).** Two ideas still to try; they may change or not work as drawn.

*Any PC as the server, from a boot stick:* a spare desktop or mini PC starts from the boot stick and runs the
whole server from memory, with nothing installed on it, and a Wi-Fi access point for phones.

![Planned: any PC as the server, from a boot stick, with a Wi-Fi access point](images/guide/setup-planned-any-pc.png)

*The server on the AREDN mesh:* the server sits off site; the shelter reaches its pages and message forms over
amateur radio mesh links. Still being worked out: privacy for messages, since Part 97 allows no encryption, so
anyone on the mesh could read one.

![Planned: the server off site on the AREDN mesh, the shelter's laptops reaching it over RF](images/guide/setup-planned-aredn-mesh.png)

All the setup pictures are also in one printable file: [KJ6TTN-shelter-server-setups.pdf](KJ6TTN-shelter-server-setups.pdf).

**Heat:** both servers run warm (about 70 °C seen). The N150 limit is 105 °C and the i5-6500T's about 100 °C. What's normal, causes and fixes: [HEAT-AND-PERFORMANCE.md](HEAT-AND-PERFORMANCE.md).

---

## Build: QTH station

![QTH wiring](images/builds/qth-wiring.svg)

The full station: a UniFi gateway does the Wi-Fi networks and firewall. The AREDN side (mesh, phones, Winlink gateway) is kept apart from the internet.

| Network (UniFi) | Range | For |
|---|---|---|
| Server network | 192.168.208.0/24 | the server (.83 = kj6ttn.com) |
| Switch network | 192.168.209.0/24 | switches, access points, trusted laptops |
| KJ6TTN Ops (Wi-Fi + AGENCY port) | 192.168.210.0/24 | operators, served agencies, the Winlink gateway's internet side |
| AREDN Gateway | 192.168.211.0/24 | the AREDN node's WAN |
| KJ6TTN Info (no internet) | 192.168.212.0/22 | the public: server only, welcome pop-up |
| KJ6TTN WiFi Calling Only | 192.168.216.0/22 | the public: Wi-Fi calling only |
| AREDN mesh (node LAN) | 10.10.69.128/27 | phones, PBX, Winlink gateway, ham computers; no internet |

**Particular to this build:**
- **Power:** mains, plus a battery for the kit gear.
- **PoE:**
  - EdgeSwitch #1 ports 6–8 are 24 V passive for the LiteBeams. **Never change PoE on those ports**: the wrong setting can damage the radios.
  - The access points take 802.3at from EdgeSwitch #2.
- **No internet:**
  - the information side, the library, forms and the mesh keep working;
  - Wi-Fi calling and Winlink over the internet (CMS) stop;
  - radio Winlink (VARA, packet) keeps going through the gateway's radios.
- **Optional:** the weather station (WeeWX, Davis Vantage Pro2), the NOAA dongle, Wi-Fi calling.
- **Heat:** the OptiPlex 7040 Micro runs warm at rest (about 73 °C). Clean the fan and heatsink (see HEAT-AND-PERFORMANCE.md).
- **Details:** `network-inventory.md` in the project notes (private; holds real addresses).

## Build: go-box kit

![Go-box wiring](images/builds/kit-wiring.svg)

The portable version: one mini PC, one PoE switch, one access point, all on 12 V. It hands out its own addresses and runs its own Wi-Fi, so it works with **nothing on the internet port**.

![Kit networks](images/builds/kit-networks.svg)

**Particular to this build:**
- **No radios in the computer:** the mini PC's own Wi-Fi/Bluetooth card is taken out, so no radio can be turned
  back on in an attack (people connect through the access point). Steps and photos: [KIT-BUILD.md](KIT-BUILD.md),
  Step 1a. The health check shows "radios: no Wi-Fi or Bluetooth hardware" and warns if one appears.
- **Power:**
  - 12 V battery through Anderson Powerpoles (ARES/RACES layout).
  - Mini PC: 12 V 3 A with a 3 A fuse (about 1 A normal).
  - Switch: 12–48 V DC in; its PoE comes out of this feed (the U7 Pro Outdoor can draw up to 21 W).
  - Plan for **24 hours on battery**: measure the total draw at the fair.
- **PoE:**
  - The kit switch gives 802.3at (30 W per port) at full power on 12 V.
  - It **can't** power 24 V passive radios (Rocket, LiteBeam): use the hAP ac3's port 5 (fed 24 V) or an injector.
- **Network:**
  - LAN 1: whatever internet there is.
  - LAN 2: the kit network, four networks on VLANs through the unmanaged switch, using **the same numbers as the QTH** (server 192.168.208.83, Ops 192.168.210.x, Info 192.168.212.x, Calling 192.168.216.x).
  - Wi-Fi names (different from the QTH's): **KJ6TTN GoBox Info (no internet)**, **KJ6TTN GoBox Calls Only + Info**, **KJ6TTN GoBox Ops**. Setup and the access point steps: [KIT-NETWORK.md](KIT-NETWORK.md).
  - **Known limit: plugging the kit into the QTH for internet.**
    - Use a QTH Switch-network port (192.168.209.x, e.g. EdgeSwitch #2 port 3). That works with no clash.
    - While connected, the kit can't reach the QTH's own server: both are 192.168.208.83. Use the USB seed drive to copy the library.
    - A work-around is planned after the street fair (details in KIT-NETWORK.md).
- **Not on the kit:** the weather station page, the QTH's certificate (the kit makes its own), saved messages, passwords.
- **Heat:** the Mini S13 is small; a stand and an open lid in use help. See HEAT-AND-PERFORMANCE.md.
- **Build log** with every step and photo reference: [KIT-BUILD.md](KIT-BUILD.md).

## Build: Raspberry Pi

A Raspberry Pi 5 (8 GB), or a Pi 4 with 8 GB, can be a kit. Setup asks "What kind of kit is this?": **1** USB stick only (forms and messages; the usual choice on a Pi) or **2** full kit (everything; slower on a Pi). See [USB-stick-only kit](#usb-stick-only-kit-raspberry-pi) for what it shows.

Keep in mind: the Pi's built-in Wi-Fi serves only a handful of phones, and the full library (1.5 TB) and the translator want more power and storage, so the go-box uses a mini PC.

Parts, steps and limits: [PI-EDITION.md](PI-EDITION.md). Install from a PC stick: [INSTALL-PC-STICK.md](INSTALL-PC-STICK.md); on Windows: [INSTALL-WINDOWS.md](INSTALL-WINDOWS.md).

## Build: personal edition (one computer)

**Purpose:** the offline resources on your own laptop (Windows, Mac or Linux), for you alone: the library, the info pages, the Recovery Kit and the shared files, in your browser at `http://127.0.0.1:8400/`. No other device can open it.

- **Nothing installed:** unzip the personal edition's zip file (for example `KJ6TTN-Personal-20261021.zip`) into a folder or onto a USB drive.
- **The data can be on a big external drive.** It is found again whatever letter or name the drive gets.
- **Fill or update it:** double-click "Get or update the library", with a code from a station's Manager (System → Share with a new server) while on the station's network. Pick the shelves that fit the disk. Copies carry on where they stopped, and later runs copy only what changed.
- **Use it:** double-click "Start". The browser opens; leave the small window open.
- **Not included:** messages, Winlink, the weather radio, the translator and the Manager (they need a station).
- **Not tested** on real Windows and Mac computers yet (built 21 Oct 2026).

**Under the hood:** [personal/README.md](../personal/README.md): one small program for 6 systems, which runs Kiwix's own kiwix-serve per shelf behind its own web server on 127.0.0.1.

## Installing

**An Intel Mac as the server (being tested, 22 Nov 2026).** An Intel Mac from 2012 to 2017 can run the server with Ubuntu Server on it (on an external SSD to keep macOS). Start the Ubuntu stick by holding **Option** at power-on, then install as on a PC; setup sees the Mac and offers the Mac changes (lid, fans, T2 kernel). Step by step: [INSTALL-UBUNTU.md, part H](INSTALL-UBUNTU.md#h-an-intel-mac-as-the-server-being-tested-22-nov-2026). macOS itself can't run the server (its helpers need Ubuntu), and Apple-chip Macs aren't covered.

### Build a new server in the field (no internet)

Full steps with pictures for every screen are in the install guide (Installing the server, step by step): **part I** (no internet, from a running station) and **part J** (from a sealed kit, during a cyber attack). This section is the short version.

For making another server at a shelter or EOC from a server that is already running there (a go box or the Trailer), with no internet at all. **First real run: 22 and 23 Dec 2026**, the Trailer's Beelink Mini S, from a PC install stick made by the QTH, with the library copied from the go box. It worked. The problems found then are in the table at the end of this section; most are fixed in 2026.12.24, and each row says so. The whole run in one pass, as written here, is still to be tested on real hardware.

**Two ways.** The **stick** is the safest: it carries everything. Usually the stick is made at a server that is already running there (a sealed spare in the kit is a bonus). **From the other server over a cable** works too, if the other server has its install files (its **Install sticks** card shows both as ready).

**Before you leave the QTH (with the internet).** In the field none of this can be made:

1. **Update the station you take to 2026.12.24 or later first, then check its install files are ready for that same version** (after an update it makes them again): Manager → System → **Install sticks** shows the **PC install stick** and **Pi install stick** with their size and fingerprint. Since 2026.12.13.1 every station makes them by itself while it has internet, after each update (the PC and Pi sets of programs, Docker and the helpers for each, its site settings without passwords, and the Ubuntu installer files). Nothing to type. It takes about 1 to 3 hours on a PC and several hours on a Raspberry Pi, in the background; **Get it now** on the card starts it at once. The card shows each step while it works.
2. A station that couldn't make them (no internet at home, too little room) gets them with **Copy from another station** (Manager → Offline Resources, Recovery Kit ticked) from one that has them. **A station with no internet can't make install sticks itself**, ever: the new server gets them from the running one by itself with the copy below, when both run the same version.
3. Pack **two USB sticks**: one of 32 GB or more, formatted **exFAT** (FAT32 can't hold the big files), for the KJ6TTN install stick, and a second one of 8 GB or more for the Ubuntu installer. Label them so they don't get mixed up. Also a Windows laptop (for Rufus) and a phone to read the time from.
4. The new computer: Intel or AMD, 4 GB of memory or more (8 GB for a full kit), with a wired network port; or a Raspberry Pi 5 with its card, the official 27 W power supply, and a laptop to write the card (Raspberry Pi Imager is in the Recovery Kit).

**Way 1: an install stick.** There are **two USB sticks**, with different jobs:

- **Stick 1, the KJ6TTN install stick:** made **at the running server**. It carries the server itself.
- **Stick 2, the Ubuntu installer:** made **on the laptop** with Rufus. It installs Ubuntu on the new computer.

1. **Stick 1, at the running server.** Plug the exFAT stick into the server. Manager → **System** → card **Install sticks (new server, no internet)** → **Make the PC install stick** (Intel or AMD) or **Make the Pi install stick**, on the line for that stick. The card names it KJ6TTN, copies the files straight onto it, and reads every file back from the stick. Nothing goes to the laptop. Wait for "every file was read back from the stick and matches", then safely remove it. The card may not move on by itself while it works: reload the page (Shift+F5) to see how far it has got. (No server running? A laptop can take the same folder from the Recovery Kit: `9-rebuild-this-server/Install_on_each_device/PC or laptop (Intel or AMD)/2 - Add contents to USB drive`, or for a Pi `Raspberry Pi 5/3 - Add contents to USB drive`.)
2. **Then a different card, on the laptop.** With the laptop on the server's network, open the Manager → **Offline Resources** → card **Download Ready Operating Systems**. Download **two files into the laptop's Downloads folder**: the **Ubuntu Server** `.iso` (Operating systems → Ubuntu Server (LTS)) and **Rufus** (Rescue and USB tools → Rufus → Download (2)).
   - **Which Rufus:** take the file whose name ends in **`p.exe`** (for example `rufus-4.16p.exe`): the **portable** one. It runs straight from Downloads with nothing to install, so it suits a borrowed or shared laptop. The other file is the standard version of the same program.
   - Both files are for ordinary Windows laptops (**x64**). A Windows laptop with an **ARM** processor (Snapdragon) needs Rufus's ARM64 build, which the kit doesn't hold: use another laptop. Rufus is Windows only: on a Mac or Linux laptop use **balenaEtcher** from the same group.
3. **Stick 2, on the laptop.** Plug the second stick into the laptop. Run Rufus, choose the stick, **SELECT** the `.iso` from Downloads and press **START**. Its questions, in order: Windows "allow this app to make changes": **Yes**. **ISOHybrid image detected**: keep **ISO Image mode**, OK. **Download required** (Rufus offers to fetch GRUB start-up files that match the image; on 22 Dec it named GRUB 2.14 and 2.16): **Yes** with internet, **No** without; both work. **ALL DATA ON DEVICE … WILL BE DESTROYED**: read the name and size: it must be stick 2, **not KJ6TTN**. Then wait for **READY**: about **3 to 5 minutes** (4 min 06 s for a 32 GB stick, 22 Dec). In File Explorer the finished stick is called **Ubuntu-Server 26.04.1 LTS amd64**: a quick check it worked. Pictures of each screen: install guide, part B.
4. **Install Ubuntu Server** on the new computer from stick 2. On a Beelink, press **F7 the moment the Beelink logo appears** (it waits only about 1 second) and pick the USB line. Missed it and Windows first-time setup came up? See the install guide, part C2 (holding the power button only brings setup back). With no network, choose **Continue without network**. This erases its disk (the screens and what to answer: install guide, part D). With no cable at all, the installer's first start and Ubuntu's first start each show "Wait for Network to be Online" counting up to **2 minutes**, then FAILED: that is harmless. The offline install itself takes about 2 minutes.
5. **Sign in, plug in stick 1 (KJ6TTN), and type:** `sudo mount -L KJ6TTN /mnt` then `bash /mnt/KJ6TTN-PC-INSTALL/install.sh`. If it says `can't find LABEL=KJ6TTN`, wait about 5 seconds (the stick may not be ready yet) and type it again; then see `lsblk` in the install-stick guide.
6. **Check the clock:** the PC install stick shows the computer's time and asks **Is that the time now?** Look at a phone: press **Enter** if it is right, or type the phone's time (like `20:12`) and it is set for you. A new computer's clock can be hours off (the Trailer's was 7 hours ahead: the factory Windows keeps the clock in local time). If the clock is *earlier* than the day the stick was made, it stops instead and shows the one line to type; then run it again. (A Pi asks for the time at its own first start, not here.) Later, the Manager's **Kit clock** card does the same: tick the box, then **Set the server clock to this device's time**.

Steps 4 and 5 in detail: [INSTALL-PC-STICK.md](INSTALL-PC-STICK.md).

**A Raspberry Pi instead:** write its card from `Raspberry Pi 5/1 - Write to SD card`, add the files from `2 - Add contents to SD card`, and start the Pi. Signed in, plug in the Pi install stick and type `install-server`. Setup's answers are printed on the stick (START-HERE.txt).

**Way 2: from the other server over a cable.** Plug the new computer into the running server's **kit network** (or the same home network), where it is handed an address: a computer with only Ubuntu on it has no link address yet. Make a **Share with a new server** code there (Manager → System; *Shelter-friendly only* is enough to build the server, *Everything* also lets it copy the Recovery Kit afterwards), then on the new computer type: `bash get-server.sh --from <its address>` and the code. When setup asks **Other station's address**, type the same address: Docker and the helpers come from it, and later in setup the server's programs too (about 5 GB). (From 2026.12.23 only, setup didn't fetch the programs and stopped at "No image copies here": use the stick, or a station on 2026.12.24.) Before you answer **y** to **Make this the network now?**, unplug the new computer from the running server's kit network: two kits on one switch confuse each other. Once the new server is set up, later copies use the link addresses ([Connecting two stations](#connecting-two-stations-no-internet-needed)). (`get-server.sh` itself comes from the Recovery Kit page: `9-rebuild-this-server/Install_a_new_server`.)

**Setup's answers in the field** (the full list: [the setup questions](#install-over-the-internet-raspberry-pi-or-pc), step 4):

- **Is this computer on unmetered internet right now?** **n** with no cable. Everything that needs the internet is then skipped (Ubuntu updates, the hub, the website's certificate).
- **Turn on find-by-name?** **y**. With the install stick the helper is already there ("Already on"), so it works with no internet.
- **Storage:** a new, empty second drive: type **ERASE** (it formats only that drive; see the setup questions). A drive set up before (label `kitdata`) is reused without asking. Setup then moves the data folder onto the drive by itself; it asks first only if that folder already holds more than 50 GB.
- **Content: where from?** Press **Enter** (skip), then copy the library later with the Manager's **Copy from another station** card. **1** copies from a seed drive now, if you brought one. (Before 2026.12.23 there was also a choice 2, over the network, and Enter meant 1 whenever a USB stick was plugged in: on those versions type **3**.)
- **What kind of kit is this?** **2** for a full kit (library, File Browser, translator, Pat); **1** (on screen "USB stick only") for messaging only. The library copy below is for a full kit; a messaging-only kit has no library.
- **Make this the network now?** First read the two lines above it: **LAN 1** (your internet: a home router, Starlink, an EOC network; the internet cable always goes in this port) and **LAN 2** (the kit's switch and access point) must be two **different** ports (setup makes sure since 2026.12.23). After **y** setup says it is applying the settings, then the screen can stay **still for up to about 2 minutes**: don't press any keys (a stray Enter answers the next question). If PuTTY drops, sign in again after a minute and run `bash setup/setup.sh network` in `~/docker/auxcomm`: it's safe to run twice.

**After setup: copy everything from the running server, step by step** (a full kit; no internet; nothing typed at the server itself)

1. **Cables.** Plug three cables into one plain (dumb) switch: the new station's **LAN 1**, the running station's **LAN 1**, and your laptop. No router, and nothing from either kit's LAN 2. Turn the laptop's Wi-Fi off. The laptop gives itself an address after about a minute.
2. **Open the new station's Manager** on the laptop: `https://<new station's name>.local/forms/login`. If the name doesn't open, use its link address: `https://169.254.…/forms/login` (in the list of network ports setup shows at the end, on the LAN 1 line; `ip -br a` at its screen shows it again). The browser warns about the certificate: **Advanced**, then go on.
3. **At the running station's Manager** (in another tab, by *its* name or link address): **System** → **Share with a new server** → set **Shares** to **Everything (our own stations)** → **Make a code**. Write down the code and the link address on that card. The usual choice, *Shelter-friendly only*, leaves out the Recovery Kit, so the new station would get no install sticks. Use *Everything* only for your own stations.
4. **At the new station:** **Offline Resources** → **Copy from another station**. Type the running station's link address and the code, and press **Look** (up to a few minutes the first time).
5. When the list shows, tick **Everything not here yet**. (Tick it after Look, not before.) When both stations run the same version, the row `9-rebuild-this-server` has a green note, "The other station has the install sticks for …, the same version as this one", and is ticked with the rest. A grey note there means the versions differ or that station's set isn't complete: see the table below.
6. Read the **room line**. If it says **Too much: untick some**, untick shelves until it fits; leave the Recovery Kit rows ticked. Press **Copy**. Plan on about 2½ to 3 hours for each TB. You can close the page; it carries on.
7. **Check the result:** a green line, "Copied … from …". Yellow means some files didn't arrive: press **Copy** again.
8. **Look at the System tab:** the red problem list is empty, and the **Network ports** card says **OK**. The **Install sticks** card shows the PC and Pi sets for this version, so this station can make the stick for the next one.
9. **Stop the code** on the running station (Share card, **Stop**), then unplug the copy cables. There is nothing to switch back on either kit.

More about each step: [Connecting two stations](#connecting-two-stations-no-internet-needed) and [Copy from another station, step by step](#copy-from-another-station-step-by-step).

**Then, in order:** sign out of the server and in again and run the health check; set up the switch and access point ([Set up the kit's switch and access point in the field](#set-up-the-kits-switch-and-access-point-in-the-field)); then on the Manager set **This site** and the shelter's own information, and clear anything that came over from the other station (below).

**Where it can get stuck, and what to do:**

| It says, or you see | Why | Do this |
|---|---|---|
| The clock is wrong (it stops) | the computer's clock is earlier than the day the stick was made. (A clock that is only some hours off doesn't stop it: the PC stick asks for the time instead.) | Type the line it shows with the time from a phone, then run `install.sh` again. On a Pi the line starts a short question instead. |
| `9-rebuild-this-server` has a grey note and isn't ticked | the two stations run different versions, or the running one hasn't finished its install sticks | The library still copies. The new station makes its own install sticks once it has internet; or bring both to the same version and press **Look** again. |
| `9-rebuild-this-server` isn't in the list at all | the code was made as *Shelter-friendly only* | Make a new code with **Shares: Everything**, and press **Look** again with it. |
| "No image copies here and no unmetered internet" (a build over a cable) | the programs didn't come from the other station: the code ran out or was stopped, the cable is out, or this is 2026.12.23 | Check the cable and make a new code. Type `SHARE_CODE=<the code> bash setup/setup.sh start` in `~/docker/auxcomm`: it carries on. On 2026.12.23 use an install stick. |
| Station ... has no install packages for this computer | the station hasn't made its install files yet, or the Recovery Kit copy is older | Use the stick, or let that station make them while it has internet (Install sticks card, Get it now). |
| this stick is for an Intel or AMD computer | the computer is a Pi | Make the **Pi install stick** instead (same card). |
| FAT32 ... cannot hold files over 4 GB | the stick is FAT32 | Format it exFAT on a laptop, plug it in again. |
| The Wi-Fi needs hostapd ... Could not install them | the helpers are missing (from a cable install from a station with no install files yet) | The phones' Wi-Fi can wait: use a separate access point, or run `bash setup/setup.sh network` again once a stick is made. |
| The browser warns about the certificate | offline, the server makes its own | Expected. Press **Advanced**, then go on. |
| No translator voices | they weren't copied yet | On the new station's **Copy from another station** card, press **Look**, tick **Translator voices and models**, then **Copy**. Either kind of code offers them. |
| `LAN 1 (enp1s0) … LAN 2 (enp1s0)`: the same port twice | with no internet cable, setup's guess of the ports went wrong (2026.12.22-test only; fixed in 2026.12.23) | Answer **n**. Then name them: `SETUP_LAN1=enp1s0 SETUP_LAN2=enp2s0 bash setup/setup.sh network` (LAN 1 is the one for the internet cable; `ip -br link` lists the ports). |
| **Copy from another station** says "couldn't reach the other station … timed out", although `ping` works | a new station with no internet had only its link address in a form the copy couldn't use (2026.12.23 and older; fixed in 2026.12.24: the address is set up so the copy can use it, within a minute of the update) | Update the station (from another station: see [Keeping the station up to date](#keeping-the-station-up-to-date)). On 2026.12.23 and older: `python3 setup/pull-data.py --from <the other station's link address> --parts library,filebrowser,recovery-kit` in `~/docker/auxcomm`. |
| `https://<name>.local` says the site can't be reached (ERR_SSL_UNRECOGNIZED_NAME_ALERT), or Staff sign-in jumps to kj6ttn.com | the station's web server settings came from an older copy (2026.12.22-test; since 2026.12.24 a kit makes them again from its own version by itself, once, after the update) | Wait for the update to settle (up to an hour), or sign in by number: `https://<link address or number>/forms/login`. If a laptop has cables to **two kits**, see the row below. |
| The Copy card's room line counts the system drive, although a data drive was set up | the data folder stayed on the system drive (2026.12.23 and older) | Since 2026.12.24 setup moves it onto the data drive by itself (copy, check, switch) and removes the old copy after its health check. On an older station: `bash setup/setup.sh storage` once does the same. |
| The kit network never starts; the Manager says a network port **is missing** (`lspci` lists one Intel I226-V where there are two) | one network port has dropped off the computer (seen once on the Trailer, 24 Dec 2026) | Shut down, **unplug the power for 30 seconds**, start again: a plain restart isn't enough. If it keeps happening, the port has failed: tell the seller. Setup and **Apply the kit network again** refuse to change the network while a port is missing. |
| LAN 1 has a cable in (your internet) but no address; the Manager or health check says so | an offline install left LAN 1 without asking for an address (2026.12.23 and older), or the router at the other end is off | Since 2026.12.24 LAN 1 always asks. A kit set up before that gets it by itself after the update (or press Manager › System › Network ports › **Apply the kit network again**). If the Manager says nothing answers on LAN 1: check the router or Starlink is on. |
| Phones and the access point stop answering soon after LAN 1 is plugged in somewhere; the Manager says "LAN 1 got … one of this kit's own numbers" | LAN 1 is on the QTH's own network or another kit's switch: both sides use the same numbers | Unplug LAN 1. Plug it into your internet (a home router, Starlink, an EOC network) or leave it empty. A QTH Switch-network port is fine. |
| The Manager says "a router is handing out addresses on the kit's port" | the internet cable is in the kit port (LAN 2) instead of LAN 1 | Move the internet cable to **LAN 1** (the Network ports card names the port). Until then the kit may hand out addresses on that network too. |
| On a laptop, `https://<station>.local` opens the **other** station, or a page says "This is kj6ttn-gobox, not kj6ttn-trailer" | the laptop has cables to **two kits**: both use the same numbers (192.168.223.1) | One kit cable on the laptop at a time. To reach two stations at once, use their link addresses over LAN 1 (each station's Share card or Network ports card shows it). |
| The laptop shows the **welcome page** instead of the Manager | it joined the public Wi-Fi (Info or Calls + Info) | Operators use the **Ops** Wi-Fi, or a cable in the switch's **service port** (the devices network). Never the public Wi-Fi names. |
| The Updates card shows no Install now, only a few lines | there is no newer version, or the station couldn't ask (the card says which) | With internet: press **Check now**. A station older than the release after 2026.12.25 still needs a join code (**Hub** card) for this one update. With none: **Update from another station** (Updates card), or an install stick and `update-server`. |
| An agency form says "Error saving check-in to server" or "Error saving form to server" | versions from 24 November 2026 up to 2026.12.27.2 refused every served agency form (nothing was saved). Public messages were not affected | Update this station, then fill in the form again |
| **Open Pat's mailbox** ends at "Page not found" | 2026.12.27.2 and older; messages still go out | Update this station (a kit takes the fix within about an hour after the update) |
| "Page /filebrowser/ fails (404)" on the System tab after an update | the web server still uses the programs' old inside addresses (2026.12.27.2 and older) | Type once: `docker exec nginx nginx -s reload`, or restart the server. Later versions do it by themselves |
| A collected agency form says To: FORMSERVER, not the address the person typed | 2026.12.27.4 and older | Look at the form in the Manager: **Sent Messages**, open it as it was filled in. Later versions keep the typed address in the form |
| After the served agency sign-in, the website's front page opens, not the forms | 2026.12.27.2 and older; the sign-in did work | Press **Served agency forms** in the menu again. Fixed in later versions |
| A visitor sees "We could not send your message just now" | Pat refused the message or isn't running. Sent Messages and Message numbers show Pat's own reason. "missing forminstance key" is an older release with Pat 1.1.0: update this station | Until it is fixed: General › **Send messages by** › **USB stick**. Then open the message's **Edit** and send it again |
| Updated, but the restart after it didn't happen | the update could not ask for it; the Updates card says why | Restart from the Restart card. Type `bash setup/setup.sh host` once at the server if it says it may not write in the restart folder |
| Install now stops at once: "can't read this station's hub key" | the Manager saved the key as root when the station joined (2026.12.23 and older) | Since 2026.12.24 the station puts it right by itself at its next start. On an older version, type once: `sudo chown kj6ttn ~/docker/auxcomm/data/forms/submissions/manager/hub/station.key`. |
| Health check: many FAIL lines "kiwix-shelf-…: keeps restarting", and the Manager shows many "system problems" (older versions; since 2026.12.25.1 an empty shelf waits for its first book, and the Manager shows one yellow line) | no library books yet (content was skipped): each empty shelf stops and starts again | Expected until books are copied. They go away once the library is in. |
| After **Make this the network now? y** the screen stands still | the network is being changed (since 2026.12.24 setup says so first; before that the screen just went blank) | Wait up to about 2 minutes without pressing keys. Still blank after 5 minutes: open a second PuTTY session to the link address and run the health check. |
| Download Ready Operating Systems shows many items **with a problem**, each "A problem in the Recovery Kit program itself (being fixed)", and under **more**: `Temporary failure in name resolution` | the station has no internet, so it can't check the makers' sites for newer copies; the copied files are still there (2026.12.22-test; later versions show a grey **Can't check now** instead) | Nothing to do: the files work (press **Open the kit** to see them). It clears once the station has internet. |
| Red banner on the Kit clock card "the clock went back" stays after you set the clock right | the station remembered the latest time it saw while the clock was fast (2026.12.22-test; fixed in later versions: setting or accepting the time clears it) | On 2026.12.22-test: harmless; it clears by itself once real time passes the old reading (as many hours as the clock was ahead). |
| The home page shows **another station's event** and news posts | the station was set up from another station's site settings, which held its event (before 2026.12.25.1; a new station now starts with none) | Manager → Shelter Feed: press **End this event…**, and set **This site** on the General tab, before the station goes out. |
| Boot sticks card: "no boot stick image for this version" right after a copy | the card looked before the copy finished | Press **Look for sticks** (or reload the page): the image that came with the copy shows. |

### Set up the kit's switch and access point in the field

Done for the first time on the Trailer, offline, on 23 Dec 2026 (a Linovision POE-SWR612GM-Solar managed PoE switch and a UniFi U7 Pro Outdoor). Each step below says **what you are trying to do** (for any make), then **what we did** on our kit. More detail on the networks: [KIT-NETWORK.md](KIT-NETWORK.md).

**What you are trying to do.** The server's **LAN 2** port sends four networks down **one cable**, kept apart by VLAN numbers:

| Network | VLAN | Addresses | Who uses it |
|---|---|---|---|
| devices | none (untagged, VLAN 1) | 192.168.223.x | the switch and the access point themselves; a service laptop |
| ops | 10 | 192.168.210.x | operators (password Wi-Fi, the ops switch port) |
| info | 20 | 192.168.212.x – 215.x | the public (open Wi-Fi, welcome pop-up, no internet) |
| calling | 30 | 192.168.216.x – 219.x | the public's Wi-Fi calling, plus the info pages |

```
 server LAN 2 ──one cable (1 untagged + 10, 20, 30 tagged)──► switch uplink
     switch ──► access point port (1 untagged + 10, 20, 30 tagged) ──► three Wi-Fi names, one per VLAN
     switch ──► ops port (VLAN 10 only) / info ports (VLAN 20) / phone ports (VLAN 30)
```

The **server** hands out every address on every network. The switch and the access point only pass the networks along: turn off any DHCP server, router mode or guest portal on them.

**With a plain (unmanaged) switch** there is nothing to set on the switch: it passes the tags through. Every wired port is then the devices network, so don't put public computers on it; the access point still puts each Wi-Fi name on its VLAN.

#### The managed switch

1. **First visit.** Find the switch's factory address and password on its label or manual (ours: `192.168.2.1`, admin / admin). Plug the laptop straight into a switch port and give the laptop's network port a fixed address in the same range (Windows: Settings → Network → Ethernet → IP assignment → Manual: for a switch at 192.168.2.1, use `192.168.2.5`, mask `255.255.255.0`; the DNS box needs something, anything works offline). Open the switch's address in the browser. **Set the laptop back to automatic** when you're done.
2. **Find the reset button first**, and change only the admin **password**. Never lower the admin account's level or "priority": on our switch, priority 1 locked the admin out of the web pages (they need 15), and only the front-panel **Reset** (hold 5 seconds with power on) got it back. Keep the new password in your password manager.
3. **Turn off cloud or remote management** if it is on (ours: Cloud Settings → MQTT Config, already Disabled).
4. **Make the VLANs** 10 (ops), 20 (info) and 30 (calling); keep 1 (ours: VLAN Config → VLAN ID).
5. **Set the ports** (ours: VLAN Config → Port Config, then Show VLAN to check):

   | Port | Mode | Native VLAN | Tagged | Untagged | Goes to |
   |---|---|---|---|---|---|
   | P1 | Hybrid | 1 | 10;20;30 | 1 | the access point |
   | P2 | Hybrid | 1 | 10;20;30 | 1 | spare, for a second access point |
   | P3 | Access | 10 | | | ops laptop |
   | P4–P6 | Access | 20 | | | info / public table |
   | P7–P8 | Access | 30 | | | phones |
   | Uplink 9 | Hybrid | 1 | 10;20;30 | 1 | the server's LAN 2 |
   | Uplink 10 | Access | 1 | | | service port (a laptop on the devices network) |

   Other makes call these "trunk" (tagged) and "access" (untagged), or mark each port T or U per VLAN; "native VLAN" is also called PVID.
6. **Give the switch an address on the devices network**, outside the server's pool: `192.168.223.2`, mask `255.255.255.0` (ours: System Config → IP Config → IPv4 Config, VLAN0001, Static). The page stops answering when you apply it: that's expected. Now plug **Uplink 9** into the server's **LAN 2** and the laptop into **Uplink 10**; the laptop gets a 192.168.223.x address from the server, and the switch answers at `http://192.168.223.2`. If the laptop says "Media disconnected", it's a cable: plug it in again.
7. **Save** to the startup configuration (ours: Save, top right).
8. **Back up the switch's settings** (ours: System Config → Management Config → HTTP → Download, Startup Config). The browser may block the `.cfg` file ("can harm your device"): open the download's **…** menu → **Keep**. Then add it on the Manager: Backups → Network device settings (the file holds the switch's passwords: keep it there, not in a shared folder).
9. **PoE.** Standard PoE (802.3af/at, about 54 V) is safe for anything made for it. **Never** set a port to *Force* or *Legacy* PoE: that pushes about 54 V into whatever is plugged in, and a **24 V passive radio** (AREDN dishes and the like) is destroyed by it. Those radios stay on their own 24 V switch or injectors. Set the switch's PoE budget to what its power supply can give (ours: only 70 W from 12 V).

#### The access point (UniFi)

The UniFi controller runs on the server (setup's network stage, answer **1** for UniFi and **y** to run the controller). A UniFi access point on its own (the phone app) can't put Wi-Fi names on VLANs; the controller can.

1. **Laptop on the devices network** (the switch's service port). Type the whole address **with `https://`**: `https://192.168.223.1:8443` (plain http gives "Bad Request – This combination of host and port requires TLS"). Certificate warning: Advanced → Continue.
2. **First visit:** name it (ours: "KJ6TTN Trailer"), choose the country you're operating in (it sets the legal channels and power), and accept the terms yourself. **Don't sign in with a UI account**: choose the local / advanced option so it stays offline, and make a local admin (keep the password in your password manager).
3. **Plug the access point into the switch's P1.** Its light: **steady white** = ready to adopt; **steady blue** = still adopted by another controller (a "new" one may be too). Blue: **factory-reset** it (hold its reset button 5 to 10 seconds with power on, until the light flashes; much longer puts it into recovery mode: unplug and try again) and wait for white. It then shows as ready to adopt: press **Adopt**. Ours went from Pending to **Online** in about 2 minutes.
4. **"Enable 6 GHz?"**: Cancel. Outdoors in the US, 6 GHz needs an online location check, and most evacuees' phones don't use it.
5. **Networks** (Settings → Networks → New): type **Third-party Gateway** / VLAN only (the server does the addresses): "Ops" VLAN **10**, "Info" VLAN **20**, "Calls" VLAN **30**. In each, **DHCP Guarding**: clear the address it suggests and add the server's address on that network (`192.168.210.1`, `192.168.212.1`, `192.168.216.1`).
6. **Wi-Fi names** (Settings → WiFi → Create; 32 characters at most), 2.4 + 5 GHz:
   - **"<station> Info"**: Open, network Info, **Client Device Isolation on**, Minimum Data Rate 12 Mbps.
   - **"<station> Calls + Info"**: Open, network Calls, isolation on, Minimum Data Rate 12 Mbps.
   - **"<station> Ops"**: WPA2/WPA3 with a strong password, network Ops, isolation off, Minimum Data Rate off.
   
   **Minimum Data Rate** is a floor, not a speed cap: it keeps very old or far-away devices from slowing everyone down. (A per-device cap is **WiFi Speed Limit**; leave it off.) Leave **Guest Hotspot / portal off**: the server's own welcome pop-up does that job. Busy places: 2.4 GHz at 20 MHz, 5 GHz at 40 MHz.
7. **Check:** a phone on **Info** gets a 192.168.212–215.x address and the welcome pop-up opens by itself; a laptop on **Ops** gets 192.168.210.x and the Manager opens. (Calls needs internet on LAN 1 to test Wi-Fi calling.)
8. **Back up the controller:** Settings → System → Backups → Download, then Manager → Backups → Network device settings.

**A UniFi device brought in from another site (in an emergency).** A device still adopted by another controller won't show as ready to adopt. Only use equipment you're allowed to use (the owner's say-so). If the old site's controller can be reached, **Forget / Remove** it there first. Otherwise **factory-reset** it (as in step 3): it loses its old settings and the kit's controller finds it by itself. Advanced: sign in to it with SSH (after a reset: `ui` / `ui` on current firmware, `ubnt` / `ubnt` on older units) and type `set-inform http://192.168.223.1:8080/inform`. Label it, and tell the owning site afterwards. Other makes: reset it, then adopt it with that make's own controller or app.

#### Other access points

What any access point must do for the kit: put each Wi-Fi name on its own VLAN (Info 20, Calls 30, Ops 10) and take its own address untagged; **no DHCP server, router/NAT mode or guest portal** on the access point; work with **no internet, cloud account or phone app**; client isolation on the two open names; standard PoE (or its own power supply).

1. **Is it a 24 V passive device** (old UniFi AC Lite/LR from before late 2016, TP-Link EAP110, MikroTik hAP, AREDN dishes)? Not on the kit switch.
2. **Does it need an app, a cloud account or internet to set up** (eero, Google/Nest Wifi, TP-Link Deco, Aruba Instant On, Meraki, EnGenius Cloud)? Don't use it on an offline kit.
3. **Can it put each Wi-Fi name on its own VLAN** in its own web page or our controller? Then set it up like the UniFi above: UniFi and TP-Link Omada (setup runs their controllers), or Ruckus Unleashed, Grandstream GWN, Netgear WAX (local mode), Cisco Business Wireless, MikroTik cAP, OpenWrt/GL.iNet, some ASUS models. Each one's catch: [ap/3-other-vlan.md](ap/3-other-vlan.md).
4. **Only one Wi-Fi name?** The switch port it is plugged into decides who it is for ([ap/4-basic.md](ap/4-basic.md)). On an ordinary kit port: **operators only**, with a password, because that network reaches the whole server. For the public: a managed switch port set to **untagged VLAN 20 only**, so its one name is the Info network with the welcome pop-up (not tried on a kit yet).

Watch for settings with misleading names: Omada's **Guest Network** box also blocks the server (leave it off or add a rule that allows the server); Ruckus **Gateway mode** and Netgear **NAT mode** must be off. Client isolation often works per radio, so check with two phones, one on 2.4 GHz and one on 5 GHz: they shouldn't reach each other.

### Install over the internet (Raspberry Pi or PC)

No code is needed. The steps here put **Stable** on a Raspberry Pi. For a PC, put Ubuntu on it with [INSTALL-UBUNTU.md](INSTALL-UBUNTU.md), then carry on at step 7. One line per step. Example: a Raspberry Pi 5 (8 GB) at home, on its network cable, with internet.

**What you need:** the Pi, a microSD card (32 GB or more), a laptop, and the Pi's power supply and network cable.

**Which Pi and parts.** What we have tested is marked **Tested**; the rest is our best judgement, **not tested** yet. Tell the project team what you used, and how it went.

| Part | Recommended | Minimum (not tested) | Notes |
|---|---|---|---|
| **The Pi** | Raspberry Pi 5, 8 GB (**Tested** 6 Nov 2026, USB-stick-only kit) | Pi 5 4 GB, or Pi 4 4 GB or 8 GB: USB-stick-only kit (setup's "What kind of kit?" = 1) | **Won't work:** Pi 3, Pi Zero / Zero 2, any Pi with 2 GB or less (not enough memory), or a 32-bit system. A Pi 4 is about half as fast (install about 40–60 minutes), has no clock chip, and can't run a UniFi controller. A Pi 5 16 GB works the same as 8 GB. |
| **System** | Ubuntu Server 26.04.1 (64-bit) (**Tested**) | Raspberry Pi OS Lite (64-bit) or Debian 13: **being tested** (see below) | Not Desktop, not 32-bit (see step 2). |
| **Card** | named-brand A2, U3, 64–256 GB (**Tested**: 256 GB SDXC) | 32 GB (64 GB to keep the boot stick image: it needs about 3 GB plus 10 GB kept free) | See *Which microSD card* below. A USB 3 SSD or an NVMe drive (Pi 5 M.2 HAT) is faster and lasts longer for data. |
| **Power** | the official Raspberry Pi **27 W USB-C** supply (5.1 V, 5 A) for a Pi 5; the official **15 W** (5.1 V, 3 A) for a Pi 4 | a good USB-C supply rated 5 V 3 A or more | A weaker supply works but Ubuntu warns "not capable of supplying 5A" and USB drives may not get enough power. **Tested 30 Oct:** a plain 12 V to 5 V converter froze the first start; the official supply started it at once. Running from a 12 V battery: a USB-C **PD** converter rated 27 W, tried with the Pi before any event. |
| **Cooling** | the official **Active Cooler** (fan and heat sink, clips on) or a case with a fan | none for a short test on a desk | **Tested:** the Pi ran at 70–82 °C during the install with no cooler. A Pi 5 slows itself down at 85 °C, so for a warm room, a closed box or long running, fit the cooler. |
| **Clock** | Pi 5: the official **RTC battery** in its BAT socket | none (the Pi sets its clock from the internet when it has it) | With no battery and no internet, the Pi's clock is wrong after every power cut; check it on the Manager's Kit clock card. A Pi 4 has no clock chip at all. |
| **Network** | its network cable to a router with internet (**Tested**) | the same, for the install | Wi-Fi for the install is possible (Imager's Wi-Fi screen) but not tested. A second network port (USB 3 gigabit adapter) is only needed for a full kit network. |
| **Laptop** | Windows 11 with Raspberry Pi Imager and PowerShell (**Tested**) | any laptop that runs Imager (Windows, Mac, Linux), and a **SDXC** card reader | Only for writing the card and signing in. A screen (micro-HDMI) and USB keyboard on the Pi work instead of the laptop for signing in. |

**Raspberry Pi OS or Debian 13 (being tested, 11 Nov 2026).** The steps below are for Ubuntu, the system we test on. A tester's Pi runs our station on Debian 13, and setup now knows it. What is different there:
- **Writing the card:** choose **Raspberry Pi OS Lite (64-bit)** in Imager and fill in Imager's own settings (user name, the Pi's name, SSH). Skip "Add the card file": it is for Ubuntu only (sign in as in step 6, then type or paste the line in step 7).
- **That line and setup's questions are the same.** Setup says which system it found and installs Docker from Docker's Debian packages.
- **A USB-stick-only kit plugged into a router or switch** that hands out addresses. Making the Pi itself the network is not offered on these systems yet (setup says so and skips it).
- **No offline install stick** for these systems yet: install with internet.
- Tell the project team anything that looks different from the pictures.

**Which microSD card.** A server writes to its card all day (logs, messages, the database), and that is harder on a card than a camera's use. The markings on the card tell you what it can do:

| Marking | What it means | For the station |
|---|---|---|
| **A1 / A2** (application class) | How quickly it handles many small reads and writes, which is how a running system uses its card. A2 is faster than A1. | **A2 is best**; A1 works. A card with no A mark starts and runs more slowly. |
| **U1 / U3, V10 / V30** (speed class) | Its steady writing speed, made for video. | **U3 / V30** makes writing the card quicker. It matters less once the Pi is running. |
| **"High endurance" / "Max endurance"** | Made for dashcams and cameras that write all the time; it lasts much longer. | **Good for a server.** Often slower at small reads and writes than an A2 card, so the Pi may start a little more slowly. |
| **SDHC (up to 32 GB) / SDXC (64 GB and up)** | The size family. | 64 GB or more is suggested. An older reader marked "SDHC" won't see an SDXC card (found 30 Oct). |

- **Best for the station:** a named-brand **A2, U3** card of **64–256 GB**. A high-endurance card is a fine choice too, if you'd rather have long life than speed.
- **Better still for a station that runs a lot:** keep the system on the card, and put the library and data on an **NVMe drive** (M.2 HAT) or a **USB 3 SSD**. Both are much faster and last far longer. See [PI-EDITION.md](PI-EDITION.md).
- **Avoid** no-name cards and deals that look too good: fake cards report more space than they have and fail once that space fills up.
- **Keep a spare card**, already written and labelled, with the kit.
- **How long writing takes** depends mostly on the card: "Limited by storage device speed" in Imager means the card is the slow part, which is normal.

**1. Put Ubuntu on the card (on the laptop, about 15 minutes)**
1. Install **Raspberry Pi Imager**: copy this address into your browser's address bar, `https://www.raspberrypi.com/software/` , then **Download for Windows** (Mac and Ubuntu downloads are on the same page) and open it. Windows asks "allow this app to make changes?": the publisher is **Raspberry Pi Limited**, so **Yes**. Accept the licence; the other installer screens are fine as they are. If Windows asks to install "Raspberry Pi Ltd Universal Serial Bus devices", either answer is fine: an SD card doesn't need it.

<p class="pics-title">Pictures for step 1: download and install Raspberry Pi Imager</p>
<div class="pics"><img src="images/install-pi/online/01-download-imager.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/02-downloads-folder.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/03-allow-changes.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/04-language.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/05-welcome.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/06-licence.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/07-folder.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/08-shortcut.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/09-installing.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/10-driver.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"><img src="images/install-pi/online/11-finish.png" alt="Pictures for step 1: download and install Raspberry Pi Imager"></div>

2. Imager asks one thing per screen; click **NEXT** after each:
    - **Device:** **Raspberry Pi 5**.
    - **OS:** **Other general-purpose OS › Ubuntu › Ubuntu Server 26.04.1 (64-bit)**. Not Desktop: the station runs with no desktop, and Desktop wastes memory and card space. Not 26.10: it gets updates for about 9 months only. 26.04.1 is the long-term (LTS, 5 years of updates) release we test on, even though Imager's label doesn't say LTS. Not "Use custom": Imager downloads Ubuntu itself.
    - **Storage:** **your card**. Check its size matches. Leave **Exclude system drives** ticked: it hides the laptop's own drives so they can't be erased by mistake.

<p class="pics-title">Pictures for step 2: device, OS and card</p>
<div class="pics"><img src="images/install-pi/online/12-device.png" alt="Pictures for step 2: device, OS and card"><img src="images/install-pi/online/13-os-top.png" alt="Pictures for step 2: device, OS and card"><img src="images/install-pi/online/14-os-other.png" alt="Pictures for step 2: device, OS and card"><img src="images/install-pi/online/15-os-ubuntu.png" alt="Pictures for step 2: device, OS and card"><img src="images/install-pi/online/16-os-skip-2610.png" alt="Pictures for step 2: device, OS and card"><img src="images/install-pi/online/17-os-server-2604.png" alt="Pictures for step 2: device, OS and card"><img src="images/install-pi/online/18-storage.png" alt="Pictures for step 2: device, OS and card"></div>

3. **Customisation** (don't press SKIP CUSTOMISATION, or none of this is set):
    - **Hostname:** a name for the Pi, e.g. `simi-eoc-pi` (rules below; the rest of this section uses that name: put in yours).
    - **Localisation:** your **time zone** (e.g. America/Los_Angeles) and **keyboard** (e.g. us), so the Pi's clock and keys are right from the start. Tip: click a box and type the first few letters ("Los", "us"); the list narrows as you type. "National capital" only suggests the others.
    - **User:** your own username and password (**write them down**). The username is lowercase letters, numbers, `_` and `-`, starting with a letter (e.g. your call sign in lowercase, like `n0call`).
    - **Wi-Fi:** **leave it empty** when the Pi is on its network cable. This screen doesn't make a Wi-Fi network: it tells the Pi which **existing** Wi-Fi (your router's) to join. Our setup handles the Pi's Wi-Fi itself later. Only if the Pi must join Wi-Fi: the network name is 1–32 characters and must match the router exactly, capitals and spaces included (KJ6TTN-Pi and kj6ttn-pi are different); avoid emoji and symbols; the password is 8–63 characters, capitals count. Tick Hidden SSID only if the router hides its name.
    - **Remote access:** **Enable SSH** on, **Use password authentication**. This lets you sign in from the laptop (PuTTY) with the User screen's username and password. (Public key is more secure but needs a key made on the laptop first.)

**Choosing the Pi's name (hostname).** It is the computer's name on the network. You use it to reach the Pi from a laptop (`simi-eoc-pi.local` in PowerShell or the browser), and it shows in your router's device list.

- **Allowed:** letters a–z, numbers 0–9 and hyphens (-). No spaces, underscores, dots or other symbols. It can't start or end with a hyphen. The limit is 63 characters; keep it under 15 so Windows tools show it whole.
- **Common practice:** short and lowercase, saying what it is and where: `simi-eoc-pi`, `shelter-pi`, `simi-shelter-1`. Number them (`-1`, `-2`) if you have several.
- **Every station on one network needs its own name.** Two Pis both called `shelter-pi` will clash, and one will quietly become `shelter-pi-2`.
- **Keep people's names and addresses out of it.** Every phone and laptop that joins the shelter's network can see it.
- **Where shelter folks meet it:** staff type it to reach the Manager or sign in (`https://simi-eoc-pi.local/forms/login`); it's printed on the connection card at the end of setup; a helper on the phone may ask "what's your Pi called?". Evacuees never need it: their phones are sent to the station's pages by the Wi-Fi pop-up.
- It's a different thing from the **website title** evacuees see. You can change the hostname later, but every bookmark and note that uses it would need changing too.

<p class="pics-title">Pictures for step 3: the settings, one screen each</p>
<div class="pics"><img src="images/install-pi/online/19-hostname.png" alt="Pictures for step 3: the settings, one screen each"><img src="images/install-pi/online/20-localisation.png" alt="Pictures for step 3: the settings, one screen each"><img src="images/install-pi/online/21-user.png" alt="Pictures for step 3: the settings, one screen each"><img src="images/install-pi/online/22-wifi.png" alt="Pictures for step 3: the settings, one screen each"><img src="images/install-pi/online/23-ssh.png" alt="Pictures for step 3: the settings, one screen each"></div>

4. **Write image:** check the summary (Raspberry Pi 5, Ubuntu Server 26.04.1 (64-bit), your card; Hostname, Localisation, User, SSH; no Wi-Fi when on the cable), then **WRITE** and confirm.
    - **WRITE erases the whole card.** You don't need to empty it first. Files Windows won't delete (a dashcam's protected recordings, for example) are erased too. Copy off anything you want to keep **before** you press WRITE.
    - Card in a full-size SD adapter? Its small side slider must be pushed **toward the gold contacts** (unlocked). If it's locked, the write fails: unlock it and press WRITE again.
    - While it writes, Windows may say **"You need to format the disk"**: always **Cancel**. Then it may say **"not accessible"**: **OK**. Both are normal, and Imager carries on.
    - Let it **verify** (don't press Skip verification). It takes about 5–15 minutes in all, depending on your internet and card. When Imager says it's done, take the card out.

<p class="pics-title">Pictures for step 4: write, verify, done</p>
<div class="pics"><img src="images/install-pi/online/24-write.png" alt="Pictures for step 4: write, verify, done"><img src="images/install-pi/online/25-writing.png" alt="Pictures for step 4: write, verify, done"><img src="images/install-pi/online/26-verifying.png" alt="Pictures for step 4: write, verify, done"><img src="images/install-pi/online/27-done.png" alt="Pictures for step 4: write, verify, done"></div>


**Add the card file (still on the laptop, 2 minutes; it saves the hard parts later)**

1. In the laptop's browser, open `https://hub.hamradiocomms.org/card` (copy it into the address bar). It downloads one file called **vendor-data** (no ending: that's right).
2. Put the card back in the laptop. Windows shows a drive called **system-boot**. (If Windows offers to format another part of the card: **Cancel**.)
3. Copy **vendor-data** from your Downloads folder onto **system-boot** (drag it, or copy and paste). The name must stay exactly `vendor-data`: if Windows added `.txt`, rename it.
4. Eject the card (right-click system-boot, **Eject**) and take it out.

What it does on the Pi's first start, by itself: the laptop can then find the Pi as `simi-eoc-pi.local` (your Pi's name) with no number to look up; the Pi's own screen shows its name and number above `login:`; and the first sign-in offers **"Install it now? Press Enter"**. It holds no password or code. (This card file was changed after 2026.12.25 and hasn't been tried on a Pi yet. Without it, the line in step 7 does the same.)

**2. First start (on the Pi, about 5 minutes)**
5. Card in, **network cable plugged in first** (to your router, or a switch on the network that has internet), **power last**; wait 3–5 minutes (the first start applies your settings and may restart once by itself). Not showing up on the network after 5 minutes (not in the router's device list)? Unplug the power, wait 10 seconds, plug it back in, and wait again. That fixed it on the first test (6 Nov 2026).
6. Sign in, one of two ways. **With the card file (above), from the laptop it's simply:** open PowerShell (Start, type `powershell`, **Open**) and type `ssh yourusername@simi-eoc-pi.local` (your own username and Pi name), `yes` the first time, then your password.
    - **A. At the Pi (simplest, nothing to look up):** a screen (micro-HDMI) and a USB keyboard on the Pi. At `login:` type your username, then your password (your typing may show as stars, or not at all: both are normal, the keyboard is working).
    - **B. From the laptop (lets you paste the long lines):**
        1. **Find the Pi's number** (its IP address, like `192.168.1.57`). Any one of these:
            - **Your router's or Wi-Fi system's app or page**, under "Clients", "Connected devices" or "DHCP clients". Search for the Pi's name (e.g. `simi-eoc-pi`). On UniFi: Client Devices, then search the name. On a home router: its app (Spectrum, Xfinity, eero, Google Home and the like) or its page, often `http://192.168.1.1` or `http://192.168.0.1`.
            - **A free network-scanner app on your phone** (for example Fing), on the same network: the Pi shows as "Raspberry Pi" with its number.
            - **Not there?** Unplug the Pi's power, wait 10 seconds, plug it back in, wait 3–5 minutes and look again. Check the network cable's port lights. If the Pi is on a network with no internet (a guest or "shelter" network, or a mesh), move its cable to one that has internet.
        2. **Open PowerShell** on the laptop: Start, type `powershell`, **Open**. (Run as Administrator isn't needed.)
        3. **Sign in.** Type `ssh`, a space, your username, `@` and the Pi's number, then Enter, for example:
        ```
        ssh n0call@192.168.1.57
        ```
        Put in your own username and number; don't type any brackets.
        4. **First time only:** it asks "Are you sure you want to continue connecting (yes/no/[fingerprint])?" Type `yes` and Enter. Then type your Pi password (your typing may show as stars, or not at all: both are normal, the keyboard is working) and Enter. You're in when the line ends with `$`.
        5. **To paste** in PowerShell: right-click (or Ctrl+V).
    - **Without the card file**, a fresh Ubuntu Server doesn't answer to its `.local` name until our setup turns it on (the "find-by-name" question): use way A, or way B by number. Found 6 Nov 2026.

<p class="pics-title">Pictures for signing in from the laptop (way B)</p>
<div class="pics"><img src="images/install-pi/online/28-open-powershell.png" alt="Pictures for signing in from the laptop (way B)"><img src="images/install-pi/online/29-ssh.png" alt="Pictures for signing in from the laptop (way B)"><img src="images/install-pi/online/30-ssh-yes.png" alt="Pictures for signing in from the laptop (way B)"></div>


**3. Download (about 5 minutes)**
7. **With the card file:** right after you sign in it asks **"Install it now?"**: press **Enter**. Nothing else to type.
   **Without it** (or on a PC), paste this line (right-click in PowerShell) and press Enter:
   ```
   curl -fsSL https://raw.githubusercontent.com/Donnie2369/Offline-Communications-Project/stable/setup/get-server.sh -o get-server.sh && bash get-server.sh
   ```
8. **Want Field Test instead** (the next release, before it is Stable)? No code either:
   ```
   curl -fsSL https://raw.githubusercontent.com/Donnie2369/Offline-Communications-Project/dev/setup/get-server.sh -o get-server.sh && bash get-server.sh --field-test
   ```
   Later you can switch between the two on the Manager's **Updates** card (System tab).
9. **R&D only** (new ideas that may be broken; never for a real event) needs a **join code**. Ask at `https://hub.hamradiocomms.org/signup` and choose R&D. The code comes by itself, **by email**, from noreply@mail.hamradiocomms.org (look in junk or spam too). It works once, within 24 hours. Then type:
   ```
   curl -fsSL "https://hub.hamradiocomms.org/join?channel=rd" | bash
   ```
   It asks for the code (capitals or not, with or without the dashes) and a **station name**, so the project team can tell your station apart: where and what, like `Simi EOC Pi`. Visitors never see it.
10. It downloads the software and starts the setup questions by itself.

**4. The setup questions (about 30–60 minutes, mostly waiting)**

Press Enter to take the answer shown in [brackets]. **Typed something wrong? Type `B` and Enter to go back**: to the start of that section, or to the section before. Where setup works without asking, the table says what it is doing and roughly how long it takes (times from the first Raspberry Pi 5, on home internet).

| Question | Answer |
|---|---|
| Before you install: please read | read it, type `I AGREE` |
| Is this computer on unmetered internet right now? | `y` (home internet) |
| Install Ubuntu's updates now? | `y` (it may say "0 upgraded": Ubuntu already put them in by itself). If it asks to restart: `y`; see *After the restart* below |
| Time zone | Enter if it shows yours, or type it (e.g. `America/Los_Angeles`) |
| Station call sign | your call sign; no ham on site: just Enter (messages say NOCALL) |
| Website title | e.g. `Springfield Shelter Information` |
| Turn on find-by-name? | `y` (installs a small helper so the laptop finds it as `name.local`: under a minute). **Why it matters:** the operator's laptop uses the name to open the **Manager** and to sign in with **PuTTY** or **WinSCP** for updates and fixes (`<server>.local`, for example `kj6ttn-trailer.local`). The number can change whenever the server moves to a new network (shelter, EOC, Starlink); the name keeps working, so nobody has to hunt for the address on site. It works with no internet when the install stick already put the helper on (setup says "Already on") |
| Storage: a drive for the library | no second drive on a Pi: nothing to answer (or Enter to skip). **On a computer with a second drive:** the drive holds the big things that would fill the system drive: the **library, File Browser files, Recovery Kit and backups**. Setup names the drive and its size. Typing **ERASE** wipes **only that drive**, never the drive Ubuntu is on. On a **new or empty** drive (the usual case) that is what you want. If the drive holds anything you need, press Enter to skip and copy it off first. A drive set up before (label `kitdata`) is reused **without** erasing. Example: the Trailer's new Samsung 4 TB, formatted as `kitdata` and opened at `/srv/data` |
| Docker | installs by itself (about a minute), then setup **pauses** ("Paused, not finished: sign out and back in"): press Enter, type `exit`, sign in again (laptop: Up arrow, Enter, your password). It carries on by itself |
| Content: where from? | **Enter** to skip (always, since 2026.12.23). The library, File Browser files and Recovery Kit are copied later with the Manager's **Copy from another station** card (Offline Resources): choose what to copy, see the progress, stop and carry on. **1** copies now from a seed drive (a USB drive with another station's Data backup): the fastest if one is at hand. See [Connecting two stations](#connecting-two-stations-no-internet-needed) |
| Is a weather station connected? | `n` |
| Is this a portable kit? | `y` |
| What kind of kit is this? | `1` USB stick only (the usual choice on a Pi). **1 (on screen "USB stick only") is a messaging server:** public and served-agency forms (which of the two is the next question); messages leave on a Message Transfer USB to a radio laptop. No Pat, library, File Browser, translator. **2 is a full kit:** messaging plus the library, File Browser, translator, and Pat so a radio operator can connect |
| What is this station for? | `3` both (or 1 / 2; change it later on the Manager's Features card) |
| Manager admin username / password | e.g. `admin` and a password of 8+ characters, typed twice: **write it down**. **Then setup installs and starts the server's programs by itself: about 4 minutes, no questions**, and runs a health check |
| This computer has its own Wi-Fi (…). How should it be used? (only on a computer with Wi-Fi) | `1` Wi-Fi for phones, with the network cable left on your router; `2` this computer is the whole network (laptops and an access point plug into its port); `3` leave the network as it is. With **2**, an access point does the phones' Wi-Fi, so answer **n** when it then asks **Use this computer's own Wi-Fi for phones?** |
| Which Wi-Fi access point will the kit use? | the one you have: UniFi, Omada, another make that can put each Wi-Fi name on a VLAN, a basic one, or none. See [Set up the kit's switch and access point in the field](#set-up-the-kits-switch-and-access-point-in-the-field) |
| Make this the network now? | **`n` while it is on your home network** (it would hand out addresses on it); `y` only on its own network at a shelter. First check the **LAN 1** and **LAN 2** lines above it name two **different** ports. After `y` the screen can stay still for up to about 2 minutes: don't press keys |
| Server helpers: Install the helpers now? | **Enter** (yes: USB sticks, Safely remove, Restart and Shut down, the kit clock, Install now): under a minute; it asks for your password once. Then the summary box: setup is finished |

**After the restart (signed in from the laptop):** the Pi restarts and PowerShell says **"Connection to … closed"**, back at its own `PS C:\...>` line. That's expected. **Keep the window open:** wait about 2 minutes, press the **Up arrow** (it brings back your `ssh` line), Enter, and type the **same Pi password** again. It won't ask "yes" a second time. The setup carries on by itself ("Carrying on with the server setup"). If it shows only a plain `$` line, type `tmux attach`. At the Pi's own screen and keyboard: just sign in again when `login:` comes back.

11. **Setup is finished** when you see the box **SETUP IS FINISHED** (on the first Pi: about 35–40 minutes from the first question, including one restart and one sign-out). Before you close it, **take a photo of the screen with your phone, or print it**: it's how you reach this station from now on.

    ![The end-of-setup summary, with what each part is for](images/install-pi/online/31-setup-finished.png)

    What to look at, in plain words:
    - **By name** (e.g. `simi-eoc-pi.local`): type it after `ssh yourusername@` to sign in from the laptop.
    - **eth0** and its number (e.g. `192.168.209.125`): the station's number on the network. If the `.local` name doesn't open in a browser, type `http://` and this number into the browser's **address bar** instead.
    - **docker0** and **br-…** lines: the server's own inside networks. Ignore them.
    - **SSH key fingerprints**: the first time you sign in from a laptop it shows one of these; it should match.
    - **Web pages** and the last box: the addresses to type into your browser's **address bar**: the station's pages, and the Manager (`…/forms/login`; continue past the certificate warning once).
    - **Trouble?** line: if something went wrong, run that line and send the file it makes to the project team.
    - Closing the window now (Enter, or the X) is fine: the server keeps running and starts by itself every time it powers up.

    **To keep a copy:** the same details are saved on the station in `data/connection-card.txt`. To print it from a Windows laptop, open PowerShell and type (your own username and the station's name or number):
    ```
    ssh n0call@simi-eoc-pi.local "cat docker/auxcomm/data/connection-card.txt" > connection-card.txt
    ```
    Then open `connection-card.txt` (in your PowerShell folder, often `C:\Users\you`) and print it. WinSCP can copy the file too.

**5. Sign in to the Manager and finish the settings (about 10 minutes)**

The Manager is the station's staff page: messages, settings, USB sticks, backups. On the laptop, on the same network as the station:

12. Open the browser and type into the **address bar**: `https://simi-eoc-pi.local/forms/login` (your station's name), or by its number, e.g. `https://192.168.209.125/forms/login`. Type `https://` at the start.
13. The browser warns "Not secure" / "Your connection isn't private" the first time: choose **Advanced**, then **Continue** (it's your own station's certificate, not one from a public authority). **More than one station on the same network?** Open each by its own name with `https://` as above. A browser that has visited another station before may jump to that one: use a private (InPrivate / Incognito) window. (From 8 Nov 2026 a station sends the browser from `http://` to `https://` for that visit only, so browsers no longer remember it; one that remembered it from before can still jump until its browsing history is cleared.)
14. **Admin Login:** the username (`admin` unless you chose another) and the Manager password from the setup questions. The first time on each computer it also asks **"Does the public or a served agency also use this computer to enter messages?"**: **Yes** signs out when no one is using it ("Are you still there?" after 15 minutes); **No** keeps you signed in while you watch for messages and asks for the password again every 4 hours. **Login**. A **Log out** button is at the top right of every Manager page.
15. **General** tab, check and set:
    - **Website title**: the heading visitors see (e.g. `Simi Valley EOC Pi`). Change it here any time.
    - **Call sign**: left empty, messages say NOCALL and the radio operator who sends them puts in their own call. Put a call sign here if a ham is responsible for this station.
    - **This site**: the shelter's or EOC's name and place. **Set it first: the public message form opens only once the site's location is set.**
    - **Winlink standard forms** (needs internet, about a minute): a new station has none yet ("Installed version: none yet"). Press **Check now**, then **Install** with the version it names. Served-agency forms, single welfare messages and the safety copy of each message need them; batch files do not. After it installs, it lists the forms; you don't need to try them all for the batch test.
    - Save each card.

    ![General tab, This site card](images/guide/batch-test/15a-general-this-site.png)

    **1** General tab · **2** Location: city and state (needed) · **3** Site name (optional) · **4** Save

    ![General tab, Winlink standard forms card](images/guide/batch-test/15b-general-forms-install.png)

    **1** General tab · **2** Check now (needs internet) · **3** Install, with the version it names

16. **Public Messages** tab: **Precedence** stays **TEST W, test welfare** for all testing (every message is marked TEST). Leave **Single message** in use unless you are testing Batch (step 6).

    ![Public Messages tab, Precedence](images/guide/batch-test/16-public-precedence.png)

    **1** Public Messages tab · **2** Precedence: TEST W, test welfare · **3** Save

17. **System** tab › **Updates** card: it shows the version, and which updates the station takes. Press **Check now**. When a newer one is out, an **Update** button appears at the top right and **Install now** does the rest. **Joining the project (Hub card) is a choice:** it lets the project team know your station by name and help you. A joined station shows when it last checked in; fill in **Contact for this station** there (your name and email, for security notices).
18. The public side: open `http://simi-eoc-pi.local` (or `http://` and the number). With only health-and-welfare messages chosen it opens the message form; fill in one test message to see it arrive on the Manager.

**6. Batch, for approved testers only**

19. Batch is locked on every station. The card shows "Batch — For testing only. Not an approved method.", Batch size N/A, and one button: **I have an unlock code**. Tell the project team your station's name; they send you an **unlock code for that station** by phone or text (it works once, within 7 days).
20. Manager › **Public Messages** tab › Batch card › **I have an unlock code** › type the code (capitals and dashes don't matter) › **Unlock**. The station needs internet this once; after that it works offline.

    ![Batch locked, with the unlock code box](images/guide/batch-test/19-public-batch-locked.png)

    **1** Batch, locked · **2** I have an unlock code: type the code, then Unlock

21. It now says **"Batch — Unlocked for testing on this station."**, with the batch details and a **Lock again** button. A wrong code says "That code doesn't unlock Batch on this station."
22. To test: choose **Batch**, set the **Batch size**, **Save**.

    ![Batch unlocked and chosen](images/guide/batch-test/22-public-batch-on.png)

    **1** Batch · **2** Batch size (10 for a test) · **3** Save

23. Done testing? Choose **Single message** (or **Off**), **Save**, then **Lock again**. (Lock again is refused while Batch is in use.) The project team can also lock it from the hub; it takes effect at the station's next check-in.

**7. The batch test on a USB stick, step by step (needs version 2026.11.09.2 or newer)**

A station with no radio puts each batch file on a **Message Transfer USB** stick; the stick goes to a Winlink Express station, which sends each batch file as one Winlink message. Do these in order; each step says where on the Manager.

24. **Check the version, on Field Test:** System › **Updates** card › **Which updates this station takes**: choose **Field Test** and **Save**, then **Check now**. When it offers 2026.11.09.2-test (or newer), press **Install now** and wait for "Updated to …" (a few minutes; the page comes back by itself). Older versions put each message on the stick on its own, even in Batch mode.

    ![System tab, Updates card: which updates this station takes](images/guide/batch-test/24-updates-field-test.png)

    **1** Field Test · **2** Save · **3** Check now, then **Install now** when it offers the new version

25. **Settings first** (step 15): General › **This site** (location set, and the station's call sign if it has one: without it the batch files and radiograms say NOCALL) and **Winlink standard forms** (installed). Public Messages › **Precedence: TEST W** (every message marked TEST).
26. **Batch on** (steps 19–22): Public Messages › Batch card › unlock code › **Batch**, **Batch size** (10 is a good test size) › **Save**.
27. **The stick:** a USB stick of 16 GB or more (exFAT is best; FAT32 works). Plug it into the Pi. General › **USB sticks and message copies**: it shows "Stick found: …, What is it for?" › press **Message Transfer USB: goes to the radio operator**. The station names it (its short name and a number, for example `KJ6TTN-1`) and writes a small tag file on it, so it is used by itself from then on. Don't choose **Server Message Backup USB** for this stick: that one stays in the Pi and never carries traffic.

    ![General tab, USB sticks card, a new stick](images/guide/batch-test/27-usb-new-stick.png)

    **1** General tab · **2** The stick you plugged in · **3** Message Transfer USB: goes to the radio operator

28. **Which port (once):** the card then says the stick "is in a port not set up yet. Tap the port it is in" and shows a picture of the Pi's ports: **tap the port the stick is in**. Check the picture matches your Pi once; if the ports are the other way round, press **Flip the picture**. From then on the card names the port ("top Blue USB 3 port"), so staff know which stick to pull.

    ![USB sticks card, tap the port the stick is in](images/guide/batch-test/28-usb-which-port.png)

    **1** Tap the port the stick is in (once). **Flip the picture** is under **Stick settings**, only if the ports are the other way round.

29. **Messages:** either fill in the public message form from a phone on the station's Wi-Fi (or `http://` and the station's name or number), or file made-up test messages from the laptop. In a terminal signed in to the Pi (PowerShell on Windows, step 6; Terminal on a Mac or Linux: `ssh` and the Pi's user name and address), type this one line and press Enter: `docker exec winlink-forms python3 tools/batch_test.py --count 25 --batch-size`. **What it does:** it files 25 made-up messages, all **TEST W**, each text starting "TEST ONLY X NOT FOR INJECTING INTO NTS TRAFFIC", and builds a batch file for every full batch (25 at a batch size of 10 = two files of 10, and 5 waiting). Add `--dry` first to see three samples without filing anything.
30. **Onto the stick:** each full batch goes to the stick within seconds. The USB card shows **writing: don't pull**, then **OK to pull**. Messages fewer than the batch size wait on **Waiting to Send** (yellow after 15 minutes, red after 30): press **Build now** to send them as a smaller batch file. The card goes back to **writing: don't pull** until that file is on the stick too.

    ![Waiting to Send, messages queued for a batch](images/guide/batch-test/30-waiting-build.png)

    **1** Waiting to Send tab · **2** Messages waiting for the next batch file · **3** Build now

31. **Take the stick out:** wait for **OK to pull**, with the number of files you expect ("3 files on it"), then press **Safely remove**, then pull it. **Never pull a stick that says "writing: don't pull"**: the last files can be lost.

    ![USB sticks card, OK to pull](images/guide/batch-test/31-usb-ok-to-pull.png)

    **1** OK to pull, with the number of files on it · **2** Safely remove, then pull the stick

32. **On the Winlink Express computer:** open the stick's `KJ6TTN-handoff` folder › the dated folder › **Batch files**: one `.txt` file per batch, named with the call sign, time and number of messages (`KJ6TTN_20261110-0455Z_10msg_9534ca.txt`). **README.txt** (in `KJ6TTN-handoff`) lists each file's subject and body; **HAND-OFF SLIP.html** opens in a browser to print and sign.

    ![The stick in File Explorer: the Batch files folder](images/guide/batch-test/32-stick-batch-files.png)

    **1** KJ6TTN-handoff › the dated folder › Batch files · **2** One file per batch (10msg = 10 radiograms)

33. **Send each batch file as one Winlink message.** Before any test batch goes to a hub, tell the hub operator it is a test. Either way:
    - **RRI Radiogram Batch Loader** (in Winlink Express's Global Templates): Step 1 pick (or add) the hub or tactical address › Step 2 **Browse for Batch File…**, **Load File** (it reads the precedence and counts the radiograms) › Step 3 **Submit to Winlink Express**, close the browser window: the message is in the outbox with the file attached.

    ![RRI Radiogram Batch Loader in Winlink Express](images/guide/batch-test/33a-batch-loader.png)

    **1** Step 1: the hub address (label and address, Add to Address Book, then Select) · **2** Browse for Batch File…, Load File · **3** The file, with its precedence and count · **4** Submit to Winlink Express

    ![Winlink Express outbox with the batch message](images/guide/batch-test/33b-winlink-outbox.png)

    **1** Outbox · **2** The message, with a paperclip: the batch file is attached · **3** "Message has 1 attached files" · **4** Subject QTC 10 1 TEST W and the body

    - **By hand:** Message › New Message (no template) › To: the hub address › Subject and body exactly as README.txt lists for that file (for example `QTC 10 1 TEST W`, then "10 radiogram(s) attached in batch file: …", a blank line, "Precedence: TEST W") › attach the batch file unchanged › Post to Outbox.
34. **Back at the station:** Sent Messages › **Trips by USB stick**: each stick trip with its **Hand-off slip**, **ICS-309** and **Mark sent** (type the radio operator's call sign and the time). If the operator saves Winlink Express's own ICS-309 onto the stick (README step 4), the station reads it when the stick comes back and marks each batch's messages sent by itself.

    ![Sent Messages, Trips by USB stick](images/guide/batch-test/34-sent-trips.png)

    **1** Sent Messages tab · **2** Hand-off slip (print and sign) · **3** Mark sent: the radio operator's call sign and the time

35. **Afterwards:** delete the message files from the stick (they hold names and addresses); leave the stick's tag file so the station knows it next time.

**For the project team (owner):** join code: hub admin page (`https://hub.hamradiocomms.org/admin`) › Add a station › a note › **Make a code**. Unlock code: the station's row › **Batch unlock code**; take it back with **Lock batch** (at the station's next check-in). Send codes by phone or text, never in a shared document.

- **Ubuntu on a new computer, step by step with pictures:** [INSTALL-UBUNTU.md](INSTALL-UBUNTU.md). It covers Windows, Mac and Linux for making the stick, plus the critical steps and power cuts.
- **The server's setup questions** (`setup/setup.sh`):
  1. updates
  2. time zone
  3. station (call sign and website title)
  4. find-by-name
  5. data drive
  6. Docker
  7. content (seed drive or network)
  8. weather
  9. **start**
  10. **network** (kit)
  11. **host** (USB drives, Safely remove, kit clock)

  The first time setup runs on a server, it shows a short "before you install" notice ([TERMS.md](TERMS.md)); type I AGREE to go on.
- **If an install goes wrong:** every `setup.sh` run keeps a log in `~/kj6ttn-setup-logs/` (what was shown, the answers, each step's time and result; never a password). `bash setup/setup.sh report` makes one file with the logs, the health check, versions and hardware, with passwords, codes and keys removed. Read it, then send it to the project team (WinSCP copies it to your computer).
- **Access points:** one short page per type in [ap/](ap/) (UniFi, Omada, another make with VLANs, a basic one).
- **Settings per station:** [INSTALL-SETTINGS.md](INSTALL-SETTINGS.md).
- **Winlink gateway operating procedure:** [SOP-winlink-gateway.md](SOP-winlink-gateway.md).

---

## Troubleshooting

### The station can't be reached

The station's pages and SSH stopped answering, or it doesn't come back after a restart. Work down this list in order: the first steps are quick and change nothing on the station. **Not tested** as a whole; written from a tester's Pi (12 Nov 2026) that stopped answering two hours after a clean update.

1. **Give it time.** After power-up the pages usually answer within 1-2 minutes ([Appendix C](#appendix-c-what-happens-at-power-on)). Wait about 3 minutes before deciding something is wrong.
2. **Try its number instead of its name.** A name like `simi-eoc-pi.local` doesn't work on every laptop or network. Try the number in a browser:
   ```
   http://192.168.209.125
   ```
3. **Look at your router's list of connected devices.** Is the station there (for example `simi-eoc-pi`), and at the same number as before? A router can give it a new number; try the new one. If it isn't in the list at all, the station isn't on the network: carry on below.
4. **Read the Pi's lights** (Raspberry Pi 5).
   - **Red** means it has power.
   - **Green** flickers while it reads the card, most at power-up (about 30 seconds). Green going quiet after that does **not** prove the Pi failed: a running Pi reads the card very little. Step 5 tells you for sure.
   - **Red only, after the green stops**, can mean the Pi has shut itself down (not tested: tell the project team what you see).
   - **Green flashing a repeating pattern** of long and short flashes is an error code from the Pi itself. Count the long and short flashes and tell the project team.
5. **Plug in a screen and keyboard.** On a Pi 5, use the micro-HDMI port **nearest the power socket**, then power up and wait.
   - **A login prompt** means the station is running and the problem is the network (cable, router, or its network settings). Sign in and run the health check:
     ```
     cd ~/docker/auxcomm && bash setup/health-check.sh
     ```
   - **Error text or a stop part-way** means it isn't starting properly. Take a phone photo of the screen for the project team.
6. **Only for a kit set up as "the network":** a kit hands out its own addresses, so plug a laptop straight into it with a network cable (laptop set to get its address automatically, laptop Wi-Fi off). The laptop should get a number starting `192.168.223.`; then open `http://192.168.223.1`. If the laptop gets no number, the station is **not** acting as the network (or isn't running). A station on your home router normally is not "the network", so getting no number there is expected.
   - **Never plug a kit that is the network into a home router or an EOC network.** It would hand out addresses there too and fight the router.
7. **Save the station's own record before you wipe or rewrite anything.** The card holds a log of what happened, and rewriting the card loses it. Put the card in another computer and copy these folders from the card's main part (called `rootfs`), then send them to the project team:
   - `/var/log` (the system's own record; the `journal` folder inside it shows what happened and when. Setup keeps it on the drive; the health check's "system log" line says if it is only in memory);
   - `/home/n0call/kj6ttn-setup-logs` (how setup was answered);
   - `/home/n0call/kj6ttn-updates` (each update's log, its old files and how to undo it).
   Windows can't open `rootfs` on its own; a Linux or Mac computer, or a free Windows reader for Linux drives, can.

**Common causes**
- **The card is worn or damaged.** Updates and the library write a lot to the card, and a cheap or tired card can fail after a big burst of writing. A card that still opens on another computer can still have damaged files. Use a named-brand A2 / U3 card (see *Which microSD card* under [Installing](#installing)); a USB 3 SSD lasts longer.
- **The power supply is too weak.** A Pi 5 can reset or freeze under load on anything less than the official 27 W supply (**Tested 30 Oct 2026:** a plain 12 V to 5 V converter froze the first start).
- **It was set up as "the network" while plugged into a router** (step 6). When setup asks "Make this the network now?" on a station that will live on your home or EOC network, answer **no**.

**If it started after an update, and the station still answers:** every update keeps its old files and an UNDO.txt in its own dated folder, for example `~/kj6ttn-updates/20261112-110340/UNDO.txt`. Follow those lines to go back, and tell the project team.

**Starting over** (after saving the folders in step 7): write a fresh card and install again as in [Installing](#installing). Your join code and the steps are the same.

### Copying between stations: problems seen on real hardware

Each of these happened during the first full copy between two stations (QTH to go box, 13-14 Dec 2026), and each
fix below is what worked. The commands only look, unless the step says it changes something.

**1. A station "took too long to respond" after a copy.** Its cable is probably still on the copy switch or the other
network. From a laptop at home, `ping` its usual address: **"Destination host unreachable" from your router** means
the station isn't on its usual network. Put its cable back.

**2. The first Look timed out, right after an update.** The station link arrives with the update's helpers. From the
release after 2026.12.13.2 the update asks for them at once and they arrive within a few minutes; before that it could
take up to an hour. The Share card says "Other stations reach this one at 169.254..." once it's there. Check **both**
stations; wait, or run `cd ~/docker/auxcomm && bash setup/setup.sh host` at the one without it.

**3. ping to the link address says "Destination Host Unreachable".** The two stations are on different networks. At
home this means the router splits the house (VLANs): put both stations on one dumb switch, as in
[Connecting two stations](#connecting-two-stations-no-internet-needed).

**4. The same few files "didn't arrive" every time.** The giving station can't read them (they belong to root and
only root may read them). On the **giving** station, list them:

    sudo find ~/docker/auxcomm/data/recovery-kit ~/docker/auxcomm/data/kiwix -type f ! -perm -o+r | grep -v '/9-rebuild-this-server/'

For each file listed that is meant to be shared, make it readable (`sudo chmod 644 <file>`; this changes the file's
permissions only), then press **Copy** again. **Leave `9-rebuild-this-server` as it is:** its program images are
kept root-only on purpose, because they hold the station's private settings. From the release after 2026.12.13.2 the
giving station no longer offers files it can't send: the Copy card lists them under **"Kept on <station>"**, with why,
instead of failing partway through. On 14 Dec 2026 two small files in the
Recovery Kit's `10-ai-models/metadata` were the cause.

**5. Which files didn't arrive, and how long it took.** From the release after 2026.12.13.2 the card names them
under **"Which files"** and in **Earlier looks and copies**, and the copy helper's own log lists each file as it
arrives (`docker logs copy-helper --timestamps`). On an older station, or for the start and finish times, read the
copy's own record on the **receiving** station:

    sudo python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));d.pop("ids",None);print(json.dumps(d,indent=1))' ~/docker/auxcomm/data/forms/submissions/manager/copy-from/status.json

`failed` names the files; `started_at` and `finished_at` give the time it took.

**6. A library shelf keeps restarting after a copy** (System tab: "keeps restarting", the shelf's page gives 502). A
book on it is damaged. On 14 Dec 2026 the go box's Gutenberg came out 220.6 GB instead of 197.7 GB: the station was
**downloading the same book** while the copy brought it, so two programs wrote one file. From the release after
2026.12.13.2 the copy leaves alone any book on the station's own download list, and the download checks a book already
on the shelf against Kiwix's checksum instead of calling it installed; a book damaged any other way is still found and
fixed like this.

1. Compare the book's size on both stations: `ls -l ~/docker/auxcomm/data/kiwix/<shelf>/<book>.zim`. Different
    sizes mean the receiving copy is damaged.

2. Move it aside (this changes something; nothing is deleted yet), then restart the shelf:

        cd ~/docker/auxcomm/data && sudo mkdir -p quarantine
        sudo mv kiwix/<shelf>/<book>.zim quarantine/
        docker restart kiwix_shelf_<shelf>

    After 30 seconds, `docker ps --filter name=kiwix_shelf_<shelf> --format '{{.Status}}'` should say **Up**.

3. Make sure no download of that book is waiting (Offline Resources, library list): cancel it if there is one.

4. On the Copy card, tick only that book and press **Copy** (with a new code if the old one ran out).

5. When the sizes match on both stations and the shelf stays up, delete the moved copy:
    `sudo rm ~/docker/auxcomm/data/quarantine/<book>.zim`.

**7. The receiving drive is fuller than the giving one.** Compare the shelves on both stations:

    du -sh ~/docker/auxcomm/data/kiwix/*

A shelf much bigger on one station usually holds an **older edition** of a book beside the newer one (same name, an
older date, for example `gutenberg_mul_all_2025-11.zim` beside `..._2026-11c.zim`). Older editions left from before,
or brought by a copy when this station already had a newer one (before the release after 2026.12.13.2, which shows
those as **newer here** and doesn't copy them), take up the room. To see them, list the shelf
biggest first (`ls -laS ~/docker/auxcomm/data/kiwix/<shelf> | head`); to remove them, use the Offline Resources
card [Older copies taking up space](#older-copies-taking-up-space) (**Remove these N older copies**: the newest copy
of each title is never touched). On 14 Dec 2026 the go box held 253 GB of an older Gutenberg and 23 GB of an older
Crash Course this way.

### Commands to copy and paste

A normal build and a normal day need no typed commands: the Manager has a button for almost everything. These are for when something is wrong and the project team, or this guide, asks you to look. Copy them from this guide on the station itself (Manager → the guide, or `https://<station>/guide/`), so nothing has to be typed from a photo.

**How to run them.** Sign in with **PuTTY** to `<your user>@<the station's name or link address>`, then type `cd ~/docker/auxcomm`. **In PuTTY, paste with a right-click** (not Ctrl+V). When `sudo` asks for a password, it's the one you sign in with, and nothing shows while you type: that's normal. The ones marked **reads only** change nothing.

| To see | Command | Changes anything? |
|---|---|---|
| Everything at once (OK / WARN / FAIL) | `bash setup/health-check.sh` | reads only |
| A file to send to the project team | `bash setup/collect-logs.sh` (writes `~/server-logs-<name>-<date>.txt`) | reads only |
| Which programs are running | `docker compose ps` | reads only |
| The last lines of one program's log | `docker compose logs --tail 50 forms` (or `nginx`, `copy_helper`, `recovery_helper`, `kiwix-shelf-reference`, …) | reads only |
| Start whatever is stopped | `docker compose up -d` | starts programs |
| Free space on the drives | `df -h / /srv/data` | reads only |
| Is the data folder on the data drive? | `readlink -f data` (should show `/srv/data/auxcomm-data`) | reads only |
| The drives and their names | `lsblk -o NAME,SIZE,LABEL,MOUNTPOINT` | reads only |
| Which network socket is which (the one that says UP has the cable) | `ip -br link` | reads only |
| This station's addresses, including the 169.254 link address | `ip -br addr` | reads only |
| Can it reach another station? | `ping -c 3 <the other station's address>` | reads only |
| The clock | `timedatectl` | reads only |
| The helpers that failed | `systemctl list-units 'kj6ttn-*' --failed` | reads only |
| Why one helper failed | `journalctl -u kj6ttn-update.service -n 50` (or `kj6ttn-stationlink`, `kj6ttn-kit-dhcp`, `kj6ttn-kit-dns`, `kj6ttn-kit-firewall`, …) | reads only |
| Is the web server's settings file valid? | `docker compose exec nginx nginx -t` | reads only |
| A USB stick was pulled out while in use | `sudo umount -l /mnt` | unmounts it |

**"Docker is not answering for this user"** straight after setup from an install stick: sign out and back in once (your user was just added to the docker group), then run the command again.

**Update stuck at "Starting":** see [An update says it can't write in the server's folders](#an-update-says-it-cant-write-in-the-servers-folders).

### An update says it can't write in the server's folders

The Updates card says **the update can't write in N of the server's folders: they belong to another account**. Nothing changed: the station checked every folder it needed before copying anything.

**Why:** the update runs as the server's own user, not as root (on purpose, so an update can never change Ubuntu itself). Some folders were left owned by root by an older install or a copy done with `sudo` in front. While no update changed anything in them, nobody noticed; the first one that does stops there.

**Fix (once):** at the server, type

    cd ~/docker/auxcomm && bash setup/setup.sh owners

It lists the server's own files and folders that belong to another account, asks for the server's password once, and gives them back to the server's user. Only the program files the release list names are changed: the data folder, settings, old backups and other programs' databases (for example UniFi's) are left as they are. Then press **Install now** again. `bash setup/setup.sh host` does the same check every time it runs.

Stations installed from an install stick, a boot stick or `get-server.sh` don't have this: their files belong to the server's user from the start.

### The station switched itself off

You come back and find the station off, or it restarted on its own. Before changing anything (the power supply, a setting), find out **why**: the station's log says how the last run ended. **Tested** on the go box, 26 Nov 2026: the log showed a power cut at 8:44 PM, and the cause turned out to be a house breaker tripped by a space heater, not the go box or its 14 V supply.

1. Start it again, sign in at its screen or over SSH (user `n0call` in the examples), and type:
   ```
   journalctl --list-boots | tail -3
   journalctl -b -1 -n 40 --no-pager
   journalctl -b -1 --no-pager | grep -iE "thermal|critical|temperature|power key|shutting down|out of memory" | tail -15
   ```
   `-b -1` means "the run before this one". If `--list-boots` shows only one run, the station isn't keeping its log across restarts, and the answer is gone: tell the project team.
2. **Read the last lines:**
   - **The log just stops, in the middle of ordinary lines, with no "Shutting down":** the power went away. Check the breaker or outlet, the fuse, the plug or Powerpole, the battery, and the supply's own protection.
   - **"Power key pressed" or "Shutting down":** something asked it to stop. Someone bumped the power button, or pressed **Shut down** or **Restart** on the System tab's Power card (the event recorder shows who).
   - **"Critical temperature":** it got too hot. Give it air and shade; the PoE switch next to a go box runs warm.
   - **"Out of memory":** a program used up the memory. Tell the project team which one.
3. **About the go box's voltage:** a go box has run for days on a supply set to about 14 V without trouble (see the field note in KIT-BUILD.md), so a higher voltage is not the first thing to suspect. Still feed it 12 V through its regulator for normal use.

### A laptop sharing its Wi-Fi to the Pi by cable (no router)

Away from the station's network, a Windows laptop can reach the Pi over one network cable and pass it the laptop's Wi-Fi internet (for an update or a boot stick image). On the laptop: Wi-Fi adapter › Properties › **Sharing** › tick "Allow other network users to connect" and choose the **Ethernet** adapter the cable is in. The laptop becomes `192.168.137.1` and the Pi gets a `192.168.137.` number. **Tested 18 Nov 2026** (EOC Pi, laptop on a hotel Wi-Fi).

- **Turn the laptop's Wi-Fi on first, and keep it on.** If the Pi starts while the laptop's Wi-Fi is off, sharing gives it no number. The browser may still open `simi-eoc-pi.local` through a back way, but only while Wi-Fi stays off; turn Wi-Fi on and the Pi disappears, and it has no internet either.
- **To find the Pi's number,** run `arp -a -N 192.168.137.1` in Command Prompt. The Pi is the `192.168.137.` line that isn't `.255`. Open `https://192.168.137.x/forms/login` with that number: the number keeps working with Wi-Fi on, even when the name doesn't. Use it for SSH too: `ssh -4 yourusername@192.168.137.x`.
- **If the list shows no Pi** (only `.255` and lines starting 224 or 239): with Wi-Fi on and connected, untick sharing, OK, then tick it again with **Ethernet** chosen. Unplug the cable from the Pi for 10 seconds and plug it back in, so it asks for a number again (no need to power it off). Wait 30 seconds and run the `arp` line again.
- **The Pi's number can change** each time it reconnects. Look it up again rather than reusing an old one.

## Appendix A: What gets installed, in order

Everything `setup/setup.sh` puts on a new computer, in the order it does it (stage name in brackets; run one stage alone by its name, for example `bash setup/setup.sh host`). Ubuntu Server itself comes first, from the USB stick ([INSTALL-UBUNTU.md](INSTALL-UBUNTU.md)).

| # | Stage | Installed or changed | What it is for |
|---|---|---|---|
| 1 | internet | Ubuntu's updates (`apt full-upgrade`) | Security and bug fixes for Ubuntu itself. Only on unmetered internet; may ask for a restart. |
| 2 | timezone | The clock's time zone (`timedatectl`) | Times on forms, messages and logs. |
| 3 | station | Settings only: the call sign and the website title | The call sign goes on every public message (blank = NOCALL); the title is the home page heading. |
| 4 | name | `avahi-daemon` (Ubuntu package) | Lets laptops reach the server by name (for example `simi-eoc-pi.local`) instead of a number that can change. |
| 5 | storage | The data drive: one ext4 partition labelled `kitdata`, mounted at `/srv/data` (a line in `/etc/fstab`, with a backup copy) | Holds the library, files and Recovery Kit. Only after you type ERASE; a drive already labelled kitdata is reused, not erased. |
| 6 | docker | Docker's packages from Docker's own site (or another station's Recovery Kit): `docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin`, `docker-compose-plugin`; your user joins the `docker` group | Docker runs each of the server's programs in its own container. The group lets you run them without sudo (after signing out and in). |
| 7 | content | The data folder link (`data` → `/srv/data/auxcomm-data`), then the library, File Browser files and Recovery Kit from a seed drive or another station | The books, files and rebuild kit. Nothing installed in Ubuntu. |
| 8 | weather | Settings only: which station, from a list (Davis Vantage, Davis WeatherLink Live, Ecowitt/Fine Offset, Ambient, AcuRite, La Crosse, other; one file each in `host/weewx/types/`), and its serial port when it has one. WeeWX itself is installed by hand, following the steps shown for that station | Shows or hides the Weather page. |
| 9 | start | Site settings (from a kit-settings file or the repository), the server's own certificate, the Manager's admin account (Guide A2), the web server's kit name, then the programs (Docker images, below), the shared container network `eoc`, and the containers themselves; then (full kit, new install) the translator's voices and listening and caption models: copied from the station it was set up from, or downloaded in the background if there is internet (about 600 MB; progress on the Manager's Translator card) | The server itself. |
| 10 | network (kit) | `dnsmasq-base` (Ubuntu package); `/etc/netplan/60-kj6ttn-kit.yaml`; three services (`kj6ttn-kit-firewall`, `kj6ttn-kit-dhcp`, `kj6ttn-kit-dns`) with `/usr/local/sbin/kj6ttn-kit-firewall` and `/etc/kj6ttn/*`; the kit's name service and UniFi controller containers | The kit's own networks on LAN 2: addresses, names, firewall, and the access point's controller. Every file it replaces is kept with `.before-kit-` and the date added to its name (for example `60-kj6ttn-kit.yaml.before-kit-20261107`). Which access point (UniFi, TP-Link Omada, another make with VLANs, or a basic one; one page each in `docs/ap/`) decides which controller, if any, runs on the server. |
| 11 | host | `chrony` (Ubuntu package; replaces the basic time client) and `/etc/chrony/chrony.conf`; the USB drive rule `/etc/udev/rules.d/99-kj6ttn-usb.rules` with `/usr/local/sbin/kj6ttn-usb-mount`; Safely remove and the time watch in `/usr/local/lib/kj6ttn/` with their systemd units; the saved system log setting `/etc/systemd/journald.conf.d/50-kj6ttn-journal.conf` | Lets the Manager's Data backup, USB hand-off, Safely remove and Kit clock cards work. The system's own log is kept on the drive (at most 200 MB, oldest deleted first), so if the station ever drops off there is a record of why (see [Troubleshooting](#troubleshooting)). The kit clock keeps time from 4 authenticated time servers, serves it to the kit's devices and keeps time on its own with no internet. Every file it replaces is kept with `.before-host-` and the date added to its name. |

**The programs (Docker images and containers), in the order the start stage loads them.** Images marked *built* are made from this project's own code.

| Container | Image | What it does |
|---|---|---|
| backup_helper | built (`backup/`) | Backups: settings to download, data to the backup USB drive. |
| captive | built (`winlink_forms/`) | The welcome pop-up on the public Wi-Fi. |
| cert_helper | built | "Renew now" for the website certificate (QTH). |
| forms | built (`winlink_forms/`) | The Manager and the message forms; hands messages to Pat. |
| forms_public | built (`winlink_forms_public/`) | The public message form. |
| library_helper | built | Keeps the library up to date (newest Kiwix releases) and the Entertainment music list. |
| media | built (`media/`) | Video for the Shelter Feed. |
| netwatch | built (`netwatch/`) | System health, crash reports and the Wi-Fi monitor (Manager → System). |
| noaa | built (`noaa/`) | NOAA Weather Radio as a stream any phone can play. |
| recovery_helper | built (`recovery_kit/`) | Downloads and checks the Recovery Kit; saves this server's own images. |
| shelter_dns / kit_dns | built | Answers every name on the info Wi-Fi with the server, for the welcome pop-up (`kit_dns` on a kit, built at the network stage). |
| translate | built (`media/`) | The Translator page. |
| usb_handoff | built (`usb_handoff/`) | Writes waiting messages to approved USB sticks, for stations without a radio operator. |
| zim_maker | built | "Make a ZIM from a website" (Offline Resources). |
| certbot | `certbot/dns-cloudflare` | QTH only: renews the public website certificate. Not used on a kit. |
| pat | `la5nta/pat` | Winlink: sends and receives the station's messages. |
| kiwix-shelf-* (10) | `ghcr.io/kiwix/kiwix-serve` | The library shelves: one container per shelf. |
| filebrowser | `hurlenko/filebrowser` | The shared files. |
| libretranslate | `libretranslate/libretranslate` | Optional translation engine (profile `translator`). |
| unifi | `lscr.io/linuxserver/unifi-network-application` | Kit: the UniFi controller for the access point. |
| unifi-db | `mongo:7.0` | Kit: the controller's database (downloaded at the network stage). |
| omada | `mbentley/omada-controller:6.4` | Kit with a TP-Link Omada access point: its controller, instead of UniFi. Needs a fairly recent processor or a Pi 5. |
| nginx | `nginx:1.31-alpine` | The web server in front of everything: one address, the certificate, and who may open what. |

## Appendix B: The last stage (start), line by line

**This is only the last of setup's stages, `start`.** Setup asks other questions before it (the terms notice with **I AGREE**, *Is this computer on unmetered internet right now?*, time zone, call sign and title, find-by-name, storage, content, weather) and after it (the network and the helpers). The full list, in order: [the setup questions](#install-over-the-internet-raspberry-pi-or-pc) (step 4 under *Install with a join code*) and the install guide, part F.

What `bash setup/setup.sh start` prints, and what each line means. First recorded on the go box on 21 Oct 2026; brought up to date on 24 Dec 2026 from the setup program of 2026.12.22-test (checked against the program's own lines, not a new recording on a station).

| Line on screen | What is happening |
|---|---|
| `If it asks for a password, type the one you sign in to this computer with. …` | Which password sudo wants: this computer's own, the one you sign in with (Guide A1). Your typing doesn't show: that is normal. |
| `== Start the server` | The start stage begins. |
| `Where will this server run?` / `y = a portable kit …` / `n = the main station …` / `Is this a portable kit? [Y/n]` | Yes for a go box or any server carried to a shelter: it makes its own network and hands out addresses (`docker-compose.kit.yml`). No for a main station that joins the network already there. |
| `What kind of kit is this?` / `1 USB stick only …` / `2 Full kit …` | Kits only. **1** is a messaging server: forms, with messages leaving on a Message Transfer USB (no Pat, library, File Browser or translator). **2** is everything. Enter keeps the earlier answer; a new Pi offers 1, any other computer 2. The Trailer: 2. |
| `What is this station for?` / `1 Public messages …` / `2 Served agency …` / `3 Both` | Which forms visitors are offered. Change it later on the Manager's System tab, **Features** card. |
| `After the admin account, setup installs and starts the server's programs by itself …` | No more questions in this stage after the admin account. |
| `Site settings from …kit-settings-YYYYMMDD.tar.gz (files already here are kept)` / `Unpacked.` | Unpacks the website, theme, info pages and forms library made on a working station (an install stick brings one). The web server settings always start from this release's own copy (since the release after 2026.12.22-test). Files already on this server are not overwritten. With no such file: `Site settings: the standard pages (no kit-settings file here; that's fine).` |
| `Winlink forms: not installed yet …` | Only with no forms library: install it later on the Manager (General, **Winlink standard forms**; needs internet once). |
| `Certificate: made for this server (10 years) …` | A certificate for https made here (first run only). Browsers warn once on the Manager's sign-in page: choose Advanced, then Continue. |
| `== Manager admin account` / username, password, `Again:` | The Manager admin (Guide A2). Asked only once per server. |
| `Saved (as a hash, never the password itself) in winlink_forms/.env.` | Only a scrambled copy is kept. |
| `Web server settings: this kit's own name added …` | The web server also answers to this kit's name (for example `kj6ttn-gobox.local`). The old copy is kept as `nginx.conf.before-kit`. |
| `Loading the server's programs (Docker images) …` / `ok  Image 5 of 23: …` / `23 image(s) loaded` | The programs come from the saved images (install stick, seed drive or share), so no internet is needed. While each loads the line moves: spinner, time so far, and the usual time. On a second run, images already loaded are skipped. |
| `Made the containers' shared network (eoc).` | First run only: the private network the containers use to reach each other. |
| `Starting everything (docker compose up -d)...` / `ok  Starting the containers` | Every container is created and started. They restart by themselves after a power cut. |
| `ok  Giving the programs time to start   0:20` | A 20-second pause so the programs are ready before they are checked. |
| `== Health check …` then `OK  container …` lines | Each container is running (and healthy, where it reports that). |
| `WARN  library: no books yet on 10 shelf(s) …` | **On a new station with no library books yet** (content skipped). Expected until books are copied. (2026.12.22-test showed a FAIL line for each empty shelf and a 502 for the first shelf page instead.) |
| `OK  page home (/): 200` and the other pages | The main pages answer through the web server as a visitor would see them. 200 means OK; 302 means "go to another page". |
| `OK  drive / …`, `OK  drive /srv/data …` | Free space on the system drive and the data drive. |
| `OK  processor temperature 27 C`, `OK  load …`, `OK  memory …` | Heat, how busy it is and free memory (normal ranges: [HEAT-AND-PERFORMANCE.md](HEAT-AND-PERFORMANCE.md)). |
| `OK  clock: set from a time server` | The clock is right. With no internet it says so as a WARN; that is normal. |
| `== 39 OK, 0 WARN, 0 FAIL` | The count (the number of lines differs from station to station; the Trailer had 47 OK). Any FAIL line says what to look at. With no internet, the clock line is a WARN: that is normal. |
| `Next: sign in to the Manager (https://<name>.local/forms/login) …` | What to do next: station call sign, place (This site) and website title, File Browser's first password (Guide A4). |
| `== Start-up check` / `OK: it starts from 'Ubuntu …' first` | The computer starts from its own drive, not a USB stick left in. |
| `== How to reach this server …` | The connection card: name, `.local` name, user, port and addresses, plus the SSH fingerprints PuTTY shows the first time. Also saved in `data/connection-card.txt`. |
| `== Saved in …/.env` | Where this server's answers are kept (private, not in the repository). |

**Running the health check yourself, straight after setup from an install stick:** it may say "Docker is not answering for this user". Sign out and back in first (your user was just added to the docker group), then `bash setup/health-check.sh`.

## Appendix C: What happens at power-on

1. **Power:** with the BIOS set to *Restore AC Power Loss: Power On*, the computer starts by itself when power comes back.
2. **Ubuntu starts** from its own drive (the Start-up check above confirms this).
3. **Networks come up** (netplan): LAN 1 asks for an address (Starlink, an EOC or the house). On a kit, LAN 2 and its three VLANs get the kit's fixed addresses, with or without a cable.
4. **The data drive opens** at `/srv/data` (by its label; `nofail` means a missing drive doesn't stop the start).
5. **Kit services start:** the firewall rules, then the address service (DHCP) and the name service for the kit's networks.
6. **Docker starts, then every container** set to restart (all of them except certbot): the web server, website, forms, library shelves, helpers and, on a kit, the name service and UniFi controller. The site is usually answering within 1-2 minutes.
7. **Find-by-name** (`avahi-daemon`) announces the station's name (for example `simi-eoc-pi.local`).
8. **Timed jobs** run on their own: the library check and (QTH) the certificate at 03:00. Backups are not on a timer: they are made from the Manager.

Nothing needs to be typed after a power cut. **How long:** the pages usually answer within 1–2 minutes of power coming back. To check, at the server:
```
cd ~/docker/auxcomm && bash setup/health-check.sh
```
