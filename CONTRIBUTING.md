# Contributing to Lin2Win

## Licence of what you send

Lin2Win is GPL-3.0-or-later. Anything you contribute comes in under the same licence. Add the
two-line header to any new source file (after the `#!` line in scripts):

```
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
```

## Sign off your commits (DCO)

Each commit carries a `Signed-off-by:` line (`git commit -s`). It means you agree to the
Developer Certificate of Origin: you wrote the change, or have the right to submit it under the
project's licence.

## The scope rule

Lin2Win puts images on USBs unchanged (decision D1). Changes that bypass Windows' requirements,
add answer files, or alter, re-export or recompress an image will not be merged, however they
are offered. `tests/test_scope.py` checks for the common ones.

## Dependencies

Only code with a licence compatible with GPL-3.0 (MIT, BSD, ISC, Apache-2.0, MPL-2.0,
LGPL-2.1-or-later or 3.0, GPL-3.0). `tests/test_licences.py` checks every installed dependency.
Add each new one to [THIRD-PARTY.md](THIRD-PARTY.md) and [docs/LICENSING.md](docs/LICENSING.md).
GPL-2.0-only and LGPL-2.1-only code is refused.

### The bundles' pins

What goes into the AppImage, tarball and Flatpak is pinned in
`packaging/bundle-requirements.txt` (with hashes), at the top of `scripts/build-appimage.sh`
(Python, Qt, wimlib) and in `packaging/flatpak/io.github.the_cate_tech.Lin2Win.yml`. Change a
version and its hash together everywhere it appears, build, and read the notices the build
writes before tagging.

GitHub Actions are pinned to full commit hashes with the version in a comment (decision D15).
Dependabot opens a pull request when one has a new release; check its release notes before
merging. A pull request that touches packaging runs the whole release build and the distro
installs, without publishing.

### Releasing

1. Change `__version__` in `lin2win/__init__.py`, add the version to the top of CHANGELOG.md and
   to `data/io.github.the_cate_tech.Lin2Win.metainfo.xml`.
2. Merge to `main`.
3. Tag it and push the tag: `git tag -a v0.1.1 -m "Lin2Win 0.1.1"` then `git push origin v0.1.1`.
   The release workflow refuses a tag that doesn't match `__version__` or has no CHANGELOG entry.

## Code that erases drives needs extra care

- Every destructive step goes through `core.writer`, after `_guard()` has checked the drive
  again. Don't add another path to `prepare_fat32` or `open_raw(write=True)`.
- Anything new that could erase or write a drive needs a test through `TestBackend`, including
  the case where it must refuse.
- Test on a stick you don't need before sending a change to the udisks2 backend.

## Tests

```
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
```
```
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

## AI-assisted work

This project is written with an AI programming assistant, and says so. If you use one, say so
in the commit with an `Assisted-by:` line, and make sure you understand and have tested what
you send. You answer for it, not the tool.

AI-assisted work is welcome when it says so: see [AI-POLICY.md](AI-POLICY.md).
