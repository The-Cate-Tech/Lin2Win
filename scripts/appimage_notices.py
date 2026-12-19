# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Write the licence notices for everything inside the AppImage and tarball (D12).

Run by scripts/build-appimage.sh after the AppDir is trimmed. It fails, and so fails the build,
if a notice it needs is missing: an AppImage without its notices is not shipped.

    python3 appimage_notices.py APPDIR DOC_DIR PBS_DIR QT_SRC [QT_SRC...]

APPDIR   the AppDir, already trimmed (so only what ships is looked at)
DOC_DIR  where the notices go (usr/share/doc/lin2win)
PBS_DIR  the "python" folder of python-build-standalone's full archive for the same build:
         PYTHON.json and licenses/
QT_SRC   Qt source checkouts (qtbase, qtsvg) at the version PySide6 was built from; only the
         qt_attribution.json files and LICENSES/ are needed
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

PY = "python3.12"

# Qt source folders whose third-party code is not in the libraries shipped here: tests, other
# platforms, build tools.
QT_SKIP = re.compile(r"/(tests|examples|util|testlib|testinternal|android|wasm|wintab|cocoa|"
                     r"D3D12MemoryAllocator|gradle|cmake)/|^cmake/")


def die(msg: str) -> None:
    print(f"notices: {msg}", file=sys.stderr)
    raise SystemExit(1)


