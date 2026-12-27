# Rules for anyone writing scripts in this repo

These come from the owner. They apply to every install script, package and tool.
It is for people working on the code; running a station needs none of it.

- **Never sit silent.** Any step that can pause more than about 5 seconds first prints an
  estimated time ("about 2 minutes"), then shows a working line while it runs (a spinner,
  dots, or "page 4/30, about 6 min left"). If a step can't show progress, say so up front:
  "nothing shows until it is done".
- **One station first.** A new release goes on one test station before any other.
- **Packages stay out of the repository** (6 Nov 2026). Build them in `setup/packages/` (ignored by git). Their messages
  say "the project team", never a tool or person.
- **Backups, several versions.** Installers keep the old files in their own `before/` folder
  and write an UNDO.txt. Nothing is deleted without the owner's OK.
- **Plain words.** Output and docs are for a non-programmer: short lines, what happened, what to
  do next.
- **Branches (25 Dec 2026):** `stable` is what new installs download and holds the current Stable release. `dev` is the
  Field Test release and the workbench: every change starts there. `rd` is R&D: everything on `dev` plus work that is
  still being built. A change moves up (R&D, Field Test, Stable) only when the owner says so.
- **One commit for each fix, plain pushes only.** Nothing is amended or force-pushed once it is on GitHub. Every fix
  goes on `dev` first, then onto `rd` (`git cherry-pick`), so R&D always has everything Field Test has, and Field Test
  everything Stable has. Nothing is pushed without the owner's OK. The release steps are in docs/RELEASING.md.
- **Upstream check before a Stable release (5 Nov 2026).** On a computer with internet, run
  `python3 setup/check-upstream.py`. It checks every web link and YouTube video in
  the files we ship, the Docker images, the pinned Python packages (newer versions and known security problems), end of
  life dates, upstream licences (against `setup/upstream-baseline.json`) and the Translate page voices. Nothing DEAD,
  MISSING, SECURITY or LICENCE CHANGED may go to `stable`; fix it on `dev` first. Read "could not check" by hand.
  Too slow for every daily commit (`--quick` skips the links, about a minute). A licence change means updating
  `THIRD-PARTY-NOTICES.md` and the baseline together. Translate page voices are added only when their MODEL_CARD shows
  recordings, and any voice they were built on, free for any use.
- **Messages must reach Pat before any release (26 Dec 2026).** Run `python3 setup/check-pat.py` (about 1 minute, needs
  internet). It hands a made-up message to the real Pat programs, the newest and the one before. It must end in PASS
  before Field Test, R&D or Stable goes out. The link and version check above can't see this: Pat 1.1.0 was there,
  current and under the same licence, and refused every message.
- **No outside program goes to stations untried (26 Dec 2026).** Each one is named with a fixed version that ran on
  one of our own stations, never `latest`. A newer version is a change like any other: tried first, then released.
- **Commits are the owner's (4 Nov 2026).** Author `Donnie2369 <Donnie2369@users.noreply.github.com>`
  (the owner's own commits); no co-author, session or tool lines in commit messages.
- **No AI or tool names in shipped files (4 Nov 2026).** Code, screens, messages and docs never name an AI
  assistant or the tools used to build them. Where a message says who to ask for help, it says
  "the project team". Project notes are named by file name only ("project note time-plan-20261018.md").
  `python3 setup/check-release.py` must pass before every push.
- **Version numbers are the build date (25 Dec 2026):** year.month.day (`2026.12.25`), then `.1`, `.2` for another release
  the same day. No channel or "-test" in the number; the channel is in the tag (`stable-`, `test-`, `rd-` + the number)
  and shown beside it. The number is in `winlink_forms/VERSION` and `bootstick/VERSION`.
- **Installer, install guide and Install Screen Demo stay in step (28 Oct 2026).** After changing
  `setup/setup.sh`, `get-server.sh`, `import-data.sh`, `pull-data.py`, `health-check.sh`, `docs/INSTALL-UBUNTU.md`
  or `docs/demo/install-screen-demo.html`, run `python3 setup/check-install-demo.py` and fix every FAIL
  (the demo, the guide, or `setup/install-demo-not-in-scripts.txt`), then republish the Install Screen Demo page
  from the repo copy, and the Install Guide page (`python3 docs/tools/make-guide-page.py docs/INSTALL-UBUNTU.md
  "Install a new server" OUT.html`, publish OUT.html).
- **User guide matches every install and every push (4 Nov 2026).**
  - Every package installed on the QTH (the test server) brings `docs/GUIDE.md` up to date for what it changes,
    and ships the refreshed Manager copy. The owner checks the guide on the QTH along with the rest of the package.
  - Nothing is pushed to GitHub unless the guide matches what is being pushed. Before a push: read each changed
    screen or card against its guide section, then run the two commands below and the guide test.
  - Refresh the Manager's own copy (served behind the sign-in, opened by the "?" beside each card):
    `python3 docs/tools/make-guide-page.py docs/GUIDE.md "Server User Guide" --folder winlink_forms/guide`, then the
    same command with `--check`. A Manager card's "?" opens the part named in `templates/_help.html`; a renamed
    guide heading must be renamed there too (`winlink_forms/tests/test_guide_20261028.py` fails otherwise).
  - Republish the User Guide page: `python3 docs/tools/make-guide-page.py docs/GUIDE.md "Server User Guide" OUT.html`
    (clickable contents built from every heading).
