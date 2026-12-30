# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The release machinery stays tight (D12, D14, D15, D16)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WF = ROOT / ".github" / "workflows"


def test_every_action_is_pinned_to_a_commit():
    for f in WF.glob("*.yml"):
        for line in f.read_text().splitlines():
            m = re.search(r"uses:\s*(\S+)", line)
            if m:
                assert re.fullmatch(r"actions/[\w-]+@[0-9a-f]{40}", m.group(1)), f"{f.name}: {line.strip()}"


def test_workflows_start_read_only():
    for f in WF.glob("*.yml"):
        assert yaml.safe_load(f.read_text())["permissions"] == {"contents": "read"}, f.name


def test_every_distro_family_is_installed_and_used():
    jobs = yaml.safe_load((WF / "release.yml").read_text())["jobs"]
    images = {m["image"].split(":")[0] for m in jobs["distros"]["strategy"]["matrix"]["include"]}
    for want in ("rockylinux/rockylinux", "fedora", "opensuse/tumbleweed", "debian", "ubuntu", "archlinux"):
        assert want in images
    assert set(jobs["publish"]["needs"]) == {"build", "flatpak", "distros", "vm"}
    assert jobs["publish"]["if"] == "github.event_name != 'pull_request'"


def test_installer_asks_for_files_the_release_publishes():
    published = (WF / "release.yml").read_text()
    for name in re.findall(r"fetch (\S+)", (ROOT / "scripts" / "install.sh").read_text()):
        if name in ("FILE:",):
            continue
        assert f"dist/{name}" in published, name


def test_flatpak_runtime_is_current():
    m = yaml.safe_load((ROOT / "packaging/flatpak/io.github.the_cate_tech.Lin2Win.yml").read_text())
    year, month = (int(x) for x in m["runtime-version"].split("."))
    assert (year, month) >= (25, 8)


def test_package_templates():
    spec = (ROOT / "packaging/rpm/lin2win.spec").read_text()
    assert "Requires:       udisks2" in spec and "AutoReqProv:    no" in spec
    for name in re.findall(r"%\{l2w_data\}/(\S+)", spec):
        assert (ROOT / "data" / name).is_file(), name
    control = (ROOT / "packaging/deb/control.in").read_text()
    assert "Depends: udisks2" in control and "@VERSION@" in control
    pkgbuild = (ROOT / "packaging/arch/PKGBUILD.in").read_text()
    assert "@VERSION@" in pkgbuild and "@SHA256@" in pkgbuild and "udisks2" in pkgbuild


def test_vms_cover_the_main_targets_and_packages_bring_dosfstools():
    vm = yaml.safe_load((WF / "release.yml").read_text())["jobs"]["vm"]["strategy"]["matrix"]["include"]
    assert {m["name"] for m in vm} >= {"rocky10", "centos-stream10", "debian13", "arch", "rocky10-flatpak"}
    for f in ("rpm/lin2win.spec", "deb/control.in", "arch/PKGBUILD.in"):
        assert "dosfstools" in (ROOT / "packaging" / f).read_text(), f
