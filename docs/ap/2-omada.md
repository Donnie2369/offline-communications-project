# Access point: TP-Link Omada (EAP series)

name: TP-Link Omada (controller runs on this server, or the access point's own web page; not yet tried on hardware)

**Not yet tried with a real Omada access point.** Please tell us what happens (`bash setup/setup.sh report`).

There are two ways. For one or two access points the second is simpler.

**With the controller on this server** (Docker profile `omada`, `https://192.168.223.1:8043`, from the kit's devices network only). It needs a fairly recent processor or a Raspberry Pi 5; a Pi 4 can't run it.
1. Factory reset the access point (hold reset until its light flashes, about 5 to 10 seconds) and plug it into the kit switch.
2. Open `https://192.168.223.1:8043` from a laptop on the kit switch; make the controller's **local** admin (write it down). Don't turn on Cloud Access: signing in can hang when the internet is down.
3. Adopt the access point (Devices). It finds the controller through DHCP option 138.
4. Wired networks / LAN: add VLANs 10 (Ops), 20 (Info) and 30 (Calls) with the purpose **VLAN**, not Interface: the server hands out the addresses.
5. Wireless networks: the three names from [KIT-NETWORK.md](../KIT-NETWORK.md), each with its VLAN. Info and Calls open; Ops WPA2/WPA3.
6. Leave the portal off: the server does the welcome pop-up.

**Without a controller, in the access point's own web page**
1. Reset it as above and plug it into the kit switch. Its address is in the server's address list; sign in with `admin` / `admin` and set a new password.
2. Wireless, Wireless Settings: the three names, each with its **Wireless VLAN ID** (Ops 10, Info 20, Calls 30).
3. Leave its Management VLAN off.

**Careful with "Guest Network".** On an Omada that tick keeps phones apart, but it also blocks every private address, and the kit's server has one. Leave it off, or (controller only) add an EAP ACL rule that permits the server's address, and check with a phone that the welcome page still opens.

**Power:** most take standard PoE (802.3af/at). **EAP110 and EAP110-Outdoor are 24 V passive only:** never plug one into the kit switch.
