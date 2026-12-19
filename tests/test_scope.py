# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Lin2Win's promise (README, decision D1): the image goes on unchanged. Nothing in the app
bypasses Windows' hardware checks, adds answer files, or edits the image. These tests keep it so."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN = [r"LabConfig", r"Bypass(TPM|SecureBoot|RAM|CPU|NRO)", r"autounattend",
             r"unattend\.xml", r"oobe\\bypassnro", r"appraiserres", r"ei\.cfg", r"pid\.txt",
             r"export-image", r"wimlib-imagex.{0,20}(update|optimize|export|mount)"]


def test_no_image_tampering_in_the_app():
    for py in (ROOT / "lin2win").rglob("*.py"):
        text = py.read_text()
        for pat in FORBIDDEN:
            assert not re.search(pat, text, re.I), f"{py.name} mentions {pat}"


def test_wimlib_is_only_asked_to_split_and_verify():
    text = (ROOT / "lin2win" / "core" / "wimlib.py").read_text()
    used = set(re.findall(r'\["(\w+)", w\.path', text))
    assert used == {"split", "verify"}, used


def test_the_iso_is_mounted_read_only():
    text = (ROOT / "lin2win" / "core" / "udisks.py").read_text()
    assert "O_RDONLY" in text and "read_only=True" in text
