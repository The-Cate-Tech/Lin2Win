# Testing

How Lin2Win is tested and what still needs real hardware. The README's
"What is tested" section is the short version of this page.

## Run the tests

```sh
pip install -e ".[dev]"
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

`lin2win --test-mode` runs everything against files in a temporary folder,
with a pretend drive, so nothing real is ever written.

## On every push (GitHub, `.github/workflows/tests.yml`)

Ubuntu 22.04: the full test suite offscreen, plus `shellcheck` on
`scripts/*.sh`. Every release build is also installed on seven distro setups
and used there: version, bundled wimlib, sample Windows and Linux USBs on a
pretend drive, and the window (decision D16).

## The automated tests

| File | What it checks |
|---|---|
| `test_checksum.py` (2) | forms; errors |
| `test_cli.py` (3) | info and drives; write needs the flag and an offered drive; checksum |
| `test_drives.py` (3) | rules; udisks objects are read; polkit errors are explained |
| `test_iso.py` (9) | sample windows folder and hybrid; udf without partition table is windows; plain iso without partition table is refused; stray signature is not an mbr; disk image with gpt; editions from the wim header; scan finds the layout; big wim is split big esd is refused; missing efi is a problem |
| `test_licences.py` (4) | every dependency has an allowed licence; dependencies are written up; source files carry the spdx header; shell scripts carry the spdx header |
| `test_packaging.py` (6) | every action is pinned to a commit; workflows start read only; every distro family is installed and used; installer asks for files the release publishes; flatpak runtime is current; package templates |
| `test_scope.py` (3) | no image tampering in the app; wimlib is only asked to split and verify; the iso is mounted read only |
| `test_ui.py` (2) | window gets ready for windows and linux; confirm needs the tick |
| `test_writer.py` (11) | windows copies every file unchanged; windows splits a big wim and verifies the parts; big wim without wimlib stops before erasing; a swapped drive is never touched; too small and internal drives are refused; raw write and read back; raw verify catches a bad stick; windows verify catches a bad file; cancel before anything is written; unsupported is never raw written; labels |

The scope tests (`test_scope.py`) hold the line the README draws: Lin2Win
never alters a Windows image, only asks wimlib to split and verify, and
mounts the ISO read-only.

## In virtual machines (decision D18)

`tests/vm/run.sh` does, on Rocky Linux 10, CentOS Stream 10, Debian 13 and Arch, and
with the Flatpak on Rocky, what a person would: install, pick, write, cancel, pull off.
The stick is emulated; udisks2, polkit, SELinux and the kernel are real. The result has
to boot a UEFI PC. To run one yourself (about five minutes with KVM), build the
downloads into `dist` first, then:

```sh
tests/vm/images.sh img /opt/lin2win/usr/bin/wimlib-imagex
tests/vm/run.sh rocky10 https://dl.rockylinux.org/pub/rocky/10/images/x86_64/Rocky-10-GenericCloud-Base.latest.x86_64.qcow2 rpm dist img
```

## Not tested yet

**No real USB stick with a real Windows ISO is recorded here yet.** Until one is, try
it on a stick you don't need. Secure Boot and Windows Setup itself are also untested.

## By hand, before a release (on Petra)

1. A real Windows 11 ISO to a spare 16 GB+ stick: wait for **Verified**, then
   boot a test PC (or VM with USB passthrough) from it to the installer.
2. A real Linux live ISO (Rocky) the same way; it boots.
3. A stick that's too small, and an internal drive, are both refused.
4. Unplug and swap the stick between choosing and writing: the swap is noticed
   and nothing is written.
5. Record drive, stick, ISO and result in this file.