def copy(src: Path, dest: Path) -> None:
    if not src.is_file():
        die(f"missing licence file {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def python_notices(appdir: Path, pbs: Path, out: Path) -> list[str]:
    """CPython and the libraries python-build-standalone compiled into it, for the parts that
    are still in the AppDir after trimming."""
    info = json.loads((pbs / "PYTHON.json").read_text())
    dyn = appdir / "usr/python/lib" / PY / "lib-dynload"
    shipped_so = {p.name.split(".")[0] for p in dyn.glob("*.so")}
    paths: set[str] = {info["license_path"]}
    tag = os.environ.get("PBS_RELEASE", "")
    if not tag:
        die("PBS_RELEASE (the python-build-standalone release) is not set")
    names = [f"CPython {info['python_version']} ({' / '.join(info['licenses'])}), "
             f"python-build-standalone release {tag}"]
    for ext, variants in sorted(info["build_info"]["extensions"].items()):
        v = variants[0]
        built_in = v.get("in_core") or not v.get("shared_lib")
        if not built_in and ext not in shipped_so:
            continue  # removed when the AppDir was trimmed
        for lp in v.get("license_paths") or []:
            paths.add(lp)
        if v.get("licenses"):
            names.append(f"{ext}: {', '.join(v['licenses'])}")
    for lp in sorted(paths):
        copy(pbs / lp, out / "python" / Path(lp).name)
    return names


def qt_attributions(srcs: list[Path], out: Path) -> list[dict]:
    entries: list[dict] = []
    for src in srcs:
        for f in sorted(src.rglob("qt_attribution.json")):
            rel = f.relative_to(src).as_posix()
            if QT_SKIP.search("/" + rel):
                continue
            data = json.loads(f.read_text(encoding="utf-8"), strict=False)
            for e in data if isinstance(data, list) else [data]:
                lic_files = e.get("LicenseFiles") or ([e["LicenseFile"]] if e.get("LicenseFile") else [])
                texts = []
                for lf in lic_files:
                    p = f.parent / lf
                    if p.is_file():
                        texts.append(p.read_text(encoding="utf-8", errors="replace"))
                ids = re.findall(r"[A-Za-z0-9.+-]+(?:-[A-Za-z0-9.+-]+)*", e.get("LicenseId", ""))
                for i in ids:
                    if i in ("AND", "OR", "WITH"):
                        continue
                    lp = src / "LICENSES" / f"{i}.txt"
                    if lp.is_file():
                        copy(lp, out / "qt" / "LICENSES" / lp.name)
                entries.append({"module": src.name, "path": rel, "name": e.get("Name", e.get("Id")),
                                "version": e.get("Version", ""), "license": e.get("LicenseId", ""),
                                "copyright": e.get("Copyright", ""), "texts": texts})
    if not entries:
        die("no qt_attribution.json found: is the Qt source checkout there?")
    return entries


def main(argv: list[str]) -> int:
    if len(argv) < 5:
        die(__doc__ or "usage")
    appdir, doc, pbs = Path(argv[1]), Path(argv[2]), Path(argv[3])
    qt_srcs = [Path(a) for a in argv[4:]]
    out = doc / "licenses"
    out.mkdir(parents=True, exist_ok=True)

    py = python_notices(appdir, pbs, out)

    # Qt and PySide6 are used under LGPL-3.0-only, which also needs the GPL-3.0 text.
    copy(qt_srcs[0] / "LICENSES" / "LGPL-3.0-only.txt", out / "LGPL-3.0-only.txt")
    copy(qt_srcs[0] / "LICENSES" / "GPL-3.0-only.txt", out / "GPL-3.0-only.txt")
    qt = qt_attributions(qt_srcs, out)
    with (out / "qt" / "ATTRIBUTIONS.txt").open("w", encoding="utf-8") as fh:
        fh.write("Third-party code in Qt (qtbase, qtsvg) at the version the Qt libraries in this\n"
                 "AppImage were built from, as Qt itself records it in its qt_attribution.json\n"
                 "files. Folders plainly used only in tests, tools or on other systems are left\n"
                 "out; a few entries that are not compiled into the Linux libraries may remain.\n"
                 "Licence texts by SPDX id are in LICENSES/.\n\n")
        for e in sorted(qt, key=lambda x: x["name"].lower()):
            cr = e["copyright"]
            cr = "\n".join(cr) if isinstance(cr, list) else cr
            fh.write(f"== {e['name']} {e['version']}  ({e['license']})\n   from {e['module']}/{e['path']}\n")
            if cr:
                fh.write("".join(f"   {line}\n" for line in cr.strip().splitlines()))
            for t in e["texts"]:
                fh.write("\n" + t.strip() + "\n")
            fh.write("\n")

    sp = appdir / "usr/python/lib" / PY / "site-packages"
    # jeepney (MIT), from its installed metadata.
    jl = sorted(sp.glob("jeepney-*.dist-info/licenses/LICENSE*")) or \
        sorted(sp.glob("jeepney-*.dist-info/LICENSE*"))
    if not jl:
        die("jeepney's licence (MIT) is not in its dist-info")
    copy(jl[0], out / "jeepney" / "LICENSE-MIT.txt")
    # wimlib (GPL-3.0-or-later), from its source at the pinned commit (scripts/build-wimlib.sh).
    wl = sorted((appdir / "usr/share/doc/wimlib").glob("COPYING*"))
    if not wl:
        die("wimlib's COPYING files are not in usr/share/doc/wimlib")
    for f in wl:
        copy(f, out / "wimlib" / f.name)

    if (sp / "PySide6/Qt/lib/libxcb-cursor.so.0").exists() and not (out / "libxcb-cursor").is_dir():
        die("libxcb-cursor is bundled but its licence was not copied")

    # ICU, shipped by PySide6 as libicu*.so: Unicode-3.0.
    if list(sp.glob("PySide6/Qt/lib/libicu*")):
        copy(qt_srcs[0] / "LICENSES" / "Unicode-3.0.txt", out / "icu" / "Unicode-3.0.txt")

    (out / "README.txt").write_text(
        "Licences of everything inside this AppImage\n"
        "===========================================\n\n"
        "Lin2Win: GPL-3.0-or-later, ../LICENSE\n\n"
        "Qt 6 and Qt for Python (PySide6, shiboken6): LGPL-3.0-only, LGPL-3.0-only.txt with\n"
        "GPL-3.0-only.txt. Third-party code inside Qt: qt/ATTRIBUTIONS.txt, texts in qt/LICENSES/.\n"
        "Qt's libraries are separate .so files under usr/python/lib/" + PY + "/site-packages/\n"
        "PySide6/Qt/lib. To use your own build of Qt, run the AppImage with --appimage-extract and\n"
        "replace them.\n\n"
        "ICU (libicu*.so, shipped with PySide6): Unicode-3.0, icu/Unicode-3.0.txt\n\n"
        + ("libxcb-cursor (beside Qt's libraries, for X11): MIT, libxcb-cursor/\n\n"
           if (out / "libxcb-cursor").is_dir() else "") +
        "jeepney: MIT, jeepney/LICENSE-MIT.txt\n\n"
        "wimlib (usr/bin/wimlib-imagex): GPL-3.0-or-later, wimlib/ (its source is in the\n"
        "release's sources archive)\n\n"
        "CPython and the libraries compiled into it (python-build-standalone): texts in python/\n"
        + "".join(f"  {n}\n" for n in py)
        + "\nWhere to get the source of all of it: ../SOURCES.txt\n", encoding="utf-8")
    print(f"notices: {len(qt)} Qt attributions, {len(py)} Python parts, written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
