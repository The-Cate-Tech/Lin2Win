# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


def run(argv: list[str]) -> int:
    from PySide6.QtWidgets import QApplication

    from .. import __version__
    from ..core import samples
    from .window import MainWindow

    look, test = "modern", False
    it = iter(argv)
    for a in it:
        if a == "--look":
            look = next(it, "modern")
            if look not in ("modern", "crt"):
                sys.stderr.write(f"lin2win: no look called {look!r}; using modern\n")
                look = "modern"
        elif a == "--test-mode":
            test = True
    app = QApplication(sys.argv[:1])
    app.setApplicationName("lin2win")
    app.setApplicationVersion(__version__)
    # Wayland finds the window's icon by this name; a Flatpak's menu entry has its own.
    app.setDesktopFileName(os.environ.get("FLATPAK_ID") or "lin2win")
    if test:
        from ..core.backend import TestBackend
        root = Path(tempfile.mkdtemp(prefix="lin2win-test-"))
        backend = TestBackend(root / "drives")
        made = samples.make_all(root)
    else:
        from ..core.udisks import UDisksBackend
        backend, made = UDisksBackend(), None
    win = MainWindow(backend, look=look, test_mode=test, samples=made)
    win.show()
    code = app.exec()
    if win.running_jobs():
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    return code
