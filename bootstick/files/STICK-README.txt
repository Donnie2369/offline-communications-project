KJ6TTN BOOT STICK
=================

What it is
  A message station that runs from this stick on any laptop. The laptop's own drive and Windows are never
  touched. Messages are written to a Message Transfer USB stick in Winlink Express format.

How to start it
  1. Turn the laptop fully off. (From Windows: hold Shift while you click Shut down, so Windows really
     turns off and the laptop listens for the boot menu key.)
  2. Plug this stick in. Press Power, then keep tapping the boot menu key for your laptop (list below),
     about once a second, until a menu appears.
  3. Choose the USB stick. It may be called "USB", "USB HDD", "USB Memory", "UEFI: <stick name>" or
     "KJ6TTNBOOT".
  4. At the KJ6TTN menu, choice 1 "Run from memory" starts by itself after 30 seconds (press an arrow key to stop the countdown and choose). Copying into memory
     takes 1 to 3 minutes on most laptops, up to 10 on old or slow ones.
     While it copies you may see a few lines like
        mount: mounting /dev/sda1 on /cdrom failed: No such device
        mount -t tmpfs -o size=... /dev/shm /cdrom_swap
     That is normal: it looks past the laptop's own drive (sda1, sda2...) to find the boot stick, then makes
     room in memory. Nothing on the laptop is changed. Just wait.
     After that the screen may stay plain blue for a minute or more, or fill with start-up lines
     (some in orange, some saying "Temporary failure resolving archive.ubuntu.com" because it is
     offline on purpose). All normal. Just wait for the start screen.
  5. Leave this stick in. Once the screen says the laptop runs from memory, pulling it out does not stop
     the laptop, but left in it keeps the laptop's log and can be its backup stick.
  6. Answer the start questions. For the backup stick, choose this boot stick (it stays in) or another
     stick: the backup keeps a copy of every message in case the laptop loses power. Messages for the
     radio operator go on a second stick (a second boot stick works too). Each laptop needs its own boot
     stick while it runs; a laptop with one USB port needs a small USB hub.
  7. Before the public uses it: if the laptop has a number pad, check Num Lock is ON (light lit, or a
     number typed on the pad appears). Off, the pad's keys act as arrows and Page Up/Down instead.
     Check again after any restart.

Boot menu key by laptop maker
  Tap the key right after pressing Power. "Fn+" means hold the Fn key too.

  Acer, Gateway, eMachines, Packard Bell .... F12  (if nothing happens: F2 for setup, then turn on
                                               "F12 Boot Menu" on the Main page)
  Alienware ................................. F12
  ASUS ...................................... Esc  (some older models F8)
  Dell ...................................... F12
  Dynabook / Toshiba ........................ F12  (tested: Toshiba Satellite C655D)
  Framework ................................. F12
  Fujitsu ................................... F12
  Gigabyte / Aorus .......................... F12
  HP ........................................ Esc, then F9 (or F9 straight away)
  Huawei MateBook ........................... F12
  Lenovo ThinkPad ........................... F12  (some: Enter, then F12)
  Lenovo IdeaPad / Yoga / Legion ............ F12 or Fn+F12; or the small "Novo" pinhole button
                                               beside the power socket, then "Boot Menu"
  LG gram ................................... F10
  Microsoft Surface ......................... hold Volume Down while pressing Power; let go when the
                                               logo appears
  MSI ....................................... F11
  Samsung ................................... Esc  (some models F10)
  Sony VAIO ................................. F11, or the ASSIST button with the laptop off

  Not on the list, or the key does nothing?
    From Windows 10 or 11: hold Shift and click Restart, then choose "Use a device" and pick the USB stick.

