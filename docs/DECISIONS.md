# Decisions

Each entry says what was chosen, why, what else was considered, and whether it is settled.
Status is one of: DECIDED, OPEN (needs a test), or DEFERRED.

## D1. The image goes on unchanged; nothing is bypassed

DECIDED. Lin2Win copies a Windows ISO's files onto the USB byte for byte. The only change to how
files are stored is the one Microsoft documents for FAT32 USB keys: splitting an `install.wim`
over 4 GiB into `.swm` parts ([Split a Windows image file](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/split-a-windows-image--wim--file-to-span-across-multiple-dvds)).
The parts carry the same data and Windows Setup reads them as they are.

Out of scope, permanently: removing TPM, Secure Boot, RAM or CPU checks (the `LabConfig` keys,
patched `appraiserres.dll`), forced local accounts, `autounattend.xml`, `ei.cfg` or `pid.txt`,
re-exporting or recompressing images, and changing Secure Boot keys. Reason: those change what
Microsoft ships, some against its terms, and a technician should be able to trust the USB is
exactly the ISO. `tests/test_scope.py` fails if any of this creeps into the code, and checks
that wimlib is only asked to `split` and `verify`.

Considered: Rufus-style "remove requirements" options. Rejected for the reasons above.

## D2. Two ways to write, chosen by the image, never by the person

DECIDED. A Windows installer ISO is UDF with an empty first sector: no MBR, no GPT. Copied raw,
it doesn't boot from a USB. Its files go onto FAT32. A hybrid ISO (Linux live ISOs, made with
isohybrid or xorriso's `-isohybrid-gpt`) carries its own partition table and is made to be
copied raw, so it is.

How an image is recognised (`core/iso.py`, first 160 KiB only):

| What's there | Kind | How it's written |
|---|---|---|
| UDF (NSR02/NSR03), no MBR partition entry, no GPT | Windows installer | files onto FAT32, after the mounted tree is checked |
| ISO 9660 or UDF, plus an MBR entry or GPT | hybrid ISO | raw |
| no ISO 9660, plus an MBR entry or GPT | disk image | raw |
| ISO 9660 alone | refused | it can't boot from a USB either way |

An MBR counts only if it has a partition entry, not just the `55 AA` signature, so a stray
signature can't make a non-hybrid ISO look writable. There is no "write it raw anyway" switch:
that is how people make Windows USBs that don't boot.

## D3. udisks2 and polkit, never root

DECIDED. Every privileged step goes through udisks2 over D-Bus: `Format` (GPT),
`CreatePartitionAndFormat` (FAT32), `Mount`/`Unmount`, `LoopSetup` (the ISO, read-only),
`OpenForRestore`/`OpenForBackup` (raw writes and read-back), and `PowerOff`. polkit asks the
person, as GNOME Disks does. Lin2Win ships no setuid helper, runs no `sudo` or `pkexec`, and
works the same from the AppImage, the Flatpak (with `--system-talk-name=org.freedesktop.UDisks2`)
and a source install.

The D-Bus client is jeepney (pure Python, MIT) because raw writes and loop mounts pass file
descriptors, which it supports. Qt's own QtDBus could too; jeepney keeps the core free of Qt so
the command line doesn't load it.

Considered: a `pkexec` helper running `wipefs`, `parted`, `mkfs.vfat` and `dd` as root. Simpler
to write, but it puts a root-running script in the app, needs those tools on every distro, and
doesn't work from a Flatpak.

## D4. wimlib-imagex splits install.wim

DECIDED. Current Windows 11 ISOs carry an `install.wim` of 6 to 8 GiB, over FAT32's 4 GiB limit.
Microsoft's tool is `DISM /Split-Image`, which only runs on Windows. wimlib (GPL-3.0-or-later
and LGPL-3.0-or-later) makes the same `.swm` format and is the standard on Linux.

Where it comes from:

- **AppImage, Flatpak, tarball:** built from wimlib's official git repository at tag v1.14.5,
  commit `cd5e231c348c255ae5088873b5a66ee0eb96fa07` (the build checks the commit), without
  NTFS-3G or FUSE, linked statically so it is one file.
