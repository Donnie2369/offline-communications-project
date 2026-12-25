# Starting a Computer from the USB Stick

A plain-words guide for shelter volunteers.

You have a USB stick with our system on it. You have a borrowed or donated computer. This guide shows you how to make the computer start from the stick instead of from its own disk. People call this "booting" from USB.

Our stick runs a Linux system (like Ubuntu). It works on most normal Windows laptops and desktops made in roughly the last 12 years. It works with Secure Boot turned on (more on that below).

**Nothing in this guide erases the computer's own disk.** Our system runs from the stick. When you are done, the computer goes back to normal.

## A few words you will see

- **Boot** - start up the computer.
- **Boot menu** - a short list that pops up at power-on. You pick what to start from. It only affects this one start-up.
- **Setup** (also called **BIOS** or **UEFI**) - the computer's built-in settings screens. They appear before Windows loads. Changes here stay until someone changes them back.
- **UEFI** - the modern way computers start. Our stick needs it.
- **Legacy** or **CSM** - the old way computers started. Our stick does not use it.
- **Secure Boot** - a safety check that only lets approved software start. Our stick is approved.
- **Tap** - press and let go, over and over, about twice a second. Do not just hold the key down unless the table says "hold".
- **Fn** - a key on many laptops, usually bottom-left. On some laptops you must hold Fn while pressing F2, F12 and so on.

---

## Step 1. Before you start

1. Plug the stick **directly into the computer**. Do not use a hub, a dock, or an extension cable.
2. If it does not work, **try another USB port**. On desktops, use a port **on the back**. Those are wired straight to the main board.
3. Prefer the **rectangular USB-A ports** over the small oval USB-C ports. Some computers will not start from USB-C.
4. Unplug other USB drives, phones and card readers. Some computers try to start from the wrong one.
5. Plug laptops into the charger.
6. Make sure the computer is **fully off**, not asleep.
   - Windows often only "half shuts down" (this is called **Fast Startup**). The boot menu key may then do nothing.
   - To shut down fully: **hold the Shift key while you click Shut down.** Keep holding Shift until the screen goes dark.
   - Or choose **Restart** instead. Restart always does a full start. Start tapping the boot menu key as soon as the screen goes black.

---

## Step 2. The easy way: from inside Windows 10 or 11

If the computer starts into Windows and you can log in, try this first. You do not need to know any keys.

1. Plug in the stick.
2. Open **Settings**.
3. Windows 11: go to **System > Recovery**. Windows 10: go to **Update & Security > Recovery**.
4. Next to **Advanced startup**, click **Restart now**.
5. A blue screen appears. Choose **Use a device**.
6. Pick the USB stick from the list. The computer restarts into our system.

**Shortcut:** click the **Start** button, click the **power** icon, then **hold Shift** while you click **Restart**. You land on the same blue screen.

**If "Use a device" is missing, or the stick is not in the list:** the computer's start-up system did not see the stick. Try another port (Step 1), then use the boot menu key (Step 3).

**Also on that blue screen:** **Troubleshoot > Advanced options > UEFI Firmware Settings** opens Setup without needing a key. This is handy if the computer starts too fast to catch a key, or if you have a wireless keyboard.

---

## Step 3. The maker's boot menu key

1. Turn the computer **off** (fully - see Step 1).
2. Press the power button.
3. **Straight away, tap the boot menu key** for that maker, about twice a second. Start tapping as soon as you let go of the power button.
4. Keep tapping until a menu appears. If Windows starts loading, you missed it. Shut down fully and try again.
5. In the menu, use the arrow keys to pick the USB stick. Press **Enter**.
   - If the stick is listed twice, pick the one that starts with **"UEFI:"** (for example "UEFI: SanDisk").
6. Our system starts.

**Laptop tip:** if nothing happens, try holding **Fn** while you tap the key (for example **Fn + F12**).

**How sure are we?** If a key is written plainly, we checked it against the maker's own support page or manual. Where it says **"usually"**, we could not confirm it from the maker, and you may need to try a different key or use Step 2.

