# The offline library updater

Keeps the Kiwix ZIM files behind "Information Resources" up to date, from the
manager's **Offline library** page.

## The two halves

| Part | File | What it does |
| --- | --- | --- |
| The pages | `library_manager.py`, `templates/library/` | Show the library, take the operator's choices. Never download anything. |
| The helper | `library_helper.py` | A separate program. Checks Kiwix, downloads, verifies, swaps files in. |

They share only small files in the data folder,
`submissions/manager/library/`: the pages leave instructions in `requests/`,
the helper writes `status.json`, `installed.json` and `catalog.json`, and keeps
its download list in `queue.json`. `library_shared.py` is the code both use.

The helper is separate because a full refresh can run for days. It holds
nothing in memory that matters, so it survives the forms being restarted, the
connection dropping and the server rebooting.

## What happens to a file

1. **Check.** The helper fetches Kiwix's catalog (a few megabytes) and compares
   each installed ZIM, by file name, with the newest release. Nothing is
   downloaded.
2. **Choose.** The operator ticks files. A second page states the total size,
   the likely time, and the room needed, and will not start without a tick
   against "not on a metered connection".
3. **Download.** One file at a time, into `<name>.zim.part` beside the old
   file. An interrupted download continues from where it stopped.
4. **Verify.** The finished file's SHA-256 is compared with the one Kiwix
   publishes. A mismatch is thrown away.
5. **Swap.** Only then is the new file renamed into place and the old release
   removed. Old copies are never kept (since 2026-10-13); older copies left from before are listed on the Wiki tab with a button to remove them.
6. **Restart.** A Kiwix server reads its folder only when it starts, so the
   helper restarts that shelf's server straight away. The new file is on show
   a few seconds later, while the rest of the list carries on downloading.

A file there is not room for is never started. An optional data limit pauses
the run when it is reached.

## New titles

"Add new titles" lists English titles in the catalog that the library does not
have in any size, offering only the largest version of each: `maxi` where a
title comes in sizes, the only version where it comes in one. The operator
picks the shelf (folder) each goes on.

Since 2026-11-20 the page folds each project (`<project>_<lang>_<selection>`) into one line: `all` is the
complete edition, anything else a section of it. A section is marked covered, and can't be ticked, when the
library holds that project's complete edition in the same language or `mul` (a `mini` doesn't count). The
complete edition says which installed sections it holds. With only a `mini` or `nopic` installed, the `maxi`
is offered as its bigger version (`library_shared.edition`, `group_new_titles`, `new_titles`).

## Shelves

`library_shelves.json` says which folder under the library belongs to which
Kiwix server, and what to call it. It mirrors the `kiwix-server-*` services in
`docker-compose.yml`; add a line when a shelf is added there.

## Restarting the Kiwix servers

On by default. As soon as a file has been verified and swapped in, the helper
restarts the Kiwix server for that shelf, and writes it in the library log. A
shelf that gets five files is restarted five times, once after each. Anyone
reading that shelf loses it for a few seconds each time; the other shelves
are not touched.

This works through the `/var/run/docker.sock` line in the `library_helper`
service in `docker-compose.yml`. That line gives the helper container control
of Docker on the machine. The helper uses it for one thing: restarting the
containers named in `library_shelves.json`. Nothing else can be restarted from
the manager page, by any instruction.

If a restart cannot be done, the file is still installed. The shelf is listed
under "Restart needed" on the page with the reason and the command to run by
hand, for example `docker restart kiwix_server_wiki`, and the helper tries
again every five minutes.

To turn it off: untick "Restart a shelf's library server as soon as each new
file is in place" on the page. To take the helper's control of Docker away
altogether, put a `#` in front of the `docker.sock` line and recreate the
container; shelves then wait for a restart by hand.

## What the helper will and will not do

- It downloads only files listed in Kiwix's catalog, only from a `kiwix.org`
  address over https, and only into a folder that already exists in the
  library. An instruction naming anything else is refused and logged.
- It removes only an older release of the same title, in the same folder, and
  only after the new one has verified.
- Files that are not Kiwix-named (your own ZIMs) are listed and left alone.

## Settings (environment, on the `library_helper` service)

| Name | Default | Meaning |
| --- | --- | --- |
| `LIBRARY_ROOT` | `/library` | The folder of ZIM files. |
| `LIBRARY_STATE_DIR` | `/app/submissions/manager/library` | The shared files. |
| `LIBRARY_CATALOG_URL` | Kiwix's OPDS catalog | Where the list of titles comes from. |
| `LIBRARY_RETRY_SECONDS` | `60` | Wait between tries when the connection is down. |
| `LIBRARY_MAX_RETRIES` | `0` | Tries before pausing; `0` keeps trying. |
| `LIBRARY_FREE_MARGIN_MB` | `1024` | Room to leave free beyond the file itself. |
| `LIBRARY_RESTART_RETRY_SECONDS` | `300` | Wait before asking Docker again for a restart it turned down. |

## Tests

```bash
python3 tests/test_library.py
```

Runs the real helper and pages against a stand-in for Kiwix's site and a
temporary library. It needs no network and touches no real ZIM file.
