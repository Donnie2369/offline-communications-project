# Access point: a basic one with no VLANs (for example a home router in access point mode)

name: A basic access point with no VLANs (one Wi-Fi name only)

It has one Wi-Fi name, so it can serve one kind of user. **The switch port it is plugged into decides which.**

| Who it is for | Switch port | What people get |
|---|---|---|
| **Operators only** | an ordinary kit switch port (the devices network) | the whole server. Use a WPA2/WPA3 password |
| **The public** (not tried on a kit yet) | a **managed** switch port set to untagged VLAN 20 (PVID 20) and nothing else | the Info network: the information pages and the welcome pop-up, no internet |

**Never let the public use it on an ordinary port.** They could reach the server's sign-in and the controller pages.

In the access point, for both:
- access point (bridge) mode, never router mode, with its own DHCP server off;
- no guest portal;
- for the public: one open name, a strong admin password (its own page is on the public network), and "AP isolation" or "client isolation" on if it has it.

Check the public one with a phone: it gets an address from 192.168.212.x to 192.168.215.x, the welcome page opens, and nothing else does.

Many home systems (eero, Google/Nest Wifi, TP-Link Deco) can't be set up without an app, an account and internet: set those up beforehand somewhere with internet, and check that they still work after a restart with no internet, or don't bring them.
