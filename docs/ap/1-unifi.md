# Access point: UniFi (U7 Pro Outdoor, U6/U7 and other UniFi models)

name: UniFi (controller runs on this server)

The kit's own choice, tested on the kits. Setup runs the UniFi Network controller on the server (Docker profile `unifi`), reachable only from the kit's devices network at `https://192.168.223.1:8443`. Access points find it through DHCP option 43.

Steps: [KIT-NETWORK.md, "The access point"](../KIT-NETWORK.md#the-access-point-unifi-u7-pro-outdoor): forget it on any other controller, factory reset, plug into the kit switch, make the local admin (Guide A5), adopt, then three VLAN-only networks (10, 20, 30) and the three Wi-Fi names.

**Good to know**
- **It needs the controller.** The phone app's standalone mode can't put each name on its own VLAN.
- **The light:** steady white means ready to adopt; steady blue means it belongs to another controller. Reset it: hold the button 5 to 10 seconds with the power on. Much longer puts it in recovery mode; unplug it and try again.
- **Signing in by SSH after a reset:** `ui` / `ui` on current firmware, `ubnt` / `ubnt` on older units.
- **If it keeps going from Adopting to Disconnected:** in the controller, set the Inform Host to `192.168.223.1` (Settings, System; in newer versions Devices, Device Updates and Settings).
- **Newer models need a newer controller:** U7 Lite and U7 Pro Outdoor need UniFi Network 9.0.114 or later. The kit's controller is newer than that.
- **Power:** most take standard PoE (802.3af or 802.3at). **A UAP-AC-Lite or UAP-AC-LR made before late 2016 (date code before 1638) takes 24 V passive only:** never plug it into the kit switch.
