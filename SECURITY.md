# Security policy

This software runs in evacuation shelters, where people trust it with messages to their families. We welcome people
who look for weaknesses in it, and we would much rather hear about a problem from you than find it in a shelter.

## Please test only your own copy

- Install your own station (a spare PC, a virtual machine or a Raspberry Pi) and test that.
- **Never test a live station**, a station in a shelter, or the project's hub (hub.hamradiocomms.org). People may be
  relying on them in an emergency.
- Don't send real messages over the air as part of a test; Winlink and amateur radio have rules of their own.
- Don't try to read other people's messages or personal details. If you come across any by accident, stop, don't
  keep or share them, and tell us.

## How to report a problem

- **Privately**, through GitHub: the repository's **Security** tab, **Report a vulnerability**. Only the project team
  sees it.
- Or through the contact page on hamradiocomms.org, asking for a private way to send details.
- Please **don't** open a public issue for a security problem until it is fixed.

Helpful to include: the version (bottom of any Manager page, e.g. 2026.12.25), what kind of station (home station, go
box, Raspberry Pi kit, laptop), the steps to make it happen, and what someone could do with it.

## What happens next

- We aim to answer within **7 days** and to tell you whether we can reproduce it.
- Serious problems are fixed first and sent to stations through the hub and the next stable release.
- With your permission we will credit you in the release notes.
- We are volunteers: there is no paid bug bounty. A donation page exists for the project, not for reports.

## What's covered

| Part | Covered |
|---|---|
| The station software in this repository (Manager, public pages, helpers, installer) | Yes |
| The hub (hub/ in this repository) | Yes, tested on your own copy of the hub only |
| The project website | Yes |
| Other people's programs the station uses (Kiwix, Pat, nginx...) | Please report to them; tell us too if it affects stations |

## Paths we especially want tested

**Forged button presses (cross-site request forgery).** Since 2026.11.24 every Manager form and background request
carries a per-sign-in safety code, and changing requests marked as coming from another website (Sec-Fetch-Site or
Origin) are refused, signed in or not (winlink_forms/csrf_guard.py). The public pages carry the code too but don't
require it from someone who isn't signed in (plain-http phones can't keep the cookie). Try pressing a Manager button
from another page, a crafted message shown in a Manager list, or another program on the same address.

**USB sticks and boot sticks.** In a shelter, sticks go in and out of the station by hand all day: message sticks
to the radio operator's laptop, backup sticks, boot sticks that turn any laptop into a message kiosk and then come
back to the server, install and update sticks, and Recovery Kit copies. For someone who is physically there, this is
the most likely way in and the most likely way people's details leave. Please try it, on your own copy:

- sticks the server should refuse or ignore (another station's, a copied or hand-made stick tag, an empty tag);
- odd filesystems and damaged ones, huge files, very many files, names with `../`, folder loops (the server opens
  only exFAT and FAT sticks by itself; an ext4 stick should be refused unless it is a listed backup drive);
- USB devices that aren't sticks (keyboard emulators, network adapters), on the server and on a boot-stick laptop;
- a boot stick changed after it was written (its start-up settings, its system file, its forms zip, the flag files
  in its top folder), and whether the laptop or the server notices;
- a forms zip with added script on a second stick, offered to a boot-stick laptop;
- message files carried back to the server (forged, changed or duplicated messages; script or spreadsheet formulas in
  the text), and how they show in the Manager and in the ICS-309 export;
- a message stick opened on a Windows laptop (does anything run or get suggested?);
- an install, update or Recovery Kit stick with one file changed;
- what a lost stick of each kind gives away with the default settings.

Physical tests like these are welcome on hardware you own. Please don't leave test devices or doctored sticks
anywhere a live station could pick them up.

## Supported versions

Only the newest **Stable** release is supported with security fixes. **Field Test** and **R&D** releases are for testing: they
get fixes in their next release.

## Good faith

If you follow this policy (your own copy, no harm to people or live stations, private report, time for us to fix it),
we will treat your work as welcome research and will not take action against you for it.
