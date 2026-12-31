# What is in the image, and where its source is

QTARS itself (`app/`, `image/`, `tests/`, `zrob-pendrive.sh`) is under the [MIT licence](LICENSE). The image also holds other people's programs, each under its own licence:

| What | Where it comes from | Source |
|---|---|---|
| Debian 13 packages, unchanged: the kernel, the screen, the test tools | [Debian](https://www.debian.org) | the exact version of each is in `boot/packages.txt` on the stick (package, version, source package, source version); every source package is at [snapshot.debian.org](https://snapshot.debian.org) |
| memtest86+ 9.20, unchanged | [memtest86plus](https://github.com/memtest86plus/memtest86plus) | tag `v9.20`; the exact commit is in `boot/memtest-commit.txt` |
| Firmware for Wi-Fi, graphics and sound, and processor updates | Debian's `non-free-firmware` | made by the parts' makers, who allow passing it on but give no source |

- The licence of every package is on the stick's own system in `/usr/share/doc/<package>/copyright`.
- With Debian 13 and its source lists: `apt-get source <source package>=<source version>`.
- Can't find a source there? [Open an issue](https://github.com/PiotrSwitala/QTARS/issues).
