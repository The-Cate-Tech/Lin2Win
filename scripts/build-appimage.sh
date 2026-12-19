#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Build Lin2Win as one AppImage, and the same files as a portable tarball: its own Python, Qt,
# jeepney, wimlib-imagex and Lin2Win, for x86_64 Linux with glibc 2.34 or newer, installing
# nothing. Adapted from Phosphor Burn's build (its D23).
#
#   scripts/build-appimage.sh [OUTPUT_FOLDER]      (default: dist/ in the source folder)
#
# Writes:
#   Lin2Win-VERSION-x86_64.AppImage (+ .zsync)   the app in one file
#   lin2win-VERSION-x86_64.tar.gz                the same, as a folder: run lin2win/lin2win
#   Lin2Win-VERSION-sources.tar                  source of everything inside, as the GPL asks
#
# Everything that goes in is pinned and checked (D12):
#   CPython        python-build-standalone release PBS_RELEASE below, by SHA-256
#   PySide6, shiboken6, jeepney   packaging/bundle-requirements.txt, by SHA-256
#   wimlib         scripts/build-wimlib.sh: git tag checked against its commit
#   Qt's notices   Qt's own source at QT_VERSION, which must match the PySide6 that was installed
# Not inside: udisks2 and polkit, which belong to the system (D3).
#
# Needs: bash, curl, git, python3, tar with zstd, readelf (binutils), zsyncmake (zsync), gcc,
# make, autoconf, automake, libtool, pkg-config, ~2 GB. UPDATE_INFO="" builds without update
# information.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$SRC/dist}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

PY="3.12"
PY_FULL="3.12.16"
PBS_RELEASE="20261211"
PBS_SHA_INSTALL="cd959f38722c05b785b263c2514ef9fae32ee0f216de415986e673d6af73dda7"
PBS_SHA_FULL="92d5f5b5020b6e55685ed5893cd5d8701ee948a4da940cfaac7f9532214dd861"
QT_VERSION="6.12.1"
ARCH="x86_64"
NAME="Lin2Win"
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_RELEASE"
PBS_BASE="cpython-$PY_FULL+$PBS_RELEASE-$ARCH-unknown-linux-gnu"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/lin2win/__init__.py")"
UPDATE_INFO="${UPDATE_INFO-gh-releases-zsync|The-Cate-Tech|Lin2Win|latest|$NAME-*-$ARCH.AppImage.zsync}"
WORK="$(mktemp -d -t lin2win-appimage.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT
APPDIR="$WORK/$NAME.AppDir"
SOURCES="$WORK/$NAME-$VERSION-sources"

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
fetch() {  # fetch URL FILE SHA256: download unless given, then check the hash
    local url="$1" file="$2" sha="$3"
    [ -f "$file" ] || curl -fsSL --retry 3 -o "$file" "$url"
    echo "$sha  $file" | sha256sum -c --quiet - || { echo "checksum mismatch: $url" >&2; exit 1; }
}

say "Lin2Win $VERSION: CPython $PY_FULL (python-build-standalone $PBS_RELEASE)"
PA="${L2W_PYTHON_ARCHIVE:-$WORK/python.tar.gz}"
PF="${L2W_PYTHON_FULL_ARCHIVE:-$WORK/python-full.tar.zst}"
fetch "$PBS_URL/${PBS_BASE//+/%2B}-install_only.tar.gz" "$PA" "$PBS_SHA_INSTALL"
fetch "$PBS_URL/${PBS_BASE//+/%2B}-pgo%2Blto-full.tar.zst" "$PF" "$PBS_SHA_FULL"
mkdir -p "$APPDIR/usr" "$WORK/pbs" "$SOURCES"
tar xzf "$PA" -C "$APPDIR/usr"
tar --zstd -xf "$PF" -C "$WORK/pbs" python/PYTHON.json python/licenses
PYBIN="$APPDIR/usr/python/bin/python3"
rm -f "$APPDIR/usr/python/lib/python$PY/EXTERNALLY-MANAGED"
"$PYBIN" -I -c "import sys; assert sys.version.startswith('$PY_FULL'), sys.version"

say "PySide6, jeepney and Lin2Win (pinned, hash-checked)"
export PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
"$PYBIN" -I -m pip install --quiet --no-cache-dir --only-binary=:all: --require-hashes \
    -r "$SRC/packaging/bundle-requirements.txt"
"$PYBIN" -I -m pip install --quiet --no-cache-dir --no-deps "$SRC"
got_qt="$("$PYBIN" -I -c 'from PySide6.QtCore import qVersion; print(qVersion())')"
[ "$got_qt" = "$QT_VERSION" ] || { echo "PySide6 brought Qt $got_qt, QT_VERSION says $QT_VERSION" >&2; exit 1; }