- **Fedora, Debian, Ubuntu, Arch source installs:** the distro's package.
- **RHEL and Rocky 10 source installs:** no repository carries wimlib, EPEL included (checked on
  Rocky 10.3, 2026-12-14). `scripts/setup-wimlib-distrobox.sh` installs Fedora's signed
  `wimlib-utils` in a Distrobox container named `lin2win-wimlib`, and Lin2Win runs it through
  `distrobox enter`. It splits into `~/.cache/lin2win` first (the container shares your home,
  not always the stick's mount) and copies the parts over.

Not done: writing a WIM splitter in Python. The `.swm` format is undocumented outside DISM and
wimlib, and a mistake would only show on the target PC.

OPEN: a pinned SHA-256 for the wimlib release tarball from wimlib.net as a second check beside
the git commit. To be taken from the author's machine.

## D5. Only USB and removable drives, and never the running system

DECIDED. A drive is offered only if udisks says it is on the USB bus or removable. It is hidden,
with the reason shown, if it holds anything mounted at `/`, `/boot`, `/boot/efi`, `/efi`,
`/home`, `/usr`, `/var`, `/opt`, `/srv` or `/sysroot`, or active swap. Partitions, LUKS and LVM
stacked on the drive are followed through `/sys/class/block/*/holders`, and udisks' own mount
list is checked too, because inside a Flatpak `/proc` shows the sandbox's mounts.

Internal SATA and NVMe disks are never offered, even empty. A technician with a SATA-to-USB
adapter can still write to one, because it then shows as USB.

## D6. Check the drive again just before erasing it

DECIDED. The drive's udisks object path, device, serial and size are recorded when it's picked
and compared again just before the first destructive step. If anything differs (another stick in
the same port, a reconnect that renamed `/dev/sdb` to `/dev/sdc`), nothing is written. Same idea
as Phosphor Burn's disc check (its D22).

## D7. Read back by default, from the stick, not the cache

DECIDED. After writing, the FAT32 partition is unmounted and mounted again, which drops its
cached pages, and every file is hashed and compared with the ISO. The split parts are checked
by `wimlib-imagex verify`. Raw writes drop the cache with `posix_fadvise(DONTNEED)` and re-read
the whole image length. Reason: fake-capacity sticks (a "128 GB" stick with 8 GB of flash) and
failing ones pass a write and fail a read. Phosphor Burn's first M-DISC taught the same lesson.
It can be turned off, but is on by default.

## D8. GPT, one FAT32 partition, UEFI only

DECIDED. Windows 11 requires UEFI. UEFI firmware must read FAT32 on GPT, and Microsoft's boot
files on the ISO are signed for Secure Boot. Legacy BIOS boot of Windows 10 media would need
boot-sector code written to the stick (Microsoft's `bootsect`), which Lin2Win doesn't carry.

Considered: Microsoft's other documented layout, a small FAT32 boot partition plus an NTFS
partition holding the full `install.wim`. It needs `mkntfs`, which RHEL doesn't ship either,
and some firmware won't boot from a stick with two partitions. Kept as a possible later option.

## D9. Flush per file, and show the final flush

DECIDED. Each file is `fsync`ed as it is copied, so the bar reflects what reached the stick.
The final `sync` (for wimlib's output) runs in a thread while the bar counts down the kernel's
Dirty and Writeback memory from `/proc/meminfo`. This is the "why is sync taking forever?" step
from writing USBs by hand, made visible.

## D10. Python 3.11+ and PySide6, matching Phosphor

DECIDED. Same stack and theme tokens as Phosphor and Phosphor Burn, so the apps look alike. The
theme is a copy of Phosphor Burn's `ui/theme.py`. `modern` is the default look.

## D11. GPL-3.0-or-later, DCO sign-off, names reserved

DECIDED. Same as Phosphor and Phosphor Burn. See [LICENSING.md](LICENSING.md). The licence
allowlist in `tests/test_licences.py` is tighter than Burn's: LGPL-2.1-only is not on it, because
nothing here needs it.

## D12. Three downloads: AppImage, Flatpak, tarball

DECIDED. All three are built on GitHub's machines from a tagged commit
(`.github/workflows/release.yml`), with every input pinned by version and hash, as Phosphor
Burn's AppImage is (its D23). The AppImage and tarball are the same files in two wrappers; the
Flatpak uses the Freedesktop 24.08 runtime with the same pinned PySide6 wheels. A Flathub
submission is DEFERRED until real hardware has been tested.

## D13. Core, CLI and window are separate

DECIDED. `lin2win.core` does all the work and knows nothing about Qt. `cli.py` and `ui/` are
thin. `write` on the command line needs `--yes-erase-this-drive`; the window needs the confirm
dialog's tick. A script can inspect and plan freely; only a person's explicit go-ahead erases a
drive.
