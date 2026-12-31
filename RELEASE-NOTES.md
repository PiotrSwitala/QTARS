## What changed

An optional secure wipe, for a computer you are about to sell or give away.

- **Wipe the drive after the tests**: a new tick on the first page, off by default. Tick the drive and type `WIPE` to confirm. It can't be undone.
- **It runs last**, and only on drives inside the machine: never the QTARS stick or another USB drive.
- **NVMe drives erase themselves first**, if they can. Every drive is then overwritten and checked in 2000 places.
- **SATA SSDs and eMMC are only overwritten**: their spare area can't be reached, and the certificate says so.
- **The certificate shows the result** with the drive's serial number. A wipe that was stopped is marked as not safe.
- **A tester has wiped a drive with it, and it works.** It is still new, so try it first on a computer with nothing important on it. If something is wrong, please [open an issue](https://github.com/PiotrSwitala/QTARS/issues).
