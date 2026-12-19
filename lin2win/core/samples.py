# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Small stand-ins for test mode and the tests: not real Windows or Linux, and not bootable."""

from __future__ import annotations

import os
import struct
from pathlib import Path


def fake_wim(path: Path, editions: list[str], payload: int = 1024 * 1024) -> None:
    """A file with a WIM header and XML naming the editions, followed by filler."""
    xml = "<WIM>" + "".join(
        f"<IMAGE INDEX=\"{i}\"><NAME>{n}</NAME><DISPLAYNAME>{n}</DISPLAYNAME></IMAGE>"
        for i, n in enumerate(editions, 1)) + "</WIM>"
    data = "\ufeff".encode("utf-16-le") + xml.encode("utf-16-le")
    hdr = bytearray(208)
    hdr[0:8] = b"MSWIM\0\0\0"
    struct.pack_into("<I", hdr, 8, 208)
    offset = 208 + payload
    hdr[0x48:0x4F] = len(data).to_bytes(7, "little")
    struct.pack_into("<QQ", hdr, 0x50, offset, len(data))
    with open(path, "wb") as f:
        f.write(hdr)
        f.write(os.urandom(payload))
        f.write(data)


def windows_folder(root: Path) -> Path:
    """The file layout of a Windows 11 ISO, with tiny files."""
    d = root / "sample-windows-iso"
    if d.is_dir():
        return d
    for rel in ("boot/bcd", "boot/boot.sdi", "efi/boot/bootx64.efi", "efi/microsoft/boot/bcd",
                "bootmgr", "bootmgr.efi", "setup.exe", "autorun.inf", "sources/boot.wim",
                "sources/setup.exe", "support/logging/actionlist.xsd"):
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(os.urandom(4096 + len(rel) * 100))
    fake_wim(d / "sources" / "install.wim",
             ["Windows 11 Home", "Windows 11 Pro", "Windows 11 Education"], payload=3 * 1024 * 1024)
    return d


def hybrid_iso(root: Path, size: int = 8 * 1024 * 1024) -> Path:
    """An ISO-looking file with an MBR partition entry: what a Linux live ISO looks like."""
    p = root / "sample-linux-live.iso"
    if p.exists():
        return p
    buf = bytearray(os.urandom(size))
    buf[0:512] = bytes(512)
    buf[446 + 4] = 0x17            # a partition entry, as isohybrid writes
    buf[446 + 8:446 + 12] = (0).to_bytes(4, "little")
    buf[446 + 12:446 + 16] = (size // 512).to_bytes(4, "little")
    buf[510:512] = b"\x55\xaa"
    buf[0x8000:0x8800] = bytes(0x800)
    buf[0x8000] = 1
    buf[0x8001:0x8006] = b"CD001"
    buf[0x8028:0x8048] = b"SAMPLE_LINUX_LIVE".ljust(32)
    p.write_bytes(buf)
    return p


def make_all(root: Path) -> tuple[Path, Path]:
    root.mkdir(parents=True, exist_ok=True)
    return windows_folder(root), hybrid_iso(root)
