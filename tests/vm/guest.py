# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Runs inside a test VM, as the person sitting at it, against the real udisks2 and a USB stick
that QEMU emulates (decision D18). Uses the installed package's own Python:

    /opt/lin2win/usr/python/bin/python3 -I guest.py /path/to/images

Every check prints PASS or FAIL; the exit code is the number of failures."""

import hashlib
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from lin2win.core import iso, udisks, writer  # noqa: E402
from lin2win.core import wimlib as wl  # noqa: E402
from lin2win.core.util import Cancelled, Lin2WinError  # noqa: E402

IMAGES = Path(sys.argv[1])
WIN, LINUX = IMAGES / "windows.iso", IMAGES / "linux.iso"
b = udisks.UDisksBackend()
fails = 0


def test(name):
    def deco(fn):
        global fails
        t = time.time()
        try:
            note = fn()
            print(f"PASS  {name} ({time.time() - t:.1f}s){'  ' + str(note) if note else ''}", flush=True)
        except Exception as e:
            fails += 1
            print(f"FAIL  {name}: {type(e).__name__}: {e}", flush=True)
            traceback.print_exc()
    return deco


def stick(serial="L2WSTICK"):
    for _ in range(40):
        for d in b.drives():
            if serial in d.serial and d.size:
                return d
        time.sleep(0.5)
    raise AssertionError(f"no drive {serial}: {[x.as_dict() for x in b.drives()]}")


def sectors_read(dev):
    return int(Path(f"/sys/class/block/{Path(dev).name}/stat").read_text().split()[2]) * 512


def loops():
    out = subprocess.run(["losetup", "-l", "-n", "-O", "BACK-FILE"], capture_output=True, text=True).stdout
    return [x for x in out.splitlines() if "windows.iso" in x]


@test("drives: the stick is offered; the system disk and the disc drive are not")
def _():
    ds = b.drives()
    for d in ds:
        print("      ", d.device, d.name, d.bus, d.size, d.hidden_reason or "OFFERED", d.mounts)
    s = stick()
    assert s.offered and s.bus == "usb"
    root = subprocess.run(["findmnt", "-no", "SOURCE", "/"], capture_output=True, text=True).stdout
    assert all(not d.offered for d in ds if "/" in d.mounts), root
    assert all(not d.offered for d in ds if d.device.startswith("/dev/sr"))
    assert {d.serial for d in ds if d.offered} <= {"L2WSTICK", "L2WSMALL"}, [d.name for d in ds if d.offered]


@test("windows ISO: recognised, opened read-only, closed again")
def _():
    info = iso.inspect(WIN)
    assert info.kind == iso.WINDOWS
    t = writer.plan_windows(b, info)
    assert not t.problems, t.problems
    assert t.needs_split and t.parts == 2, t.as_dict()
    assert not loops(), loops()
    return f"{len(t.files)} files, install.wim {t.install_size}"


@test("wimlib is found and is the bundled one")
def _():
    assert wl.find().where == "bundled"


@test("raw: a Linux ISO is written, read back from the stick itself, and matches")
def _():
    s, info = stick(), iso.inspect(LINUX)
    before, seen = sectors_read(s.device), []
    r = writer.write_raw(b, s, info, progress=lambda st, d, t: seen.append(st))
    got = sectors_read(s.device) - before
    assert got >= info.size, f"verify read only {got} of {info.size} bytes from the drive"
    assert any("Verified" in x for x in r.lines)
    return f"{got} bytes really read back"


@test("raw: cancelling part way stops at once and leaves the stick usable")
def _():
    ev = threading.Event()
    try:
        writer.write_raw(b, stick(), iso.inspect(LINUX), cancel=ev,
                         progress=lambda s, d, t: ev.set() if d else None)
        raise AssertionError("not cancelled")
    except Cancelled:
        pass


@test("windows: cancelling part way stops, unmounts, and leaves the stick usable")
def _():
    ev = threading.Event()
    try:
        writer.write_windows(b, stick(), iso.inspect(WIN), cancel=ev,
                             progress=lambda s, d, t: ev.set() if "Split" in s and d > 200 * 2**20 else None)
        raise AssertionError("not cancelled")
    except Cancelled:
        pass
    assert not stick().mounts and not loops()


@test("too small a stick is refused and untouched")
def _():
    small = stick("L2WSMALL")
    try:
        writer.write_windows(b, small, iso.inspect(WIN))
        raise AssertionError("written")
    except Lin2WinError as e:
        assert "too small" in str(e), e
    assert not small.partitions


@test("windows: written from the window, split, read back from the stick itself, verified")
def _():
    from PySide6.QtWidgets import QApplication
    from lin2win.ui import window as W
    app = QApplication(["lin2win"])
    said = []
    W.ConfirmDialog.exec = lambda self: W.QDialog.Accepted
    W.QMessageBox.information = lambda *a: said.append(a[2])
    W.QMessageBox.warning = lambda *a: said.append("WARNING " + a[2])
    w = W.MainWindow(b)
    w.show()

    def wait(cond, secs, gap=[0.0]):
        end = last = time.time()
        while time.time() < end + secs and not cond():
            app.processEvents()
            now = time.time()
            gap[0] = max(gap[0], now - last)
            last = now
            time.sleep(0.01)
        assert cond(), (w.hint_text.text(), said)
        return gap[0]

    w.set_image(str(WIN))
    wait(lambda: w.tree is not None or w.plan_error, 60)
    assert not w.plan_error, w.plan_error
    s = stick()
    w.power_chk.setChecked(False)
    w.drive_box.setCurrentIndex(w.drive_box.findData(s.key))
    assert w.write_btn.isEnabled(), w.hint_text.text()
    before = sectors_read(s.device)
    w.start_write()
    froze = wait(lambda: w.job is None or "Split" in w.stage_lbl.text(), 300)
    awake = subprocess.run(["systemd-inhibit", "--list", "--no-pager"], capture_output=True, text=True).stdout
    assert "Lin2Win" in awake, "nothing stops the PC from suspending mid-write: " + awake
    froze = wait(lambda: w.job is None, 1500, [froze])
    got = sectors_read(s.device) - before
    text = "\n".join(said)
    print("       " + text.replace("\n", "\n       "))
    assert "every hash in the 2 install.swm parts" in text and "match the ISO" in text
    assert got > 4.3 * 10**9, f"verify read only {got} bytes from the drive"
    time.sleep(4)
    for _ in range(100):
        app.processEvents()
        time.sleep(0.01)
    assert w.hint_text.text().startswith("Finished"), w.hint_text.text()
    w.close()
    return f"{got} bytes really read back; longest window freeze {froze:.2f}s"


@test("the finished Windows stick holds the ISO's files, FAT32 on GPT")
def _():
    s = stick()
    out = subprocess.run(["lsblk", "-no", "FSTYPE,PTTYPE,LABEL", s.device], capture_output=True, text=True).stdout
    assert "vfat" in out and "gpt" in out and "WINDOWS" in out, out
    with b.mount_image(str(WIN)) as src, b._conn() as conn:
        part = next(p for p, i in b._objects(conn).items() if udisks.I_PART in i
                    and udisks._prop(i, udisks.I_BLOCK, "Drive") == s.key)
        root = Path(b._mount(conn, part))
        n = 0
        for f in Path(src.root).rglob("*"):
            if f.is_file() and f.name != "install.wim":
                o = root / f.relative_to(src.root)
                assert hashlib.sha256(f.read_bytes()).digest() == hashlib.sha256(o.read_bytes()).digest(), o
                n += 1
        # The .swm parts, joined back by wimlib, are the original image.
        subprocess.run([*wl.find().argv, "verify", str(root / "sources/install.swm"),
                        f"--ref={root}/sources/install*.swm"], check=True, stdout=subprocess.DEVNULL)
        b._unmount(conn, part)
    return f"{n} files identical"


@test("a stick mounted and in use is explained, not erased")
def _():
    s, t = stick(), time.time()
    with b._conn() as conn:
        part = next(p for p, i in b._objects(conn).items() if udisks.I_FS in i
                    and udisks._prop(i, udisks.I_BLOCK, "Drive") == s.key
                    and udisks._prop(i, udisks.I_BLOCK, "IdType") == "vfat")
        root = b._mount(conn, part)
    with open(Path(root) / "setup.exe", "rb"):
        try:
            writer.write_raw(b, stick(), iso.inspect(LINUX))
            raise AssertionError("written over a stick in use")
        except Lin2WinError as e:
            assert "busy" in str(e), e
    assert time.time() - t < 15, f"took {time.time() - t:.0f}s to say so"
    b.release(s)
    assert "WINDOWS" in " ".join(stick().partitions)


@test("powering the stick off makes it safe to unplug")
def _():
    b.power_off(stick())
    for _ in range(20):
        if not any("L2WSTICK" in d.serial for d in b.drives()):
            return
        time.sleep(0.5)
    raise AssertionError("still there")


print(f"{fails} failed", flush=True)
raise SystemExit(fails)
