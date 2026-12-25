# Access point: TP-Link Omada (EAP series)

name: TP-Link Omada (controller runs on this server; not yet tried on hardware)

Setup runs the Omada Software Controller on the server (Docker profile `omada`, image `mbentley/omada-controller`), reachable only from the kit's devices network at `https://192.168.223.1:8043`. Access points find it through DHCP option 138.

**Not yet tried with a real Omada access point.** Report what happens (`bash setup/setup.sh report`).

1. Factory reset the access point (hold reset about 10 seconds) and plug it into the kit switch.
2. Open `https://192.168.223.1:8043` from a laptop on the kit switch; make the controller's local admin (write it down).
3. Adopt the access point (Devices).
4. Wired networks / LAN: add VLANs 10 (Ops), 20 (Info), 30 (Calls) as VLAN-only networks: no DHCP on the controller, because the server hands out the addresses.
5. Wireless networks: the three names from [KIT-NETWORK.md](../KIT-NETWORK.md), each with its VLAN; Info and Calls open, with client isolation on; Ops WPA2/WPA3.
6. Leave the portal off: the server does the welcome pop-up.