| Maker | Boot menu key | Setup key | Notes |
|---|---|---|---|
| **Dell** (Inspiron, Latitude, OptiPlex, XPS, Vostro, Precision) | F12 | F2 | Tap when the Dell logo appears. Laptops may need Fn + F2. |
| **Alienware** | F12 | F2 | Same as Dell. |
| **HP** (Pavilion, ProBook, EliteBook, Envy, Omen, desktops) | Esc, then F9 | Esc, then F10 | Tap **Esc** at power-on. A "Startup Menu" appears. Then press **F9** for boot choices, or **F10** for Setup. |
| **Compaq** (older, HP-made) | usually Esc or F9 | usually F10 | Behaves like HP on most models. |
| **Lenovo IdeaPad / Yoga** | F12 (or Fn + F12) | F2 (or Fn + F2) | Many have a **Novo button**: a tiny pinhole or button on the side, often with a curved-arrow symbol. With the laptop **off**, press it with an unbent paper clip. A "Novo" menu appears. Choose **Boot Menu**. |
| **Lenovo Legion** | usually F12 (or Fn + F12) | usually F2 (or Fn + F2) | Usually has a Novo pinhole like IdeaPad. |
| **Lenovo ThinkPad** | usually F12 | F1 | Some models want you to tap **Enter** first. A "Startup Interrupt Menu" appears. Then press **F12** (boot) or **F1** (Setup). Newer ThinkPads may also need a Secure Boot change (see Step 4). |
| **Lenovo ThinkCentre / ThinkStation** (desktops) | usually F12 | F1 | Some models want **Enter** first, as with ThinkPad. |
| **Lenovo IdeaCentre** (desktops) | usually F12 | usually F1 or F2 | |
| **Acer** (Aspire, Swift, Nitro, Predator, TravelMate) | F12 | F2 | **On many Acer laptops, F12 does nothing until it is turned on.** Press F2 for Setup. Go to the **Main** tab. Set **F12 Boot Menu** to **Enabled**. Press F10 to save. Restart and tap F12. Some models have no such option; use Step 2. |
| **Gateway, eMachines, Packard Bell** (Acer brands) | usually F12 | usually F2 (older desktops: Del) | Usually the same as Acer, including the "turn on F12" step. Some older Packard Bell models use F8. |
| **ASUS laptops** (VivoBook, ZenBook, ROG, TUF) | Esc (hold) | F2 | **Hold Esc** down, then press power. Let go when the menu appears. If that fails, enter Setup and press **F8** for the boot menu. |
| **ASUS desktop boards** | usually F8 | Del (or F2) | If F8 does nothing, enter Setup with Del, then press F8 or click **Boot Menu**. |
| **MSI** (boards and laptops) | F11 | Del | Laptops: usually the same keys. |
| **Gigabyte / AORUS** boards | F12 | Del | |
| **ASRock** boards | F11 | F2 or Del | |
| **Toshiba / Dynabook** (Satellite, Tecra, Portege) | F12 | usually F2 | Some older Satellite and Tecra models use F1 or Esc for Setup. On some, you **hold** F12 while turning on. |
| **Samsung** (Galaxy Book, older Samsung laptops) | F10 | usually F2 | Must be **fully off** (not asleep). Tap F10, or try holding it. |
| **Sony VAIO** (Sony-made, 2010-2014) | ASSIST button | usually F2 | With the laptop **off**, press the **ASSIST** button (above the keyboard). Choose **Start from media (USB device/optical disc)**. Older VAIOs: usually F11 for boot, F2 for Setup. |
| **VAIO** (newer, VAIO Corp.) | usually F11 | usually F3 or F4 | Not confirmed. Use Step 2 if unsure. |
| **Microsoft Surface** (Laptop, Pro, Book, Go) | Hold **volume-down** | Hold **volume-up** | Turn off. **Hold volume-down**, press and release power, keep holding until spinning dots appear. To reach Setup: hold **volume-up** instead. **Surface Pro X and other Arm-chip Surfaces cannot run our stick** (see Step 6). |
| **Panasonic Toughbook / Let's note** | usually none at power-on | F2 (or Del) | Press F2 at the Panasonic logo. Go to the **Exit** menu. Use **Boot Override** and pick the stick. Some models show a boot pop-up; this is set under Security > Boot Popup Menu. |
| **Getac** (rugged) | usually F12 | usually F2 | Not confirmed from Getac. Getac's own manual sends you to **Step 2** (Windows Advanced startup), which is the safest route. |
| **Fujitsu** (LIFEBOOK, ESPRIMO, CELSIUS) | F12 | F2 | Press when the Fujitsu logo appears. On some, pressing **Enter** at the logo shows a menu with both. |
| **Intel NUC** | F10 | F2 | If no keys work, the key prompts may be switched off in Setup. Use Step 2. |
| **ASUS NUC** (2023 and later) | usually F10 | F2 | Same as Intel NUC on most models. |
| **Framework** laptops | F12 | F2 | If keys do nothing: unplug power for 35 seconds, then try again. Also try **Fn + Esc** (function-lock), then retry. |
| **System76** (Linux laptops and desktops) | Esc (open firmware) or F7 | Esc (open firmware) or F2 | Open-firmware models: tap **Esc**, choose **One Time Boot**. Most other laptops: F7 boot, F2 Setup. Meerkat mini: F10 boot. Thelio desktop: F8, F11 or F12 boot; Del or F2 Setup. |
| **Razer** (Blade) | usually F12 (some: Esc) | F1 or Del | Tap when the Razer logo appears. |
| **LG gram** | Esc, F10 or F12 | F2 | Varies by model. Try F10 first, then F12, then Esc. |
| **Huawei MateBook** | F12 | F2 | Some MateBook D models show the internal disk twice. Ignore that; pick the USB entry. |
| **Xiaomi / Redmi** laptops | usually F12 | F2 | Press F2 when the Mi logo appears. |
| **Medion** (Akoya, Erazer) | usually F10 | usually F2 | Not confirmed from Medion. |
| **Chuwi** | usually F7 | usually Esc or Del | Not confirmed. Use Step 2 if Windows works. |
| **Beelink** and similar mini PCs (GMKtec, Minisforum, etc.) | usually F7 | Del | Beelink support says tap **Del** for Setup. If F7 fails, use Del, then the **Boot** or **Save & Exit** page's "Boot Override". |
| **Zotac** (ZBOX mini PCs, boards) | usually F8 | Del | If no boot key works: press Del, open the **Boot** page, and choose the stick there. |
| **Anything not listed** | Try F12, then F11, F10, F9, F8, Esc | Try F2, then Del, F1, F10, Esc | Watch the bottom of the screen at power-on. It often says "Press F12 for boot menu" or similar. Or use Step 2. |

