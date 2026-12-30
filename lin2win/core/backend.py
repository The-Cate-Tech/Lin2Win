# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""What the writers need from the system, and a test stand-in that touches no real drive.

The real one is udisks.UDisksBackend: every privileged step (formatting, raw access, mounting)
goes through udisks2 and polkit, so Lin2Win itself never runs as root (decision D3).
"""

from __future__ import annotations

import io
import os
import shutil
from pathlib import Path
from typing import BinaryIO

from .drives import Drive, judge
from .util import Lin2WinError


class MountedImage:
    """A Windows ISO mounted read-only. Use as a context manager."""

    def __init__(self, root: str, close=lambda: None):
        self.root = root
        self._close = close

    def close(self) -> None:
        close, self._close = self._close, (lambda: None)
        close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Target:
    """The freshly formatted FAT32 partition, mounted. remount() drops cached data so a verify
    reads what is really on the stick."""

    def __init__(self, root: str):
        self.root = root

    def remount(self) -> str:
        return self.root

    def close(self) -> None:
        pass


class Backend:
    name = "base"

    def drives(self, image_size: int = 0) -> list[Drive]:
        raise NotImplementedError

    def find(self, drive: Drive) -> Drive | None:
        for d in self.drives():
            if d.key == drive.key:
                return d
        return None

    def mount_image(self, path: str) -> MountedImage:
        raise NotImplementedError

    def prepare_fat32(self, drive: Drive, label: str) -> Target:
        raise NotImplementedError

    def release(self, drive: Drive) -> None:
        """Unmount everything on the drive."""
        raise NotImplementedError

    def open_raw(self, drive: Drive) -> BinaryIO:
        """The whole drive, open for reading and writing, with nobody else able to use it."""
        raise NotImplementedError

    def check_can_format(self) -> None:
        """Raise if FAT32 can't be made here. Called before anything is erased."""

    def stay_awake(self):
        """Keep the PC from suspending until the returned object is closed."""
        return io.BytesIO()

    def power_off(self, drive: Drive) -> None:
        pass


# --- test mode ---------------------------------------------------------------------------------

class TestBackend(Backend):
    """Pretend drives backed by files in a folder. Nothing outside that folder is touched."""

    name = "test"
    __test__ = False   # not a pytest class
    GB = 1000**3

    def __init__(self, root: str | os.PathLike):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._specs = [
            dict(key="test-usb", model="Test USB Stick", vendor="Lin2Win", serial="TEST0001",
                 size=32 * self.GB, bus="usb", removable=True),
            dict(key="test-small", model="Small Test Stick", vendor="Lin2Win", serial="TEST0002",
                 size=2 * self.GB, bus="usb", removable=True),
            dict(key="test-internal", model="Internal SSD", vendor="Test", serial="TEST0003",
                 size=500 * self.GB, bus="ata", mounts=["/"]),
            dict(key="test-reader", model="SD/MMC", vendor="Card Reader", serial="TEST0004",
                 size=0, bus="usb", removable=True),
        ]

    def _drive(self, spec: dict, image_size: int) -> Drive:
        d = Drive(device=str(self.root / f"{spec['key']}.img"), **spec)
        fs = self.root / f"{spec['key']}.fat32"
        if fs.is_dir():
            d.partitions = [f"{fs.name} (vfat)"]
        return judge(d, image_size)

    def drives(self, image_size: int = 0) -> list[Drive]:
        return [self._drive(s, image_size) for s in self._specs]

    def mount_image(self, path: str) -> MountedImage:
        if Path(path).is_dir():
            return MountedImage(str(path))
        raise Lin2WinError("Test mode can't mount an ISO. Pick a folder that holds a Windows "
                           "ISO's files (the sample one is made for you).")

    def prepare_fat32(self, drive: Drive, label: str) -> Target:
        fs = self.root / f"{drive.key}.fat32"
        shutil.rmtree(fs, ignore_errors=True)
        fs.mkdir()
        (fs / ".label").write_text(label)
        return Target(str(fs))

    def release(self, drive: Drive) -> None:
        pass

    def open_raw(self, drive: Drive) -> BinaryIO:
        p = Path(drive.device)
        p.touch()
        return open(p, "r+b", buffering=0)
