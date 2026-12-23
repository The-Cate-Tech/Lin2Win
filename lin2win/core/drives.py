# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Which drives Lin2Win may offer, and which it hides (decision D5).

Only USB or removable drives are offered. A drive is hidden, with the reason, if anything on it
is part of the running system (mounted at /, /boot, /home, /usr, /var, or used as swap), if it
is read-only, or if the image won't fit. Internal SATA and NVMe disks are never offered, even
if empty: a technician's own system disks stay out of reach.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

SYSTEM_MOUNTS = ("/", "/boot", "/boot/efi", "/efi", "/home", "/usr", "/var", "/opt", "/srv",
                 "/sysroot", "/run/host")

# Above this, a USB drive is never picked by itself and the confirm dialog says so (D17).
BIG = 300 * 1000**3


@dataclass
class Drive:
    key: str                      # backend id (udisks drive object path, or a test name)
    device: str                   # /dev/sdX (the whole disk)
    model: str
    vendor: str = ""
    serial: str = ""
    size: int = 0
    bus: str = ""                 # usb, ata, nvme, ...
    removable: bool = False
    read_only: bool = False
    optical: bool = False
    mounts: list[str] = field(default_factory=list)
    swap: bool = False
    partitions: list[str] = field(default_factory=list)   # labels or devices, for the confirm
    hidden_reason: str = ""

    @property
    def name(self) -> str:
        v = self.vendor.strip()
        m = self.model.strip() or "USB drive"
        return m if not v or m.lower().startswith(v.lower()) else f"{v} {m}"

    @property
    def offered(self) -> bool:
        return not self.hidden_reason

    @property
    def big(self) -> bool:
        """Larger than an install stick is likely to be: probably somebody's backup drive."""
        return self.size > BIG

    def identity(self) -> tuple:
        """What must not change between confirming and writing."""
        return (self.key, self.device, self.serial, self.size)

    def as_dict(self) -> dict:
        return {"device": self.device, "name": self.name, "serial": self.serial,
                "size": self.size, "bus": self.bus, "removable": self.removable,
                "mounts": self.mounts, "partitions": self.partitions,
                "offered": self.offered, "hidden_reason": self.hidden_reason}


def judge(drive: Drive, image_size: int = 0) -> Drive:
    """Set hidden_reason. Order matters: the most important reason is the one shown."""
    system = [m for m in drive.mounts if m in SYSTEM_MOUNTS]
    if system or drive.swap:
        drive.hidden_reason = "part of the running system (" + (
            ", ".join(system) if system else "swap") + ")"
    elif drive.optical:
        drive.hidden_reason = "CD, DVD or Blu-ray drive"
    elif drive.bus != "usb" and not drive.removable:
        drive.hidden_reason = f"internal disk ({drive.bus or 'not USB'})"
    elif drive.read_only:
        drive.hidden_reason = "read-only"
    elif drive.size <= 0:
        drive.hidden_reason = "no media (an empty card slot?)"
    elif image_size and drive.size < image_size:
        drive.hidden_reason = "too small for this image"
    else:
        drive.hidden_reason = ""
    return drive


def system_swaps() -> set[str]:
    try:
        lines = Path("/proc/swaps").read_text().splitlines()[1:]
    except OSError:
        return set()
    return {ln.split()[0] for ln in lines if ln.strip()}
