#!/bin/bash
# The whole build in a fresh Debian 13 (a container): installs what build.sh needs, runs the tests and builds it. The image ends up in /work/out.
#   docker run --rm --privileged -v "$PWD:/src:ro" -v "$PWD/work:/work" debian:trixie bash /src/image/in-debian.sh
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
apt-get update -q
apt-get install -y -q --no-install-recommends ca-certificates mmdebstrap squashfs-tools xorriso mtools dosfstools grub-pc-bin grub-common grub-efi-amd64-signed shim-signed git make gcc libc6-dev
HERE="$(cd "$(dirname "$0")/.." && pwd)"
bash "$HERE/image/build.sh" /work memtest root
# the program's own tests, in the system the stick will have
rm -rf /work/root/tmp/qtars; mkdir -p /work/root/tmp/qtars; cp -r "$HERE/app" "$HERE/tests" /work/root/tmp/qtars/
chroot /work/root env LC_ALL=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover /tmp/qtars/tests
rm -rf /work/root/tmp/qtars
bash "$HERE/image/build.sh" /work iso
