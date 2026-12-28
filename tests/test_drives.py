# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
from contextlib import nullcontext

from lin2win.core import udisks
from lin2win.core.drives import Drive, judge


def test_rules():
    assert judge(Drive("k", "/dev/sdb", "Stick", size=8 * 10**9, bus="usb")).offered
    assert "internal" in judge(Drive("k", "/dev/sda", "SSD", size=10**12, bus="ata")).hidden_reason
    assert "running system" in judge(Drive("k", "/dev/sdb", "USB SSD", size=10**12, bus="usb",
                                           mounts=["/home"])).hidden_reason
    assert "swap" in judge(Drive("k", "/dev/sdb", "S", size=10**10, bus="usb", swap=True)).hidden_reason
    assert "no media" in judge(Drive("k", "", "SD/MMC", size=0, bus="usb", removable=True)).hidden_reason
    assert "too small" in judge(Drive("k", "/dev/sdb", "S", size=4 * 10**9, bus="usb"), 6 * 10**9).hidden_reason
    assert "read-only" in judge(Drive("k", "/dev/sdb", "S", size=10**10, bus="usb", read_only=True)).hidden_reason


def _v(sig, val):
    return (sig, val)


def test_udisks_objects_are_read(monkeypatch):
    D = "/org/freedesktop/UDisks2/drives/Kingston"
    I = "/org/freedesktop/UDisks2/drives/Internal"
    objs = {
        D: {udisks.I_DRIVE: {"Model": _v("s", "DataTraveler"), "Vendor": _v("s", "Kingston"),
                             "Serial": _v("s", "K1"), "ConnectionBus": _v("s", "usb"),
                             "Removable": _v("b", True)}},
        I: {udisks.I_DRIVE: {"Model": _v("s", "SN530"), "ConnectionBus": _v("s", ""),
                             "Removable": _v("b", False)}},
        "/b/sdz": {udisks.I_BLOCK: {"Drive": _v("o", D), "Device": _v("ay", b"/dev/sdz\0"),
                                    "Size": _v("t", 32 * 10**9), "ReadOnly": _v("b", False)}},
        "/b/sdz1": {udisks.I_BLOCK: {"Drive": _v("o", D), "Device": _v("ay", b"/dev/sdz1\0"),
                                     "IdLabel": _v("s", "OLDSTUFF"), "IdType": _v("s", "exfat")},
                    udisks.I_PART: {}, udisks.I_FS: {"MountPoints": _v("aay", [b"/run/media/u/OLDSTUFF\0"])}},
        "/b/nvme": {udisks.I_BLOCK: {"Drive": _v("o", I), "Device": _v("ay", b"/dev/nvme9n1\0"),
                                    "Size": _v("t", 10**12)}},
        "/b/nvme1": {udisks.I_BLOCK: {"Drive": _v("o", I), "Device": _v("ay", b"/dev/nvme9n1p1\0")},
                     udisks.I_PART: {}, udisks.I_FS: {"MountPoints": _v("aay", [b"/\0"])}},
    }
    b = udisks.UDisksBackend()
    monkeypatch.setattr(b, "_conn", lambda: nullcontext())
    monkeypatch.setattr(b, "_objects", lambda conn: objs)
    monkeypatch.setattr(udisks, "system_mounts", lambda: {})
    ds = {d.device: d for d in b.drives()}
    k = ds["/dev/sdz"]
    assert k.offered and k.name == "Kingston DataTraveler" and k.size == 32 * 10**9
    assert k.partitions == ["/dev/sdz1 OLDSTUFF exfat"]
    assert k.mounts == ["/run/media/u/OLDSTUFF"]
    n = ds["/dev/nvme9n1"]
    assert not n.offered and "running system" in n.hidden_reason


def test_polkit_errors_are_explained():
    class E(Exception):
        def __init__(self, name, msg):
            self.name, self.data = name, (msg,)
    m = str(udisks._friendly(E("org.freedesktop.UDisks2.Error.NotAuthorizedCanObtain", "x")))
    assert "polkit agent" in m and "hyprpolkitagent" in m
    assert "cancelled" in str(udisks._friendly(E("org.freedesktop.UDisks2.Error.NotAuthorizedDismissed", "x")))
    assert "wrong" in str(udisks._friendly(E("org.freedesktop.UDisks2.Error.NotAuthorized", "x")))


def test_a_disc_drive_is_never_a_target():
    d = Drive("k", "/dev/sr0", "BW-16D1X-U", size=25 * 10**9, removable=True, optical=True)
    assert "Blu-ray" in judge(d).hidden_reason
    assert judge(Drive("k", "/dev/sr1", "USB DVD", size=10**9, bus="usb", optical=True)).hidden_reason


def test_an_image_that_just_fits_is_allowed():
    assert judge(Drive("k", "/dev/sdb", "S", size=8 * 10**9, bus="usb"), 8 * 10**9).offered


def test_a_missing_loop_module_says_restart():
    class E(Exception):
        name, data = "org.freedesktop.UDisks2.Error.Failed", ("Error creating loop device: Failed to open the loop-control device: No such device",)
    assert "Restart" in str(udisks._friendly(E()))


def test_formatting_never_asks_for_system_admin_rights():
    from pathlib import Path
    assert "tear_down=" not in Path(udisks.__file__).read_text()
