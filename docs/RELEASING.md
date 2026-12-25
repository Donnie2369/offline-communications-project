# Making a release (project owner)

A release is what stations are offered by the **Update** button. Stations install only a release signed with the
owner's release key, so every release goes through these steps.

## What makes a release
- `winlink_forms/VERSION` raised (for example `2026.12.25`, the build date), with its lines in `docs/WHATS-NEW.md`.
- `release/MANIFEST.txt`: the SHA-256 of every file. Made with `python3 setup/release_verify.py make .`
- `release/MANIFEST.txt.minisig`: the owner's signature on that list, made offline on the owner's laptop.
- A tag on that commit: `test-<version>` for testers, `stable-<version>` for everyone. The hub offers the newest tag
  on each channel; work in progress on a branch is never offered.

## R&D, Field Test, Stable (8 Nov 2026)
Three channels. A release only moves forward (R&D, then Field Test, then Stable), and it keeps its version number
all the way, so a stable release can always be traced back to the field test it came from.

1. **R&D (tags `rd-<version>`).** Ideas being built: new work, as often as needed. The owner's stations run it;
   anyone may choose it, with a plain warning: parts may be broken, change without notice or be removed, and it is
   not for a real event.
2. **Field Test (tags `test-<version>`).** One R&D release that has run well on the owner's stations. Testers'
   stations use it for real. It **holds** (no new releases on this channel) until the owner decides it is ready;
   only an urgent fix goes in.
3. **Stable (tags `stable-<version>`).** The field test release the owner has OK'd. The one offered
   to everyone.

**Version numbers:** the date the release was built (`2026.11.20`); a second one the same day adds `.1`, `.2`
(R&D only in practice). The number never changes as the release moves along: R&D `2026.11.20.1` becomes Field
Test `2026.11.20.1` and later Stable `2026.11.20.1`. The channel is shown beside it ("2026.11.20.1, Field Test").

**Who gets which (8 Nov 2026, the owner):** the sign-up page offers **Stable** and **Field Test**. **R&D is never a
free choice:** a station gets it only by asking the owner for an R&D code.

**Stable changes only for a critical fix** (security, or something that stops a station working or loses
messages) between promotions. When a fix may need to go to Stable, it is raised with the owner, who
decides; everything else waits for the next Field Test release to be promoted.

Before the stable tag, look at the hub's admin page: how many tester stations ran that field test release, for how
long, and that none turned red because of it; plus any reports from testers. The user guide must match.

## Standing rules (13 Nov 2026, the owner)
- **R&D >= Field Test >= Stable.** R&D always carries everything Field Test has, and Field Test everything Stable
  has. Every fix goes on dev first (even a critical fix cut from a channel tag is also on dev), and version numbers
  go R&D >= Field Test >= Stable, so no station loses a fix when it moves between channels.
- **One version everywhere.** Anything carrying a copy of the program (the boot stick image, install sticks,
  station-to-station shares, Recovery Kit copies) is made from a signed release and shows its version. Each release
  rebuilds or refreshes every copy. A copy that meets a newer signed release offers it, with an admin's OK.
- **No restart during an update.** The Restart and Shut down buttons wait while an update installs, and the
  server's power helper refuses until the update has ended. When Ubuntu's own updates wait for a restart, use
  "Restart when the update finishes" on Install now rather than restarting by hand.

## Releases are kept (17 Dec 2026, the owner)
- **Every release page and every tag is kept**, on all three channels. Nothing is deleted when a new release comes
  out: an old version stays findable and can be rebuilt, and its notes stay on GitHub.
- Tags especially are never deleted: the hub finds each channel's newest release by its tag.
- If the list ever needs tidying, only old R&D and Field Test release
  pages would go, never Stable and never a tag; that is a decision for the owner at the time.

## Release notes (23 Nov 2026, the owner: practise it now, before the project is public)
Two places, each with one job:
- **`docs/WHATS-NEW.md` is the full history** (the changelog). Every version, newest at the top, older ones below.
  Old entries are never rewritten. Stations' Updates card reads it. One short plain line per change.
