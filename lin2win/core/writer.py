# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Writing a USB: the Windows way (files onto FAT32) and the raw way (byte for byte).

Both check the drive again just before erasing it, so a stick swapped after you confirmed is
never touched, and both read the result back by default.
"""

from __future__ import annotations

import functools
import hashlib
import os
import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import wimlib as wl
from .backend import Backend
from .drives import Drive, judge
from .iso import ImageInfo, WindowsTree, scan_windows
from .util import (CHUNK, Lin2WinError, Progress, check, human, human_gib, no_progress,
                   explain_os_error, sha256_file, sync_with_progress, syncfs)

SLACK = 64 * 1024 * 1024   # FAT32 tables and the GPT take a little room


@dataclass
class Result:
    lines: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _careful(fn):
    """Around both writers: no suspend while writing, and plain words for a pulled stick."""
    @functools.wraps(fn)
    def run(backend, *a, **k):
        awake = backend.stay_awake()
        try:
            return fn(backend, *a, **k)
        except OSError as e:
            raise Lin2WinError(explain_os_error(e)) from e
        finally:
            awake.close()
    return run


def _guard(backend: Backend, drive: Drive, need: int) -> Drive:
    """The drive about to be erased must be the one that was confirmed, and still allowed."""
    fresh = backend.find(drive)
    if fresh is None:
        raise Lin2WinError(f"{drive.name} is no longer connected. Nothing was written.")
    if fresh.identity() != drive.identity():
        raise Lin2WinError("The drive changed since you confirmed (a different stick in the same "
                           "port?). Nothing was written. Pick it again.")
    judge(fresh, need)
    if not fresh.offered:
        raise Lin2WinError(f"{fresh.name} can't be used: {fresh.hidden_reason}. Nothing was written.")
    return fresh


def plan_windows(backend: Backend, image: ImageInfo) -> WindowsTree:
    """Mount the ISO read-only and check it. Read-only: safe to run whenever an ISO is picked."""
    with backend.mount_image(image.path) as img:
        tree = scan_windows(img.root)
    return tree


def _copy(src: Path, dst: Path, progress: Progress, cancel, done: int, total: int,
          stage: str = "Copying files") -> int:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        while chunk := fi.read(CHUNK):
            check(cancel)
            fo.write(chunk)
            done += len(chunk)
            progress(stage, done, total)
        fo.flush()
        os.fsync(fo.fileno())   # so the bar shows what reached the stick, not the page cache
    return done


@_careful
def write_windows(backend: Backend, drive: Drive, image: ImageInfo, label: str = "WINDOWS",
                  verify: bool = True, power_off: bool = False, progress: Progress = no_progress,
                  cancel: threading.Event | None = None, finder=wl.find) -> Result:
    res = Result()
    label = sanitize_label(label)
    progress("Opening the ISO", 0, 0)
    with backend.mount_image(image.path) as img:
        src_root = Path(img.root)
        tree = scan_windows(src_root)
        if tree.problems:
            raise Lin2WinError("\n".join(tree.problems))
        w = None
        if tree.needs_split:
            w = finder()
            if w is None:
                raise Lin2WinError(
                    f"install.wim is {human_gib(tree.install_size)}, over FAT32's 4 GiB limit, so "
                    "it must be split, which needs wimlib-imagex. Nothing was written.\n"
                    + wl.install_hint())
        backend.check_can_format()
        drive = _guard(backend, drive, tree.total + SLACK)
        check(cancel)

        # ---- the drive is erased from here on ----
        progress("Erasing and formatting the drive (FAT32)", 0, 0)
        target = backend.prepare_fat32(drive, label)
        res.lines.append(f"Formatted {drive.name} ({drive.device}) as FAT32, label {label}.")
        try:
            dst_root = Path(target.root)
            copy_list = [(r, s) for r, s in tree.files
                         if not (tree.needs_split and r == tree.install_rel)]
            total = sum(s for _, s in copy_list)
            done = 0
            for rel, _ in copy_list:
                done = _copy(src_root / rel, dst_root / rel, progress, cancel, done, total)
            res.lines.append(f"Copied {len(copy_list)} files ({human(total)}) unchanged.")

            parts: list[Path] = []
            if tree.needs_split:
                assert w is not None
                wim = src_root / tree.install_rel
                first_name = Path(tree.install_rel).with_suffix(".swm")
                if w.in_container:
                    # Distrobox shares $HOME but not always the stick's mount, so split into a
                    # private folder first and copy the parts over.
                    tmp = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / \
                        "lin2win" / f"split-{os.getpid()}"
                    shutil.rmtree(tmp, ignore_errors=True)
                    tmp.mkdir(parents=True)
                    try:
                        made = wl.split(w, str(wim), str(tmp / first_name.name), progress, cancel)
                        pdone, ptotal = 0, sum(p.stat().st_size for p in made)
                        for p in made:
                            dst = dst_root / first_name.parent / p.name
                            pdone = _copy(p, dst, progress, cancel, pdone, ptotal,
                                          "Copying install.swm parts")
                            parts.append(dst)
                    finally:
                        shutil.rmtree(tmp, ignore_errors=True)
                else:
                    (dst_root / first_name.parent).mkdir(parents=True, exist_ok=True)
                    parts = wl.split(w, str(wim), str(dst_root / first_name), progress, cancel)
                res.lines.append(
                    f"Split {tree.install_rel} ({human_gib(tree.install_size)}) into {len(parts)} "
                    f".swm parts with wimlib-imagex ({w.where}), as DISM /Split-Image would.")

            sync_with_progress(progress, flush=lambda: syncfs(dst_root))
            check(cancel)

            if verify:
                root = Path(target.remount())   # unmounting drops the cache: read the real stick
                vtotal, vdone = 2 * total, 0
                for rel, size in copy_list:
                    a = sha256_file(src_root / rel, progress, cancel, "Verifying files", vdone, vtotal)
                    vdone += size
                    _drop_file_cache(root / rel)
                    b = sha256_file(root / rel, progress, cancel, "Verifying files", vdone, vtotal)
                    vdone += size
                    if a != b:
                        raise Lin2WinError(
                            f"{rel} on the USB doesn't match the ISO. The stick may be failing, "
                            "or fake (claiming more space than it has). Try another drive.")
                res.lines.append(f"Verified: all {len(copy_list)} files read back from the stick "
                                 "match the ISO.")
                if parts:
                    first = root / first_name
                    wl.verify(w, str(first), progress, cancel, 0, tree.install_size)
                    res.lines.append("Verified: wimlib-imagex checked every hash in the "
                                     f"{len(parts)} install.swm parts.")
        finally:
            target.close()
    if tree.editions:
        res.notes.append("Editions in this image: " + ", ".join(tree.editions))
    _finish(backend, drive, power_off, res)
    return res


@_careful
def write_raw(backend: Backend, drive: Drive, image: ImageInfo, verify: bool = True,
              power_off: bool = False, progress: Progress = no_progress,
              cancel: threading.Event | None = None) -> Result:
    if not image.raw:
        raise Lin2WinError("This image isn't made to be copied byte for byte.")
    res = Result()
    size = image.size
    drive = _guard(backend, drive, size)
    check(cancel)
    h = hashlib.sha256()
    # ---- the drive is overwritten from here on ----
    progress("Opening the drive", 0, 0)
    dev = backend.open_raw(drive)
    try:
        done = 0
        with open(image.path, "rb") as src:
            while chunk := src.read(CHUNK):
                check(cancel)
                view = memoryview(chunk)
                while view:
                    n = dev.write(view)
                    if not n:
                        raise Lin2WinError("The drive stopped taking data.")
                    view = view[n:]
                h.update(chunk)
                done += len(chunk)
                progress("Writing the image", done, size)
        sync_with_progress(progress, flush=lambda: os.fsync(dev.fileno()))
        res.lines.append(f"Wrote {human(size)} to {drive.name} ({drive.device}), byte for byte.")
        if verify:
            _drop_cache(dev)     # so this reads the stick, not Linux's memory
            dev.seek(0)
            v = hashlib.sha256()
            left = size
            while left:
                check(cancel)
                chunk = dev.read(min(CHUNK, left))
                if not chunk:
                    raise Lin2WinError("The drive ended before the image did.")
                v.update(chunk)
                left -= len(chunk)
                progress("Verifying the drive", size - left, size)
            if v.hexdigest() != h.hexdigest():
                raise Lin2WinError("What was read back from the USB doesn't match the image. The "
                                   "stick may be failing, or fake (claiming more space than it has).")
            res.lines.append(f"Verified: read back from the drive, SHA-256 {h.hexdigest()[:16]}… matches.")
    finally:
        dev.close()
    _finish(backend, drive, power_off, res)
    return res


def _drop_file_cache(path: Path) -> None:
    with open(path, "rb") as f:
        _drop_cache(f)


def _drop_cache(f) -> None:
    try:
        os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
    except (OSError, AttributeError):
        pass


def _finish(backend: Backend, drive: Drive, power_off: bool, res: Result) -> None:
    if not power_off:
        res.lines.append("Done. Eject the drive before unplugging it.")
        return
    try:
        backend.power_off(drive)
        res.lines.append("Done. The drive is powered off; you can unplug it.")
    except Lin2WinError as e:
        res.notes.append(f"Couldn't power the drive off ({e}). Eject it before unplugging.")


def sanitize_label(label: str) -> str:
    """FAT volume labels: 11 characters, upper case, no punctuation that FAT refuses."""
    keep = "".join(c for c in label.upper() if c.isascii() and (c.isalnum() or c in "_-"))
    return (keep or "WINDOWS")[:11]
