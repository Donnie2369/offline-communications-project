#!/bin/sh
# Render the setup drawings into the guide's images and build the letter-size PDF.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../../.." && pwd)
cd "$HERE"
python3 gen_new.py >/dev/null
python3 gen_boot_v2.py >/dev/null
python3 - "$TOP" <<'PY'
import subprocess, sys, os
from PIL import Image
from pypdf import PdfReader, PdfWriter
top = sys.argv[1]
pages = [
    ('setup-boot-stick-kiosk', 'svg/new-5b-boot-stick-layout-b.svg'),
    ('setup-staff-and-public', 'svg/manager-access.svg'),
    ('setup-no-operator-kiosks', 'svg/manager-access-offsite-kiosks.svg'),
    ('setup-hf-winlink-station', 'svg/manager-access-hf.svg'),
    ('setup-wired-kiosks', 'svg/new-4-operator-on-site-wifi-and-kiosks.svg'),
    ('setup-agency-desk', 'svg/new-7-served-agency-desk.svg'),
    ('setup-planned-any-pc', 'svg/new-8-planned-any-pc-server-mode.svg'),
    ('setup-planned-aredn-mesh', 'svg/new-9-planned-aredn-mesh.svg'),
]
DPI = 300; W, H = int(11 * DPI), int(8.5 * DPI); M = int(0.3 * DPI)
out = []
for name, src in pages:
    png = os.path.join(top, 'docs/images/guide', name + '.png')
    subprocess.run(['rsvg-convert', '-w', '1700', src, '-o', png], check=True)
    im = Image.open(png).convert('RGBA'); bg = Image.new('RGB', im.size, 'white'); bg.paste(im, mask=im.split()[3]); bg.save(png, optimize=True)
    subprocess.run(['rsvg-convert', '-w', '3300', src, '-o', '/tmp/setup-page.png'], check=True)
    im = Image.open('/tmp/setup-page.png').convert('RGBA'); bg = Image.new('RGB', im.size, 'white'); bg.paste(im, mask=im.split()[3])
    s = min((W - 2 * M) / bg.width, (H - 2 * M) / bg.height)
    bg = bg.resize((int(bg.width * s), int(bg.height * s)), Image.LANCZOS)
    page = Image.new('RGB', (W, H), 'white'); page.paste(bg, ((W - bg.width) // 2, (H - bg.height) // 2)); out.append(page)
out[0].save('/tmp/setup-raw.pdf', save_all=True, append_images=out[1:], resolution=DPI)
w = PdfWriter()
for p in PdfReader('/tmp/setup-raw.pdf').pages:
    w.add_page(p)
w.add_metadata({'/Title': 'Shelter server setups', '/Author': 'KJ6TTN', '/Creator': 'KJ6TTN', '/Producer': 'KJ6TTN',
                '/Subject': 'Example setups for the KJ6TTN shelter server'})
w.write(os.path.join(top, 'docs', 'KJ6TTN-shelter-server-setups.pdf'))
print('done')
PY
