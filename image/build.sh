#!/bin/bash
# Builds the QTARS image: bash image/build.sh <work folder> [memtest|root|iso ...]   (default: what is missing, then the image)
# Runs as root on Debian 13 with: mmdebstrap squashfs-tools xorriso mtools dosfstools grub-pc-bin grub-common
# grub-efi-amd64-signed shim-signed git make gcc. QTARS_ZSTD=3 packs fast, for trying things out. Nothing on the machine that builds is changed outside <work folder>.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"; W="${1:?work folder}"; shift || true
WHAT="${*:-memtest root iso}"; mkdir -p "$W"
VER="${QTARS_VERSION:-$(tr -d ' \r\n' < "$HERE/VERSION").0}"
MT_TAG=v9.20; MT_REPO=https://github.com/memtest86plus/memtest86plus.git
has() { case " $WHAT " in *" $1 "*) return 0;; esac; return 1; }

if has memtest && [ ! -s "$W/memtest.efi" ]; then
  rm -rf "$W/memtest-src"; git -c advice.detachedHead=false clone -q --depth 1 -b "$MT_TAG" "$MT_REPO" "$W/memtest-src"
  make -s -C "$W/memtest-src/build/x86_64" mt86plus
  cp "$W/memtest-src/build/x86_64/mt86plus" "$W/memtest.efi"; git -C "$W/memtest-src" rev-parse HEAD > "$W/memtest.commit"
fi

if has root && [ ! -s "$W/root.done" ]; then
  rm -rf "$W/root"
  main=$(sed -E '/^(#|\+|$)/d' "$HERE/image/packages.txt" | tr '\n' ',' | sed 's/,$//')
  newer=$(sed -nE 's/^\+//p' "$HERE/image/packages.txt" | tr '\n' ' ')
  C="main contrib non-free non-free-firmware"; D=https://deb.debian.org/debian
  mmdebstrap --mode=root --variant=minbase --include="ca-certificates,initramfs-tools,$main" \
    --dpkgopt='path-exclude=/usr/share/man/*' --dpkgopt='path-exclude=/usr/share/locale/*' \
    --customize-hook="echo 'deb $D trixie-backports $C' > \"\$1/etc/apt/sources.list.d/backports.list\"" \
    --customize-hook='cp /etc/resolv.conf "$1/etc/resolv.conf"; chroot "$1" apt-get update -q' \
    --customize-hook="chroot \"\$1\" apt-get install -y --no-install-recommends -t trixie-backports $newer" \
    --customize-hook='chroot "$1" dpkg-query -W -f "\${Package} \${Version} \${source:Package} \${source:Version}\n" > "$1/usr/share/qtars-packages.txt"' \
    --customize-hook='chroot "$1" apt-get clean; rm -rf "$1"/var/lib/apt/lists/*' \
    trixie "$W/root" "deb $D trixie $C" "deb $D trixie-updates $C" "deb https://security.debian.org/debian-security trixie-security $C"
  date -u +%F > "$W/root.done"
fi

if has iso; then
  R="$W/root"; T="$W/tree"; rm -rf "$T"; mkdir -p "$T"/{live,boot/grub,EFI/BOOT,raporty}
  # the app
  rm -rf "$R/opt/qtars"; mkdir -p "$R/opt/qtars"; cp -r "$HERE/app/." "$R/opt/qtars/"; find "$R/opt/qtars" -name __pycache__ -prune -exec rm -rf {} +
  echo "$VER" > "$R/opt/qtars/VERSION"
  cp -r "$HERE/image/files/." "$R/"; chroot "$R" /bin/bash /usr/lib/qtars/setup.sh; chroot "$R" update-initramfs -u -k all
  K=$(ls "$R/boot"/vmlinuz-* | sort -V | tail -1); K=${K##*/vmlinuz-}
  cp "$R/boot/vmlinuz-$K" "$T/live/vmlinuz"; cp "$R/boot/initrd.img-$K" "$T/live/initrd.img"
  rm -f "$T/live/filesystem.squashfs"
  mksquashfs "$R" "$T/live/filesystem.squashfs" -comp zstd -Xcompression-level "${QTARS_ZSTD:-19}" -noappend -quiet -no-progress -wildcards -e 'boot/vmlinuz*' 'boot/initrd*' 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'var/cache/apt/*' 'root/.*'
  # the start: Debian's own signed files for UEFI, GRUB for older machines
  cp "$W/memtest.efi" "$T/boot/memtest.efi"; sed "s/@VER@/$VER/" "$HERE/image/grub.cfg" > "$T/boot/grub/grub.cfg"
  cp /usr/lib/shim/shimx64.efi.signed "$T/EFI/BOOT/BOOTX64.EFI"; cp /usr/lib/shim/mmx64.efi.signed "$T/EFI/BOOT/mmx64.efi"
  cp /usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed "$T/EFI/BOOT/grubx64.efi"
  mkdir -p "$T/boot/grub/i386-pc"; cp /usr/lib/grub/i386-pc/*.mod /usr/lib/grub/i386-pc/*.lst "$T/boot/grub/i386-pc/"
  grub-mkimage -O i386-pc -p '(hd0,msdos1)/boot/grub' -o "$T/boot/grub/usb-core.img" biosdisk part_msdos fat normal linux linux16 search configfile test echo
  cp /usr/lib/grub/i386-pc/boot.img "$T/boot/grub/usb-boot.img"
  grub-mkimage -O i386-pc-eltorito -p /boot/grub -o "$T/boot/grub/cd.img" biosdisk iso9660 normal linux linux16 search configfile test echo
  echo "$VER" > "$T/qtars.txt"; cp "$HERE/image/qtars.json" "$T/qtars.json"; cp "$R/usr/share/qtars-packages.txt" "$T/boot/packages.txt"; cp "$W/memtest.commit" "$T/boot/memtest-commit.txt"
  (cd "$T" && find live boot EFI -type f ! -name cd.img -print0 | sort -z | xargs -0 sha256sum > sha256sums.txt)
  sha256sum "$T/live/filesystem.squashfs" | cut -c1-64 > "$T/live/image.sha256"
  E="$W/efi.img"; rm -f "$E"; truncate -s 8M "$E"; mkfs.vfat -n QTARSEFI "$E" >/dev/null
  mmd -i "$E" ::/EFI ::/EFI/BOOT ::/boot ::/boot/grub; mcopy -i "$E" "$T"/EFI/BOOT/* ::/EFI/BOOT/
  printf 'search --no-floppy --file --set=root /qtars.txt\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' > "$W/efi-grub.cfg"; mcopy -i "$E" "$W/efi-grub.cfg" ::/boot/grub/grub.cfg
  cp "$E" "$T/boot/efi.img"
  mkdir -p "$W/out"; rm -f "$W/out/qtars.iso"
  xorriso -as mkisofs -quiet -iso-level 3 -V QTARS -J -joliet-long -R -o "$W/out/qtars.iso" \
    -b boot/grub/cd.img -no-emul-boot -boot-load-size 4 -boot-info-table -eltorito-alt-boot -e boot/efi.img -no-emul-boot \
    -isohybrid-gpt-basdat -partition_offset 16 "$T" 2>&1 | grep -v '^$' || true
  (cd "$W/out" && sha256sum qtars.iso > qtars.iso.sha256; ls -l; cat qtars.iso.sha256)
fi
