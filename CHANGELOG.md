# Changelog

## 0.1.3 (2026-12-27)

Lin2Win's real drive code had only ever run against pretend drives. It now runs on every change in
virtual machines (Rocky Linux 10, CentOS Stream 10, Debian 13, Arch, and the Flatpak on Rocky),
writing an emulated USB stick that a UEFI PC then boots from. That, and a read through the code,
found these:

**Safety**

- A CD, DVD or Blu-ray drive with a disc in it could be offered as a USB drive. Never now.
- Unplugging the stick you had chosen silently selected the next drive, which could be a backup
  disk. Now nothing is selected until you choose. A drive is only picked for you when it is the
  only one, was just plugged in, and isn't larger than 300 GB. Larger drives carry a warning.
- A missing `mkfs.vfat` (dosfstools) was only noticed after the drive had been erased. It is
  checked first now, and the packages install dosfstools.
- The PC can't suspend in the middle of a write.

**Fixed**

- Making a Windows USB asked for system administrator rights every time, for nothing. On Rocky and
  RHEL 10 with udisks2 2.11 it needs no password at all now.
- A good Linux USB could fail its check if the desktop mounted it between writing and reading
  back. The stick is now held for Lin2Win alone from the first byte to the last check.
- "Finished", "Cancelled" and error messages were replaced within three seconds. They stay.
- Another program using the stick, or a file indexer looking at it, no longer ends the job; a stick
  that stays in use is reported in seconds.
- The last flush waited for every disk in the PC. It waits for the stick only.
- Pulling the stick out, a full or fake stick, a blocked UDF module, and a kernel that was updated
  without a restart are each explained instead of showing a traceback.
- Closing the window while an ISO was being opened could crash and leave the ISO mounted.
- Looking for drives no longer runs in the window's own thread, so a slow drive can't freeze it.
- An image that exactly fits the stick is allowed; drives over 2 TB can be formatted.
- On a small screen the buttons could end up off the bottom. The cards scroll now.
- Flatpak on Wayland showed a generic icon, and couldn't open ISOs under `/mnt`.
- The .rpm of 0.1.2 couldn't be built on GitHub, so 0.1.2 was never released.

**New**

- The version and "By Dennis Godowsky, a.k.a. Cate-Tech" in the bottom bar.

**Good to know:** udisks2 2.12 (Arch, CentOS Stream 10, and later RHEL and Rocky) asks for your
password to open any ISO, so you'll see a prompt right after choosing one. A real USB stick and a
real Windows ISO on real hardware are still to be recorded in docs/TESTING.md.

## 0.1.2 (2026-12-23)

- The app is called **Phosphor Lin2Win** now, in the app menu, the software store and its own
  window. Searching for "phosphor" finds it next to the other Phosphor apps.
- The .rpm is called `phosphor-lin2win`. It replaces `lin2win` when you update. The command is
  still `lin2win`, and the .deb keeps its name.
- The .rpm now carries Lin2Win's store listing, so GNOME Software and KDE Discover show its
  description, pictures and release notes.
- Shorter summary, brand colours, a new picture and release notes in the listing.

## 0.1.1 (2026-12-18)

Easier to install on every distro, and a tighter release process. No change to how USBs are made.

- New downloads: an .rpm (Rocky, RHEL, Alma, Fedora, openSUSE), a .deb (Debian, Ubuntu, Mint,
  Pop!_OS) and an AUR PKGBUILD (lin2win-bin). Like the AppImage, they carry their own Python, Qt
  and wimlib, so nothing is needed from EPEL or extra repositories.
- One-line installer, `scripts/install.sh`: picks the right download, checks it against
  `SHA256SUMS`, installs it. A no-root home-folder install with `--user`, and `--uninstall`.
- Every download is now installed and used on Rocky 10, Fedora, openSUSE Tumbleweed, Debian 12
  and 13, Ubuntu 24.04 and Arch before a release is published.
- The Flatpak moved to the Freedesktop 25.08 runtime (24.08 reached end of life).
- When no polkit agent is running (a bare Hyprland, Sway or i3), Lin2Win now says so and names
  agents to start, instead of a bare "not authorized". A cancelled password prompt says so too.
- GitHub: actions pinned to commits and kept current by Dependabot, read-only workflow
  permissions, release builds tested on pull requests, issue forms, and SECURITY.md with
  private vulnerability reporting.
- Release notes now open with a "which download is for me" table.
- **Still not tested on real hardware.** No real USB has been flashed or booted with Lin2Win
  yet; every test so far uses pretend drives. The first real Windows 11 stick is planned next.
  Try it on a stick you don't need, and please report what happens.

## 0.1.0 (2026-12-17)

First version.

- Windows installer USBs from Microsoft's ISOs: GPT and one FAT32 partition, every file copied
  unchanged and flushed, `install.wim` over 4 GiB split into `.swm` parts with wimlib-imagex
  (Microsoft's documented FAT32 method), then read back and compared after a remount.
- Linux live ISOs and disk images written byte for byte and read back.
- Images recognised from their first sectors; ISOs that can't boot from a USB are refused with
  the reason.
- Only USB and removable drives are offered; drives holding the running system (including LUKS
  and LVM on top) are hidden, with the reason shown.
- The drive is checked again just before it is erased.
- Optional SHA-256 check (a hash, a line, or a SHA256SUMS file) before writing.
- No root: everything privileged goes through udisks2 and polkit.
- Phosphor `modern` look (and `crt`), new "L2W" CRT icon.
- Command line: `info`, `drives`, `checksum`, `write`, with `--json` and `--test-mode`.
- Downloads: AppImage, Flatpak, a portable tarball and the source, built and published by
  GitHub Actions from the tag.
- Not yet tested on real hardware (see README).