---

## Step 4. If the stick is not in the boot menu

Work down this list. Stop at the first one that fixes it.

1. **Different port, firm push.** Go back to Step 1. Try every port. Try the back of desktops.
2. **Pick the UEFI entry.** If you see two entries for the stick, choose the one starting "**UEFI:**". The other one is the old "Legacy" way and will not work.
3. **Fast Boot is on.** Some computers start so fast they ignore the keyboard. Use Step 2 (Windows) instead. Or go into Setup and turn **Fast Boot** (sometimes "Quick Boot") **Off**.
4. **USB boot is turned off.** In Setup, look for **USB Boot**, **Boot from USB devices**, or **External Device Boot**. Set it to **Enabled** / **On**.
5. **Old "Legacy only" mode.** In Setup, look for **Boot Mode**, **Legacy**, or **CSM**. It must allow **UEFI**. Choose "UEFI" or "UEFI and Legacy". (Read Step 5 first if the computer runs Windows.)
6. **Lenovo and some newer laptops ("Secured-core" PCs).** Secure Boot may be set to only allow Windows. In Setup, go to **Security > Secure Boot** and turn **"Allow Microsoft 3rd Party UEFI CA"** to **On**. This keeps Secure Boot on but lets our approved stick start. (Read Step 5 first.)
7. **Secure Boot.** Our stick works with Secure Boot **on**. Leave it on. Only turn Secure Boot **off** as a last resort, after everything above has failed. Write down that you changed it, and turn it back **on** when you are done. (Read Step 5 first.)
8. **Boot order.** If the boot menu key will not work at all, you can put **USB** at the top of the **Boot** list in Setup. Write down the old order and put it back afterwards. (Read Step 5 first.)
9. **A Setup password appears.** Some computers ask for a "supervisor", "administrator" or "BIOS" password when you open Setup. This was set by a school, company or agency. **Stop. Do not guess.** Ask the owner. If they cannot help, use a different computer.

To save Setup changes, most computers use **F10**, then **Enter** (or "Yes").

---

## Step 5. Warning: BitLocker (Windows disk lock)

Many Windows computers lock their disk with **BitLocker**. It is often on without the owner knowing.