Make a laptop start from the stick by itself (no key to press)
  Set "USB" first in the laptop's start-up order. With the stick in, it starts the message station; without
  it, Windows starts as usual. Set it up once per laptop, before an event:
  1. Get into the laptop's setup screen (BIOS):
       From Windows 10 or 11: Settings > System > Recovery (Windows 10: Update & Security > Recovery) >
       Advanced startup > Restart now. Then Troubleshoot > Advanced options > UEFI Firmware Settings >
       Restart.
       Or at power-on, tap the setup key: F2 on most laptops (Acer, ASUS, Dell, Lenovo, Samsung, Toshiba,
       Dynabook, Fujitsu), F10 on HP (Esc then F10), Del on Gigabyte and MSI, F1 on some ThinkPads.
       Older laptops (Windows 7 era, like the Toshiba C655D) have no "UEFI Firmware Settings": use the key.
  2. Find the Boot page (or "Boot Order", "Boot Priority", "Startup").
  3. Move "USB", "USB HDD" or "USB Storage Device" to the top. On many setup screens: select it, then F5/F6
     or +/- to move it.
  4. Save and exit: usually F10, then Yes.
  Some laptops only list a USB stick that is plugged in while you are in the setup screen: plug it in first.

Will not start from this stick
  Chromebooks; laptops too old for 64-bit (most from before about 2008); Macs with an Apple chip (see below).

Apple Macs (22 Nov 2026; tell the project team which Macs you try: model, year, worked or not, which choice)
  Find out which Mac it is: Apple menu > About This Mac. It shows the year and the chip ("Intel" or "Apple M1",
  "M2" and so on); System Report shows the "Model Identifier" (like MacBookPro14,2). Only start a Mac you are
  allowed to (ask its owner). Nothing on the Mac is changed: the stick runs in memory.

  Which Macs work (updated as testers report):
    TESTED, WORKS    MacBook Pro 13-inch 2017, four Thunderbolt 3 ports (MacBookPro14,2), macOS Ventura.
                     Built-in keyboard and trackpad work. Start: Option, "EFI Boot". (22 Nov 2026)
    EXPECTED TO WORK (not tested yet; same kind of Mac as the tested one)
                     Other MacBook Pros from 2016-2017 (MacBookPro13,x and 14,x) and the 12-inch MacBook
                     2015-2017: the same start-up and the same kind of built-in keyboard and trackpad.
                     Intel Macs from 2012-2015 (MacBook Pro, MacBook Air, iMac, Mac mini): the same start-up;
                     their keyboard and trackpad are the ordinary kind that works on any laptop.
    UNTESTED         Intel Macs from 2007-2011; the first Intel Macs with 32-bit firmware (2006-2007);
                     Macs with the T2 chip (2018-2020, choice 6). The stick is built for them; nobody has tried yet.
    WILL NOT WORK    Macs with an Apple chip (M1, M2, M3, M4 and newer; 2020 on): they cannot start from any USB
                     stick, by Apple's design (a way to run the kiosk inside them is planned). The very first
                     Core Duo Macs from early 2006.
  Wi-Fi on a Mac may not work from the stick; the kiosk doesn't need it.

  Intel Macs, 2007 to 2017 (MacBook, MacBook Pro, MacBook Air, iMac, Mac mini, Mac Pro):
    1. Turn the Mac off. Plug in the stick (a USB-C Mac needs a USB-C to USB-A adapter).
    2. Press Power and at once hold the Option key (Alt on a PC keyboard) until the start-up disks show.
    3. Choose the yellow disk named "EFI Boot" and press Enter (or click the arrow under it).
    4. What you will see (the tested 2017 MacBook Pro): the KJ6TTN menu may not show at all (it starts
       choice 1 by itself after 30 seconds), then the Ubuntu logo, then a BLANK screen for a long while
       (a minute or more), then the start questions. That is normal: wait. Only if it is still blank after
       5 minutes, start again, press an arrow key as soon as you choose "EFI Boot", and choose 2 "safe graphics".
    5. Check the time page: the Mac's clock may be hours out (the tested Mac was 8 hours fast). Type the real
       date and time and press Fix (7:45 PM, 19:45 or 1945 all work), then "Yes, that's right".
    If the built-in keyboard or trackpad does not work, plug in a USB keyboard and mouse. A lock icon and a
    password box means a firmware password: only the owner can type it.

  Intel Macs from 2006-2007 with 32-bit firmware (for example MacBook2,1, Mac mini 2,1, the first Mac Pro):
    the same steps; the stick has the start-up file they need. The very first 2006 Intel Macs (Core Duo, not
    Core 2 Duo) cannot run this stick at all.

  Intel Macs with the T2 chip, 2018 to 2020 (MacBook Pro and Air 2018-2020, Mac mini 2018, iMac 2020,
  iMac Pro, Mac Pro 2019). These need a setting changed first, by the Mac's owner (it needs an admin password):
    1. Turn the Mac on and at once hold Command + R until the Apple logo, to start macOS Recovery.
    2. Menu bar: Utilities > Startup Security Utility. Sign in with an admin account.
    3. Secure Boot: choose "No Security". Allowed Boot Media: choose "Allow booting from external or removable
       media". Quit, and turn the Mac off.
    4. Start as above (hold Option, choose "EFI Boot"). On these Macs the stick starts choice 6 "Mac with the
       T2 chip" by itself after 30 seconds: the built-in keyboard and trackpad work with that choice. If they
       do not, plug in a USB keyboard and mouse, start again and choose 1.
    5. Afterwards, the owner puts both settings back (Full Security; Disallow booting from external media)
       the same way. Write down that you changed them.

  Macs with an Apple chip (M1, M2, M3, M4 and newer; 2020 on): cannot start from any USB stick, by Apple's
  design. A version that runs inside these Macs from the stick is being built; until then, use a PC or an
  Intel Mac.

