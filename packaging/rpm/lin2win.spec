# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
#
# Lin2Win as an .rpm for Rocky, RHEL, Alma, Fedora and openSUSE (decision D14). It holds the same
# self-contained build as the portable tarball (its own Python, Qt and wimlib) under /opt/lin2win,
# so it needs nothing from EPEL or RPM Fusion, and asks the system only for udisks2 and the
# graphics libraries every desktop has. Built by scripts/build-packages.sh; not for rpmbuild by hand.

%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none

Name:           phosphor-lin2win
Version:        %{l2w_version}
Release:        1
Summary:        Create bootable install USBs
License:        GPL-3.0-or-later AND LGPL-3.0-only AND MIT AND PSF-2.0
URL:            https://github.com/The-Cate-Tech/Lin2Win
BuildArch:      x86_64
AutoReqProv:    no
# Called lin2win up to 0.1.1. Every Phosphor package starts with phosphor- so one search finds them all.
Provides:       lin2win = %{version}-%{release}
Obsoletes:      lin2win < 0.1.2
Requires:       udisks2
Requires:       dosfstools
Requires:       libEGL.so.1()(64bit)
Requires:       libGL.so.1()(64bit)
Requires:       libfontconfig.so.1()(64bit)
Requires:       libfreetype.so.6()(64bit)
Requires:       libglib-2.0.so.0()(64bit)
Requires:       libgthread-2.0.so.0()(64bit)
Requires:       libxkbcommon.so.0()(64bit)
Requires:       libdbus-1.so.3()(64bit)
Recommends:     libxkbcommon-x11.so.0()(64bit)
Recommends:     libxcb-cursor.so.0()(64bit)
Recommends:     libwayland-client.so.0()(64bit)

%description
Phosphor Lin2Win turns a Windows ISO from Microsoft into a bootable UEFI install USB on Linux, and writes
Linux live ISOs too. Windows files are copied onto FAT32 unchanged; an install.wim over 4 GiB is
split into .swm parts, the method Microsoft documents. Nothing is bypassed or added. Every USB is
read back and checked. Only USB drives are offered, and Lin2Win never runs as root: udisks2 and
polkit do the privileged steps.

%install
mkdir -p %{buildroot}/opt/lin2win %{buildroot}%{_bindir} %{buildroot}%{_datadir}/applications \
         %{buildroot}%{_datadir}/icons/hicolor/scalable/apps \
         %{buildroot}%{_datadir}/icons/hicolor/256x256/apps \
         %{buildroot}%{_datadir}/icons/hicolor/128x128/apps %{buildroot}%{_datadir}/metainfo \
         %{buildroot}%{_datadir}/icons/hicolor/48x48/apps
cp -a %{l2w_tree}/. %{buildroot}/opt/lin2win/
ln -s /opt/lin2win/lin2win %{buildroot}%{_bindir}/lin2win
sed 's|^Exec=.*|Exec=lin2win|' %{l2w_data}/lin2win.desktop > %{buildroot}%{_datadir}/applications/lin2win.desktop
install -m 644 %{l2w_data}/lin2win.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/lin2win.svg
install -m 644 %{l2w_data}/lin2win-256.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/lin2win.png
install -m 644 %{l2w_data}/lin2win-128.png %{buildroot}%{_datadir}/icons/hicolor/128x128/apps/lin2win.png
install -m 644 %{l2w_data}/lin2win-48.png %{buildroot}%{_datadir}/icons/hicolor/48x48/apps/lin2win.png

# What GNOME Software and KDE Discover show. The RPM's desktop file is called lin2win.desktop.
sed 's|io.github.the_cate_tech.Lin2Win.desktop|lin2win.desktop|' %{l2w_data}/io.github.the_cate_tech.Lin2Win.metainfo.xml > %{buildroot}%{_datadir}/metainfo/io.github.the_cate_tech.Lin2Win.metainfo.xml

%files
%{_datadir}/metainfo/io.github.the_cate_tech.Lin2Win.metainfo.xml
%{_datadir}/icons/hicolor/128x128/apps/lin2win.png
/opt/lin2win
%{_bindir}/lin2win
%{_datadir}/applications/lin2win.desktop
%{_datadir}/icons/hicolor/scalable/apps/lin2win.svg
%{_datadir}/icons/hicolor/256x256/apps/lin2win.png
%{_datadir}/icons/hicolor/48x48/apps/lin2win.png
