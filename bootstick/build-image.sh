#!/bin/bash
# Build the boot stick image (11 Nov 2026). Run as root on an Ubuntu build machine with internet.
#   bash bootstick/build-image.sh base       # Ubuntu 26.04 system in WORK/root (about 15 minutes)
#   bash bootstick/build-image.sh custom     # our programs into it
#   bash bootstick/build-image.sh image      # WORK/kj6ttn-bootstick-<version>.img (+ .img.xz)
# Needs: debootstrap squashfs-tools mtools dosfstools grub-pc-bin parted xz-utils
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${WORK:-$HOME/bootstick-build}"
R="$WORK/root"
VER="$(cat "$REPO/bootstick/VERSION")"
M=http://archive.ubuntu.com/ubuntu

in_root() { chroot "$R" env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root \
            LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive http_proxy="$http_proxy" https_proxy="$https_proxy" \
            HTTP_PROXY="$http_proxy" HTTPS_PROXY="$https_proxy" bash -c "$1"; }
binds_on()  { for d in proc sys dev dev/pts; do mountpoint -q "$R/$d" || mount --bind "/$d" "$R/$d"; done; }
binds_off() { for d in dev/pts dev sys proc; do mountpoint -q "$R/$d" && umount "$R/$d" || true; done; }
trap binds_off EXIT

case "$1" in
base)
    mkdir -p "$WORK"; rm -rf "$R"
    debootstrap --variant=minbase --components=main,universe resolute "$R" "$M"
    printf 'deb %s resolute main universe\ndeb %s resolute-updates main universe\ndeb http://security.ubuntu.com/ubuntu resolute-security main universe\n' \
        "$M" "$M" > "$R/etc/apt/sources.list"
    binds_on
    in_root 'apt-get update && apt-get install -y --no-install-recommends \
      linux-image-generic linux-firmware casper initramfs-tools systemd-sysv udev kmod dbus \
      shim-signed grub-efi-amd64-signed grub-pc-bin grub-efi-amd64-bin \
      python3 python3-venv python3-pip python3-gi gir1.2-gtk-4.0 gir1.2-webkit-6.0 \
      cage xwayland fonts-dejavu-core fonts-noto-core libgl1-mesa-dri mesa-vulkan-drivers \
      nginx-light exfatprogs dosfstools util-linux dmidecode kbd console-setup locales tzdata \
      plymouth-theme-spinner sudo less && apt-get clean' ;;
