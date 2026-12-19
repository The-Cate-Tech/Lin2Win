# Third-party software

## Python libraries (installed by pip; inside the AppImage, tarball and Flatpak)

| Package | Version pinned in bundles | Licence | Where the licence was read |
|---|---|---|---|
| PySide6-Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (used under LGPL-3.0) | package metadata, qt.io |
| shiboken6 | 6.12.1 | same as PySide6 | package metadata |
| jeepney | 0.9.0 | MIT | package metadata (`License-Expression: MIT`) |

## Programs bundled in the AppImage, tarball and Flatpak

| Program | Version | Licence | Source |
|---|---|---|---|
| wimlib-imagex (wimlib) | 1.14.5, commit cd5e231c348c255ae5088873b5a66ee0eb96fa07 | GPL-3.0-or-later (library also LGPL-3.0-or-later) | https://wimlib.net, https://github.com/ebiggers/wimlib |
| CPython (AppImage, tarball) | 3.12.16, python-build-standalone 20261211 | PSF-2.0 and others | https://github.com/astral-sh/python-build-standalone |
| Qt 6 (inside PySide6) | 6.12.1 | LGPL-3.0-only, with third-party notices | https://download.qt.io |

## Used from the system, not shipped

| Program | Licence | What for |
|---|---|---|
| udisks2 | GPL-2.0-or-later | formatting, mounting, raw access (over D-Bus) |
| polkit | LGPL-2.0-or-later | asks for your password |
| Distrobox (optional, RHEL/Rocky source installs) | GPL-3.0-only | runs Fedora's wimlib-utils when there is no wimlib on the system |
