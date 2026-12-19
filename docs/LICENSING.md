# Licensing: what Lin2Win is, what it stands on

Written for 0.1.0 on 2026-12-17. A careful reading of each project's own licence, done in the
open so anyone can check it. It is not legal advice: nobody involved is a lawyer. It follows the
approach in Phosphor's and Phosphor Burn's `docs/LICENSING.md`.

## The decision

**Lin2Win is GPL-3.0-or-later.** Copyright (C) 2026 Dennis Godowsky, personally (not the LLC).
Every source file and script says so in its first lines, and `tests/test_licences.py` fails if
one doesn't.

Why:

1. **It matches its siblings.** Phosphor and Phosphor Burn are GPL-3.0-or-later, and Lin2Win
   shares their look and conventions.
2. **wimlib asks for it.** The AppImage, Flatpak and tarball carry wimlib-imagex, which is
   GPL-3.0-or-later. Shipping it beside a GPL-3.0 program is the simplest honest arrangement.
3. **A tool that erases drives should stay inspectable.** The GPL keeps it open; nobody can take
   it closed.
4. **"Or later"** lets it follow the FSF if a GPL-4 ever fixes something.

## What it stands on

| Part | Licence | How it's used |
|---|---|---|
| PySide6-Essentials, shiboken6 (Qt for Python) | LGPL-3.0-only (or GPL-2.0/3.0-only) | imported library, used under LGPL-3.0 |
| Qt 6 (inside the PySide6 wheel) | LGPL-3.0-only | shared libraries, replaceable |
| jeepney | MIT | imported library (D-Bus) |
| wimlib / wimlib-imagex | GPL-3.0-or-later; libwim is also LGPL-3.0-or-later | separate program, run as a subprocess; bundled in the AppImage, Flatpak and tarball |
| udisks2, polkit | GPL-2.0-or-later / LGPL-2.0-or-later | system services, talked to over D-Bus, not linked or shipped |
| CPython (AppImage and tarball) | PSF-2.0 and the licences of what is compiled in | interpreter, shipped with its notices |

No dependency is GPL-2.0-only (which can't join a GPL-3.0 program) and none is LGPL-2.1-only.
The allowlist in `tests/test_licences.py` is accordingly tighter than Phosphor Burn's.

## The bundles (AppImage, tarball, Flatpak)

Each ships copies of other people's code, which is distributing it. What each licence asks for,
and how it's met:

- **Qt, PySide6, shiboken6 (LGPL-3.0-only).** The LGPL-3.0 and GPL-3.0 texts ship. Qt's
  libraries are separate `.so` files loaded at run time, so anyone can replace them
  (`--appimage-extract`, or the unpacked tarball). The release's `SOURCES.txt` points to the
  exact Qt and PySide6 sources, and a written offer stands behind it for three years.
- **Third-party code inside Qt.** Notices come from Qt's own `qt_attribution.json` at the same
  version, as in Phosphor Burn.
- **wimlib (GPL-3.0-or-later).** Its `COPYING` files ship. Its complete source, the exact git
  commit the binary was built from, is inside the release's `-sources.tar`, as GPL-3.0 section 6
  asks for object code.
- **jeepney (MIT).** Its licence file ships.
- **CPython.** python-build-standalone's `PYTHON.json` lists every compiled-in module's
  licences; the build copies the texts for what stays after trimming.

The AppImage build (`scripts/build-appimage.sh`, adapted from Phosphor Burn's) removes what the
app never loads before writing notices, and fails if a notice it needs is missing. The Flatpak
gets the same texts in `/app/share/doc/lin2win/licenses`.

## What is not code

- **The icon** is original to the project. **The names** are in [TRADEMARKS.md](../TRADEMARKS.md).
- **Fonts:** none shipped.
- **Windows images** are never shipped, downloaded or modified by Lin2Win.

## Contributions

They come in under the same licence, signed off with the Developer Certificate of Origin
([CONTRIBUTING.md](../CONTRIBUTING.md)).

## Keeping it true

- A new dependency must pass `tests/test_licences.py` and be written up in THIRD-PARTY.md.
- A dependency that is GPL-2.0-only, proprietary, or has no licence in its metadata is refused.
- Re-read the licences before each release, and read the notices the build writes whenever a
  pinned version changes.
