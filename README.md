<p align="center"><img src="docs/screenshots/banner.png" alt="QTARS: Know it works before you buy it." width="100%"></p>

# QTARS

Tests a used laptop or PC from a USB stick, then writes a certificate as a PDF. Nothing is installed on the machine, nothing on its drives is changed (unless you ask for a wipe), and nothing goes online.

Free and open source. You can check the download, or build it yourself (see [Checking it yourself](#checking-it-yourself)).

**[Download qtars.zip](https://github.com/PiotrSwitala/QTARS/releases/latest/download/qtars.zip)** (about 1 GB) · [All releases](https://github.com/PiotrSwitala/QTARS/releases) · [Website](https://qtars.switala.win)

Inside the .zip: `qtars.iso` (the stick) and `zrob-pendrive.sh` (makes the stick on Linux).

> **QTARS is new:** so far it was tried in virtual machines and on a few laptops. If something is wrong on your computer, please [open an issue](https://github.com/PiotrSwitala/QTARS/issues).

## See it in 50 seconds

[![Watch the video](docs/video/qtars-en.jpg)](docs/video/qtars-en.mp4)

[Video in English](docs/video/qtars-en.mp4) · [Film po polsku](docs/video/qtars-pl.mp4)

The screens and the certificate are in English and Polish (PL / EN, top right).

![Testing](docs/screenshots/testing.png)

<sub>The picture shows a made-up laptop.</sub>

## Make the stick

A USB stick of 4 to 32 GB. **Everything on it is deleted.**

**On Windows:**

1. In File Explorer, right-click the stick → **Format…**. File system: **FAT32**. Volume label: **QTARS**. Press **Start**.
2. Unpack `qtars.zip`, then double-click `qtars.iso`: it opens like a drive.
3. Copy **everything** in it to the stick (Ctrl + A, then drag it over). Wait until it's done.
4. Right-click the stick → **Eject**.

This starts on any computer with UEFI (nearly all since 2012). Older ones need a stick made on Linux. Don't use a program that writes the image "as it is" (DD mode, balenaEtcher): it starts, but reports can't be saved.

**On Linux** (starts on older computers too), with [`zrob-pendrive.sh`](zrob-pendrive.sh):

```bash
sudo bash zrob-pendrive.sh qtars.iso /dev/sdX
```

The script only accepts a USB drive, never the one the computer runs from, shows it, and waits until you type `tak`. A newer version on the same stick, keeping reports and settings: add `--tylko-iso` before `qtars.iso`.

## How it goes

1. **Start the computer from the stick**: plug in the charger, switch it on and open the boot menu (F12, F9, F8 or Esc). The memory test (memtest86+) starts by itself after 15 seconds; for a quick look, pick **2. QTARS** before that.
2. When the green **PASS** appears (from half an hour to several hours, by the amount of memory), press **F1** until its menu opens, then **F6**: the report is saved on the stick. Restart and pick **2. QTARS**.
3. Confirm the three things only you can check (BIOS password, anti-theft lock, charger), type your name, and choose **Quick** or **Extended**.
4. Do the tests by hand while the others run by themselves.
5. **Save the certificate.** It is in the folder `raporty` on the stick: a PDF, and a .zip with everything the tools said.

**Secure Boot:** QTARS starts with it on, but the memory test can't. The start menu says so; switch Secure Boot off in the BIOS for that one test, then on again.

> **BitLocker:** if Windows on that computer is encrypted, have its recovery key at hand **before** you change Secure Boot or anything else in the BIOS: Windows may ask for it at the next start.

**Black screen after choosing 2:** restart and pick **3. Safe graphics**. The graphics and screen panel tests are then "not done".

## What it tests

44 tests in 11 groups: 27 run by themselves, 14 are done by hand and 3 are confirmed by the tester. One of the 27, wiping a drive, only runs when you ask for it.

| Group | Tests |
|---|---|
| Identity and specs | model and serial number, processor, memory modules, drive, screen panel, BIOS and Secure Boot |
| Power and battery | wear, cycles, voltage and temperature, charger, speed on battery |
| Memory | quick test, deep test (memtest86+) |
| Drive | SMART, SSD wear, reading speed, surface scan, secure wipe (optional) |
| Processor, graphics, heat | load, highest temperature, slowdown, graphics, fans |
| Screen | dead pixels, backlight, colours, resolution |
| Input | keyboard, touchpad, function keys |
| Sound and video | speakers, microphone, camera, headphone jack |
| Ports and network | USB, Wi-Fi, Bluetooth, network cable, video output |
| Security and firmware | BIOS password, anti-theft lock, TPM, Windows key in the BIOS |
| Overall | looks (A+ to C) |

- **PASS:** everything works. **PASS, with remarks:** it works, and the remarks are listed on page one. **FAIL:** at least one test failed; the paper is then called a test report, not a certificate.
- A part the machine doesn't have is N/A and doesn't lower the result.
- Without the memory report the test still works, but only gives a draft report.
- A memory report counts only when it is from this machine (serial number and amount of memory), finished, less than 24 hours old, and not used before.
- If the machine freezes during a test, start it from the stick again: that test is marked FAIL and the rest goes on.

## Secure wipe (optional)

Off unless you tick **Wipe the drive after the tests** on the first page. Then tick the drive, type `WIPE` (or `KASUJ`), and start. **It can't be undone.**

- It runs last, after every other test. Only drives inside the machine are offered, never the QTARS stick or another USB drive.
- Just before it starts, QTARS checks that it is still the same drive (model, serial number, size) and that nothing is using it.
- **NVMe drives** erase themselves first (NVMe Format, secure erase), if they can. **Every drive** is then overwritten with zeros, and read back at the start, at the end and in 2000 places between.
- **SATA SSDs and eMMC** are only overwritten. The spare area such a drive keeps for itself can't be reached that way, and the certificate says so. For secret data, use the drive maker's own secure erase as well.
- If it is stopped, or the machine switches off, the certificate says the drive is **not** safely wiped. After a restart it never goes on by itself.

New in 1.1.0: **a tester has wiped a drive with it, and it works.** It is still new, so try it first on a computer with nothing important on it.

## Good to know

- **Drives are only read**, unless you ask for a wipe. The speed test and the surface scan never write.
- **The report holds the serial numbers** of the computer and its drive. Think of that before you post one.
- **Never saved:** the Windows key itself (only whether there is one) and the names of Wi-Fi networks nearby.
- The BIOS password and the anti-theft lock can't be read reliably on most machines, so the certificate says "confirmed by the tester".
- The certificate is the tester's own paper: no company stands behind it, and it has no online check.

## Settings

`qtars.json` on the stick, in any text editor: the language, the line at the bottom of the certificate (`footer`, for a shop's name), and the limits (battery, temperature, how long the processor is loaded…).

## Checking it yourself

- The [release page](https://github.com/PiotrSwitala/QTARS/releases/latest) shows the SHA-256 of `qtars.zip`. Compare it with your download: `certutil -hashfile qtars.zip SHA256` on Windows, `sha256sum qtars.zip` on Linux.
- The SHA-256 at the bottom of a certificate is the one in `live/image.sha256` on the stick.
- What is in the image, and where its source is: [SOURCES.md](SOURCES.md).

**Build it** with Docker, on Linux, in this repository's folder:

```bash
mkdir -p work
docker run --rm --privileged -v "$PWD:/src:ro" -v "$PWD/work:/work" debian:trixie bash /src/image/in-debian.sh
```

| Folder | What is in it |
|---|---|
| `app/` | the tests (`qtars/checks.py`), the certificate, the screens (`web/`) |
| `image/` | the stick: packages, start menu, services |
| `tests/` | `python3 -m unittest discover tests`; `python3 tests/demo.py` shows the screens with a made-up laptop |

## Support QTARS

QTARS is free and open source. If you find it useful, you can support its development. Your contribution helps me maintain the project and improve it.

☕ **[Donate via Suppi](https://suppi.pl/switala)** — thank you for your support! ❤️

## Licence

[MIT](LICENSE) for QTARS itself, © 2026 [Piotr Świtała](https://switala.win); the other programs in the image keep their own ([SOURCES.md](SOURCES.md)).