custom)
    binds_on
    cp /etc/resolv.conf "$R/etc/resolv.conf" || true
    # the build machine's certificate bundle (for a build behind a proxy); removed again below
    [ -f "${PIP_CERT:-/nonexistent}" ] && cp "$PIP_CERT" "$R/tmp/build-ca.crt"
    in_root 'apt-get update -qq && apt-get install -y --no-install-recommends libpam-systemd dbus-user-session zstd xz-utils ca-certificates python3-dev build-essential libjpeg-dev zlib1g-dev'
    in_root 'id kj6ttn >/dev/null 2>&1 || useradd -m -u 1000 -s /bin/bash kj6ttn;
             id kiosk >/dev/null 2>&1 || useradd -m -u 1001 -s /usr/sbin/nologin -G video,input,render kiosk'
    # the forms program at /app (same layout as its container), the USB helper, host helpers
    rm -rf "$R/app" "$R/opt/kj6ttn"; mkdir -p "$R/app" "$R/opt/kj6ttn/bootstick" "$R/opt/kj6ttn/usb_handoff" \
        "$R/usr/local/lib/kj6ttn" "$R/srv/info" "$R/var/www/bootstick" "$R/etc/kj6ttn"
    # 18 Nov 2026: only the files in the release (the committed tree), never the build machine's working folder.
    # A test left an account file in winlink_forms/submissions there, the build copied it, and on the stick it
    # replaced the Manager password typed at the start screen.  git archive takes exactly what is committed.
    git -C "$REPO" diff --quiet HEAD -- winlink_forms site/info usb_handoff bootstick setup/kit-front.html \
        || { echo "Uncommitted changes in the program: commit first, so the stick is exactly the release." >&2; exit 1; }
    git -C "$REPO" archive HEAD:winlink_forms | tar -xf - -C "$R/app" --exclude=tests --exclude=.env
    find "$R/app" -name __pycache__ -prune -exec rm -rf {} +
    left="$(find "$R/app/submissions" "$R/app/data" -type f 2>/dev/null | head -5)"
    [ -z "$left" ] || { echo "Refusing to build: station data would go onto the stick:" >&2; echo "$left" >&2; exit 1; }
    mkdir -p "$R/app/submissions" "$R/app/Standard_Forms" "$R/app/grav_config" "$R/app/grav_home"
    cp "$REPO/usb_handoff/handoff_helper.py" "$REPO/usb_handoff/stick_files.py" "$R/opt/kj6ttn/usb_handoff/"
    git -C "$REPO" archive HEAD:site/info | tar -xf - -C "$R/srv/info"
    install -m 755 "$REPO/host/usb/kj6ttn-usb-mount" "$R/usr/local/sbin/kj6ttn-usb-mount"
    install -m 755 "$REPO/host/usb/kj6ttn-usb-port" "$R/usr/local/lib/kj6ttn/kj6ttn-usb-port"
    install -m 755 "$REPO/host/usb-eject/kj6ttn-usb-eject" "$R/usr/local/lib/kj6ttn/kj6ttn-usb-eject"
    install -m 755 "$REPO/host/usb-label/kj6ttn-usb-label" "$R/usr/local/lib/kj6ttn/kj6ttn-usb-label"
    mkdir -p "$R/srv/kj6ttn/data/forms" && ln -sfn /app/submissions "$R/srv/kj6ttn/data/forms/submissions"
    for f in "$REPO"/host/usb-eject/systemd/* "$REPO"/host/usb-label/systemd/*; do
        # the real folder, not the /srv link: the stick helpers refuse a control folder reached through a link
        # (2026-11-14 test log: naming and Safely remove did nothing and hit the start limit)
        sed -e 's|@DATA@/forms/submissions|/app/submissions|g' -e 's|@DATA@|/srv/kj6ttn/data|g' "$f" \
            > "$R/etc/systemd/system/$(basename "$f")"; done
    install -m 644 "$REPO/bootstick/files/99-kj6ttn-usb.rules" "$R/etc/udev/rules.d/99-kj6ttn-usb.rules"
    install -m 755 "$REPO/bootstick/files/kj6ttn-prepare" "$R/usr/local/sbin/kj6ttn-prepare"
    install -m 755 "$REPO/bootstick/files/start_screen.py" "$REPO/bootstick/files/kiosk.py" "$R/opt/kj6ttn/bootstick/"
    cp "$REPO/setup/kit-front.html" "$R/opt/kj6ttn/bootstick/kit-front.html"
    cp "$REPO/bootstick/VERSION" "$R/opt/kj6ttn/bootstick/VERSION"
    cp "$REPO"/bootstick/files/systemd/*.service "$R/etc/systemd/system/"
    rm -f "$R/etc/nginx/sites-enabled/default"
    cp "$REPO/bootstick/files/nginx-bootstick.conf" "$R/etc/nginx/sites-enabled/bootstick.conf"
    printf 'auth required pam_unix.so nullok\naccount required pam_unix.so\nsession required pam_unix.so\nsession required pam_systemd.so\n' > "$R/etc/pam.d/cage"
    mkdir -p "$R/etc/systemd/logind.conf.d"
    printf '[Login]\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\nHandlePowerKey=poweroff\n' > "$R/etc/systemd/logind.conf.d/bootstick.conf"
    printf '0.0 0 0.0\n0\nLOCAL\n' > "$R/etc/adjtime"            # the laptop's clock is Windows local time
    ln -sf /usr/share/zoneinfo/America/Los_Angeles "$R/etc/localtime"; echo America/Los_Angeles > "$R/etc/timezone"
    echo kj6ttn-bootstick > "$R/etc/hostname"
    printf '127.0.0.1 localhost\n127.0.1.1 kj6ttn-bootstick\n' > "$R/etc/hosts"
    # Python packages for the forms program
    in_root 'python3 -m venv /opt/kj6ttn/venv &&
             if [ -f /tmp/build-ca.crt ]; then export PIP_CERT=/tmp/build-ca.crt; fi;
             /opt/kj6ttn/venv/bin/pip install --no-cache-dir -q -r /app/requirements.txt'
    rm -f "$R/tmp/build-ca.crt"
    # forms program runs with /app as its folder; its files belong to kj6ttn
    in_root 'chown -R kj6ttn:kj6ttn /app; locale-gen en_US.UTF-8 >/dev/null 2>&1 || true'
    # no live user, no network at all
    rm -f "$R"/usr/share/initramfs-tools/scripts/casper-bottom/*adduser* \
          "$R"/usr/share/initramfs-tools/scripts/casper-bottom/*autologin* 2>/dev/null || true
    # 12 Nov 2026 (Toshiba test): quiet start. These live-user scripts printed "chown: '.' should be ':'", casper's
    # crash note wanted /var/crash, and the splash needs the framebuffer in the start-up image to cover the text.
    rm -f "$R"/usr/share/initramfs-tools/scripts/casper-bottom/*gnome_initial_setup* \
          "$R"/usr/share/initramfs-tools/scripts/casper-bottom/*mozc* 2>/dev/null || true
    mkdir -p "$R/var/crash"
    mkdir -p "$R/etc/initramfs-tools/conf.d" && echo FRAMEBUFFER=y > "$R/etc/initramfs-tools/conf.d/splash"
    # 19 Nov 2026: the log on the stick is in every build, asleep unless the stick's record (or a LOGGING-*.txt
    # file on it) turns it on: the station that makes a stick writes its channel's level (R&D full, Field Test
    # light, Stable off).  One image for every channel, so the signed image stays the same.  A TEST build
    # (BOOTSTICK_TEST_LOG=1, as on 14 Nov 2026) always logs fully.
    rm -f "$R/etc/kj6ttn/test-log" "$R/usr/local/lib/kj6ttn/kj6ttn-testlog" "$R"/etc/systemd/system/kj6ttn-testlog* \
          "$R/etc/systemd/system/timers.target.wants/kj6ttn-testlog.timer" \
          "$R/etc/systemd/system/multi-user.target.wants/kj6ttn-testlog-last.service"
    rm -rf "$R/etc/systemd/system/kj6ttn-forms.service.d"
    install -m 755 "$REPO/bootstick/files/kj6ttn-sticklog" "$R/usr/local/lib/kj6ttn/kj6ttn-sticklog"
    cp "$REPO"/bootstick/files/systemd/*.timer "$R/etc/systemd/system/"
    in_root 'systemctl enable kj6ttn-sticklog.timer kj6ttn-sticklog-last.service >/dev/null 2>&1'
    if [ "${BOOTSTICK_TEST_LOG:-0}" = 1 ]; then
        echo "test build $(date -u +%Y-%m-%dT%H:%MZ): full log on the sticks whatever the stick says" > "$R/etc/kj6ttn/test-log"
        echo "custom: TEST LOGGING is on in this build"
    fi
    in_root 'systemctl enable kj6ttn-prepare.service kj6ttn-start.service kj6ttn-kiosk.service nginx.service \
               kj6ttn-usb-label.path kj6ttn-usb-eject.path >/dev/null 2>&1;
             systemctl set-default graphical.target;
             systemctl mask systemd-networkd.service systemd-networkd.socket systemd-resolved.service \
               systemd-timesyncd.service apt-daily.timer apt-daily-upgrade.timer getty@tty1.service >/dev/null 2>&1 || true;
             apt-get purge -y python3-dev build-essential >/dev/null 2>&1; apt-get autoremove -y >/dev/null 2>&1;
             apt-get clean; rm -rf /var/lib/apt/lists/* /root/.cache;
             update-initramfs -u -k all'
    # 22 Nov 2026 (Mac boot stick): the 32-bit EFI start-up (2006-07 Macs with 32-bit firmware) and the t2linux
    # kernel (2018-20 Macs with the T2 chip: their built-in keyboard and trackpad).  MAC_FILES = a folder holding
    # the checked linux-image-*-t2-*.deb (sha256 888617ed..., checked 22 Nov 2026); without it the T2 choice is left out.
    in_root 'apt-get update -qq && apt-get install -y --no-install-recommends grub-efi-ia32-bin >/dev/null && apt-get clean'
    # With no MAC_FILES, the station's own Recovery Kit copy is used (fetched and checked while online), so a
    # station can build a Mac-ready stick with no internet.
    T2DEB="$(ls "${MAC_FILES:-/nonexistent}"/linux-image-*-t2-*_amd64.deb 2>/dev/null | head -1)"
    [ -n "$T2DEB" ] || T2DEB="$(ls "$REPO"/data/recovery-kit/9-rebuild-this-server/t2-mac-kernel/*/linux-image-*-t2-*_amd64.deb \
        2>/dev/null | sort -V | tail -1)"
    if [ -n "$T2DEB" ]; then
        cp "$T2DEB" "$R/tmp/t2-kernel.deb"
        in_root 'dpkg -i /tmp/t2-kernel.deb >/dev/null; rm -f /tmp/t2-kernel.deb'
        echo "custom: T2 Mac kernel added ($(basename "$T2DEB"))"
    fi
    in_root 'update-initramfs -u -k all >/dev/null 2>&1; rm -rf /var/lib/apt/lists/*'
    echo "custom: done" ;;
