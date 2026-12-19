# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Check an image against the SHA-256 its publisher gives, before it goes anywhere.

Microsoft lists SHA-256 values on its download page; Linux distros publish SHA256SUMS files.
Accepts a bare hash, a `HASH  filename` line, a BSD `SHA256 (file) = HASH` line, or a whole
SHA256SUMS file (the line for this image's name is used).
"""

from __future__ import annotations

import re
from pathlib import Path

from .util import Lin2WinError

HEX = re.compile(r"\b([0-9a-fA-F]{64})\b")
BSD = re.compile(r"^SHA256 \((.+)\) = ([0-9a-fA-F]{64})$")


def expected_for(text: str, image_name: str) -> str:
    text = text.strip()
    if not text:
        raise Lin2WinError("No checksum given.")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    found: list[tuple[str, str]] = []   # (hash, filename or "")
    for ln in lines:
        m = BSD.match(ln)
        if m:
            found.append((m.group(2), m.group(1)))
            continue
        m = HEX.search(ln)
        if m:
            rest = (ln[:m.start()] + ln[m.end():]).strip().lstrip("*").strip()
            found.append((m.group(1), rest))
    if not found:
        raise Lin2WinError("That doesn't contain a SHA-256 (64 hexadecimal characters).")
    if len(found) == 1:
        return found[0][0].lower()
    name = Path(image_name).name
    for h, fn in found:
        if Path(fn.lstrip("*")).name == name:
            return h.lower()
    raise Lin2WinError(f"The checksum list has no line for {name}.")


def matches(actual: str, expected: str) -> bool:
    return actual.lower() == expected.lower()