- **Each GitHub release's notes hold only that release's changes,** counted from the **previous release on the same
  channel**. R&D: since the last R&D. Field Test: since the last Field Test. **Stable: everything since the last
  Stable**, because Stable stations skip every test version in between. No pile of old versions in the notes; they
  end with a pointer to `docs/WHATS-NEW.md` for the full history.

Draft them from WHATS-NEW, then fill in the two parts only a person can write:
```
python3 setup/release_notes.py 2026.12.25.1 --since 2026.12.24-test --channel "Field Test"
```
The sections, always in this order (leave out New, Changed, Fixed or Security when empty):
1. Title `R&D <version>`, `Field Test <version>` or `Stable <version>`, then **one to three plain
   sentences** on what the release is for.
2. **Before or after you update:** any one-time step (for example `bash setup/setup.sh host`), or "Nothing extra:
   press Install now". Always first, so nobody misses it.
3. **New**, **Changed**, **Fixed**, **Security**.
4. **Known issues:** what still goes wrong and what to do about it; "None known" if none.
5. **Tested on:** the stations and laptops it really ran on (QTH, go box, Pi, phones, boot stick laptops).
6. **Checking it:** signed with the project key; full history in `docs/WHATS-NEW.md`.

Also:
- Plain words; no messages, names of people, addresses, passwords, or tool names (check-release rules apply).
- A published release's notes are not rewritten. If a problem turns up later, add one dated line at the **top**
  ("Known issue, 24 Nov: ..." or "Withdrawn 24 Nov: use 2026.11.22.6 instead") and say it in the next release too.
- R&D and Field Test are **Pre-release**; only Stable is **Latest**.

## New pills on the Manager (24 Nov 2026)
Each release that adds or changes a Manager card adds one line per card to `winlink_forms/whats_new_cards.json`:
`{"id": "<short-name>-<date>", "since": "<build date, e.g. 2026.11.24>", "tab": "<tab key>", "card": "<card's id>",
"who": "admin" (only if admins alone see the card), "text": "<one plain sentence: what's new>"}`. After the update,
that card and its tab show **New** until each person clicks into the card (45 days at most). A brand-new station
shows nothing as new. Old lines can stay; they stop showing by themselves.

## Steps
1. On the workbench copy: raise VERSION, add the WHATS-NEW lines (and draft the release notes, above), run every test (`bash setup/tests/run-all.sh`) and
   `python3 setup/check-release.py`.
   **The guide goes out with the update, never after (13 Dec 2026, the owner).** Before `release_verify.py make`,
   check-release lists every screen, setup, helper and boot stick file changed since the last signed release. Go
   through each and make sure docs/GUIDE.md (and docs/INSTALL-UBUNTU.md when installing changes) says what it does
   now: the card's own section, the steps, and **the room, sizes and times it needs** (free disk space, stick size,
   download size, how long, and a Raspberry Pi's longer times). Then rebuild the Manager's copy and the install guide
   page. check-release fails when the version is new but the guide hasn't changed, or when either page is older than
   its source.
2. `python3 setup/release_verify.py make .` and commit `release/MANIFEST.txt` with the release.
3. Copy `release/MANIFEST.txt` to the laptop that holds the release keys. In PowerShell, in the Signing Keys folder:
   ```
   minisign -S -s main.key -m MANIFEST.txt
   ```
   Type the MAIN key's passphrase. It writes `MANIFEST.txt.minisig` beside the list.
4. Commit `release/MANIFEST.txt.minisig` (nothing else in that commit) and push it. Then tag that commit on GitHub:
   Releases > Create a new release > Choose a tag: `test-2026.11.6` (Create new tag) > Target: the branch with the
   signature commit > title `2026.11.6 (Field Test)` > Pre-release > Publish release. (Or `git tag test-2026.11.6` and
   `git push origin test-2026.11.6`.)
5. Check it from a station: Manager > System > Updates > **Check now**.

Any change after step 2 (even one file) makes stations refuse the release: make the list again and sign again.

## A critical fix on its own (9 Nov 2026)
For a fix that must reach Field Test or Stable **without** the newer R&D work: lost or unsent messages, a security hole,
a station that stops working. The owner decides; the project team raises any fix that may qualify.

