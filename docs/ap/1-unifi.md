# Access point: UniFi (U7 Pro Outdoor, U6/U7 and other UniFi models)

name: UniFi (controller runs on this server)

The kit's own choice, tested on the gobox. Setup runs the UniFi Network controller on the server (Docker profile `unifi`), reachable only from the kit's devices network at `https://192.168.223.1:8443`. Access points find it through DHCP option 43.

Steps: [KIT-NETWORK.md, "The access point"](../KIT-NETWORK.md#the-access-point-unifi-u7-pro-outdoor): forget it on any other controller, factory reset, plug into the kit switch, make the local admin (Guide A5), adopt, then three VLAN-only networks (10, 20, 30) and the three Wi-Fi names.
