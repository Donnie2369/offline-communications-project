# Access point: a basic one with no VLANs (for example a home router in access point mode)

name: A basic access point with no VLANs (one Wi-Fi name only)

**Not recommended for the public.** With no VLANs, everything on the Wi-Fi lands on the kit's devices network, which can reach the whole server (SSH, the controller pages). The kit's separate info, calling and operator networks need VLANs.

If it is all you have:
- use it for **operators only**, with a WPA2/WPA3 password;
- set it to access point (bridge) mode, with its own DHCP server off;
- for the public, get an access point that can put Wi-Fi names on VLANs (any UniFi or Omada model, or the makes in the "another make" page).

A real "one network for everyone" mode, which would put the public rules on the untagged network, is on the to-do list. (An idea to test first: plug a one-name access point into a switch port set to VLAN 20 only, so its one Wi-Fi name is the Info network with the welcome pop-up. Not tried on the kit yet.)

Many home systems (eero, Google/Nest Wifi, TP-Link Deco) can't even be set up without an app, an account and internet: set those up beforehand somewhere with internet, or don't bring them.
