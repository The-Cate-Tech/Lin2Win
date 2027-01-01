# Phosphor Lin2Win

Make Windows install USBs on Linux, with a window that works. By [Cate-Tech](https://github.com/The-Cate-Tech).
Linux live USBs too.

![Lin2Win window: an image card, a USB drive card, options, and a hint bar saying what's next](docs/images/window.png)

*The window in test mode, with the sample Windows ISO picked.*

## The goal

A technician or sysadmin whose own machine runs Linux should be able to turn a Windows ISO from
Microsoft into a working install USB in a minute, without a Windows PC, without a terminal
recipe, and without wondering what was done to the image.

Today on Linux the choices are poor. Fedora Media Writer and `dd` copy the ISO raw, and a raw
Windows ISO doesn't boot from a USB. WoeUSB is barely maintained. Ventoy works but adds its own
bootloader, and its binary blobs drew questions in 2024. The manual way (partition, format,
copy, split `install.wim`) works, but it takes a dozen commands and a careful eye on `lsblk`.
On RHEL and Rocky 10 it is harder still: wimlib isn't in any repository. Lin2Win does that
manual method for you, checks every step, and reads the result back.

Linux live ISOs are the second job: they're written byte for byte and verified, as their
makers intend.

## What Lin2Win will not do

This is the line, and the code is tested to stay on the right side of it (`tests/test_scope.py`):

- **It never changes the Windows image.** Every file from the ISO goes onto the USB byte for
  byte. The one exception is the one Microsoft documents: when `install.wim` is over FAT32's
  4 GiB limit, it is split into `.swm` parts, as Microsoft's
  [`DISM /Split-Image`](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/split-a-windows-image--wim--file-to-span-across-multiple-dvds)
  page describes for FAT32 USB keys. The parts hold the same data; Windows Setup reads them as
  they are. wimlib is only ever asked to `split` and `verify`.
- **It doesn't bypass anything.** No TPM, Secure Boot, RAM or CPU check removal, no forced
  local account, no `autounattend.xml`, no edition or product-key files. If a PC can't run
  Windows 11, Lin2Win won't pretend it can.
- **It doesn't change Secure Boot.** The USB boots Microsoft's own signed boot files.
- **It doesn't activate, license or download Windows.** Get the ISO from Microsoft.

## What it does

- **Knows the image.** A Windows installer (UDF, no partition table) gets its files copied onto
  FAT32. A hybrid ISO (almost every Linux live ISO) or a disk image is written raw. An ISO that
  is neither is refused, with the reason, instead of making a USB that won't boot.
- **Shows what's inside.** For Windows: file count, size, UEFI architecture, the editions in
  `install.wim` (Home, Pro, ...), and whether it will be split.
- **Only offers USB drives.** Internal SATA and NVMe disks are never listed, and nor is any
  drive holding part of the running system (`/`, `/boot`, `/home`, swap, LUKS or LVM on top).
  Drives it hides are listed with the reason, so you're not left guessing.
- **Says exactly what will happen.** The confirm dialog names the drive, its size, serial and
  what's on it now, lists the steps, and won't go on until you tick that it will be erased.
- **Checks the drive again before erasing.** A stick swapped after you confirmed is never
  touched.
- **Checksums.** Paste the SHA-256 from Microsoft's download page, or load a distro's
  `SHA256SUMS`, and the image is checked before anything is written.
- **Reads it back.** By default every file (Windows) or every byte (raw) is read back from the
  stick after it is remounted, so the check reads the stick, not Linux's cache. A failing or
  fake-capacity stick is caught here.
- **Honest progress.** Each file is flushed as it's copied, and the final flush counts down
  what Linux still has to write, so the bar doesn't sit at 100% for five minutes.
- **No root.** Formatting, raw writes and mounting go through udisks2 and polkit, the way GNOME
  Disks does. Your system may ask for your password; Lin2Win never runs as root.
- **Looks like Phosphor.** The `modern` look by default, `crt` with `--look crt`.
- **Command line** for scripts, with `--json`.
- **Test mode.** `lin2win --test-mode` runs everything against files in a temporary folder,
  with a sample Windows ISO and Linux ISO, so you can try it without a USB stick.
- **No telemetry, no network.** Lin2Win never connects to anything.

UEFI only. Windows 11 needs UEFI, and so does every PC sold since about 2012. Legacy BIOS boot
of Windows 10 media is not supported.

## Install

### One line, any distro

```
curl -fsSL https://raw.githubusercontent.com/The-Cate-Tech/Lin2Win/main/scripts/install.sh | bash
```

It picks the right download for your system, checks it against the release's `SHA256SUMS`, and
installs it: the .rpm with dnf or zypper, the .deb with apt (sudo asks for your password), or,
anywhere else, the portable build into your home folder with a menu entry and no root at all.
Add `-s -- --user` after `bash` to always use the home-folder install, and run it with
`--uninstall` to remove that again. If you'd rather read it first, it's
[scripts/install.sh](scripts/install.sh), about a hundred lines.

### Or pick a download yourself

From the [releases page](https://github.com/The-Cate-Tech/Lin2Win/releases/latest). Every one
carries its own Python, Qt and wimlib, so nothing is needed from EPEL, RPM Fusion or any extra
repository, and they all behave the same.

| Your system | Download | Install |
|---|---|---|
| Rocky, RHEL, Alma, Fedora | `phosphor-lin2win-VERSION-1.x86_64.rpm` | `sudo dnf install ./phosphor-lin2win-*.rpm` |
| openSUSE | the same .rpm | `sudo zypper install --allow-unsigned-rpm ./phosphor-lin2win-*.rpm` |
| Debian, Ubuntu, Mint, Pop!_OS | `lin2win_VERSION_amd64.deb` | `sudo apt install ./lin2win_*.deb` |
| Arch, Manjaro, EndeavourOS | `PKGBUILD` (lin2win-bin) | `makepkg -si` in the folder you saved it to |
| Any distro, nothing installed | `Lin2Win-VERSION-x86_64.AppImage` | `chmod +x` it and run it |
| Any distro, sandboxed | `Lin2Win-VERSION.flatpak` | `flatpak install --user ./Lin2Win-*.flatpak` |
| No FUSE, or a technician's USB toolkit | `lin2win-VERSION-x86_64.tar.gz` | unpack anywhere, run `lin2win/lin2win` |

Every build is installed and used on Rocky Linux 10, Fedora, openSUSE Tumbleweed, Debian 12 and
13, Ubuntu 24.04 and Arch before a release is published (decision D16).

**What they all need:**

- **64-bit Intel/AMD with glibc 2.34 or newer:** Rocky/RHEL 9+, Fedora 35+, Debian 12+,
  Ubuntu 22.04+, openSUSE Tumbleweed and Leap 16, Arch. (openSUSE Leap 15 is too old.)
- **udisks2 and dosfstools.** Nearly every desktop install has them. The .rpm and .deb pull it in; on a minimal Arch,
  `sudo pacman -S udisks2 dosfstools`.
- **A polkit agent**, which shows the password prompt. GNOME, KDE Plasma, Cinnamon, XFCE and
  MATE start one by themselves. On a bare window manager (Hyprland, Sway, i3) start one, such as
  `hyprpolkitagent`, `polkit-gnome` or `lxqt-policykit`. Lin2Win tells you if none is running.

**AppImage notes:** it carries the static AppImage runtime, so it doesn't need the old `libfuse2`.
If FUSE isn't available at all (some containers and locked-down machines), run it with
`--appimage-extract-and-run`, or use the tarball.

**Flatpak notes:** the first install also fetches the Freedesktop 25.08 runtime from Flathub (the
bundle knows where; add Flathub with `flatpak remote-add --if-not-exists --user flathub
https://dl.flathub.org/repo/flathub.flatpakrepo` if your system doesn't have it). The sandbox may
read your home folder (to open ISOs), use the folders where USB drives are mounted, and talk to
udisks2. Nothing else.

Remove it the same way it came: `sudo dnf remove phosphor-lin2win`, `sudo apt remove lin2win`,
`sudo pacman -R lin2win-bin`, `flatpak uninstall io.github.the_cate_tech.Lin2Win`, or
`install.sh --uninstall`.

### From source

For working on Lin2Win itself. Python 3.11 or newer, and wimlib for Windows ISOs whose
`install.wim` is over 4 GiB (most current Windows 11 ISOs).

Rocky Linux, RHEL:

```
sudo dnf install python3 udisks2
```

Fedora:

```
sudo dnf install python3 udisks2 wimlib-utils
```

Debian, Ubuntu:

```
sudo apt install python3-venv udisks2 wimtools
```

Arch:

```
sudo pacman -S python udisks2 wimlib
```

Then:

```
git clone https://github.com/The-Cate-Tech/Lin2Win.git
```
```
cd Lin2Win && bash scripts/dev-install.sh
```

This makes a private environment in `~/.local/share/lin2win`, puts `lin2win` in
`~/.local/bin`, and adds an app-grid launcher with its icon. No root. Remove it with
`bash scripts/uninstall.sh`.

**RHEL and Rocky 10 have no wimlib package**, EPEL included. Every download above carries it. For
a source install, this makes a small Distrobox container from Fedora's signed `wimlib-utils`
package, which Lin2Win finds and uses by itself (decision D4):

```
bash scripts/setup-wimlib-distrobox.sh
```

## Use

1. **Choose ISO.** Lin2Win says what it is. For Windows it opens the ISO read-only and lists
   what's inside.
2. Optionally paste the **SHA-256** from where you downloaded it.
3. Plug in a **USB drive**. It shows up by itself. 8 GB or more for Windows 11.
4. Press **Write to USB**, read the confirm dialog, tick it, and enter your password when your
   system asks.
5. Wait for **Verified**. With "Power off the drive when done" ticked, you can unplug it
   straight away.

Try it first without a stick:

```
lin2win --test-mode
```

### Command line

```
lin2win info ~/Downloads/Win11_25H2_English_x64.iso
```
```
lin2win drives
```
```
lin2win checksum ~/Downloads/Fedora-Live.iso ~/Downloads/Fedora-CHECKSUM
```
```
lin2win write ~/Downloads/Win11_25H2_English_x64.iso --drive /dev/sdX --yes-erase-this-drive
```

`info`, `drives` and `checksum` never write anything. `write` refuses to run without
`--yes-erase-this-drive`, and only writes to a drive `lin2win drives` offers. Add `--json` to
`info` and `drives` for scripts, and `--test-mode` to any command for pretend drives.

## How a Windows USB is made

1. The ISO is loop-mounted **read-only** through udisks2.
2. The layout is checked: `sources/install.wim` (or `.esd`), `sources/boot.wim`, and
   `efi/boot/bootx64.efi`. Any file other than `install.wim` over 4 GiB stops it here, before
   the drive is touched.
3. The drive is checked again, then given a new GPT partition table with one FAT32 partition
   (Microsoft basic data type).
4. Every file is copied and flushed. If `install.wim` is over 4 GiB, wimlib splits it into
   3800 MiB `.swm` parts in `sources/`.
5. The partition is unmounted and mounted again (which empties Linux's cache of it), and every
   file is hashed and compared with the ISO. The `.swm` parts are checked by `wimlib-imagex
   verify`, which re-hashes every stored resource.

A Linux or other hybrid ISO is opened with udisks' `OpenForRestore`, written byte for byte,
flushed, and read back with the cache dropped. Its SHA-256 must match what was written.

## What is tested

- Automated tests: image detection (Windows UDF, hybrid, GPT disk images, plain ISOs that
  must be refused, a stray boot signature), WIM edition parsing, the FAT32 split rule, writing
  through the test backend (every file compared, split parts joined back and compared, a
  swapped drive left untouched, too-small and system drives refused, corrupted read-back caught
  on both paths, Cancel), udisks object parsing and polkit errors, the command line, the window
  and the confirm dialog, licences and headers, the release machinery (actions pinned, every
  distro family covered, the installer asking only for files a release publishes), and the
  scope tests above.
- Every release build is installed on seven distro setups and used there: version, bundled
  wimlib, sample Windows and Linux USBs on a pretend drive, and the window (D16).
- **In virtual machines** (Rocky Linux 10, CentOS Stream 10 as RHEL's stand-in, Debian 13, Arch,
  and the Flatpak on Rocky): the real udisks2, polkit and SELinux write an emulated USB stick, it is
  read back, and a UEFI PC boots from it (D18).
- **Not yet recorded: a real stick with a real Windows ISO.** Try it on a stick you don't need
  first, and please report what happens.

## Documentation

- [docs/DECISIONS.md](docs/DECISIONS.md): what was chosen, why, and what's still open
- [docs/LICENSING.md](docs/LICENSING.md): the licence and everything Lin2Win stands on
- [docs/ROADMAP.md](docs/ROADMAP.md): what's next
- [docs/TESTING.md](docs/TESTING.md): every automated test, and the by-hand checklist for real sticks
- [THIRD-PARTY.md](THIRD-PARTY.md), [TRADEMARKS.md](TRADEMARKS.md), [CONTRIBUTING.md](CONTRIBUTING.md),
  [SECURITY.md](SECURITY.md), [CHANGELOG.md](CHANGELOG.md)

## AI assistance

Written with AI assistance (Claude, by Anthropic). Dennis Godowsky decides what it does and answers for it. Details: [AI-POLICY.md](AI-POLICY.md).

## Licence

GPL-3.0-or-later. Copyright (C) 2026 Dennis Godowsky. The names "Lin2Win" and "Cate-Tech" and
the icon are covered by [TRADEMARKS.md](TRADEMARKS.md): forks are welcome under a different
name.

Windows is a trademark of Microsoft Corporation. Lin2Win is not made, endorsed or supported by
Microsoft.

Lin2Win is written with an AI programming assistant (Claude, by Anthropic), and says so. Every
change is reviewed and tested by its author before release.
