# Portable kit build log (Beelink Mini S)

A step-by-step record of building the portable go-box server, so it can be repeated. Photos for each step are kept with the project slides.

## Parts
| Part | Model | Notes |
|---|---|---|
| Mini PC | Beelink Mini S13, Intel N150, 16 GB DDR4, 512 GB SSD (board "MINI S2 V0.1"), part MINIS13-N150-16512W64-HD/NB, BIOS family MS2V | 2 × 2.5 GbE, 12 V 3 A DC. Wi-Fi/Bluetooth card removed (Step 1a). Keep the paper manual from the box with the kit; a scan goes in the Recovery Kit |
| Main storage | Samsung 990 EVO Plus 4 TB NVMe (MZ-V9S4T0) | Library and data |
| Backup drive | SanDisk Extreme Portable SSD 4 TB (SDSSDE61-4T00), USB 3.2 Gen 2 | Kit backups |
| Power | Stock 12 V 3 A adapter (MASS POWER E036-1T1203000VU), barrel plug replaced with Anderson Powerpole (PP15, 15 A contacts) | Runs from the kit 12 V supply |
| 12 V regulator (one per go box) | 120 W DC-DC converter, 8–40 V in, 12 V 10 A out (label "2636-3"; Amazon FNSKU X002XRQBW5). Added 28 Nov 2026 | Sits between the kit's 12 V supply or battery and the go box, so the Beelink always gets a steady 12 V. A charging battery (13.6–14.4 V) and a Tesla socket (15.4 V) are both above the Beelink's 12 V rating. Fuse its input. **Before the first use, check which wire is which with a meter and the label** (input + and −, output − and +), and meter about 12 V on the output with nothing connected. Not yet tested on the go box. |
| Switch | IM-PS054BGE, 4 × 802.3at PoE + uplink, 12–48 V DC | Unmanaged |

## Step 1: fit the 4 TB drive (done 2026-10-20)
1. Unplug the power and hold the power button for a few seconds to drain it. Touch bare metal before handling the drive.
2. Remove the four screws from the base and lift the cover.
3. The board has two M.2 slots:
   - **left, "M.2 SATA3/NVMe 2280":** the original 512 GB drive with Windows. Leave it there;
   - **right, "M.2 PCIe 3.0 x1" (SSD2):** empty. The 4 TB goes here.
4. Slide the Samsung into the right slot at about 30°, label side up. Press it flat; it lies over the RAM stick, which is normal. Fasten it with one screw from the bag through the notch at the end.
5. Check that no cables are pinched, then refit the cover.

**Why this slot:** it runs at about 800–900 MB/s. That's about 7 times what gigabit Ethernet can carry, so it is never the bottleneck for people using the library. The right slot is NVMe only, so the original drive (which may be SATA) stays on the left.

## Step 1a: take out the built-in Wi-Fi/Bluetooth card (security; added 14 Nov 2026)
**Why:** the station never uses the computer's own Wi-Fi or Bluetooth (people connect through the access point). A
radio switched off in software can be switched back on by anyone who takes control of the server; a card that
isn't there can't. The Mini S13's Intel AX101 card carries both Wi-Fi and Bluetooth, so removing it removes both.

**What you lose:** the computer can no longer join a venue's Wi-Fi or a phone hotspot by itself. Internet still
comes in on the second network port (Starlink, a router), or a USB Wi-Fi adapter can be added on purpose.

**Photos:** to be taken at the next build, one per step, for removal and for putting it back
(`images/builds/radio-card/`).

Remove (power unplugged, about 10 minutes):
1. Unplug the power and hold the power button for a few seconds to drain it. Touch bare metal first.
2. Check the base for a warranty sticker over a screw. Remove the four screws from the base and lift the cover
   (same as Step 1).
3. Find the small card with **two thin wires** clipped to it (the Wi-Fi/Bluetooth card). **Take a photo first**
   showing which wire goes on which socket.
4. Unclip each wire by lifting its small round connector **straight up** (a fingernail or plastic tool; don't pull
   the wire).
5. Remove the card's one screw. The card springs up at an angle; slide it out of its slot.
6. **Tape each wire end** (electrical tape or Kapton) so it can't touch the board. Leave the wires in place.
7. Check no wire is pinched, refit the cover and screws.
8. Put the card and its screw in a small bag labelled "Beelink Wi-Fi/BT card, go box" with the kit's spares.
9. Start the computer and run the health check (`bash setup/health-check.sh`): it should say
   **"radios: no Wi-Fi or Bluetooth hardware in this computer"**. From then on, a radio that appears is a WARN.

