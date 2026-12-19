# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""`lin2win` opens the window; `lin2win info|drives|checksum|write` is the command line."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--version"]:
        from . import __version__
        print(f"lin2win {__version__}")
        return 0
    if not argv or argv[0] in ("--look", "--test-mode"):
        from .ui.app import run
        return run(argv)
    from .cli import main as cli_main
    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
