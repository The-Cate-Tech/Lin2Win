# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lin2win.core import samples  # noqa: E402
from lin2win.core.backend import TestBackend  # noqa: E402


@pytest.fixture
def made(tmp_path):
    return samples.make_all(tmp_path / "samples")


@pytest.fixture
def backend(tmp_path):
    return TestBackend(tmp_path / "drives")


@pytest.fixture
def usb(backend):
    return next(d for d in backend.drives() if d.key == "test-usb")


FAKE_WIMLIB = r'''#!/usr/bin/env python3
# A stand-in for wimlib-imagex in tests: "split" cuts the file into parts of N KiB (not MiB,
# to keep tests small) and prints wimlib-style progress; "verify" checks the parts join up.
import sys, os, re
cmd = sys.argv[1]
if cmd == "split":
    src, dest, n = sys.argv[2], sys.argv[3], int(sys.argv[4]) * 1024
    data = open(src, "rb").read()
    stem, ext = os.path.splitext(dest)
    for i in range(0, len(data), n):
        k = i // n + 1
        name = dest if k == 1 else f"{stem}{k}{ext}"
        open(name, "wb").write(data[i:i + n])
        print(f"\rSplitting WIM: {min(i + n, len(data)) // 1024} KiB of {len(data) // 1024} KiB written", end="", flush=True)
    print()
elif cmd == "verify":
    first = sys.argv[2]
    stem, ext = os.path.splitext(first)
    parts = [first] + sorted((os.path.join(os.path.dirname(first), f) for f in os.listdir(os.path.dirname(first))
              if re.fullmatch(re.escape(os.path.basename(stem)) + r"\d+" + re.escape(ext), f)),
             key=lambda p: int(re.sub(r"\D", "", os.path.basename(p))))
    data = b"".join(open(p, "rb").read() for p in parts)
    if os.environ.get("FAKE_WIM_EXPECT") and open(os.environ["FAKE_WIM_EXPECT"], "rb").read() != data:
        print("ERROR: parts don't match"); sys.exit(1)
    print("Verifying file data: 1 MiB of 1 MiB (100%) done")
else:
    sys.exit(2)
'''


@pytest.fixture
def fake_wimlib(tmp_path):
    from lin2win.core.wimlib import Wimlib
    p = tmp_path / "fake-wimlib-imagex"
    p.write_text(FAKE_WIMLIB)
    p.chmod(0o755)
    return Wimlib([sys.executable, str(p)], "system")
