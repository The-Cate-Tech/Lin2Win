# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Small shared pieces: sizes, progress, cancelling, hashing, and flushing with progress."""

from __future__ import annotations

import ctypes
import errno
import hashlib
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

# The largest file FAT32 can hold: 4 GiB less one byte.
FAT32_MAX = 4 * 1024**3 - 1
# Size of each part when install.wim is split, in MiB. Microsoft's own examples use 3800.
SPLIT_MIB = 3800
CHUNK = 8 * 1024 * 1024

# progress(stage, done, total). total 0 means "no measure yet".
Progress = Callable[[str, int, int], None]


def no_progress(stage: str, done: int, total: int) -> None:
    pass


class Cancelled(Exception):
    """The person pressed Cancel."""


class Lin2WinError(Exception):
    """A problem to show the person as it is, in plain words."""


def explain_os_error(e: OSError) -> str:
    """An unplugged, full or failing stick, in plain words."""
    if e.errno in (errno.EIO, errno.ENODEV, errno.ENXIO, errno.EROFS, errno.ENOTCONN, errno.ESHUTDOWN):
        return ("The USB drive stopped responding. It was unplugged, lost power, or is failing. "
                f"Plug it straight into the PC (no hub) and write it again. ({e.strerror})")
    if e.errno == errno.ENOSPC:
        return ("The drive ran out of space before the image was done. The stick may be fake "
                "(claiming more space than it has). Try another one.")
    if e.errno in (errno.EACCES, errno.EPERM):
        return f"No permission to read or write {e.filename or 'a file it needs'}. ({e.strerror})"
    if e.errno == errno.ENOENT:
        return (f"{e.filename or 'A file'} disappeared while it was in use. Was the image or the "
                "USB drive removed?")
    return f"The system reported an error: {e}"


def check(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def human(n: int | float) -> str:
    n = float(n)
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def human_gib(n: int) -> str:
    return f"{n / 1024**3:.2f} GiB"


def sha256_file(path: str | os.PathLike, progress: Progress = no_progress,
                cancel: threading.Event | None = None, stage: str = "Checking",
                base: int = 0, total: int = 0) -> str:
    """SHA-256 of a file. Progress is reported as base + bytes read, out of total."""
    h = hashlib.sha256()
    total = total or (base + os.path.getsize(path))
    done = base
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            check(cancel)
            h.update(chunk)
            done += len(chunk)
            progress(stage, done, total)
    return h.hexdigest()


def dirty_bytes() -> int:
    """Bytes the kernel still has to write to disks (Dirty + Writeback in /proc/meminfo)."""
    try:
        text = Path("/proc/meminfo").read_text()
    except OSError:
        return 0
    total = 0
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if key in ("Dirty", "Writeback"):
            total += int(rest.split()[0]) * 1024
    return total


def syncfs(path: str | os.PathLike) -> None:
    """Flush one filesystem. os.sync() would also wait for every other busy disk in the PC."""
    fd = os.open(path, os.O_RDONLY)
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.syncfs(fd) != 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err), str(path))
    finally:
        os.close(fd)


def sync_with_progress(progress: Progress, stage: str = "Flushing to the drive",
                       poll: float = 0.5, flush=os.sync) -> None:
    """Run flush() (sync() by default), and while it runs, report how much the kernel still
    has to write.

    Without this the bar sits at 100% for minutes on a slow stick while Linux writes what it
    held in memory. This counts down what is actually left.
    """
    start = max(dirty_bytes(), 1)
    err: list[BaseException] = []

    def run():
        try:
            flush()
        except BaseException as e:  # reported on the calling thread
            err.append(e)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    while t.is_alive():
        left = dirty_bytes()
        progress(stage, max(0, start - left), start)
        t.join(poll)
    if err:
        raise err[0]
    progress(stage, start, start)


class Rate:
    """Speed and time left, smoothed, for the progress line."""

    def __init__(self) -> None:
        self.stage = ""
        self.t0 = 0.0
        self.d0 = 0

    def text(self, stage: str, done: int, total: int) -> str:
        now = time.monotonic()
        if stage != self.stage or done < self.d0:
            self.stage, self.t0, self.d0 = stage, now, done
            return ""
        dt = now - self.t0
        if dt < 1.5 or done <= self.d0:
            return ""
        speed = (done - self.d0) / dt
        left = (total - done) / speed if total > done and speed > 0 else 0
        m, s = divmod(int(left), 60)
        return f"{human(speed)}/s · about {m} min {s:02d} s left" if left else f"{human(speed)}/s"
