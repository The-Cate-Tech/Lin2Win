#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# For source installs on RHEL and Rocky 10, where no repository carries wimlib (decision D4).
# Makes a Distrobox container, lin2win-wimlib, from Fedora's toolbox image and installs Fedora's
# signed wimlib-utils package in it. Lin2Win finds the container and uses it by itself.
# Not needed with the AppImage, Flatpak or tarball: they carry wimlib.
#   bash scripts/setup-wimlib-distrobox.sh
# Remove it later with:  distrobox rm lin2win-wimlib
set -euo pipefail
name="lin2win-wimlib"
image="registry.fedoraproject.org/fedora-toolbox:latest"

if ! command -v distrobox >/dev/null; then
    echo "distrobox is missing. Install it with:  sudo dnf install distrobox" >&2
    exit 1
fi
names="$(distrobox list --no-color | awk -F'|' '{gsub(/ /,"",$2); print $2}')"
if grep -qx "$name" <<< "$names"; then
    echo "$name already exists."
else
    distrobox create --yes --name "$name" --image "$image"
fi
distrobox enter "$name" -- sudo dnf install -y wimlib-utils
distrobox enter "$name" -- wimlib-imagex --version | head -1
echo "Done. Lin2Win will use wimlib-imagex from the $name container."