If the laptop goes straight to Windows
  Secure Boot can stay on (this stick is signed). Try the boot menu key again, use the Shift + Restart way
  above, or turn on "USB boot" in the laptop's setup screen (BIOS). A laptop with a setup password needs
  that password.

If the screen goes black after choosing "Run from memory"
  A black screen for a while is normal: the laptop is copying the stick into memory (1 to 3 minutes, old
  laptops up to 10), and some laptops and Macs show nothing at all until the Ubuntu logo. Wait. Only if it
  stays black longer than that (or the laptop's light shows it has stopped), turn it off, start again, and
  choose 2 "safe graphics" at the KJ6TTN menu.

Low-memory laptops (under 4 GB)
  If it stops while copying into memory, choose 3 "Low-memory laptop" at the KJ6TTN menu. It runs from the
  stick instead, so leave the stick in the whole time.

Turning it off
  Manager, System tab, "Turn off this laptop". It checks every message is on a stick first. The laptop
  forgets everything when it is off: messages are kept only on the sticks.

Winlink forms
  The message form needs the Winlink standard forms. Put the forms zip file in the "forms" folder on this
  stick. A newer zip in that folder is used the next time the laptop starts.

Tested laptops (tell the project team about yours: maker, model, year, worked or not, which menu choice)
  Toshiba Satellite C655D (2010, 3 GB, AMD E-240): works, choice 1, about 5 minutes to start.
  Lenovo ThinkPad, type 21RK (2026): works, started from the stick after changing the boot order, about 5
    minutes to the start screen; the laptop's own system started normally afterwards (field test, 18 Nov 2026).

What this stick keeps (19 Nov 2026)
  KJ6TTN-boot-stick/logs     the laptop's log, if the station that made this stick turned logging on
                             (R&D and Field Test stations do). What the programs did: pages opened, sticks
                             plugged in, errors. No message contents. KEEP THIS FOLDER: when the stick is
                             plugged into a KJ6TTN station, the station collects the logs for the project team.
  KJ6TTN-boot-stick/sync.txt one line each time a station collected from this stick: which station, when,
                             what it took. Another station reads it so the same work is not done twice.
  KJ6TTN-messages            if this stick was the backup or message stick: copies of the messages. These
                             are people's messages: keep the stick safe, and clear them once delivered.
  Do not rename this stick: laptops find it by its name, KJ6TTNBOOT.

