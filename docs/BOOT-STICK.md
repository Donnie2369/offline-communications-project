# Starting a laptop from the boot stick

The boot stick turns almost any 64-bit laptop into a message station for a while. Nothing on the laptop
is changed: everything runs in its memory, and the laptop goes back to normal when it is turned off.

## 1. Start the laptop from the stick

Plug the boot stick in, turn the laptop on and press its boot menu key (often F12, F10, F9 or Esc).
Choose the USB stick from the list.

![Laptop boot menu with the USB stick chosen](images/bootstick/boot-01-laptop-boot-menu.jpg)

The KJ6TTN menu waits 30 seconds, then starts **1. Run from memory** by itself. Press an arrow key to
stop the countdown and choose.

## 2. What you will see while it starts (and why the "errors" are OK)

Starting takes 1 to 3 minutes on most laptops, up to 10 on old or slow ones. Leave the boot stick in
until the screen says you can remove it. Along the way the screen shows a few things that look like
trouble but are normal.

**A blank screen for a while is normal.** Some laptops and Macs show nothing at all for a minute or more.
On the tested 2017 MacBook Pro (22 Nov 2026) the long blank came **after** the Ubuntu logo, before the start
questions. Wait. Only if it stays black for more than 5 minutes (10 on an old laptop), turn it off,
start again and choose **2. safe graphics**.

![Copying into memory](images/bootstick/boot-03-copying-into-memory.jpg)

**"Copying into memory"** is the stick loading itself into the laptop's memory.

![mount ... failed: No such device](images/bootstick/boot-04b-mount-failed-normal.jpg)

**`mount: mounting /dev/sda1 on /cdrom failed: No such device`** (and sda2, sda3...). Before copying
itself, the stick looks at every drive in the laptop to find itself. sda1, sda2 and sda3 are the
laptop's own drive (Windows). It can't open those, so it says "failed" and moves on to the USB stick.
The last line, `mount -t tmpfs ... /cdrom_swap`, is it making room in memory for the copy. Nothing on
the laptop is touched.

![A plain blue screen](images/bootstick/boot-05-blue-pause.jpg)

**A plain blue screen for a minute or more.** It is still copying. Just wait.

![Start-up lines](images/bootstick/boot-06-startup-lines.jpg)

**Start-up lines**, some in orange, and lines such as `Temporary failure resolving 'archive.ubuntu.com'`.
The laptop is offline on purpose, so it cannot reach the internet to look for updates. All normal.

## Apple Macs

Hold **Option** while the Mac starts, then choose the yellow **EFI Boot** disk. Nothing on the Mac is changed.
The full steps for each kind of Mac (including the setting a 2018-2020 Mac with the T2 chip needs first) are in
the stick's **README.txt**.

| | Macs | Notes |
|---|---|---|
| **Tested, works** | MacBook Pro 13-inch 2017, four Thunderbolt 3 ports (MacBookPro14,2), macOS Ventura (22 Nov 2026) | Built-in keyboard and trackpad work. The KJ6TTN menu did not show (choice 1 starts by itself after 30 seconds); Ubuntu logo, then a long blank screen, then the start questions. Its clock was 8 hours fast: use **Fix** on the Check the time page. |
| **Expected to work** (not tested yet) | Other 2016-2017 MacBook Pros (MacBookPro13,x and 14,x), the 12-inch MacBook 2015-2017; Intel MacBook Pro, MacBook Air, iMac and Mac mini from 2012-2015 | Same start-up as the tested Mac. |
| **Untested** | Intel Macs from 2007-2011; 32-bit-firmware Macs from 2006-2007; Macs with the T2 chip (2018-2020) | The stick is built for them. On a T2 Mac it starts choice 6 (its keyboard and trackpad) by itself. |
| **Will not work** | Macs with an Apple chip (M1 and newer); the first Core Duo Macs from early 2006 | Apple-chip Macs cannot start from any USB stick. A way to run the kiosk inside them is planned. |

Wi-Fi on a Mac may not work from the stick; the kiosk doesn't need it. Please tell the project team which Mac you
tried (Model Identifier from About This Mac › System Report), whether it worked, and which choice you used.

## 3. Leave the boot stick in and answer the start questions

![The start screen once the laptop runs from memory](images/bootstick/boot-07-remove-stick-now.jpg)

(The photo is from an older version, which said to remove the stick.) Since 19 Nov 2026 the screen says
**"Leave the boot stick in"**: the laptop runs from memory, so pulling it out would not stop it, but left in
it keeps the laptop's log and can be its backup stick. Answer the start questions; the top of each page
shows the time left for all of them (about 2 minutes). For the backup stick, choose **the boot stick**
(offered first) or another stick: the backup gets a copy of every message. Messages for the radio operator
go on a second stick (a second boot stick works too).

If a red box says **"No Winlink forms found"**, the boot stick has no Winlink standard forms zip. Put
the zip in the stick's **forms** folder (on any Windows or Mac computer), then start the laptop again.

## 4. Before the public uses it: check Num Lock

If the laptop has a number pad on the side, make sure **Num Lock is on** (its light is lit, or a number
typed on the pad shows up in a text box). With Num Lock off, the pad's keys act as arrows, Page Up/Down,
Home and End, and someone typing a phone number can jump around the page instead. Check it again after
any restart.

## 5. Turning it off

Use **Manager > System > Turn off** (it asks "Turn this laptop off now?"). Plug a stick in first if any
message is not on one yet. The screen then shows the Ubuntu logo with a spinner while it closes down;
wait for the laptop to switch itself off.

![Turning off](images/bootstick/boot-08-turning-off.jpg)

## Making a boot stick (Rufus, on Windows)

![Rufus settings](images/bootstick/rufus-01-settings.png)

Choose the stick and the `.img.xz` file, then press START. Choose **DD** if asked.

![Erase warning](images/bootstick/rufus-02-erase-warning.png)

Everything on the stick is erased.

![Writing](images/bootstick/rufus-03-writing.png)

![Done](images/bootstick/rufus-04-done.png)

Wait for a green **READY**. Do not press START again.
