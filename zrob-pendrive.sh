#!/bin/bash
# Makes the QTARS stick on Linux. / Tworzy pendrive QTARS na Linuksie.
#   sudo bash zrob-pendrive.sh qtars.iso /dev/sdX               everything on the stick is deleted / kasuje pendrive
#   sudo bash zrob-pendrive.sh --tylko-iso qtars.iso /dev/sdX   new version, reports stay / nowa wersja, raporty zostaja
set -euo pipefail
case "${LANG:-}" in pl*) t() { echo "$2"; };; *) t() { echo "$1"; };; esac
die() { t "Stopped: $1" "Przerwano: $2" >&2; exit 1; }
ONLY=""; [ "${1:-}" = "--tylko-iso" ] && { ONLY=1; shift; }
ISO="${1:-}"; DEV="${2:-}"
[ -f "$ISO" ] && [ -n "$DEV" ] || { sed -n '3,4s/^# *//p' "$0"; lsblk -d -o NAME,SIZE,TRAN,MODEL | grep -E 'NAME|usb' || true; exit 1; }
[ "$(id -u)" = 0 ] || die "start it with sudo" "uruchom przez sudo"
for x in sfdisk mkfs.vfat lsblk sha256sum findmnt; do command -v "$x" >/dev/null || die "$x is missing (packages fdisk, dosfstools, util-linux)" "brak $x (pakiety fdisk, dosfstools, util-linux)"; done
DEV=$(readlink -f "$DEV"); [ -b "$DEV" ] || die "$DEV is not a drive" "$DEV nie jest dyskiem"
KIND=$(lsblk -dno TYPE "$DEV"); BUS=$(lsblk -dno TRAN "$DEV" | tr -d ' '); P=1
if [ "$KIND" = loop ] && [ "${QTARS_TEST:-}" = 1 ]; then P=p1        # a made-up disk, for the tests of this script
else
  [ "$KIND" = disk ] || die "give the whole drive (/dev/sdb), not a part of it" "podaj caly dysk (/dev/sdb), nie partycje"
  [ "$BUS" = usb ] || die "$DEV is not a USB drive" "$DEV nie jest dyskiem USB"
fi
if lsblk -nro MOUNTPOINTS "$DEV" | sed 's/\\x0a/\n/g' | grep -qxE '/|/boot|/boot/efi|/usr|/home|/var|\[SWAP\]'; then die "this computer runs from $DEV" "ten komputer dziala z $DEV"; fi
BYTES=$(lsblk -bdno SIZE "$DEV"); [ "$BYTES" -ge 3500000000 ] || die "the stick needs at least 4 GB" "pendrive musi miec co najmniej 4 GB"
if [ -f "$ISO.sha256" ]; then t "Checking the image..." "Sprawdzam obraz..."; [ "$(cut -c1-64 "$ISO.sha256")" = "$(sha256sum "$ISO" | cut -c1-64)" ] || die "the image is damaged: SHA-256 differs" "obraz jest uszkodzony: SHA-256 sie nie zgadza"
else t "No $ISO.sha256 beside the image: not checked." "Brak $ISO.sha256 obok obrazu: nie sprawdzono."; fi

echo; lsblk -o NAME,SIZE,MODEL,SERIAL,LABEL "$DEV"; echo
if [ -n "$ONLY" ]; then t "Only QTARS itself is replaced; reports and settings stay." "Wymieniam tylko QTARS; raporty i ustawienia zostaja."
else t "EVERYTHING on this drive will be deleted." "WSZYSTKO na tym dysku zostanie skasowane."; fi
read -r -p "$(t "Type tak to go on: " "Wpisz tak, aby kontynuowac: ")" A; [ "$A" = tak ] || die "nothing was changed" "nic nie zmieniono"

W=$(mktemp -d); mkdir "$W/iso" "$W/usb"
end() { umount "$W/usb" 2>/dev/null || true; umount "$W/iso" 2>/dev/null || true; rmdir "$W/iso" "$W/usb" "$W" 2>/dev/null || true; }
trap end EXIT
mount -o loop,ro "$ISO" "$W/iso"; [ -f "$W/iso/qtars.txt" ] || die "this is not a QTARS image" "to nie jest obraz QTARS"
for m in $(lsblk -nro MOUNTPOINT "$DEV" | grep . || true); do umount "$(printf '%b' "$m")"; done
if [ -n "$ONLY" ]; then
  [ -b "$DEV$P" ] && mount "$DEV$P" "$W/usb" && [ -f "$W/usb/qtars.txt" ] || die "this is not a QTARS stick" "to nie jest pendrive QTARS"
  rm -rf "$W/usb/live" "$W/usb/boot" "$W/usb/EFI"; sync
else
  wipefs -aq "$DEV"; echo '2048,,c,*' | sfdisk -q --label dos "$DEV"
  partprobe "$DEV" 2>/dev/null || blockdev --rereadpt "$DEV" || true; udevadm settle 2>/dev/null || true; sleep 1
  mkfs.vfat -F 32 -n QTARS "$DEV$P" >/dev/null; mount "$DEV$P" "$W/usb"
fi
t "Copying, a few minutes..." "Kopiuje, kilka minut..."
for x in live boot EFI sha256sums.txt qtars.txt; do cp -r "$W/iso/$x" "$W/usb/"; done
mkdir -p "$W/usb/raporty"; [ -f "$W/usb/qtars.json" ] || cp "$W/iso/qtars.json" "$W/usb/"
# for machines without UEFI: GRUB's first sector (its 440 bytes, not the partition table) and the rest before the partition
dd if="$W/iso/boot/grub/usb-boot.img" of="$DEV" bs=440 count=1 conv=notrunc status=none
dd if="$W/iso/boot/grub/usb-core.img" of="$DEV" bs=512 seek=1 conv=notrunc status=none
sync; umount "$W/usb"; echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true
t "Checking the stick..." "Sprawdzam pendrive..."
mount -o ro "$DEV$P" "$W/usb"; (cd "$W/usb" && sha256sum --quiet -c sha256sums.txt) || die "the stick is faulty: use another one" "pendrive jest wadliwy: uzyj innego"
t "Done: QTARS $(cat "$W/usb/qtars.txt") is on the stick." "Gotowe: QTARS $(cat "$W/usb/qtars.txt") jest na pendrivie."
