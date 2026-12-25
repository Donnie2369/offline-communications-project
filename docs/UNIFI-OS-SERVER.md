# UniFi OS Server on the gobox (plan, after the 24 Oct 2026 fair) — NOT YET TRIED ON HARDWARE

**Why:** Ubiquiti says UniFi Network **10.6 is the last standalone Network Application** (community post,
18 Sep 2026). The gobox runs that standalone app in Docker (10.1.85). Version 11 and later need **UniFi OS
Server**, which runs the Network app inside UniFi OS.

**Nothing has to change for now.** 10.x keeps working, and Wi-Fi access points keep working with it. Move
when a newer access point model or a needed fix requires Network 11.

## What UniFi OS Server needs (from the sources below)
| | |
|---|---|
| Hardware | x86-64 (the Beelink's N150 is fine); 2 GB RAM minimum (the gobox has 16 GB); 10 GB disk |
| OS | Ubuntu 24.04 or newer (the gobox runs 26.04) |
| Software | **Podman** 4.9.3 or newer, plus slirp4netns/uidmap (from Ubuntu, needs internet once) |
| Installer | about 800 MB, signed link from ui.com/download (it changes every release; download it on the laptop) |
| Runs as | systemd services `uosserver` and `uosserver-updater`; command `uosserver`; data in Podman volumes |
| Web page | `https://<server>:11443/` |
| Ports | 11443 TCP (page), 8080 TCP (access points check in), 8443 TCP, 8880/8843 TCP (guest portal), 3478 UDP, 10001 UDP, 1900 UDP |
| Docker | no official Docker image: it needs to run on the host. It can sit beside Docker; the clash is ports |
| Undo | `sudo uosserver-purge` removes it completely (take a backup first) |

## The clashes on the gobox and how the plan handles them
1. **Port 8080.** The current controller (Docker) holds 192.168.223.1:8080, and Pat holds 127.0.0.1:8080.
   UniFi OS Server wants 8080 on every address.
   - Step 2 stops the Docker controller.
   - Pat's host port moves to 127.0.0.1:8081. Nothing uses it from outside; nginx reaches Pat inside Docker.
2. **8443 and 3478** are also held by the Docker controller: freed by step 2.
3. **Open to every network.** UniFi OS Server listens on all addresses, including LAN 1 (Starlink or EOC side) and the public Wi-Fi.
   - The plan adds a firewall chain: its ports only from the kit's **devices** (192.168.223.0/24) and **ops** (192.168.210.0/24) networks.
   - The kit firewall already keeps the public Wi-Fi off the server's own ports; this chain also covers LAN 1.
4. **The Wi-Fi monitor and the fair recorder** read the controller with a view-only account.
   - The address becomes `https://192.168.223.1:11443` and the UniFi OS way of logging in.
   - Both readers already handle that (netwatch `ap_readers.py`, kj6ttn-fairlog). Only `KIT_CONTROLLER_URL` changes in `.env`, and the view-only account is made again.

## Steps (about 45 minutes; the project team walks through them)
1. **Backup** in the current controller: Settings → System → Backups → download (.unf). Keep it in
   `Server Project` (it holds the Wi-Fi passwords: never in GitHub).
2. **Free the ports:** stop the Docker controller (`docker compose stop unifi unifi-db`; its data stays)
   and move Pat's host port to 8081 (a one-line compose change, part of the install package).
3. **Podman:** `sudo apt-get install -y podman uidmap slirp4netns` (internet once).
4. **Installer:** download the Linux x64 installer on the laptop (ui.com → Download → UniFi OS Server) and
   copy it to the gobox with WinSCP. Then:
   `chmod +x ~/unifi-os-server*; sudo ~/unifi-os-server*`, and answer y.
5. **Firewall:** `sudo bash setup/unifi/uos-firewall.sh` (this repository): UniFi OS Server's ports only from
   the devices and ops networks.
6. **First visit:** `https://192.168.223.1:11443/` from the ops laptop. Make the local admin (skip the cloud sign-in), then Restore From Backup with the .unf.
7. **Access point:** it checks in at `http://192.168.223.1:8080/inform`, the same address as before, so no re-adoption should be needed. If it shows "disconnected", SSH to it and run `set-inform` with that address.
8. **View-only account** again, for the monitor and the recorder:
   - set `KIT_CONTROLLER_URL=https://192.168.223.1:11443` in `.env`;
   - run `docker compose up -d netwatch`;
   - run `docker exec -it netwatch python netwatch.py set-unifi` and `sudo kj6ttn-fairlog set-unifi`.
9. **Check:**
   - all three Wi-Fi names work;
   - the Info pop-up appears;
   - the Manager's Wi-Fi monitor shows the access point.

**Back out** (if step 6 or 7 fails):
1. `sudo uosserver-purge`.
2. Remove the firewall chain: `sudo bash setup/unifi/uos-firewall.sh off`.
3. `docker compose start unifi-db unifi`.
4. Pat's port back to 8080.

The old controller and its data were never touched.

## Preflight (safe to run now; changes nothing)
`bash setup/unifi/uos-preflight.sh` checks:
- architecture, memory, disk and Ubuntu version;
- whether Podman is present;
- who holds each port UniFi OS Server needs.

## Sources
- [UniFi OS Server: what it is, requirements (UniHosted, 2026)](https://www.unihosted.com/blog/unifi-os-server)
- [UniFi Network 11: migrating to UniFi OS Server (Virtualization Howto, Oct 2026)](https://www.virtualizationhowto.com/2026/10/unifi-network-11-is-here-i-migrated-my-home-lab-to-the-new-unifi-os-server/)
- [Install UniFi OS Server on Ubuntu (ComputingForGeeks)](https://computingforgeeks.com/install-unifi-os-server-ubuntu/)