say "wimlib-imagex (pinned commit, static)"
bash "$SRC/scripts/build-wimlib.sh" "$APPDIR/usr" "$SOURCES"

say "libxcb-cursor for Qt's X11 window"
QTLIB="$APPDIR/usr/python/lib/python$PY/site-packages/PySide6/Qt/lib"
cursor="" cursor_lic=""
for c in /usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0 /usr/lib64/libxcb-cursor.so.0 /usr/lib/libxcb-cursor.so.0; do
    if [ -e "$c" ]; then cursor="$c"; break; fi
done
for c in /usr/share/doc/libxcb-cursor0/copyright /usr/share/licenses/xcb-util-cursor/COPYING \
         /usr/share/licenses/xcb-util-cursor/LICENSE /usr/share/doc/xcb-util-cursor/COPYING; do
    if [ -f "$c" ]; then cursor_lic="$c"; break; fi
done
if [ -n "$cursor" ]; then
    [ -n "$cursor_lic" ] || { echo "found $cursor but not its licence file" >&2; exit 1; }
    cp -L "$cursor" "$QTLIB/libxcb-cursor.so.0"
elif [ -n "${REQUIRE_XCB_CURSOR:-}" ]; then
    echo "libxcb-cursor is not on this build machine (REQUIRE_XCB_CURSOR is set)" >&2; exit 1
else
    echo "WARNING: libxcb-cursor is not on this build machine; X11 users will need the system's" >&2
fi

say "Removing what the app never loads"
python3 "$SRC/scripts/appimage_trim.py" "$APPDIR"
find "$APPDIR/usr/python" -name __pycache__ -prune -exec rm -rf {} +
"$PYBIN" -I -m compileall -q -j 0 "$APPDIR/usr/python/lib/python$PY" >/dev/null 2>&1 || true

say "Qt's attributions at $QT_VERSION"
QTS="${QT_SRC_DIR:-$WORK/qt}"
for mod in qtbase qtsvg; do
    if [ ! -d "$QTS/$mod" ]; then
        git clone -q --depth 1 --branch "v$QT_VERSION" --filter=blob:none --sparse \
            "https://github.com/qt/$mod.git" "$QTS/$mod" 2>/dev/null
        git -C "$QTS/$mod" sparse-checkout set --no-cone '**/qt_attribution.json' \
            '**/3rdparty/**/LICENSE*' '**/3rdparty/**/COPYING*' '**/3rdparty/**/*LICENSE*' '/LICENSES/'
    fi
done

say "Licences and notices"
DOC="$APPDIR/usr/share/doc/lin2win"
mkdir -p "$DOC"
cp "$SRC/LICENSE" "$SRC/THIRD-PARTY.md" "$SRC/TRADEMARKS.md" "$DOC/"
cp "$SRC/LICENSE" "$APPDIR/LICENSE"
if [ -n "$cursor" ]; then
    mkdir -p "$DOC/licenses/libxcb-cursor"
    cp "$cursor_lic" "$DOC/licenses/libxcb-cursor/$(basename "$cursor_lic")"
fi
PBS_RELEASE="$PBS_RELEASE" python3 "$SRC/scripts/appimage_notices.py" "$APPDIR" "$DOC" "$WORK/pbs/python" "$QTS/qtbase" "$QTS/qtsvg"

cat > "$DOC/SOURCES.txt" <<EOT
Lin2Win $VERSION: where the source of everything in this AppImage and tarball is.

Lin2Win (GPL-3.0-or-later)
  $NAME-$VERSION-source.tar.gz in $NAME-$VERSION-sources.tar, published with this release at
  https://github.com/The-Cate-Tech/Lin2Win/releases/tag/v$VERSION
  and in git at https://github.com/The-Cate-Tech/Lin2Win (tag v$VERSION)

wimlib 1.14.5 (GPL-3.0-or-later), usr/bin/wimlib-imagex
  wimlib-1.14.5-source.tar.gz in the same sources archive (git commit
  cd5e231c348c255ae5088873b5a66ee0eb96fa07), and https://wimlib.net

jeepney 0.9.0 (MIT)
  https://pypi.org/project/jeepney/0.9.0/

Qt $QT_VERSION (LGPL-3.0-only): the qtbase and qtsvg modules
  https://download.qt.io/archive/qt/${QT_VERSION%.*}/$QT_VERSION/submodules/
  https://github.com/qt/qtbase/tree/v$QT_VERSION  and  https://github.com/qt/qtsvg/tree/v$QT_VERSION

Qt for Python $QT_VERSION: PySide6 and shiboken6 (LGPL-3.0-only)
  https://download.qt.io/official_releases/QtForPython/pyside6/
  https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v$QT_VERSION

ICU (Unicode-3.0), shipped inside the PySide6 wheel
  https://github.com/unicode-org/icu/releases

