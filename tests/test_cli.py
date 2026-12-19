# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import json

from lin2win.cli import main


def test_info_and_drives(made, capsys):
    assert main(["info", str(made[1])]) == 0
    assert "Bootable ISO" in capsys.readouterr().out
    assert main(["info", "--json", "--test-mode", str(made[0])]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["kind"] == "windows" and out["windows"]["arch"] == "x64"
    assert main(["drives", "--test-mode"]) == 0
    assert "not offered" in capsys.readouterr().out


def test_write_needs_the_flag_and_an_offered_drive(made, capsys):
    assert main(["write", "--test-mode", str(made[1]), "--drive", "test-usb"]) == 1
    assert "--yes-erase-this-drive" in capsys.readouterr().err
    assert main(["write", "--test-mode", str(made[1]), "--drive", "test-internal",
                 "--yes-erase-this-drive"]) == 1
    assert "isn't offered" in capsys.readouterr().err
    assert main(["write", "--test-mode", str(made[1]), "--drive", "test-usb",
                 "--yes-erase-this-drive"]) == 0
    assert "Verified" in capsys.readouterr().out


def test_checksum(made, capsys, tmp_path):
    import hashlib
    h = hashlib.sha256(made[1].read_bytes()).hexdigest()
    assert main(["checksum", str(made[1]), h]) == 0
    assert main(["checksum", str(made[1]), "0" * 64]) == 3
