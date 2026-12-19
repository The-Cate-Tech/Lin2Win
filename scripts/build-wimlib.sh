#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Build wimlib-imagex for the AppImage and tarball (decision D4): from wimlib's official git
# repository at a pinned tag, checked against its commit, linked statically so it is one file
# that needs nothing but the C library.
#   scripts/build-wimlib.sh PREFIX [SOURCES_OUT]
# Installs PREFIX/bin/wimlib-imagex and PREFIX/share/doc/wimlib/COPYING*. With SOURCES_OUT,
# also writes wimlib-VERSION-source.tar.gz there (the GPL asks for it beside the binary).
# Needs: git, gcc, make, autoconf, automake, libtool, pkg-config.
set -euo pipefail

WIMLIB_VERSION="1.14.5"
WIMLIB_TAG="v$WIMLIB_VERSION"
WIMLIB_COMMIT="cd5e231c348c255ae5088873b5a66ee0eb96fa07"
WIMLIB_GIT="https://github.com/ebiggers/wimlib.git"

prefix="$(mkdir -p "$1" && cd "$1" && pwd)"
sources="${2:-}"
work="$(mktemp -d -t lin2win-wimlib.XXXXXX)"
trap 'rm -rf "$work"' EXIT

git clone -q --depth 1 --branch "$WIMLIB_TAG" "$WIMLIB_GIT" "$work/wimlib" 2>/dev/null
got="$(git -C "$work/wimlib" rev-parse HEAD)"
[ "$got" = "$WIMLIB_COMMIT" ] || { echo "wimlib $WIMLIB_TAG is commit $got, expected $WIMLIB_COMMIT" >&2; exit 1; }
if [ -n "$sources" ]; then
    mkdir -p "$sources"
    git -C "$work/wimlib" archive --format=tar.gz --prefix="wimlib-$WIMLIB_VERSION/" \
        -o "$(cd "$sources" && pwd)/wimlib-$WIMLIB_VERSION-source.tar.gz" HEAD
fi
cd "$work/wimlib"
autoreconf -fi >/dev/null 2>&1
./configure --quiet --prefix="$work/inst" --disable-shared --enable-static \
    --without-ntfs-3g --without-fuse
make -s -j"$(nproc)" >/dev/null
make -s install >/dev/null
mkdir -p "$prefix/bin" "$prefix/share/doc/wimlib"
install -m 755 "$work/inst/bin/wimlib-imagex" "$prefix/bin/wimlib-imagex"
strip "$prefix/bin/wimlib-imagex" 2>/dev/null || true
cp COPYING* "$prefix/share/doc/wimlib/"
set -- "$prefix"/share/doc/wimlib/COPYING*
[ -e "$1" ] || { echo "wimlib's COPYING files are missing" >&2; exit 1; }
if grep -q libwim <<< "$(ldd "$prefix/bin/wimlib-imagex")"; then
    echo "wimlib-imagex is linked to a shared libwim; expected static" >&2; exit 1
fi
"$prefix/bin/wimlib-imagex" --version | head -1
