# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import hashlib
import os
import threading
from pathlib import Path

import pytest

from lin2win.core import iso, writer
from lin2win.core.util import Cancelled, Lin2WinError


def _hash(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_windows_copies_every_file_unchanged(backend, usb, made):
    res = writer.write_windows(backend, usb, iso.inspect(made[0]), "win 11!")
    dst = backend.root / "test-usb.fat32"
    for rel, _ in iso.scan_windows(made[0]).files:
        assert _hash(made[0] / rel) == _hash(dst / rel), rel
    assert (dst / ".label").read_text() == "WIN11"
    assert any("Verified" in ln for ln in res.lines)


def test_windows_splits_a_big_wim_and_verifies_the_parts(backend, usb, made, monkeypatch, fake_wimlib):
    monkeypatch.setattr(iso, "FAT32_MAX", 1024 * 1024)
    monkeypatch.setenv("FAKE_WIM_EXPECT", str(made[0] / "sources" / "install.wim"))
    real_split = writer.wl.split
    monkeypatch.setattr(writer.wl, "split", lambda *a, **k: real_split(*a, **{**k, "part_mib": 1024}))
    res = writer.write_windows(backend, usb, iso.inspect(made[0]), finder=lambda: fake_wimlib)
    src = backend.root / "test-usb.fat32" / "sources"
    assert not (src / "install.wim").exists()
    parts = sorted(src.glob("install*.swm"))
    assert len(parts) == 4
    joined = b"".join((src / n).read_bytes() for n in ("install.swm", "install2.swm", "install3.swm", "install4.swm"))
    assert joined == (made[0] / "sources" / "install.wim").read_bytes()
    assert any("swm parts" in ln for ln in res.lines)


def test_big_wim_without_wimlib_stops_before_erasing(backend, usb, made, monkeypatch):
    monkeypatch.setattr(iso, "FAT32_MAX", 1024 * 1024)
    with pytest.raises(Lin2WinError, match="wimlib"):
        writer.write_windows(backend, usb, iso.inspect(made[0]), finder=lambda: None)
    assert not (backend.root / "test-usb.fat32").exists()


def test_a_swapped_drive_is_never_touched(backend, usb, made):
    backend._specs[0]["serial"] = "SOMETHING-ELSE"
    with pytest.raises(Lin2WinError, match="changed"):
        writer.write_windows(backend, usb, iso.inspect(made[0]))
    with pytest.raises(Lin2WinError, match="changed"):
        writer.write_raw(backend, usb, iso.inspect(made[1]))
    assert not (backend.root / "test-usb.fat32").exists()
    assert not Path(usb.device).exists()


def test_too_small_and_internal_drives_are_refused(backend, made, tmp_path):
    big = tmp_path / "big.img"
    with open(big, "wb") as f:
        f.truncate(3 * 10**9)
    b = bytearray(4096)
    b[512:520] = b"EFI PART"
    with open(big, "r+b") as f:
        f.write(b)
    small = next(d for d in backend.drives() if d.key == "test-small")
    with pytest.raises(Lin2WinError, match="too small"):
        writer.write_raw(backend, small, iso.inspect(big))
    internal = next(d for d in backend.drives() if d.key == "test-internal")
    with pytest.raises(Lin2WinError, match="running system"):
        writer.write_raw(backend, internal, iso.inspect(made[1]))


def test_raw_write_and_read_back(backend, usb, made):
    res = writer.write_raw(backend, usb, iso.inspect(made[1]))
    assert Path(usb.device).read_bytes()[: os.path.getsize(made[1])] == made[1].read_bytes()
    assert any("Verified" in ln for ln in res.lines)


def test_raw_verify_catches_a_bad_stick(backend, usb, made, monkeypatch):
    real = backend.open_raw

    def lying(drive):
        f = real(drive)

        class Bad:
            def __getattr__(self, n):
                return getattr(f, n)

            def read(self, n):
                return b"\xff" + f.read(n)[1:]
        return Bad()

    monkeypatch.setattr(backend, "open_raw", lying)
    with pytest.raises(Lin2WinError, match="doesn't match"):
        writer.write_raw(backend, usb, iso.inspect(made[1]))


def test_windows_verify_catches_a_bad_file(backend, usb, made, monkeypatch):
    real = writer.sha256_file
    calls = {"n": 0}

    def flaky(path, *a, **k):
        calls["n"] += 1
        h = real(path, *a, **k)
        return "0" * 64 if "fat32" in str(path) and "setup.exe" in str(path) else h

    monkeypatch.setattr(writer, "sha256_file", flaky)
    with pytest.raises(Lin2WinError, match="doesn't match the ISO"):
        writer.write_windows(backend, usb, iso.inspect(made[0]))


def test_cancel_before_anything_is_written(backend, usb, made):
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        writer.write_raw(backend, usb, iso.inspect(made[1]), cancel=ev)
    assert not Path(usb.device).exists()


def test_unsupported_is_never_raw_written(backend, usb, tmp_path):
    p = tmp_path / "old.iso"
    b = bytearray(64 * 1024)
    b[0x8001:0x8006] = b"CD001"
    p.write_bytes(b)
    with pytest.raises(Lin2WinError):
        writer.write_raw(backend, usb, iso.inspect(p))


def test_labels():
    assert writer.sanitize_label("my win 11 usb!") == "MYWIN11USB"
    assert writer.sanitize_label("") == "WINDOWS"
    assert writer.sanitize_label("ÄÖÜ") == "WINDOWS"


def test_missing_mkfs_is_found_before_erasing(backend, usb, made, monkeypatch):
    def no():
        raise Lin2WinError("This system has no mkfs.vfat")
    monkeypatch.setattr(backend, "check_can_format", no)
    with pytest.raises(Lin2WinError, match="mkfs.vfat"):
        writer.write_windows(backend, usb, iso.inspect(made[0]))
    assert not (backend.root / "test-usb.fat32").exists()


@pytest.mark.parametrize("code,words", [("EIO", "unplugged"), ("ENOSPC", "fake")])
def test_a_pulled_or_fake_stick_is_explained(backend, usb, made, monkeypatch, code, words):
    import errno

    def boom(*a, **k):
        raise OSError(getattr(errno, code), "x")
    monkeypatch.setattr(writer, "_copy", boom)
    with pytest.raises(Lin2WinError, match=words):
        writer.write_windows(backend, usb, iso.inspect(made[0]))
