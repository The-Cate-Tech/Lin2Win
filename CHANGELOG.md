# Changelog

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
