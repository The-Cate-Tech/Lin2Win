# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""What kind of image is this, and how must it go onto a USB?

Two ways, and Lin2Win never mixes them up (decision D2):

* A **Windows installer ISO** is UDF with no partition table in its first sector, so a raw copy
  to a USB does not boot. Its files are copied onto a FAT32 drive instead, unchanged.
* A **hybrid ISO** (almost every Linux live ISO) or a disk image (.img) has a partition table in
  its first sectors, made to be copied byte for byte. It is written raw and read back.

Anything else (an ISO with neither) is refused with the reason, rather than written in a way
that won't boot.
"""

from __future__ import annotations

import os
import re
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .util import FAT32_MAX, SPLIT_MIB

SECTOR = 2048

WINDOWS = "windows"      # copy files to FAT32
HYBRID = "hybrid"        # raw write (ISO with MBR/GPT)
DISK = "disk-image"      # raw write (.img and the like)
UNSUPPORTED = "unsupported"

KIND_TEXT = {
    WINDOWS: "Windows installer",
    HYBRID: "Bootable ISO (written as is)",
    DISK: "Disk image (written as is)",
    UNSUPPORTED: "Can't be made bootable",
}


@dataclass
class ImageInfo:
    path: str
    kind: str
    size: int
    volume_id: str = ""
    is_iso9660: bool = False
    has_udf: bool = False
    has_mbr: bool = False
    has_gpt: bool = False
    reason: str = ""
    is_folder: bool = False

    @property
    def raw(self) -> bool:
        return self.kind in (HYBRID, DISK)

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in (
            "path", "kind", "size", "volume_id", "is_iso9660", "has_udf", "has_mbr", "has_gpt",
            "reason", "is_folder")}


def inspect(path: str | os.PathLike) -> ImageInfo:
    """Read the first sectors only (fast). Windows ISOs are confirmed later by scan_windows()."""
    p = Path(path)
    if p.is_dir():
        # A folder standing in for a mounted Windows ISO (test mode, or a copy you made).
        size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())
        return ImageInfo(str(p), WINDOWS, size, volume_id=p.name, is_folder=True,
                         reason="A folder, treated as the contents of a Windows ISO.")
    size = p.stat().st_size
    with open(p, "rb") as f:
        head = f.read(SECTOR * 80)
    info = ImageInfo(str(p), UNSUPPORTED, size)
    if len(head) >= 512:
        sig = head[510:512] == b"\x55\xaa"
        parts = head[446:510]
        # A real MBR has a partition entry; a sector of zeros with a stray signature does not.
        info.has_mbr = sig and any(parts[i + 4] != 0 for i in range(0, 64, 16))
        info.has_gpt = head[512:520] == b"EFI PART"
    if len(head) >= 0x8000 + SECTOR:
        info.is_iso9660 = head[0x8001:0x8006] == b"CD001"
        if info.is_iso9660:
            info.volume_id = head[0x8028:0x8048].decode("ascii", "replace").strip()
    for s in range(16, min(len(head) // SECTOR, 80)):
        ident = head[s * SECTOR + 1:s * SECTOR + 6]
        if ident in (b"NSR02", b"NSR03"):
            info.has_udf = True
            break
    bootable_raw = info.has_mbr or info.has_gpt
    if (info.is_iso9660 or info.has_udf) and bootable_raw:
        info.kind = HYBRID
        info.reason = ("A hybrid ISO: it carries its own partition table, so it is copied to the "
                       "USB byte for byte, the way its makers intend.")
    elif info.has_udf and not bootable_raw:
        info.kind = WINDOWS
        info.reason = ("UDF with no partition table: a Windows installer layout. Its files are "
                       "copied to a FAT32 USB, unchanged.")
    elif info.is_iso9660:
        info.reason = ("This ISO has no partition table, so it can't boot from a USB copy, and "
                       "it isn't a Windows installer. Lin2Win won't write it.")
    elif bootable_raw:
        info.kind = DISK
        info.reason = "A disk image with a partition table: copied to the USB byte for byte."
    else:
        info.reason = "Not an ISO or disk image Lin2Win recognises."
    return info


@dataclass
class WindowsTree:
    """The files of a mounted Windows ISO, and how they fit on FAT32."""
    root: str
    files: list[tuple[str, int]] = field(default_factory=list)   # (relative path, size)
    install_rel: str = ""          # sources/install.wim (or .esd / .swm)
    install_size: int = 0
    needs_split: bool = False
    arch: str = ""                 # x64, arm64
    editions: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(s for _, s in self.files)

    @property
    def parts(self) -> int:
        if not self.needs_split:
            return 0
        return -(-self.install_size // (SPLIT_MIB * 1024 * 1024))

    def as_dict(self) -> dict:
        return {"root": self.root, "files": len(self.files), "total": self.total,
                "install": self.install_rel, "install_size": self.install_size,
                "needs_split": self.needs_split, "parts": self.parts, "arch": self.arch,
                "editions": self.editions, "problems": self.problems, "skipped": self.skipped}


def scan_windows(root: str | os.PathLike) -> WindowsTree:
    """List a mounted Windows ISO and check it can go on FAT32 without changing any file."""
    root = Path(root)
    tree = WindowsTree(str(root))
    lower: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(filenames):
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            if full.is_symlink():
                tree.skipped.append(rel)
                continue
            size = full.stat().st_size
            tree.files.append((rel, size))
            lower[rel.lower()] = rel
    for cand in ("sources/install.wim", "sources/install.esd", "sources/install.swm"):
        if cand in lower:
            tree.install_rel = lower[cand]
            break
    if not tree.install_rel:
        tree.problems.append("No sources/install.wim or install.esd: this isn't a Windows "
                             "installer ISO, or it is a damaged one.")
    if "sources/boot.wim" not in lower:
        tree.problems.append("No sources/boot.wim: Windows Setup can't start without it.")
    if "efi/boot/bootx64.efi" in lower:
        tree.arch = "x64"
    elif "efi/boot/bootaa64.efi" in lower:
        tree.arch = "arm64"
    else:
        tree.problems.append("No EFI boot file (efi/boot/bootx64.efi): the USB couldn't boot on "
                             "a UEFI PC. Lin2Win makes UEFI USBs only.")
    sizes = dict(tree.files)
    if tree.install_rel:
        tree.install_size = sizes[tree.install_rel]
        tree.editions = wim_editions(root / tree.install_rel)
    for rel, size in tree.files:
        if size <= FAT32_MAX:
            continue
        if rel == tree.install_rel and rel.lower().endswith(".wim"):
            tree.needs_split = True
        elif rel == tree.install_rel:
            tree.problems.append(
                f"{rel} is {size / 1024**3:.1f} GiB, over FAT32's 4 GiB limit, and an .esd file "
                "can't be split without converting it, which changes the image. Use an ISO "
                "from Microsoft's download page, which carries install.wim.")
        else:
            tree.problems.append(f"{rel} is over FAT32's 4 GiB limit and isn't install.wim, so "
                                 "it can't be placed on the USB unchanged.")
    return tree


def wim_editions(path: str | os.PathLike) -> list[str]:
    """The image names in a WIM or ESD (Windows 11 Home, Pro, ...), from its XML header.

    Read-only, best effort: an empty list if the file isn't a WIM this understands.
    """
    try:
        with open(path, "rb") as f:
            hdr = f.read(208)
            if hdr[:8] not in (b"MSWIM\0\0\0", b"WLPWM\0\0\0") or len(hdr) < 0x60:
                return []
            raw = hdr[0x48:0x60]
            size = int.from_bytes(raw[0:7], "little")
            offset, = struct.unpack_from("<Q", raw, 8)
            if not 0 < size <= 32 * 1024 * 1024:
                return []
            f.seek(offset)
            data = f.read(size)
        text = data.decode("utf-16-le", "replace").lstrip("\ufeff")
        text = text[:text.rfind(">") + 1]
        root = ET.fromstring(text)
    except (OSError, ET.ParseError, struct.error, ValueError):
        return []
    names = []
    for img in root.findall("IMAGE"):
        name = img.findtext("DISPLAYNAME") or img.findtext("NAME") or ""
        name = re.sub(r"\s+", " ", name).strip()
        if name:
            names.append(name)
    return names
