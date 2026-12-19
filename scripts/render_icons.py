# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Render data/lin2win.svg to the PNG sizes menus and the AppImage use, and copy the SVG into
the package (so the window can show it). Run after changing the SVG:
    QT_QPA_PLATFORM=offscreen python3 scripts/render_icons.py
"""

import shutil
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
app = QGuiApplication(sys.argv[:1])
svg = ROOT / "data" / "lin2win.svg"
r = QSvgRenderer(str(svg))
assert r.isValid(), "the SVG doesn't parse"
for size in (48, 128, 256, 512):
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p)
    p.end()
    img.save(str(ROOT / "data" / f"lin2win-{size}.png"))
shutil.copy(svg, ROOT / "lin2win" / "data" / "lin2win.svg")
print("icons written")
