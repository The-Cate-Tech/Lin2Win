# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Command line, for scripts and for checking things without the window.

    lin2win info IMAGE [--json]        what the image is and how it would be written
    lin2win drives [--json]            the drives Lin2Win would offer, and those it hides
    lin2win checksum IMAGE EXPECTED    compare SHA-256 (a hash, a line, or a SHA256SUMS file)
    lin2win write IMAGE --drive /dev/sdX --yes-erase-this-drive [--label L] [--no-verify]
                  [--power-off] [--sha256 HASH]

`info`, `drives` and `checksum` never write anything. `write` refuses to run without
--yes-erase-this-drive, and only writes to a drive `drives` offers.
Add --test-mode to any command to use pretend drives in a temporary folder.
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
import tempfile
import threading
from pathlib import Path

from . import __version__
from .core import checksum, iso
from .core import wimlib as wl
from .core.util import Lin2WinError, explain_os_error, human, human_gib, sha256_file
from .core.writer import SLACK, plan_windows, write_raw, write_windows


def _backend(test: bool):
    if test:
        from .core.backend import TestBackend
        return TestBackend(Path(tempfile.gettempdir()) / "lin2win-cli-test" / "drives")
    from .core.udisks import UDisksBackend
    return UDisksBackend()


def _progress():
    last = {"stage": "", "pct": -1}

    def show(stage: str, done: int, total: int) -> None:
        pct = int(100 * done / total) if total else -1
        if stage != last["stage"]:
            if last["stage"]:
                sys.stderr.write("\n")
            last["stage"], last["pct"] = stage, -2
        if pct != last["pct"]:
            last["pct"] = pct
            tail = f" {pct:3d}%  {human(done)} of {human(total)}" if total else " …"
            sys.stderr.write(f"\r{stage}:{tail}   ")
            sys.stderr.flush()
    return show


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="lin2win", description="Make Windows and Linux install USBs on Linux.")
    ap.add_argument("--version", action="version", version=f"lin2win {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info", help="describe an image (reads only)")
    p.add_argument("image")
    p.add_argument("--json", action="store_true")
    p.add_argument("--test-mode", action="store_true")
    p = sub.add_parser("drives", help="list drives (reads only)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--size", type=int, default=0, help="hide drives smaller than this many bytes")
    p.add_argument("--test-mode", action="store_true")
    p = sub.add_parser("checksum", help="check an image's SHA-256 (reads only)")
    p.add_argument("image")
    p.add_argument("expected", help="a hash, a 'HASH  file' line, or a SHA256SUMS file")
    p = sub.add_parser("write", help="erase a USB drive and write the image to it")
    p.add_argument("image")
    p.add_argument("--drive", required=True, help="/dev/sdX, as `lin2win drives` shows it")
    p.add_argument("--yes-erase-this-drive", action="store_true", dest="yes")
    p.add_argument("--label", default="WINDOWS")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("--power-off", action="store_true")
    p.add_argument("--sha256", default="")
    p.add_argument("--test-mode", action="store_true")
    a = ap.parse_args(argv)
    # Stopped by a script or a logout: unmount and tidy up, as Ctrl+C does.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        return {"info": cmd_info, "drives": cmd_drives, "checksum": cmd_checksum,
                "write": cmd_write}[a.cmd](a)
    except Lin2WinError as e:
        sys.stderr.write(f"\nlin2win: {e}\n")
        return 1
    except OSError as e:
        sys.stderr.write(f"\nlin2win: {explain_os_error(e)}\n")
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("\nlin2win: interrupted\n")
        return 130


def cmd_info(a) -> int:
    info = iso.inspect(a.image)
    out = info.as_dict()
    if info.kind == iso.WINDOWS:
        tree = plan_windows(_backend(a.test_mode), info)
        out["windows"] = tree.as_dict()
        w = wl.find() if tree.needs_split else None
        out["wimlib"] = w.where if w else None
    if a.json:
        print(json.dumps(out, indent=2))
        return 0
    print(f"{info.path}\n  {iso.KIND_TEXT[info.kind]}, {human(info.size)}"
          + (f", volume {info.volume_id}" if info.volume_id else ""))
    print(f"  {info.reason}")
    if "windows" in out:
        t = out["windows"]
        print(f"  {t['files']} files, {human(t['total'])}, UEFI {t['arch'] or '?'}")
        if t["editions"]:
            print("  Editions: " + ", ".join(t["editions"]))
        if t["needs_split"]:
            print(f"  install.wim is {human_gib(t['install_size'])}: split into {t['parts']} parts "
                  f"(wimlib-imagex: {out['wimlib'] or 'NOT FOUND, ' + wl.install_hint()})")
        for pr in t["problems"]:
            print(f"  PROBLEM: {pr}")
    return 0 if info.kind != iso.UNSUPPORTED else 2


def cmd_drives(a) -> int:
    ds = _backend(a.test_mode).drives(a.size)
    if a.json:
        print(json.dumps([d.as_dict() for d in ds], indent=2))
        return 0
    for d in ds:
        mark = "  " if d.offered else "--"
        why = "" if d.offered else f"   (not offered: {d.hidden_reason})"
        print(f"{mark} {d.device or '-':<14} {human(d.size):>9}  {d.name}{why}")
    return 0


def cmd_checksum(a) -> int:
    text = Path(a.expected).read_text() if Path(a.expected).is_file() else a.expected
    want = checksum.expected_for(text, a.image)
    got = sha256_file(a.image, _progress(), None, "SHA-256")
    sys.stderr.write("\n")
    ok = checksum.matches(got, want)
    print(f"{'OK' if ok else 'MISMATCH'}  {got}  {a.image}")
    return 0 if ok else 3


def cmd_write(a) -> int:
    if not a.yes:
        raise Lin2WinError("This erases the whole drive. Add --yes-erase-this-drive to go ahead.")
    backend = _backend(a.test_mode)
    info = iso.inspect(a.image)
    if info.kind == iso.UNSUPPORTED:
        raise Lin2WinError(info.reason)
    need = info.size
    if info.kind == iso.WINDOWS:
        need = plan_windows(backend, info).total + SLACK
    match = [d for d in backend.drives(need) if a.drive in (d.device, d.key)]
    if not match:
        raise Lin2WinError(f"No drive {a.drive}. See `lin2win drives`.")
    d = match[0]
    if not d.offered:
        raise Lin2WinError(f"{d.name} ({d.device}) isn't offered: {d.hidden_reason}.")
    prog = _progress()
    cancel = threading.Event()
    if a.sha256:
        want = checksum.expected_for(a.sha256, a.image)
        got = sha256_file(a.image, prog, cancel, "SHA-256")
        if not checksum.matches(got, want):
            raise Lin2WinError(f"SHA-256 is {got}, expected {want}. Nothing was written.")
    if info.kind == iso.WINDOWS:
        res = write_windows(backend, d, info, a.label, not a.no_verify, a.power_off, prog, cancel)
    else:
        res = write_raw(backend, d, info, not a.no_verify, a.power_off, prog, cancel)
    sys.stderr.write("\n")
    for line in res.lines + res.notes:
        print(line)
    return 0