- If you **change Setup settings** (Secure Boot, boot order, Legacy/UEFI mode, the "3rd Party" setting), Windows may ask for a **48-digit recovery key** the next time it starts.
- Without that key, the owner **cannot get into Windows** or their files.
- **Do not change Setup settings** on a Windows computer unless the owner is with you and can get their recovery key. (They can often find it at aka.ms/myrecoverykey from another device, if they use a Microsoft account. Work and school computers: their IT department has it.)
- **The one-time boot menu (Step 3) and the Windows "Use a device" method (Step 2) do not change settings.** They are the safe choice. Use them whenever you can.
- If you did change a setting, **change it back** before the owner next starts Windows.

---

## Step 6. Computers that cannot run our stick

Do not spend time on these. Find another computer.

- **Apple Macs with Apple chips (M1, M2, M3, M4 and later, from late 2020).** Cannot run our stick. (Check: Apple menu > About This Mac. If it says "Chip: Apple M...", it cannot.)
- **Intel Macs (2006-2020).** May work.
  1. Plug in the stick. Turn the Mac on and **immediately hold the Option (Alt) key**.
  2. Let go when the disk icons appear.
  3. Choose the one called **"EFI Boot"**.
  4. **Macs from 2018-2020 with a "T2" security chip** block USB start-up by default. The owner must change it in **Startup Security Utility** (in macOS Recovery) to "**Allow booting from external or removable media**". This needs the Mac's admin password. Only do this with the owner.
  5. On many Intel Macs the keyboard, Wi-Fi or trackpad may not work in our system. Plug in a USB keyboard and mouse.
- **Chromebooks.** Not without deep "developer mode" changes that **erase** the Chromebook. **Do not try.**
- **Arm-chip Windows computers.** Surface Pro X, the Snapdragon versions of Surface Pro 9 (5G), Surface Pro 11 and Surface Laptop 7, and other "Windows on Snapdragon" laptops (any Windows laptop with a Snapdragon chip). **Cannot run our stick.** Our stick is built for Intel and AMD chips only. (Check: Settings > System > About. If "System type" says "ARM-based processor", it cannot.)
- **Tablets and very cheap laptops with 32-bit-only start-up.** Some 2013-2016 Atom-chip tablets and netbooks. Usually cannot.
- **Very old computers (roughly before 2010).** They usually only have Legacy start-up, not UEFI. Our stick will likely not start.

---

## Step 7. When you are done

1. In our system, choose **Shut down** (or **Power off**).
2. **Wait** until our system says it is safe to remove the stick, or until the computer is fully off.
3. **Then** pull out the stick.
4. Turn the computer back on. It starts Windows (or whatever it had) as normal.
5. If you changed any Setup settings, **put them back now** (see Step 5).
6. The computer's own disk was **not changed**. Nothing of ours is left on it.
7. Label the stick and return it to the kit.

---

## Sources