Put it back (only if a radio is needed again):
1. Power unplugged as above; cover off.
2. Slide the card into its slot at an angle, press it flat, fit its screw.
3. Untape the two wires and press each connector straight down onto its socket until it clicks (match the photos
   taken when removing; the card's sockets are usually marked 1 and 2, or MAIN and AUX).
4. Cover on, start the computer. The health check will warn once that a radio appeared; if that was on purpose,
   clear it with `rm data/health/radios.txt` in the server's folder.

## Step 2: 12 V power with Anderson Powerpoles (done 2026-10-20)
1. Cut the barrel plug off the stock adapter, leaving enough cable on the Beelink side.
2. **Check polarity with a meter before crimping:** the Beelink plug is normally centre-positive. Mark the positive wire.
3. Crimp PP15 contacts onto both wires and fit the housings in the ARES/RACES standard layout: red on the right and black on the left, with the tongue on top and looking at the contact end.
4. Before plugging into the Beelink, meter the Powerpole end on the 12 V supply: about 12 V with the correct sign.
5. **Fuse:** an inline fuse in the positive lead of the Beelink's 12 V run. The owner fitted a **3 A** fuse, matching the adapter's 3 A rating. Normal draw is about 1 A (8–15 W). If it ever blows under full load (all cores busy plus a USB drive), 4 A is the next step up, still well within the 16–20 AWG wire.

## Field note: the go box on about 14 V (26–28 Nov 2026)
**What happened:** the go box ran the whole Thanksgiving weekend, 26–28 Nov 2026, on the shack's 12 V supply set to about **14 V**, and worked fine. It ran about 30 hours straight before the one shutdown, and that shutdown was a **house breaker** tripping (a space heater on the same circuit), not the voltage. The go box's own log showed a clean, sudden power loss, with no overheating, no crash and no warning before it. After the restart it was set back to 12 V.

**What it means:** this Beelink tolerated ~14 V for days. Some owners online report trouble when these 12 V mini PCs are fed more than 12 V, and the maker rates it at 12 V, so 14 V is still **outside its rating**. Our result is one unit over a few days, not proof it is safe long-term.

**What we do:**
- **For normal use, feed it 12 V.** Use the go box's **12 V regulator** (see Parts) whenever the source can be above 12 V: a supply set to 13.8–14 V, a battery on charge (13.6–14.4 V), or a vehicle socket (up to 15.4 V on a Tesla).
- **In a pinch, ~14 V straight in has worked.** If the regulator fails or isn't to hand, the go box can run on a 13.8–14 V supply rather than be off. Meter it, and keep it at 14 V or below. **Never feed it the 15.4 V of a Tesla socket unregulated.**
- **A shutdown is not automatically the voltage.** Check the log before blaming the supply: a sudden stop with no "shutting down" line means the power went away (breaker, fuse, plug, battery). The commands are in the user guide's troubleshooting.

## Powering the kit from a vehicle (noted 2026-11-15)
- **Regulate to 12 V.** A vehicle's "12 V" socket is often higher: a Tesla (2022 and later, 16 V lithium low-voltage battery) measured **15.4 V** at its rear socket; most cars give 13.5-14.5 V with the engine running. The go box (Beelink) is rated 12 V and the maker says 13-14 V is already outside its range. Put a 12 V regulated step-down converter (rated for at least 20 V in, 10 A or more out) between the vehicle and the RIGrunner, or at least on the go box's feed. Each go box now has its own (see **12 V regulator** in Parts): its 8–40 V input takes a vehicle socket or a charging battery. Meter the output side: about 12 V.
- **Tesla: turn on Camp Mode** (or Keep Climate On) before the event. Otherwise the car goes to sleep and switches the socket off, which drops the go box mid-event.
- **Fuse the vehicle feed at 10 A** (inline fuse at the socket plug, before the converter). The Tesla Model Y outlets are rated 12 A continuous, 16 A peak, with an electronic fuse that may not reset by itself once tripped, so ours must blow first. Tesla's manual also advises against non-Tesla accessories in these outlets; it worked at the 15 Nov park test, but watch for warnings on the car's screen.
- **What 10 A runs (rough):** 10 A x 15.4 V = about 150 W in. Keep it to about 8 A (about 120 W) for all-day use, and allow about 10% loss in the 12 V converter: **about 110 W for the kit.**

  | Load | Typical | Peak |
  | --- | --- | --- |
  | Kit without laptop (go box, Starlink Mini, switch, access point), measured 15 Nov | 42 W (2.7 A) | 66 W (4.3 A) |
  | Kit with laptop charging, measured at the fair 24 Oct | 65 W (4.2 A) | 74 W (4.8 A) |
  | Room left within 110 W | about 45 W | about 35 W |

  The room left covers, for example, a second access point (about 15 W) or a receive-only radio. **A transmitting radio does not go on this feed** (a 50 W mobile draws about 10 A on transmit by itself): give it its own fused battery feed.

## Step 3: connections (done 2026-10-20)
- **Front:** keyboard and mouse in the two USB-A ports.
- **Back, top to bottom:**
  - 12 V power (barrel jack);
  - HDMI to the monitor;
  - **LAN 1** (upper network port): the blue patch cable, for the internet or Starlink side during the build;
  - **LAN 2** (lower network port): empty for now; later the shelter switch or access point;
  - two more USB-A ports (the SanDisk backup drive goes here or in front).

## Step 4: check the BIOS (done 2026-10-20)
- Del opens the BIOS (AMI Aptio). The **Setup Prompt Timeout is 1 second**, which is why Del and F7 are easy to miss. If Windows setup starts, Shift + F10 then `shutdown /r /fw /t 0` restarts straight into the BIOS.
- **Advanced > NVMe Configuration** lists the Samsung 990 EVO Plus 4TB. The 512 GB drive is **SATA**, so it only shows on the Boot page ("SSD 512GB"). That confirms keeping it in the left slot.
- Nothing was changed in the BIOS.

## Step 5: Ubuntu installer USB (done 2026-10-20)
- Ubuntu Server 26.04.1 downloaded from the server's own Recovery Kit card (Download button added the same day); SHA-256 matched (`cc8a95cd...117f1d927`).
- Written with Rufus 4.15 portable (also from the kit) to a 128 GB SanDisk Ultra USB 3.0 stick: ISO mode, MBR / BIOS or UEFI, **3 min 28 s**.

## Step 6: install Ubuntu Server (done 2026-10-20, about 25 minutes)
- Started from the stick with **Save & Exit > Boot Override > UEFI: USB, Partition 1**.
- Installer choices: English; English (US); Ubuntu Server (not minimized), no third-party drivers; network on enp1s0 (DHCP); default mirror (passed).
- **Storage:** the installer picks the 4 TB first, so change it to the **512 GB**. LVM on, no encryption. `/` resized from the default 100G to the full 473.886G. The 4 TB is left as free space.
- Profile: server name **kj6ttn-gobox**, user **kj6ttn**. Ubuntu Pro skipped. OpenSSH installed with password sign-in. No snaps.
- About 7 1/2 minutes to "Installation complete", plus about 3 minutes for the first start. The first-start login prompt is hidden among cloud-init lines: wait, then press Enter.

### Result (read-only check)
| Item | Result |
|---|---|
| sda, SSD 512GB (SATA) | /boot/efi 1G, /boot 2G, / 473.9G on LVM |
| nvme0n1, Samsung 990 EVO Plus 3.6T | blank, not mounted |
| enp1s0 (LAN 1) | up, DHCP address |
| enp2s0 (LAN 2), wlo1 (Intel AX101 Wi-Fi) | down (not connected) |
| Failed services | systemd-networkd-wait-online only (waits for LAN 2 and Wi-Fi; fix: mark LAN 2 optional) |
| Clock | UTC (time zone not set yet) |
| Waiting | 26 updates, 1 firmware update |

The step-by-step guide with recreated screens is the project doc "Making a bootable USB stick from the Recovery Kit".

## Step 7: updates, time zone, find-by-name, 4 TB, Docker (done 2026-10-20)
- `apt full-upgrade`: 38 packages (54 MB), then a restart; 0 updates left. Time zone America/Los_Angeles.
- `avahi-daemon` installed: the kit answers as `kj6ttn-gobox.local`.
- 4 TB: one GPT partition, ext4, label `kitdata`, mounted at `/srv/data` (fstab by label, `nofail`): 3.6T, 3.4T free.
- Docker 29.9.2 and Compose v5.6.0 from Docker's own repository (`resolute stable`); user kj6ttn in the docker group.
- Start-up order (`efibootmgr`): Ubuntu first, then the EFI shell; no USB entry. A stick left in is only used when picked with F7 / Boot Override. Full lock: BIOS Boot tab, USB option Disabled (optional). `setup.sh` now checks this and warns if a USB device is first.
- Netplan: enp1s0 DHCP; enp2s0 listed with no cable (the reason for the wait-online warning; fixed when LAN 2 is set up).

## Step 8: content from the seed drive (done 2026-10-20, 34 minutes)
- The QTH's backup drive 1 (SanDisk Extreme 1.8 TB, exFAT, `CE3B-6277`) was brought up to date with Data backup, then plugged into the gobox; `bash setup/setup.sh content` copies about 1.55 TB (library 1.4 TB, Recovery Kit 118 GB, File Browser 26 GB) into `/srv/data/auxcomm-data`.
- The QTH had not been opening this drive by itself: it uses the fast `uas` USB driver (`ID_BUS=scsi`), which the old USB rule did not match. Fixed on the QTH and in `host/usb/99-kj6ttn-usb.rules`.
- **Result:** 15,755 files, 1.69 TB, copied in **34 minutes** (23:24-23:58), about 830 MB/s; the check afterwards found every file present (`missing=0` in `data/import-data.log`). Timed afterwards from the files' write times, because the tmux window had been closed.
- At the end the script asked for the sudo password again to close the drive: sudo forgets it after 15 minutes. Fixed the same night: the script keeps it fresh during the copy, closes the drive itself and logs the copy time and size.
- When the drive is plugged in, the gobox console shows `scsi 2:0:0:1: Failed to get diagnostic page 0x1` / `Failed to bind enclosure -19`. Harmless: Linux asks the drive's USB bridge for an "enclosure" status page it does not have. The drive itself works normally.

## Critical steps and power cuts (noted 2026-10-20)
The full table is in [INSTALL-UBUNTU.md, part G](INSTALL-UBUNTU.md#g-critical-steps-and-power-cuts). For this kit:
- **To do (by hand in the BIOS):** set **Restore AC Power Loss / State After G3** to **Power On**, so the gobox starts by itself when 12 V comes back. Test it by pulling the Powerpole while it runs.
- **Firmware update waiting (1):** only install it on mains power, never on the battery. It's optional; a cut during a firmware write can stop the box starting.
- If Ubuntu ever needs reinstalling, the 4 TB keeps the library: setup reuses the `kitdata` drive and doesn't erase it. Keep the installer stick and the seed drive in the kit.
- Setup now carries on after a power cut at any stage, and finishes interrupted updates (`dpkg --configure -a`) by itself.

## Next steps (planned 21 Oct overnight; see the linked docs)
9. **Start the server** on the gobox:
   - On the QTH: `bash setup/make-kit-settings.sh` makes `~/kit-settings-YYYYMMDD.tar.gz`: the website, theme, plugins, info pages, forms library and nginx settings, with no messages, certificates or passwords.
   - Copy it to the gobox's home folder (WinSCP).
   - On the gobox: `cd ~/docker/auxcomm && bash setup/setup.sh start`. Answer yes to "portable kit", and choose the Manager admin password. The Docker images come from the Recovery Kit copy the seed drive brought.
   - Then `bash setup/health-check.sh`.

   **Done 2026-10-21 (morning).** What happened, and what was fixed on the way:
   - Firmware first: the gobox's Secure Boot revocation list (dbx) went from 20230501 to 20260707 (restart 08:02).
   - Kit settings from the QTH: 4,152 files, 44 MB. The gobox's server files were brought up to date with packages `gobox-20261021`, `b` and `c` (each saves what it replaces in `~/gobox-20261021*/before/`).
   - **Setup waited 20 minutes for Ubuntu updates that weren't running.** It took the always-running `unattended-upgrade-shutdown` helper for an update. Fixed: it now looks only for apt, dpkg and the real `/usr/bin/unattended-upgrade`.
   - **The seed drive's image copy was old:** 7 images from 15 Oct, none of the ones built here. Fixed on the QTH with `sudo bash setup/save-images.sh`, which saves all 21 images (7.2 GB) in under 2 minutes. `docker save` made the files root-only, so nginx refused them (403) until `chmod 644`; the script now does that itself. Then the gobox pulled them with a share code: `pull-data.py --parts docker-images`, 6.4 GB in **54 seconds**, all 16 new files' checksums the same as the QTH's.
   - Loading 23 images on the gobox: about 1.5 minutes, with the new progress lines.
   - **"network eoc declared as external, but could not be found":** a new server has no `eoc` network. setup now makes it, with the QTH's numbers (bridge, 172.21.0.0/16).
   - **Home page 500, then a redirect to /admin:** Grav accounts are never copied to a kit, and with none Grav sends every page to its "make the first account" form. setup now asks for a website editor account and makes it. On the gobox, the owner re-runs `setup.sh start` to answer it.
   - Health check after the containers started: 38 OK, 1 FAIL (the home page, until the website editor account exists). Processor 27 °C, load 1.96, 13.7 GB memory free.
10. **Station settings** on the Manager's General tab: call sign, place, tactical call. Change File Browser's admin password at the first sign-in.
11. **Kit network** on LAN 2: `bash setup/setup.sh network`. Look at the files, then yes; also yes to the UniFi controller. Wiring: LAN 2 → the kit switch uplink; the U7 Pro Outdoor on any PoE port (port 4 at the 24 Oct fair; the switch is unmanaged, so they are all the same). See [KIT-NETWORK.md](KIT-NETWORK.md).
    - **Done 2026-10-21 10:15**, but the name service and UniFi controller didn't start: no cable on LAN 2 meant no 192.168.223.1. Fixed in setup (`ignore-carrier`, `bind-dynamic`, a check of each service); re-run `setup.sh network` with package `gobox-20261021d`. Details: project note `gobox-network-20261021.md`.
11b. **Server helpers:** `bash setup/setup.sh host` (sudo): USB drives, Safely remove, the kit clock (chrony) and the time watch, so the Manager's Data backup, USB hand-off and Kit clock cards work on the kit.
12. **The access point** (U7 Pro Outdoor, moved from the QTH):
    - Forget it on the QTH UniFi.
    - Factory reset it (hold about 10 s; it's ready when the light is solid white).
    - Adopt it at `https://192.168.223.1:8443`.
    - Create the VLAN-only networks 10/20/30 and the three Wi-Fi names (names to settle: KIT-NETWORK.md).
    - **Done 2026-10-21 15:35** (Network 10.1.85). Adopted at 192.168.223.50 after Forget + reset.
    - Settings → Networks → Create New, each **Third-party Gateway**, VLAN only, no DHCP: `GoBox Ops` 10, `GoBox Info` 20, `GoBox Calls` 30. Leave `Default` (untagged) as it is.
    - Settings → WiFi → Create New, each with **Application: Standard** (not Hotspot: that turns on UniFi's own portal, which hides the gobox landing page and can block guests from the server), bands **2.4 + 5 GHz only** (6 GHz won't allow an open network), Advanced → Manual → **Minimum Data Rate** on (12–24 Mb/s sliders):

      | Wi-Fi name | Network | Security | Client isolation |
      |---|---|---|---|
      | KJ6TTN GoBox Info (no internet) | GoBox Info (20) | Open | On |
      | KJ6TTN GoBox Calls Only + Info | GoBox Calls (30) | Open | On |
      | KJ6TTN GoBox Ops | GoBox Ops (10) | WPA2/WPA3, PMF optional | Off |

    - Kit switch ports as wired for the tests: **Uplink** → gobox LAN 2; **port 1** → operator laptop (lands on the devices network, 192.168.223.x); **port 4** → U7 Pro Outdoor (PoE); ports 2–3 free.
    - Channels chosen automatically were already right: 2.4 GHz channel 6 at 20 MHz, 5 GHz at 40 MHz.
    - Back up the controller (Settings → System → Backups → Download, settings only). The `.unf` file restores all of this on another kit's controller. It holds the Ops password: keep it off GitHub.
13. **Checks:**
    - phone pop-up on the info Wi-Fi — **OK 2026-10-21** (quick, straight to the landing page; site fast);
    - Wi-Fi calling over Starlink;
    - Manager over the ops Wi-Fi — **OK** (laptop got 192.168.210.228, gateway 210.1; `https://192.168.208.83/forms/login` loaded). Getting a 210.x address also shows tagged frames cross the PoE switch;
    - unplug LAN 1 and everything on info still works — **OK**;
    - still to do: tap-through on an iPhone, the Calls Wi-Fi pop-up, full-size tagged ping through the switch.
14. **Heat and power:**
    - 15-minute rest reading with `sensors`, and a load test ([HEAT-AND-PERFORMANCE.md](HEAT-AND-PERFORMANCE.md));
    - total 12 V draw with the access point, to plan 24 hours on battery;
    - BIOS (by hand): Restore AC Power Loss = Power On.
15. **Kit backups** to the sealed SanDisk 4 TB (Manager → Backups → Data backup).
16. **AREDN gear:** hAP ac3, Rocket, LiteBeam, the three GXP1625 phones.
17. **Dress rehearsal** before the street fair (Saturday 24 Oct).
