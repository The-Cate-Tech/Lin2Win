# Changelog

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