CPython $PY_FULL and the libraries compiled into it: python-build-standalone release $PBS_RELEASE
  https://github.com/astral-sh/python-build-standalone/releases/tag/$PBS_RELEASE

Written offer: for three years from the date of this release, Dennis Godowsky will provide the
complete corresponding source code of the GPL and LGPL parts above (wimlib, Qt, PySide6,
shiboken6), for no more than the cost of providing it, to anyone who asks by opening an issue at
https://github.com/The-Cate-Tech/Lin2Win/issues

Not inside, used from the system: udisks2, polkit.
EOT
cp "$DOC/SOURCES.txt" "$SOURCES/SOURCES.txt"
cp -R "$DOC/licenses" "$SOURCES/licenses"
if git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
    git -C "$SRC" archive --format=tar.gz --prefix="lin2win-$VERSION/" \
        -o "$SOURCES/$NAME-$VERSION-source.tar.gz" HEAD
else
    tar czf "$SOURCES/$NAME-$VERSION-source.tar.gz" -C "$(dirname "$SRC")" \
        --exclude=.venv --exclude=build --exclude=dist --exclude=__pycache__ \
        --transform "s,^$(basename "$SRC"),lin2win-$VERSION," "$(basename "$SRC")"
fi
[ ! -d "$APPDIR/usr/python/lib/python$PY/site-packages/pip" ] || { echo "pip was not removed" >&2; exit 1; }

say "Launcher, menu entry and icon"
cat > "$APPDIR/AppRun" <<'EOT'
#!/bin/sh
# Lin2Win's own Python, isolated from anything installed on this computer (-I). wimlib-imagex is
# in usr/bin beside it and is found there.
HERE="$(dirname "$(readlink -f "$0")")"
unset PYTHONHOME PYTHONPATH PYTHONSTARTUP
exec "$HERE/usr/python/bin/python3" -I -m lin2win "$@"
EOT
chmod 755 "$APPDIR/AppRun"
sed -e "s|^Exec=.*|Exec=lin2win|" "$SRC/data/lin2win.desktop" > "$APPDIR/lin2win.desktop"
echo "X-AppImage-Version=$VERSION" >> "$APPDIR/lin2win.desktop"
cp "$SRC/data/lin2win-256.png" "$APPDIR/lin2win.png"
ln -s lin2win.png "$APPDIR/.DirIcon"

say "Does the trimmed copy still work?"
"$APPDIR/AppRun" --version
"$APPDIR/usr/bin/wimlib-imagex" --version | head -1
QT_QPA_PLATFORM=offscreen "$APPDIR/usr/python/bin/python3" -I -c '
import sys, tempfile
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
app = QApplication(sys.argv[:1])
from lin2win.core import samples, wimlib
from lin2win.core.backend import TestBackend
from lin2win.ui.window import MainWindow, DATA_DIR
root = Path(tempfile.mkdtemp())
made = samples.make_all(root)
w = MainWindow(TestBackend(root / "drives"), test_mode=True, samples=made)
w._poll.stop(); w.show(); app.processEvents()
assert not QIcon(str(DATA_DIR / "lin2win.svg")).isNull(), "SVG icon support is missing"
found = wimlib.find()
assert found is not None and found.where == "bundled", found
print("window, SVG icon and bundled wimlib: ok")
' 2>&1 | grep -v "^QStandardPaths"

say "Portable tarball"
PORT="$WORK/port/lin2win"
mkdir -p "$PORT"
cp -a "$APPDIR/." "$PORT/"
mv "$PORT/AppRun" "$PORT/lin2win"
rm -f "$PORT/.DirIcon"
tar czf "$OUT/lin2win-$VERSION-$ARCH.tar.gz" -C "$WORK/port" lin2win

say "Packing the AppImage"
if [ -n "${APPIMAGETOOL:-}" ]; then
    cp "$APPIMAGETOOL" "$WORK/appimagetool"
else
    curl -fsSL --retry 3 -o "$WORK/appimagetool" "$TOOL_URL"
fi
chmod 755 "$WORK/appimagetool"
TARGET="$OUT/$NAME-$VERSION-$ARCH.AppImage"
UPD=()
if [ -n "$UPDATE_INFO" ]; then
    command -v zsyncmake >/dev/null || { echo "zsyncmake is missing (package zsync); or set UPDATE_INFO=\"\"" >&2; exit 1; }
    UPD=(-u "$UPDATE_INFO")
fi
( cd "$OUT" && APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$WORK/appimagetool" --no-appstream \
    "${UPD[@]}" --comp zstd "$APPDIR" "$TARGET" )
tar cf "$OUT/$NAME-$VERSION-sources.tar" -C "$WORK" "$NAME-$VERSION-sources"
say "Done: $TARGET ($(du -h "$TARGET" | cut -f1))"