**On dev, every fix is its own commit,** fix and test only, nothing else in it, its message starting
`Critical fix:`. Then it can be lifted onto an older release alone.

**To put it on Stable (and Field Test) alone:**
1. Start from the release the stations run, not from dev: `git checkout -b fix-<date> stable-<version>`
   (for example `stable-2026.11.08`).
2. Copy over only the fix: `git cherry-pick <commit>`. If the code around it changed since, write the same fix again
   by hand on this branch (small, with its test).
3. VERSION = today's date (`2026.11.20`), one WHATS-NEW line ("Fixed: ..."), the guide only where the fix changes
   what people see. Run every test (`bash setup/tests/run-all.sh`) and `python3 setup/check-release.py` on this branch.
4. Make the list, sign it, commit the signature (Steps 2-4 above), push the branch, verify a clean copy.
5. Tag that signed commit **`stable-<version>`** (Latest) and, when Field Test is not ahead of Stable,
   **`test-<version>`** too. Target: the fix branch, never dev.
6. **Field Test ahead of Stable** (it runs newer work): make a second fix release the same way from `test-<version>`,
   tag it `test-<new version>` only.
7. **R&D and dev** get the fix the normal way: it is already on dev; it goes out with the next R&D release.
8. The stable branch: fast-forward or reset it to the fix release's signed commit, so new installs download it.
   Delete the fix branch once tagged.

Numbers only go up: a fix release's version is newer than the release it fixes, so every station on that channel
is offered it. A station on R&D is never offered an older-numbered fix (it already has the fix, or gets it in the
next R&D release).

**Check before tagging:** the fix release holds only the fix (`git diff stable-<old>..HEAD --stat`: the fix's files,
VERSION, WHATS-NEW, the guide, release/). Nothing else.

## A bad release: stop offering it
On the hub's admin page, **Releases on offer**: press **Stop offering this release** beside the tag. At once, stations
are offered the release before it on that channel (or nothing, if every release there is stopped), and a station that
already shows the **Update** button drops it at its next check. **Resume** offers it again. Then fix it, and make the
next release as above (a new version number).

## Security notices (signed like a release)
A security notice shows inside every station's Manager (a red line at the top for its admins, and on its Hub card).
Each station shows it only when it is signed with a key in `setup/release-keys.pub`, so it is signed offline, exactly
like a release. News notices need none of this: write them on the hub's admin page.
1. Write `notice.txt` (plain text). The first lines, then an empty line, then the text:
   ```
   Notice: security
   ID: s-2026-11-20-1
   Channel: all
   Date: 2026-11-20
   Title: Update now: a fix for the sign-in page

   A short text: what is wrong, and what to do (for example: Manager > System > Updates > Install now).
   ```
   - **ID:** new for each notice (letters, numbers, dots and dashes; up to 40). The hub refuses an ID it already has.
   - **Channel:** `all`, `test` or `stable`.
   - Only when the hub's news key was changed (admin page, **The hub's news key**, **Make a new news key**): add the line
     it shows, `News-key: ...`, under the Title line. Stations then take news signed with the new key.
2. Copy it to the laptop that holds the release keys. In PowerShell, in the Signing Keys folder:
   ```
   minisign -S -s main.key -m notice.txt
   ```
   Type the MAIN key's passphrase. It writes `notice.txt.minisig` beside the notice.
3. Hub admin page, **Notices to stations**, **Security notice**: choose `notice.txt` and `notice.txt.minisig`, press
   **Upload the security notice**.
4. Stations show it after their next check-in or report (once a day, or **Check in now**). Any change to the file after
   signing (even a space) makes every station refuse it: sign it again, with a new ID.
**Withdraw** on the admin page stops handing a notice out; stations drop it at their next check-in.

## The keys
- `setup/release-keys.pub` holds the two public keys every station trusts: **MAIN** (used for every release) and
  **SPARE** (kept locked away).
- If MAIN is lost or exposed: sign with SPARE from then on (`-s spare.key`), and in the next release take MAIN out of
  `setup/release-keys.pub`. No station needs to be touched.
- The secret keys and their passphrases never go on a server, GitHub, the hub, a cloud folder or email.
