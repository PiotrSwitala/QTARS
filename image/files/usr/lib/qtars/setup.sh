#!/bin/bash
# Runs once, inside the stick's system, while the image is built.
set -e
id qtars >/dev/null 2>&1 || useradd -m -s /usr/sbin/nologin -G video,render,audio,input qtars
passwd -l root >/dev/null
echo qtars > /etc/hostname; printf '127.0.0.1 localhost qtars\n::1 localhost\n' > /etc/hosts; : > /etc/fstab; rm -f /etc/machine-id; : > /etc/machine-id; rm -f /etc/resolv.conf
ln -sf /usr/share/zoneinfo/UTC /etc/localtime      # so the time shown is the one in the BIOS, as Windows and memtest86+ use it
chmod 755 /etc/initramfs-tools/hooks/zz-qtars /usr/lib/qtars/*.sh /opt/qtars/*.py
chmod -x /usr/share/initramfs-tools/hooks/kms      # Debian's step that puts graphics drivers and 150 MB of firmware into the start files
systemctl enable qtars-engine.service qtars-screen.service seatd.service
# nothing on this stick looks for updates, trims drives or asks for a login
systemctl mask apt-daily.timer apt-daily-upgrade.timer fstrim.timer dpkg-db-backup.timer e2scrub_all.timer e2scrub_reap.service getty@tty1.service systemd-networkd-wait-online.service smartmontools.service sleep.target suspend.target hibernate.target
systemctl set-default multi-user.target
