#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Wrap the portable tarball (from build-appimage.sh) as an .rpm, a .deb and an AUR PKGBUILD
# (decision D14). Same files in each, under /opt/lin2win.
#
#   scripts/build-packages.sh dist/lin2win-VERSION-x86_64.tar.gz [OUTPUT_FOLDER]
#
# Writes phosphor-lin2win-VERSION-1.x86_64.rpm, lin2win_VERSION_amd64.deb and PKGBUILD (version and
# checksum filled in). Needs rpmbuild (package rpm) and dpkg-deb.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARBALL="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
OUT="${2:-$(dirname "$TARBALL")}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/lin2win/__init__.py")"
case "$(basename "$TARBALL")" in
    "lin2win-$VERSION-x86_64.tar.gz") ;;
    *) echo "expected lin2win-$VERSION-x86_64.tar.gz, got $(basename "$TARBALL")" >&2; exit 1 ;;
esac
WORK="$(mktemp -d -t lin2win-pkg.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT
say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }

mkdir -p "$WORK/tree"
tar xzf "$TARBALL" -C "$WORK/tree"
[ -x "$WORK/tree/lin2win/lin2win" ] || { echo "the tarball has no lin2win/lin2win launcher" >&2; exit 1; }

say "rpm"
rpmbuild -bb --quiet \
    --define "_topdir $WORK/rpm" \
    --define "l2w_version $VERSION" \
    --define "l2w_tree $WORK/tree/lin2win" \
    --define "l2w_data $SRC/data" \
    "$SRC/packaging/rpm/lin2win.spec"
cp "$WORK/rpm/RPMS/x86_64/phosphor-lin2win-$VERSION-1.x86_64.rpm" "$OUT/"

say "deb"
ROOT="$WORK/deb"
mkdir -p "$ROOT/DEBIAN" "$ROOT/opt" "$ROOT/usr/bin" "$ROOT/usr/share/applications" \
         "$ROOT/usr/share/icons/hicolor/scalable/apps" "$ROOT/usr/share/icons/hicolor/256x256/apps" \
         "$ROOT/usr/share/icons/hicolor/48x48/apps" "$ROOT/usr/share/doc/lin2win"
cp -a "$WORK/tree/lin2win" "$ROOT/opt/lin2win"
ln -s /opt/lin2win/lin2win "$ROOT/usr/bin/lin2win"
sed 's|^Exec=.*|Exec=lin2win|' "$SRC/data/lin2win.desktop" > "$ROOT/usr/share/applications/lin2win.desktop"
install -m 644 "$SRC/data/lin2win.svg" "$ROOT/usr/share/icons/hicolor/scalable/apps/lin2win.svg"
install -m 644 "$SRC/data/lin2win-256.png" "$ROOT/usr/share/icons/hicolor/256x256/apps/lin2win.png"
install -m 644 "$SRC/data/lin2win-48.png" "$ROOT/usr/share/icons/hicolor/48x48/apps/lin2win.png"
{
    echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
    echo "Upstream-Name: Lin2Win"
    echo "Source: https://github.com/The-Cate-Tech/Lin2Win"
    echo
    echo "Files: *"
    echo "Copyright: 2026 Dennis Godowsky"
    echo "License: GPL-3.0-or-later"
    echo " Bundled components and their licences: /opt/lin2win/usr/share/doc/lin2win/"
    echo " The full GPL-3.0 text: /usr/share/common-licenses/GPL-3"
} > "$ROOT/usr/share/doc/lin2win/copyright"
size="$(du -sk --exclude=DEBIAN "$ROOT" | cut -f1)"
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$size/" "$SRC/packaging/deb/control.in" > "$ROOT/DEBIAN/control"
dpkg-deb --build --root-owner-group -Zxz "$ROOT" "$OUT/lin2win_${VERSION}_amd64.deb" >/dev/null

say "PKGBUILD (AUR: lin2win-bin)"
sha="$(sha256sum "$TARBALL" | cut -d' ' -f1)"
sed -e "s/@VERSION@/$VERSION/" -e "s/@SHA256@/$sha/" "$SRC/packaging/arch/PKGBUILD.in" > "$OUT/PKGBUILD"

ls -la "$OUT"/phosphor-lin2win-"$VERSION"-1.x86_64.rpm "$OUT"/lin2win_"$VERSION"_amd64.deb "$OUT/PKGBUILD"
