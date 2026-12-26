# The public website over the AREDN mesh (meshweb)

Mesh users anywhere on AREDN can **read** the station's public pages: home, info, Current Events and the
library. Nothing else: no Manager, no forms (not even the public message form), no File Browser, no
Recovery Kit, no https. Built 22 Oct 2026; install **after** the 24 Oct street fair.

## What you need
- A USB Ethernet adapter in the server, and a cable from it to a **LAN port (2–4)** of the station's node.
  - Gobox: kit node port 2 (adapter `enx6c6e072d4260`, hardware address 6c:6e:07:2d:42:60, address
    10.96.137.42).
  - QTH: an adapter into the QTH node or the trusted dumb switch. **Leave its cable unplugged until the
    package has been installed.** The installer puts the firewall on first and then asks you to plug it in.

Why the order matters: the moment the cable goes in, the server takes an address from the node by itself, and
the whole site answers on it, Manager included (found on the gobox, 21 Oct). The package closes that.

## A station the node's LAN already reaches another way
Some stations (the QTH) are also reached from the node's own LAN through the station's gateway. Since 25 Dec
2026 that is fine: the adapter's routes are in a table of their own (142), used only to answer visitors who
came in by the adapter. The station's own routes don't change, so the node's own computers keep the Manager and
Pat by the old way. Tested in `host/meshweb/tests/test_routing.sh`.

## Install
Put `meshweb.py`, `install.sh` and a `station.conf` in one folder on the station. `station.conf` holds
`ADDR=` (the adapter's address on the node's LAN, with its /size) and `GW=` (the node). Then:
1. Plug the adapter into the server, **USB end only, no network cable**.
2. `bash install.sh look` (reads only).
3. `sudo bash install.sh install`. The firewall goes on first.
4. Plug the cable in, wait 30 seconds, then `sudo bash install.sh check`.

`sudo bash install.sh undo` puts it back.

## On the node (laptop on one of the node's LAN ports; log in)
1. **LAN DHCP → reservation:** the adapter's hardware address, its address (the installer prints it),
   name `<server>-web` (e.g. `kj6ttn-gobox-web`), **Propagate on** so mesh users can find the name.
2. **Local Services → add:** name **KJ6TTN Shelter Info**, type http, host `<server>-web`, port 80, path `/`.
3. From any mesh computer: `http://kj6ttn-gobox-web.local.mesh/`. The service also shows in the mesh's
   services list.

## What the package changes
| Part | Change | Undo |
|---|---|---|
| Firewall | Its own chains for the adapter, loaded in one go before the network starts at boot (if they can't load, the adapter is shut instead). Ping and port 80 come in, from mesh addresses only. Nothing passes between the mesh and the station's networks or the internet. The server itself sends only replies and ping into the mesh. No IPv6 | `UNDO.txt` |
| nginx | Mesh addresses (10.x, 44.32.112.0/20) may only GET/HEAD public pages. Operator pages answer 403 with a short note, whatever the capitals. Sending answers 405. Other names get a note instead of the pop-up. No redirect to https. About 4 Mbit/s per download and 6 connections per visitor, so the mesh's radio links stay usable | the old `nginx.conf` is kept |
| Adapter | A netplan file matched by hardware address: fixed address; its routes to the mesh are in table 142, for answers only. No default route, no name service from the node | delete the file |

Not changed: the kit's address and name service (they never listen on the adapter), Docker, the containers.

## Why plain http
FCC Part 97 doesn't allow messages to be scrambled to hide their meaning over amateur radio, and the mesh
runs on amateur frequencies. https does exactly that, so it's blocked from the mesh at the firewall.
Operators still use https on the station's own networks.

## Tests
`python3 host/meshweb/tests/test_meshweb.py` checks the generated files. It also runs the real nginx with the
patched `nginx.conf`, asked from a mesh address and from an ops address (it needs root, nginx, curl and
openssl).
