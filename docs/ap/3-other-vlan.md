# Access point: another make that can put Wi-Fi names on VLANs

name: Another make that can put each Wi-Fi name on a VLAN (Ruckus Unleashed, Grandstream GWN, Netgear WAX, MikroTik cAP, OpenWrt/GL.iNet ...)

No controller is needed on the server. Set the access point up in its own app or web page:

- Its own address: from the server (DHCP) on the untagged network, which is the kit's devices network (192.168.223.x).
- Three Wi-Fi names, each tagged with its VLAN:
  - **... Info (no internet):** VLAN **20**, open, client isolation on;
  - **... Calls Only + Info:** VLAN **30**, open, client isolation on;
  - **... Ops:** VLAN **10**, WPA2/WPA3 with a strong password.
- Turn off the access point's own DHCP server, router mode and portal: the server does addresses, names and the welcome pop-up.

Check: a laptop on Ops gets 192.168.210.x; a phone on Info gets 192.168.212.x or above and the welcome pop-up.

**Makes that can do this with no internet** (desk research, 24 Dec 2026; only UniFi has been tried on the kit so far):

| Make | Set it up in | Watch out for |
|---|---|---|
| Ruckus Unleashed (R350/R550/R650/R750; used R510/R610) | the AP's own web page | turn **Gateway mode off** (in it the AP does NAT and its DHCP can't be turned off) |
| Grandstream GWN (7605/7660/7664/7670) | the AP's own web page (login on the label) | each name in **Bridge** mode; a used unit tied to someone's GDMS cloud account isn't freed by a reset |
| Netgear WAX (WAX214/610/615/620/630) | **Web-browser (local)** mode, not Insight | NAT mode off; a reset may come back in Insight mode |
| Cisco Business Wireless (CBW150AX/151AXM) | the Primary AP's web page | 8-10 minute start; the Primary AP needs two addresses |
| MikroTik **cAP ax / cAP ac** | WinBox | command-line work; the **hAP** models are 24 V passive only and can't go on the kit switch |
| OpenWrt / GL.iNet (Flint 2, Beryl AX) | LuCI (not the GL screens) | no PoE; turn its DHCP, DNS and firewall off |
| ASUS, listed models on firmware 3.0.0.6.102 or later | the router's web page, in AP mode | use Customized Network with "same subnet" off; never Guest Portal |
| Cambium cnPilot / XV2-2 | the AP's web page, on 6.x firmware only | firmware 7.1 and later removed the settings pages |

**Not for an offline kit:** Aruba Instant On, Meraki Go and Meraki MR, EnGenius ECW Cloud, eero, Google/Nest Wifi, TP-Link Deco (they need an app, a cloud account or internet to set up, and several can't be freed from a previous owner's account). TP-Link Omada has its own page (it works offline, even without a controller).

**Power:** the kit switch gives standard PoE (802.3af/at) only. Never put a 24 V passive device on it, and never use a 24 V passive injector on anything else.