- Dell - How to Enter BIOS or UEFI Setup on a Dell Computer: https://www.dell.com/support/kbdoc/en-us/000126121/access-uefi-bios-system-setup-from-windows-on-your-dell-system
- Dell - How to Boot to the Advanced Startup Options Menu in Windows 11 and Windows 10: https://www.dell.com/support/kbdoc/en-us/000147155/booting-to-the-advanced-startup-options-menu-in-windows-10
- HP - Using Computer Setup (Esc / F9 / F10): https://support.hp.com/in-en/document/c04201984
- HP - How to boot from a USB drive: https://www.hp.com/au-en/tech-takes/software/how-to/how-to-boot-from-usb-drive-on-windows-10-pcs.html
- HP - Fast Startup and full shutdown (Shift + Shut down): https://www.hp.com/us-en/tech-takes/software/how-to/how-to-optimize-fast-startup-windows.html
- Lenovo - Recommended way to enter BIOS (IdeaPad, Novo button): https://support.lenovo.com/cz/en/solutions/ht500216
- Lenovo - Recommended ways to enter BIOS (ThinkPad, ThinkCentre, ThinkStation): https://support.lenovo.com/ng/th/solutions/ht500222
- Lenovo - Enable Secure Boot for Linux on Secured-core PCs (archived PDF): https://webcf.waybackmachine.org/web/20220712213922/https://download.lenovo.com/pccbbs/mobiles_pdf/Enable_Secure_Boot_for_Linux_Secured-core_PCs.pdf
- Acer - Why can't I get the F12 Boot Menu to work: https://community.acer.com/en/kb/articles/563-why-cant-i-get-the-f12-boot-menu-to-work-on-my-notebook-or-netbook
- ASUS - How to boot from a USB flash drive (changing boot options): https://www.asus.com/us/support/FAQ/1013017/
- ASUS - NUC POST hotkeys: https://www.asus.com/sg/support/faq/1052727/
- MSI - Z790 board manual (BIOS setup page): https://www.manualslib.com/manual/3181632/Msi-Z790-S01.html?page=46
- Gigabyte - B650 AERO G manual, BIOS setup page: https://www.manualowl.com/m/Gigabyte/B650-AERO-G/Manual/683796?page=35
- ASRock - FAQ (F2 setup, F11 boot): https://www.asrock.com/support/faq.vn.asp?id=152
- ASRock - FAQ (F2 setup): https://asrock.com.tw/support/faq.asp?id=181
- Toshiba - Tecra M7 user manual (F12 boot device): https://www.manualsdir.com/manuals/489056/toshiba-tecra-m7.html?page=166
- Samsung - Boot your PC with a USB drive or other external media: https://www.samsung.com/us/support/answer/ANS10002820/
- Sony - VAIO user guide, booting from external devices: https://www.manualslib.com/manual/643099/Sony-Svt1121.html?page=134
- Microsoft - Boot Surface from a USB device: https://support.microsoft.com/en-US/surface/drivers-firmware/boot-surface-from-a-usb-device
- Microsoft - BitLocker recovery overview: https://learn.microsoft.com/nb-no/windows/security/operating-system-security/data-protection/bitlocker/recovery-overview
- Panasonic - Toughbook reference manual, Setup Utility: https://dl-pc-support.connect.panasonic.com/itn/manual/cfh2/P-2012-0269/referenc/manual/en/chapter39.html
- Getac - B360 user manual: https://manualmachine.com/getac/b360/17905046-user-manual
- Fujitsu - LIFEBOOK E780 manual, entering BIOS setup: https://www.manualslib.fr/manual/972/Fujitsu-Lifebook-E780.html?page=59
- Intel - Enable POST function hotkeys on Intel NUCs: https://www.intel.com/content/www/us/en/support/articles/000089907/intel-nuc.html
- Intel - NUC 12 technical spec, boot device selection during POST: https://edc.intel.com/content/www/kr/ko/publications/specification-nuc12dcm-nuc12edb/boot-device-selection-during-post/
- Framework - How do I enter the BIOS on the Framework Laptop: https://knowledgebase.frame.work/en_us/how-do-i-enter-the-bios-on-the-framework-laptop-HydmWf5Ad.md
- System76 - Boot menu: https://system76.com/support/boot-menu
- Razer - How to access the BIOS settings on the Razer Blade: https://mysupport.razer.com/app/answers/detail/a_id/1541/
- LG - Booting from USB (notebook): https://www.lg.com/us/support/help-library/booting-from-usb-notebook--20154861869766
- Huawei - Two hard disk boot items displayed (F2 / F12): https://consumer.huawei.com/ca/support/content/en-us15827647
- Xiaomi - RedmiBook 15 FAQ (F2): https://www.mi.com/uk/support/faq/details/KA-05031/
- Medion community - Erazer boot key thread: https://community.medion.com/t5/ERAZER-Gaming/Medion-Erazer-Major-X10-boot-key/m-p/166576
- Beelink forum - Can't access boot options menu or BIOS settings: https://bbs.bee-link.com/d/8761-cant-access-boot-options-menu-or-bios-settings
- Zotac - ZBOX user manual: https://www.manualslib.com/manual/862781/Zotac-Zbox.html?page=28
- Apple - Mac startup key combinations: https://support.apple.com/en-au/102603
- Apple - About Startup Security Utility on a Mac with the Apple T2 Security Chip: https://support.apple.com/102522
- University of Wisconsin KB - Booting to the Boot Menu and BIOS: https://kb.wisc.edu/58779
- Ultramarine Linux wiki - BIOS keys: https://wiki.ultramarine-linux.org/en/setup/bioskeys
- KillDisk - Hot keys for Boot Menu / UEFI Settings: https://www.killdisk.com/faq/authoring/hot-key-uefi.html
- Tom's Hardware - BIOS keys by manufacturer: https://www.tomshardware.com/reviews/bios-keys-to-access-your-firmware,5732.html
