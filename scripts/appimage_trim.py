# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Remove what Lin2Win never loads from the AppDir (D12; taken from Phosphor Burn's D23).

    python3 appimage_trim.py APPDIR

Less inside means a smaller download, less code that could hold a bug, and fewer licences to
honour. What stays is worked out, not guessed: the Qt modules the app imports, the plugins a
Linux desktop needs to show a window (X11, Wayland, themes, input methods, icons), and every Qt
library those link to, followed through the ELF NEEDED entries. Then the build runs the app to
prove nothing it needs went missing.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

PY = "python3.12"
BINDINGS = {"QtCore", "QtGui", "QtWidgets"}  # what lin2win imports (Svg icons load as a plugin)
PLUGIN_DIRS = {"platforms", "platformthemes", "platforminputcontexts", "imageformats",
               "iconengines", "xcbglintegrations", "wayland-decoration-client",
               "wayland-graphics-integration-client", "wayland-shell-integration"}
DROP_PLUGINS = {  # inside the kept plugin folders: other display systems and formats not used
    "platforms": ("libqeglfs.so", "libqlinuxfb.so", "libqminimalegl.so", "libqvkkhrdisplay.so",
                  "libqvnc.so"),
    # the on-screen keyboard needs Qt Quick and a library the wheel doesn't even ship
    "platforminputcontexts": ("libqtvirtualkeyboardplugin.so",),
    "imageformats": ("libqpdf.so", "libqicns.so", "libqtga.so", "libqtiff.so", "libqwbmp.so",
                     "libqwebp.so"),
}
# Python modules compiled as separate files that the app never imports. The licences they
# carry (Tcl/Tk and X11 libraries, Berkeley DB, ncurses, libedit) go with them.
PY_EXT_DROP = ("_tkinter", "_dbm", "_curses", "_curses_panel", "readline", "_gdbm",
               "_test", "xxlimited", "_xxtestfuzz", "_ctypes_test")
PY_LIB_DROP = ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data",
               "turtle.py")


def needed(path: Path) -> list[str]:
    out = subprocess.run(["readelf", "-d", str(path)], capture_output=True, text=True,
                         check=False).stdout
    return [ln.split("[", 1)[1].split("]", 1)[0] for ln in out.splitlines() if "(NEEDED)" in ln]


def rm(p: Path) -> int:
    if p.is_symlink() or p.is_file():
        n = p.lstat().st_size
        p.unlink()
        return n
    if p.is_dir():
        n = sum(f.lstat().st_size for f in p.rglob("*") if f.is_file() or f.is_symlink())
        shutil.rmtree(p)
        return n
    return 0


def main(appdir: Path) -> int:
    py = appdir / "usr/python"
    lib = py / "lib" / PY
    sp = lib / "site-packages"
    ps = sp / "PySide6"
    qt = ps / "Qt"
    freed = 0

    # Python: unused stdlib parts, pip (nothing installs packages at run time), headers, docs.
    for name in PY_LIB_DROP:
        freed += rm(lib / name)
    for ext in PY_EXT_DROP:
        for f in (lib / "lib-dynload").glob(f"{ext}.cpython-*.so"):
            freed += rm(f)
    for d in sorted(py.glob("lib/itcl*")) + sorted(py.glob("lib/thread*")) + \
            sorted(py.glob("lib/tcl*")) + sorted(py.glob("lib/tk*")) + \
            sorted(py.glob("lib/libtcl*")) + sorted(py.glob("lib/libtk*")):
        freed += rm(d)
    for d in (py / "share", py / "include", py / "lib/pkgconfig"):
        freed += rm(d)
    for d in list(sp.glob("pip")) + list(sp.glob("pip-*.dist-info")):
        freed += rm(d)
    for f in (py / "bin").glob("pip*"):
        freed += rm(f)
    for f in (py / "bin").glob("idle*"):
        freed += rm(f)
    for f in (py / "bin").glob("pydoc*"):
        freed += rm(f)

    # PySide6: bindings not imported, and the developer tools.
    for so in ps.glob("Qt*.abi3.so"):
        if so.name.split(".")[0] not in BINDINGS:
            freed += rm(so)
            freed += rm(so.with_name(so.name.split(".")[0] + ".pyi"))
    for name in ("doc", "lib", "include", "typesystems", "glue", "scripts", "examples"):
        freed += rm(ps / name)
    for f in ps.glob("libpyside6qml*"):  # QML support; the app has no QML
        freed += rm(f)
    for f in ps.iterdir():  # stray executables (designer, uic, ...) at the top of PySide6
        if f.is_file() and f.suffix == "" and f.stat().st_mode & 0o111:
            freed += rm(f)
    for name in ("qml", "libexec", "metatypes", "resources", "translations"):
        freed += rm(qt / name)

    plugins = qt / "plugins"
    for folder in list(plugins.iterdir()):
        if folder.name not in PLUGIN_DIRS:
            freed += rm(folder)
    for sub, files in DROP_PLUGINS.items():
        for fname in files:
            freed += rm(plugins / sub / fname)

    # Keep exactly the Qt libraries the remaining code links to.
    roots = list(ps.glob("*.so*")) + list(plugins.rglob("*.so"))
    have = {p.name: p for p in (qt / "lib").iterdir()}
    keep: set[str] = set()
    todo = [r for r in roots if r.is_file()]
    while todo:
        for dep in needed(todo.pop()):
            if dep in have and dep not in keep:
                keep.add(dep)
                todo.append(have[dep].resolve())
    for name, p in have.items():
        real = p.resolve().name
        if name not in keep and real not in keep:
            freed += rm(p)
    print(f"trim: kept {len(keep)} Qt libraries, freed {freed / 2**20:.0f} MiB")
    print("trim: Qt libraries kept: " + " ".join(sorted(k.split(".so")[0] for k in keep)))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main(Path(sys.argv[1])))
