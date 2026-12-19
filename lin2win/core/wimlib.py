# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""wimlib-imagex, for the one job FAT32 forces on us: splitting install.wim (decision D4).

Microsoft's own tool for this is `DISM /Split-Image`, and Windows Setup reads the .swm parts
it makes. wimlib-imagex `split` makes the same .swm format. Nothing inside the image changes:
the parts hold the same data, and `wimlib-imagex verify` checks every stored hash afterwards.

Where wimlib-imagex is looked for, in order:
1. inside the AppImage or Flatpak (bundled, built from a pinned source),
2. on PATH (Fedora: wimlib-utils, Debian/Ubuntu: wimtools, Arch: wimlib),
3. a Distrobox container named lin2win-wimlib (RHEL and Rocky 10, where no repository carries
   wimlib; scripts/setup-wimlib-distrobox.sh makes it from Fedora's signed package).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from .util import Cancelled, Lin2WinError, Progress, SPLIT_MIB

CONTAINER = "lin2win-wimlib"
UNITS = {"bytes": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}
_PROGRESS = re.compile(r"(\d+)\s*(bytes|KiB|MiB|GiB) of (\d+)\s*(bytes|KiB|MiB|GiB)")


@dataclass
class Wimlib:
    argv: list[str]
    where: str                      # "bundled", "system", "distrobox"
    in_container: bool = False

    def path(self, p: str | os.PathLike) -> str:
        """A host path as the tool sees it. Distrobox shares $HOME; everything else is under
        /run/host."""
        p = os.path.abspath(p)
        if not self.in_container:
            return p
        home = os.path.expanduser("~")
        if p == home or p.startswith(home + os.sep):
            return p
        return "/run/host" + p


def find() -> Wimlib | None:
    here = Path(sys.prefix)
    for cand in (here / "bin" / "wimlib-imagex",                      # AppImage (usr/python/bin)
                 here.parent / "bin" / "wimlib-imagex",               # AppImage (usr/bin)
                 Path("/app/bin/wimlib-imagex")):                     # Flatpak
        if cand.is_file() and os.access(cand, os.X_OK):
            return Wimlib([str(cand)], "bundled")
    sysw = shutil.which("wimlib-imagex")
    if sysw:
        return Wimlib([sysw], "system")
    db = shutil.which("distrobox")
    if db:
        try:
            out = subprocess.run([db, "list", "--no-color"], capture_output=True, text=True,
                                 timeout=20).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        if any(col.strip() == CONTAINER for line in out.splitlines() for col in line.split("|")):
            return Wimlib([db, "enter", CONTAINER, "--", "wimlib-imagex"], "distrobox", True)
    return None


def install_hint() -> str:
    if shutil.which("dnf"):
        rel = Path("/etc/os-release").read_text() if Path("/etc/os-release").exists() else ""
        if "fedora" in rel.lower():
            return "sudo dnf install wimlib-utils"
        return ("No RHEL/Rocky repository has wimlib. Use the AppImage or Flatpak (they carry "
                "it), or run scripts/setup-wimlib-distrobox.sh from the source folder once.")
    if shutil.which("apt-get"):
        return "sudo apt install wimtools"
    if shutil.which("pacman"):
        return "sudo pacman -S wimlib"
    return "install wimlib (wimlib-imagex) with your package manager"


def _run(w: Wimlib, args: list[str], stage: str, progress: Progress,
         cancel: threading.Event | None, base: int, total: int) -> None:
    proc = subprocess.Popen(w.argv + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    tail: list[str] = []
    buf = b""
    stop = threading.Event()

    def watch():
        while not stop.wait(0.3):
            if cancel is not None and cancel.is_set() and proc.poll() is None:
                proc.terminate()

    t = threading.Thread(target=watch, daemon=True)
    t.start()
    try:
        assert proc.stdout is not None
        while chunk := proc.stdout.read1(4096):
            buf += chunk
            *lines, buf = re.split(rb"[\r\n]", buf)
            for raw in lines:
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                tail = (tail + [line])[-8:]
                m = _PROGRESS.search(line)
                if m:
                    done = int(m.group(1)) * UNITS[m.group(2)]
                    progress(stage, base + done, total)
        code = proc.wait()
    finally:
        stop.set()
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    if code != 0:
        raise Lin2WinError(f"wimlib-imagex {args[0]} failed (exit {code}):\n" + "\n".join(tail))


def split(w: Wimlib, src: str, dest_first: str, progress: Progress,
          cancel: threading.Event | None = None, base: int = 0, total: int = 0,
          part_mib: int = SPLIT_MIB) -> list[Path]:
    """Split src into dest_first (install.swm), install2.swm, ... Returns the parts."""
    size = os.path.getsize(src)
    _run(w, ["split", w.path(src), w.path(dest_first), str(part_mib)], "Splitting install.wim",
         progress, cancel, base, total or base + size)
    d = Path(dest_first)
    stem = d.stem
    parts = [d] + sorted((p for p in d.parent.glob(f"{stem}*{d.suffix}") if p != d),
                         key=lambda p: int(re.sub(r"\D", "", p.stem[len(stem):]) or 0))
    if len(parts) < 2:
        raise Lin2WinError("wimlib-imagex didn't produce the split parts.")
    return parts


def verify(w: Wimlib, first: str, progress: Progress, cancel: threading.Event | None = None,
           base: int = 0, total: int = 0) -> None:
    """Check every stored hash in a split WIM (all parts)."""
    d = Path(first)
    ref = str(d.parent / f"{d.stem}*{d.suffix}")
    _run(w, ["verify", w.path(first), f"--ref={w.path(ref)}"], "Verifying install.swm",
         progress, cancel, base, total)