image)
    binds_off
    S="$WORK/stick"; rm -rf "$S"; mkdir -p "$S/casper" "$S/.disk" "$S/boot/grub" "$S/EFI/BOOT" "$S/EFI/ubuntu" "$S/forms"
    # the Ubuntu kernel for every PC and Mac (22 Nov 2026: by name, so the T2 kernel never becomes the default)
    K="$(ls "$R"/boot/vmlinuz-*-generic | sort -V | tail -1)"; I="$R/boot/initrd.img-${K##*/vmlinuz-}"
    cp "$K" "$S/casper/vmlinuz"; cp "$I" "$S/casper/initrd"
    # the T2 Mac kernel, a separate menu choice (only when the custom step added it)
    KT="$(ls "$R"/boot/vmlinuz-*-t2-* 2>/dev/null | sort -V | tail -1)"
    if [ -n "$KT" ]; then cp "$KT" "$S/casper/vmlinuz-t2"; cp "$R/boot/initrd.img-${KT##*/vmlinuz-}" "$S/casper/initrd-t2"; fi
    echo "KJ6TTN boot stick $VER - amd64" > "$S/.disk/info"
    if [ "${SKIP_SQUASH:-}" != 1 ] || [ ! -s "$WORK/filesystem.squashfs" ]; then
    echo "Packing the system (about 10 minutes)..."
    rm -f "$WORK/filesystem.squashfs"
    mksquashfs "$R" "$WORK/filesystem.squashfs" -comp xz -b 1M -noappend -no-progress \
        -wildcards -e 'boot/vmlinuz*' 'boot/initrd*' 'boot/grub' 'tmp/*' 'var/cache/apt/archives/*.deb' 'etc/kj6ttn/forms.env'
    fi
    cp "$WORK/filesystem.squashfs" "$S/casper/filesystem.squashfs"
    du -sx --block-size=1 "$R" | cut -f1 > "$S/casper/filesystem.size"
    cp "$R/usr/lib/shim/shimx64.efi.signed.latest" "$S/EFI/BOOT/BOOTX64.EFI" 2>/dev/null || cp "$R/usr/lib/shim/shimx64.efi.signed" "$S/EFI/BOOT/BOOTX64.EFI"
    cp "$R/usr/lib/shim/mmx64.efi" "$S/EFI/BOOT/mmx64.efi"
    cp "$R/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed" "$S/EFI/BOOT/grubx64.efi"
    cp "$REPO/bootstick/files/grub.cfg" "$S/boot/grub/grub.cfg"
    sed "s|@VER@|$VER|g" -i "$S/boot/grub/grub.cfg"
    # no T2 kernel in this build: leave its menu choice out
    [ -f "$S/casper/vmlinuz-t2" ] || sed -i '/# T2-START/,/# T2-END/d' "$S/boot/grub/grub.cfg"
    # 22 Nov 2026: 2006-07 Macs (and some tablets) have 32-bit firmware and start only EFI/BOOT/BOOTIA32.EFI.  A
    # 32-bit GRUB that finds the stick and opens the same menu; it starts the same 64-bit system (EFI mixed mode).
    if [ -d "$R/usr/lib/grub/i386-efi" ]; then
        printf 'search --no-floppy --label KJ6TTNBOOT --set=root\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' > "$WORK/ia32.cfg"
        grub-mkstandalone -O i386-efi -d "$R/usr/lib/grub/i386-efi" -o "$S/EFI/BOOT/BOOTIA32.EFI" \
            --modules="part_msdos part_gpt fat search search_label configfile normal linux echo test all_video efi_gop gfxterm" \
            "boot/grub/grub.cfg=$WORK/ia32.cfg"
        rm -f "$WORK/ia32.cfg"
    fi
    printf 'search --no-floppy --label KJ6TTNBOOT --set=root\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' > "$S/EFI/ubuntu/grub.cfg"
    cp "$S/EFI/ubuntu/grub.cfg" "$S/EFI/BOOT/grub.cfg"
    cp -r "$R/usr/lib/grub/i386-pc" "$S/boot/grub/i386-pc"
    cp "$REPO/bootstick/files/STICK-README.txt" "$S/README.txt"
    cp "$REPO/bootstick/files/forms-README.txt" "$S/forms/README.txt"
    for z in "$WORK"/forms/*.zip; do [ -f "$z" ] && cp "$z" "$S/forms/"; done
    # one FAT32 partition, label KJ6TTNBOOT, starting at 1 MiB; room left for forms
    need=$(( $(du -s --block-size=1M "$S" | cut -f1) + 400 ))
    IMG="$WORK/kj6ttn-bootstick-$VER.img"; rm -f "$IMG" "$IMG.xz"
    truncate -s $(( need + 1 ))M "$IMG"
    parted -s "$IMG" mklabel msdos mkpart primary fat32 1MiB 100% set 1 boot on
    P="$WORK/part.img"; rm -f "$P"; truncate -s ${need}M "$P"
    mkfs.vfat -F 32 -n KJ6TTNBOOT "$P" >/dev/null
    (cd "$S" && mcopy -s -i "$P" ./* ./.disk ::/)
    dd if="$P" of="$IMG" bs=1M seek=1 conv=notrunc status=none; rm -f "$P"
    # BIOS start (older laptops, or UEFI with legacy/CSM): GRUB in the first megabyte
    grub-mkimage -O i386-pc -o "$WORK/core.img" -p '(hd0,msdos1)/boot/grub' -d "$R/usr/lib/grub/i386-pc" \
        biosdisk part_msdos fat search search_label configfile normal linux echo test all_video gfxterm
    # boot.img in the MBR (partition table kept) and core.img in the gap before the partition (sector 1 on),
    # then tell each where the other is: what grub-bios-setup does, done here on the image file itself.
    python3 - "$IMG" "$R/usr/lib/grub/i386-pc/boot.img" "$WORK/core.img" <<'PY'
import struct, sys
img, boot, core = sys.argv[1], open(sys.argv[2], 'rb').read(), bytearray(open(sys.argv[3], 'rb').read())
n = (len(core) + 511) // 512
assert n < 2000, 'core.img too big for the gap before the partition'
seg = struct.unpack_from('<H', core, 0x1fe)[0]
struct.pack_into('<QHH', core, 0x1f4, 2, n - 1, seg or 0x820)    # load sectors 2.. (the rest of core.img)
with open(img, 'r+b') as f:
    mbr = bytearray(f.read(512))
    mbr[0:440] = boot[0:440]
    struct.pack_into('<Q', mbr, 0x5c, 1)                        # core.img starts at sector 1
    mbr[0x64] = 0xff                                              # read from the drive the BIOS started from
    f.seek(0); f.write(mbr)
    f.seek(512); f.write(core)
print('BIOS boot: core.img %d sectors, segment %#x' % (n, seg))
PY
    rm -f "$WORK/core.img"
    if [ "${NO_XZ:-}" = 1 ]; then ls -lh "$IMG"; exit 0; fi
    echo "Compressing for download (about 10 minutes)..."
    xz -T0 -6 -k "$IMG"
    ls -lh "$IMG" "$IMG.xz"; sha256sum "$IMG.xz" > "$IMG.xz.sha256" ;;
*) echo "use: base | custom | image"; exit 1 ;;
esac
