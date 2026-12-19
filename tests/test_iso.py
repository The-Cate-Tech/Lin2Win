# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import os

from lin2win.core import iso, samples


def _blank(path, size=256 * 1024):
    path.write_bytes(bytes(size))
    return path


def test_sample_windows_folder_and_hybrid(made):
    win, lin = made
    assert iso.inspect(win).kind == iso.WINDOWS
    info = iso.inspect(lin)
    assert info.kind == iso.HYBRID and info.raw and info.volume_id == "SAMPLE_LINUX_LIVE"


def test_udf_without_partition_table_is_windows(tmp_path):
    p = _blank(tmp_path / "win.iso")
    b = bytearray(p.read_bytes())
    b[0x8001:0x8006] = b"CD001"
    b[17 * 2048 + 1:17 * 2048 + 6] = b"NSR02"
    p.write_bytes(b)
    info = iso.inspect(p)
    assert info.kind == iso.WINDOWS and info.has_udf and not info.raw


def test_plain_iso_without_partition_table_is_refused(tmp_path):
    p = _blank(tmp_path / "old.iso")
    b = bytearray(p.read_bytes())
    b[0x8001:0x8006] = b"CD001"
    p.write_bytes(b)
    info = iso.inspect(p)
    assert info.kind == iso.UNSUPPORTED and "partition table" in info.reason


def test_stray_signature_is_not_an_mbr(tmp_path):
    p = _blank(tmp_path / "x.iso")
    b = bytearray(p.read_bytes())
    b[510:512] = b"\x55\xaa"
    b[0x8001:0x8006] = b"CD001"
    p.write_bytes(b)
    assert iso.inspect(p).kind == iso.UNSUPPORTED


def test_disk_image_with_gpt(tmp_path):
    p = _blank(tmp_path / "disk.img")
    b = bytearray(p.read_bytes())
    b[512:520] = b"EFI PART"
    p.write_bytes(b)
    assert iso.inspect(p).kind == iso.DISK


def test_editions_from_the_wim_header(tmp_path):
    samples.fake_wim(tmp_path / "i.wim", ["Windows 11 Home", "Windows 11 Pro"], payload=1000)
    assert iso.wim_editions(tmp_path / "i.wim") == ["Windows 11 Home", "Windows 11 Pro"]
    (tmp_path / "junk.wim").write_bytes(os.urandom(500))
    assert iso.wim_editions(tmp_path / "junk.wim") == []


def test_scan_finds_the_layout(made):
    t = iso.scan_windows(made[0])
    assert not t.problems and t.arch == "x64" and t.install_rel == "sources/install.wim"
    assert not t.needs_split and len(t.editions) == 3


def test_big_wim_is_split_big_esd_is_refused(made, tmp_path, monkeypatch):
    monkeypatch.setattr(iso, "FAT32_MAX", 1024 * 1024)
    t = iso.scan_windows(made[0])
    assert t.needs_split and not t.problems and t.parts == 1
    esd = made[0] / "sources" / "install.esd"
    (made[0] / "sources" / "install.wim").rename(esd)
    t = iso.scan_windows(made[0])
    assert any(".esd" in p for p in t.problems)


def test_missing_efi_is_a_problem(made):
    os.remove(made[0] / "efi" / "boot" / "bootx64.efi")
    assert any("UEFI" in p for p in iso.scan_windows(made[0]).problems)
