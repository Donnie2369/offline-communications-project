# Setup drawings

Sources for the example-setup pictures in the user guide and the "Shelter server setups" PDF.

- `kit.py`: shared drawing pieces (server, laptop, radio, Starlink dish, switch, people, ...).
- `gen_new.py`: draws the operator kiosk, served agency desk, planned PC and planned mesh pages into `svg/`.
- `gen_boot_v2.py`: draws the boot stick kiosk page into `svg/`.
- `svg/manager-access*.svg`: the no-operator Wi-Fi, no-operator kiosk and operator Wi-Fi pages (edited by hand).
- `make.sh`: renders every page into `docs/images/guide/` and builds the PDF.

Needs `rsvg-convert` (librsvg), Python 3 with Pillow and pypdf.
