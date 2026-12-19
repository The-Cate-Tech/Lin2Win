# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import pytest

from lin2win.core import checksum
from lin2win.core.util import Lin2WinError

H1 = "a" * 64
H2 = "B" * 64


def test_forms():
    assert checksum.expected_for(H1, "x.iso") == H1
    assert checksum.expected_for(f"{H2}  x.iso", "x.iso") == H2.lower()
    assert checksum.expected_for(f"SHA256 (x.iso) = {H1}", "/d/x.iso") == H1
    sums = f"# comment\n{H1} *other.iso\n{H2}  Fedora-Live.iso\n"
    assert checksum.expected_for(sums, "/home/u/Fedora-Live.iso") == H2.lower()


def test_errors():
    with pytest.raises(Lin2WinError):
        checksum.expected_for("not a hash", "x.iso")
    with pytest.raises(Lin2WinError, match="no line"):
        checksum.expected_for(f"{H1}  a.iso\n{H2}  b.iso", "c.iso")
