# Heat and performance

Written 21 Oct 2026 after the owner noticed both servers sit near the top of their temperature range even with
nobody connected. This covers:
- what is normal;
- what to check;
- how many people each build can serve and what limits it;
- what to upgrade for more.

**Numbers marked "estimate"** are worked out from published specs and reviews, not measured on our hardware yet. The measurement plan at the end turns them into real numbers.

## What we saw

| Server | Reading | When |
|---|---|---|
| gobox (Beelink Mini S13, Intel N150) | 69.8 °C | Ubuntu's sign-in banner, a few minutes after the 34-minute, 830 MB/s seed copy |
| QTH (Dell OptiPlex 7040 Micro, Intel i5-6500T) | 72.8 °C | Sign-in banner, load 0.02 (doing almost nothing) |

**Caution:** the banner's number comes from a general thermal sensor (ACPI), which is not always the processor itself, and has a history of odd readings. `bash setup/health-check.sh` reads the processor's own sensor when there is one. With `lm-sensors` installed, `sensors` shows "Package id 0".

## What is normal

| | gobox: Intel N150 | QTH: Dell OptiPlex 7040 Micro, Intel i5-6500T (35 W, 4 cores, 2015) |
|---|---|---|
| Hard limit (TjMax): the chip slows itself down here | **105 °C** (Intel) | **about 100 °C** |
| Power limits as shipped | Beelink sets 20 W sustained / 25 W short bursts (Intel's base is 6 W) | depends on model |
| Normal at rest | **40–55 °C** (Mini S13 reviews: 45 °C and 53 °C idle) | **30–50 °C** for a small desktop PC |
| Normal under full load | **66–70 °C** (reviews, 60-minute stress test, no slowing) | 60–85 °C |

**gobox: probably fine.** 69.8 °C is what reviewers saw at *full load*, so it's high for rest. But it was read right after a long, hard copy (processor, drive and case all warm), and it is 35 °C below the limit. Re-check after 15+ minutes of real rest. Look into it only if the processor stays above about **60 °C at rest**.

**QTH: worth a look.** About 73 °C while doing nothing is not normal for a desktop-class PC (30–50 °C is typical). It still has about 27 °C of margin, so there's no danger today. But it points to cooling: the OptiPlex 7040 Micro is from 2015–2016, with one small blower fan. Most likely, in this order:
1. The fan stopped, slowed or clogged (`sensors` shows fan speed on most boards).
2. Dust packed in the heatsink fins.
3. Dried-out thermal paste.
4. Blocked vents, a closed cabinet, or heat from radio power supplies nearby.
5. A "quiet" fan setting in the BIOS.
6. The banner reading a board sensor rather than the processor.

**Fix:** blow out the dust (power off), check the fan spins, set the BIOS fan profile to standard or performance, and repaste if it's still hot. All of these are hands-on and done by the owner; nothing was changed on the servers for this.

## Common causes of a warm mini PC at rest, and what to try

| Cause | Check | Try |
|---|---|---|
| Fan curve too lazy / fan not ramping | the fan stays slow while hot | BIOS (Beelink, AMI Aptio): Advanced → Thermal Configuration → **CPU Smart Fan Mode**: lower the start temperature, raise the slope. Some Mini S13 units have a fan that ignores its curve (known Beelink forum issue) |
| Background work | `top`, or `docker stats --no-stream` | see "What runs all the time" below |
| Airflow | sitting on a soft surface, in a closed box, or stacked | raise it on a stand, open the go-box lid in use, add a small USB fan (owners report 55–60 °C → 38–45 °C with one) |
| Dust / old paste | (QTH) | clean, repaste |
| Power limits higher than needed | — | optional: cap the power in Linux (`powercap` / `intel_rapl`), e.g. to 12 W. Cooler and longer on battery, a little slower at peaks. Not applied; decide after measuring |

## What runs all the time (about 30 containers)

Most are idle almost all the time. These can make a server warm while nobody is connected:

| Service | When it works hard | What to do during an event |
|---|---|---|
| recovery_helper | downloading or refreshing the Recovery Kit (also writes Docker image copies weekly) | **Pause** on the Manager's Recovery Kit card |
| library_helper / zim_maker | adding or updating library books, making website copies | don't start book updates during an event |
| backup_helper | a backup is running | run backups before or after |
| media / translate / libretranslate | speech-to-text and translations (heavy while working; translator models also take memory) | fine for a few users; see capacity |
| kiwix shelves (10) | full-text searches | cheap while idle |
| netwatch | checks every page once a minute | light |

## How many people can each build serve?

What a user does decides the load:
- reading the library or info pages: small pages, mostly text;
- sending a message: tiny;
- searching the library: heavier;
- translating: heavy;
- watching library videos: heavy on Wi-Fi.

**The limit, in the order it usually bites:**

1. **Wi-Fi airtime (the access point).** By far the first limit.
   - Ubiquiti lists the U7 Pro Outdoor at "300+" connected devices, but that's how many can *join*, not how many work well.
   - Busy-venue guidance (Cisco Meraki) is about **25 active devices per radio, about 50 per access point**.
   - For phones reading pages and sending forms (light use), estimate **50–100 comfortable per access point**.
   - Video or big downloads cut that sharply.
2. **Translator.** On a small processor, about **1–3 sentences a second** (estimate from LibreTranslate's maintainers), so a short message takes 0.5–2 s. Good for a few people at a time; beyond that, requests queue. The first request for a new language is slower while the language loads.
3. **Library search.** Each full-text search uses the processor for a moment. Estimate tens of searches at once before it feels slow on the N150. Reading pages is much cheaper than searching.
4. **The web server itself (nginx) and the drive: not a limit.**
   - nginx: estimate 10,000+ small requests a second on an N150, based on published results for similar chips.
   - The drive: measured 830 MB/s.
   - LAN 2 (gigabit, about 110 MB/s): hundreds of page loads a second.
5. **Memory (16 GB on the gobox).** Enough for everything including the translator (estimate). Check with `free -h` during the fair.

### Estimates per build

| | gobox (N150, 16 GB, 1 × U7 Pro Outdoor) | QTH (2 access points: UAP-AC-M-Pro + U7 Pro Outdoor) |
|---|---|---|
| People reading and sending messages comfortably | **50–100** (Wi-Fi bound) | **100–200** (Wi-Fi bound) |
| Connected at once (some idle) | 200–300 | 400+ |
| People translating at the same moment | 2–4 | 2–4 (the i5-6500T is about as fast as the N150 for this) |
| Video from the library | a handful at a time | a handful at a time per access point |

### Upgrades, best value first

1. **A second access point** (in another part of the room, on its own channel): about doubles the comfortable number. The kit switch has PoE ports to spare; the same Wi-Fi names on both let phones move between them.
2. **Wired places for kiosks, staff and agencies**: takes them off the Wi-Fi.
3. **Keep video off the public Wi-Fi at busy events** (or let it play only on staff Wi-Fi). One video stream uses the airtime of dozens of readers.
4. **A faster processor** only matters for the translator, library search and speech-to-text. For example an Intel N305 (8 cores) or a Core i5 mini PC is about 2–4× faster at these; reading pages does not need it.
5. **More memory (32 GB)**: only if more translator languages or speech models are added.
6. **Cooling**: a stand and a small fan help the most for the least money, especially in a closed go-box on a hot day.

## Measurement plan

**On the gobox, tomorrow (after the server is started):**
1. `sudo apt install lm-sensors` (one time), then let it rest **15 minutes** and run `sensors`. Write down the "Package id 0" figure and the fan speed if shown. Also run `bash setup/health-check.sh`.
2. `docker stats --no-stream`: which containers use the processor at rest.
3. **Load test** from a laptop on the ops network, for 5 minutes, watching `sensors` on the gobox:
   - `ab -n 5000 -c 50 https://<gobox>/` (home page);
   - then a library article page;
   - then 10 translations in a row from the translator page.

   Record: requests a second, the hottest temperature, whether it slowed down (`grep MHz /proc/cpuinfo` during the test).
4. Same 15-minute rest reading with the go-box lid open vs. closed.

**At the street fair (Saturday):**
- `bash setup/health-check.sh` every hour, with `>> ~/fair-health.log` added. It logs temperature, memory, load and how many devices have a kit address.
- Note the busiest moment: how many phones, and whether pages felt slow (which ones).
- The UniFi controller shows Wi-Fi clients and airtime per radio. Take a screenshot at the busiest time.

**On the QTH, when convenient:** `sensors` (processor and fan), then clean the fan and heatsink and compare the before and after rest temperatures.

## Sources

- Intel N150 specifications: <https://www.intel.com/content/www/us/en/products/sku/241636/intel-processor-n150/specifications.html>
- Beelink Mini S13 reviews (temperatures, power limits): <https://minipc-review.com/en/beelink-mini-s13-mini-pc-full-review>, <https://www.profesionalreview.com/2025/01/15/beelink-mini-s13-review/amp/>
- Mini S13 fan-curve reports (Beelink forum): <https://bbs.bee-link.com/d/9097-mini-s13-smart-fan-ignores-pwm-curve-runs-full-speed-or-oscillates>
- N100-class idle temperatures and fixes: <https://forum.netgate.com/post/1161042>
- Intel i5-8500T (example of 6th–10th gen TjMax): <https://en.wikichip.org/wiki/i5-8500T>
- Kiwix server and Kiwix Hotspot: <https://get.kiwix.org/en/solutions/applications/kiwix-server/>, <https://get.kiwix.org/en/solutions/hotspots/kiwix-hotspot/>, <https://man.archlinux.org/man/kiwix-serve.1.en>
- nginx benchmark results: <https://mail.openbenchmarking.org/test/pts/nginx>
- Busy-venue Wi-Fi guidance: <https://documentation.meraki.com/MR/WiFi_Basics_and_Best_Practices/High_Density_Wi-Fi_Deployment_Guide>
- U7 Pro Outdoor specifications: <https://techspecs.ui.com/unifi/wifi/u7-pro-outdoor-us>
- LibreTranslate performance (community): <https://community.libretranslate.com/t/performance-benchmark-data/486>
