# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The real backend: udisks2 over D-Bus (decision D3).

Formatting, raw writes and mounting are done by udisks2, which asks polkit, which asks the
person (usually for their password) the way GNOME Disks and KDE Partition Manager do. Lin2Win
never runs as root and ships no setuid helper. The D-Bus client is jeepney (pure Python, MIT),
chosen because it can pass file descriptors, which raw writes and loop mounts need.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import BinaryIO

from .backend import Backend, MountedImage, Target
from .drives import Drive, judge, system_swaps
from .util import Lin2WinError

UD = "org.freedesktop.UDisks2"
ROOT = "/org/freedesktop/UDisks2"
MANAGER = ROOT + "/Manager"
I_DRIVE = UD + ".Drive"
I_BLOCK = UD + ".Block"
I_PART = UD + ".Partition"
I_TABLE = UD + ".PartitionTable"
I_FS = UD + ".Filesystem"
I_LOOP = UD + ".Loop"
I_SWAP = UD + ".Swapspace"
MS_BASIC_DATA = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"   # GPT type for a FAT32 data partition
LONG = 900.0   # a polkit prompt waits for the person
FAT_MAX = 1024**4   # FAT32 stops at 2 TiB; on anything larger, use the first 1 TiB
LOGIN = "org.freedesktop.login1"


def in_flatpak() -> bool:
    return os.path.exists("/.flatpak-info")


def _is_busy(err: Exception) -> bool:
    """Worth another try: in use for a moment, or udisks2 lost a race with the kernel's news of
    its own change ("Timed out waiting for object", seen on Arch)."""
    text = str(err).lower()
    return "busy" in text or "timed out waiting for object" in text


def _s(value) -> str:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).rstrip(b"\0").decode("utf-8", "replace")
    return str(value)


def _prop(ifaces: dict, iface: str, name: str, default=None):
    props = ifaces.get(iface)
    if not props or name not in props:
        return default
    v = props[name]
    return v[1] if isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) else v


def _friendly(err) -> Lin2WinError:
    name = getattr(err, "name", "") or ""
    data = getattr(err, "data", ())
    detail = _s(data[0]) if data else str(err)
    if "NotAuthorizedCanObtain" in name or "authentication agent" in detail.lower():
        return Lin2WinError(
            "No password prompt could be shown: no polkit agent is running. GNOME, KDE Plasma, "
            "Cinnamon, XFCE and MATE start one by themselves. On a bare window manager (Hyprland, "
            "Sway, i3) start one first: hyprpolkitagent, polkit-gnome or lxqt-policykit. Over SSH, "
            "run the lin2win command with sudo. Nothing was changed by that step.")
    if "NotAuthorizedDismissed" in name:
        return Lin2WinError("The password prompt was cancelled. Nothing was changed by that step.")
    if "NotAuthorized" in name:
        return Lin2WinError("Permission was refused: the password was wrong, or this account "
                            "isn't allowed to manage drives. Nothing was changed by that step.")
    if "loop-control" in detail.lower() or "error creating loop device" in detail.lower():
        return Lin2WinError(
            "This system can't open ISO files right now: the kernel's loop module won't load. "
            "That usually means the kernel was updated and the PC hasn't been restarted since. "
            f"Restart it and try again. ({detail})")
    if "unknown filesystem type" in detail.lower() and "udf" in detail.lower():
        return Lin2WinError(
            "This system can't open UDF, the format Windows ISOs use: the kernel's udf module is "
            "missing or blocked (hardened systems often block it in /etc/modprobe.d). "
            f"({detail})")
    if "DeviceBusy" in name or "busy" in detail.lower():
        return Lin2WinError("The drive is busy. Close any window or terminal that has files open "
                            f"on it, then try again. ({detail})")
    return Lin2WinError(f"udisks2 said: {detail}")


# --- what the running system uses, read from /proc and /sys (no udisks needed) ------------------

def _unescape(s: str) -> str:
    return s.replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")


def system_mounts() -> dict[str, list[str]]:
    """{source device: [mount points]} from /proc/self/mountinfo."""
    out: dict[str, list[str]] = {}
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return out
    for ln in lines:
        left, _, right = ln.partition(" - ")
        f, r = left.split(), right.split()
        if len(f) >= 5 and len(r) >= 2:
            out.setdefault(_unescape(r[1]), []).append(_unescape(f[4]))
    return out


def descendants(dev: str) -> set[str]:
    """/dev paths of a disk, its partitions, and anything stacked on them (LUKS, LVM, RAID)."""
    name = Path(dev).name
    seen: set[str] = set()
    todo = [name]
    sysblock = Path("/sys/class/block")
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        base = sysblock / n
        try:
            for child in base.iterdir():
                if child.name.startswith(n) and (child / "partition").exists():
                    todo.append(child.name)
            for h in (base / "holders").iterdir():
                todo.append(h.name)
        except OSError:
            pass
    paths = set()
    for n in seen:
        paths.add(f"/dev/{n}")
        try:
            paths.add("/dev/mapper/" + (sysblock / n / "dm" / "name").read_text().strip())
        except OSError:
            pass
    return paths


class NotVisible(Lin2WinError):
    pass


class UDisksBackend(Backend):
    name = "udisks2"

    # --- D-Bus plumbing ------------------------------------------------------------------------

    def _conn(self):
        try:
            from jeepney.io.blocking import open_dbus_connection
            return open_dbus_connection(bus="SYSTEM", enable_fds=True)
        except Exception as e:  # no system bus (a container, a minimal server)
            raise Lin2WinError(f"Can't reach the system D-Bus to talk to udisks2 ({e}).") from e

    def _call(self, conn, path: str, iface: str, method: str, sig: str = "", body=(),
              timeout: float = 30.0):
        from jeepney import DBusAddress, new_method_call
        from jeepney.wrappers import DBusErrorResponse, unwrap_msg
        msg = new_method_call(DBusAddress(path, bus_name=UD, interface=iface), method, sig, body)
        try:
            return unwrap_msg(conn.send_and_get_reply(msg, timeout=timeout))
        except DBusErrorResponse as e:
            if "ServiceUnknown" in (e.name or ""):
                raise Lin2WinError("udisks2 isn't running. Install it (it is the udisks2 "
                                   "package on every distro) and try again.") from e
            raise _friendly(e) from e
        except TimeoutError as e:
            raise Lin2WinError(f"udisks2 didn't answer ({method}).") from e

    def _objects(self, conn) -> dict:
        (objs,) = self._call(conn, ROOT, "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        return objs

    @staticmethod
    def _opts(**kw) -> dict:
        sigs = {bool: "b", str: "s", int: "t"}
        return {k.replace("_", "-").replace("auth-", "auth."): (sigs[type(v)], v)
                for k, v in kw.items()}

    def _retry_busy(self, fn, tries: int = 8, wait: float = 0.75):
        """Desktops and file indexers grab a new volume for a moment. Wait them out."""
        for i in range(tries):
            try:
                return fn()
            except Lin2WinError as e:
                if not _is_busy(e) or i == tries - 1:
                    raise
                time.sleep(wait)

    def _unmount(self, conn, path: str, tries: int = 8) -> None:
        """Unmount every place this block device is mounted; fine if it isn't."""
        for _ in range(16):
            if not _prop(self._objects(conn).get(path, {}), I_FS, "MountPoints", []):
                return
            self._retry_busy(lambda: self._call(conn, path, I_FS, "Unmount", "a{sv}",
                                                (self._opts(),), timeout=LONG), tries)

    def check_can_format(self) -> None:
        """udisks2 makes FAT32 with mkfs.vfat (dosfstools), which some distros leave out.
        Found out before the drive is erased, not after."""
        with self._conn() as conn:
            ((ok, missing),) = self._call(conn, MANAGER, UD + ".Manager", "CanFormat", "s", ("vfat",))
        if not ok:
            raise Lin2WinError(
                f"This system has no {missing or 'mkfs.vfat'}, which makes FAT32. Install the "
                "dosfstools package and try again. Nothing was written.")

    def stay_awake(self):
        """Ask systemd not to suspend mid-write. Best effort: returns something to close()."""
        try:
            from jeepney import DBusAddress, new_method_call
            from jeepney.io.blocking import open_dbus_connection
            from jeepney.wrappers import unwrap_msg
            with open_dbus_connection(bus="SYSTEM", enable_fds=True) as conn:
                msg = new_method_call(
                    DBusAddress("/org/freedesktop/login1", bus_name=LOGIN, interface=LOGIN + ".Manager"),
                    "Inhibit", "ssss", ("sleep:idle:handle-lid-switch", "Lin2Win",
                                        "Writing a USB drive", "block"))
                (fd,) = unwrap_msg(conn.send_and_get_reply(msg, timeout=5))
            return os.fdopen(fd.to_raw_fd(), "rb", buffering=0)
        except Exception:   # no logind, or not allowed: writing still works
            return super().stay_awake()

    def _wait_iface(self, conn, path: str, iface: str, seconds: float = 15.0) -> dict:
        end = time.monotonic() + seconds
        while True:
            ifaces = self._objects(conn).get(path, {})
            if iface in ifaces:
                return ifaces
            if time.monotonic() > end:
                raise Lin2WinError(f"udisks2 didn't finish setting up {path.rsplit('/', 1)[-1]}.")
            time.sleep(0.3)

    # --- drives ----------------------------------------------------------------------------------

    def drives(self, image_size: int = 0) -> list[Drive]:
        with self._conn() as conn:
            objs = self._objects(conn)
        mounts, swaps = system_mounts(), system_swaps()
        whole: dict[str, tuple[str, dict]] = {}
        parts: dict[str, list[dict]] = {}
        for path, ifaces in objs.items():
            if I_BLOCK not in ifaces:
                continue
            drv = _prop(ifaces, I_BLOCK, "Drive", "/")
            if drv in ("/", ""):
                continue
            if I_PART in ifaces:
                parts.setdefault(drv, []).append(ifaces)
            else:
                whole[drv] = (path, ifaces)
        out = []
        for path, ifaces in objs.items():
            if I_DRIVE not in ifaces:
                continue
            g = lambda n, d=None: _prop(ifaces, I_DRIVE, n, d)  # noqa: E731
            block_path, bifaces = whole.get(path, ("", {}))
            dev = _s(_prop(bifaces, I_BLOCK, "Device", b"")) if bifaces else ""
            d = Drive(key=path, device=dev, model=_s(g("Model", "")), vendor=_s(g("Vendor", "")),
                      serial=_s(g("Serial", "")),
                      size=int(_prop(bifaces, I_BLOCK, "Size", 0) or 0) if bifaces else 0,
                      bus=_s(g("ConnectionBus", "")),
                      removable=bool(g("Removable", False) or g("MediaRemovable", False)),
                      optical=(bool(g("Optical", False)) or dev.startswith("/dev/sr")
                               or any(str(m).startswith("optical")
                                      for m in g("MediaCompatibility", []) or [])),
                      read_only=bool(_prop(bifaces, I_BLOCK, "ReadOnly", False)))
            devs = descendants(dev) if dev else set()
            for p in devs:
                d.mounts.extend(mounts.get(p, []))
                d.swap = d.swap or p in swaps
            # udisks' own view of mounts too: inside a Flatpak, /proc shows the sandbox's mounts,
            # not the host's.
            on_drive = {bp for bp, bi in objs.items() if I_BLOCK in bi and
                        (_prop(bi, I_BLOCK, "Drive", "/") == path or
                         _s(_prop(bi, I_BLOCK, "Device", b"")) in devs)}
            for bp, bi in objs.items():
                if I_BLOCK not in bi:
                    continue
                if bp in on_drive or _prop(bi, I_BLOCK, "CryptoBackingDevice", "/") in on_drive:
                    d.mounts.extend(_s(m) for m in _prop(bi, I_FS, "MountPoints", []) or [])
                    d.swap = d.swap or bool(_prop(bi, I_SWAP, "Active", False))
            d.mounts = sorted(set(d.mounts))
            for pi in sorted(parts.get(path, []), key=lambda i: _s(_prop(i, I_BLOCK, "Device", b""))):
                pdev = _s(_prop(pi, I_BLOCK, "Device", b""))
                label = _s(_prop(pi, I_BLOCK, "IdLabel", ""))
                fstype = _s(_prop(pi, I_BLOCK, "IdType", ""))
                d.partitions.append(f"{pdev} {label or '(no label)'} {fstype}".strip())
            out.append(judge(d, image_size))
        out.sort(key=lambda d: (not d.offered, d.device))
        return out

    def _blocks_of(self, conn, drive: Drive) -> tuple[str, list[str]]:
        """(whole-disk block path, [all block paths on the drive, partitions included])."""
        objs = self._objects(conn)
        if drive.key not in objs:
            raise Lin2WinError(f"{drive.name} is no longer connected.")
        whole, allb = "", []
        devs = descendants(drive.device) if drive.device else set()
        for path, ifaces in objs.items():
            if I_BLOCK not in ifaces:
                continue
            on_drive = _prop(ifaces, I_BLOCK, "Drive", "/") == drive.key
            dev = _s(_prop(ifaces, I_BLOCK, "Device", b""))
            if on_drive or dev in devs:
                allb.append(path)
                if on_drive and I_PART not in ifaces:
                    whole = path
        if not whole:
            raise Lin2WinError(f"{drive.name} has no media.")
        return whole, allb

    def release(self, drive: Drive, tries: int = 8) -> None:
        with self._conn() as conn:
            _, blocks = self._blocks_of(conn, drive)
            objs = self._objects(conn)
            # Stacked devices (an unlocked LUKS volume) first, then partitions.
            blocks.sort(key=lambda p: I_PART in objs.get(p, {}))
            for b in blocks:
                ifaces = objs.get(b, {})
                self._unmount(conn, b, tries)
                if I_SWAP in ifaces and _prop(ifaces, I_SWAP, "Active", False):
                    raise Lin2WinError(f"{drive.name} holds active swap; it can't be erased.")
                if UD + ".Encrypted" in ifaces and _prop(ifaces, UD + ".Encrypted", "CleartextDevice", "/") != "/":
                    self._call(conn, b, UD + ".Encrypted", "Lock", "a{sv}", (self._opts(),), timeout=LONG)

    # --- Windows: FAT32 target -------------------------------------------------------------------

    def _mount(self, conn, path: str) -> str:
        try:
            (mp,) = self._call(conn, path, I_FS, "Mount", "a{sv}", (self._opts(),), timeout=LONG)
            return self._visible(mp)
        except Lin2WinError:
            ifaces = self._objects(conn).get(path, {})
            mps = _prop(ifaces, I_FS, "MountPoints", [])
            if mps:  # the desktop mounted it first
                return self._visible(_s(mps[0]))
            raise

    @staticmethod
    def _visible(mp: str) -> str:
        """A Flatpak sees /run/media only if it existed when the app started, and udisks2 makes
        it at the first mount after boot. By now it exists, so starting again is enough."""
        if in_flatpak() and not os.path.isdir(mp):
            raise NotVisible(
                "The Flatpak sandbox can't see newly mounted drives yet. Close Lin2Win and open "
                "it again; this is only needed once after the PC starts.")
        return mp

    def prepare_fat32(self, drive: Drive, label: str) -> Target:
        self.release(drive)
        with self._conn() as conn:
            whole, _ = self._blocks_of(conn, drive)
            # No "tear-down" option: release() has unmounted and locked everything, and asking for
            # it makes udisks2 demand system administrator rights for every stick.
            self._retry_busy(lambda: self._call(conn, whole, I_BLOCK, "Format", "sa{sv}",
                                                ("gpt", self._opts()), timeout=LONG), tries=4)
            self._wait_iface(conn, whole, I_TABLE)
            (part,) = self._call(
                conn, whole, I_TABLE, "CreatePartitionAndFormat", "ttssa{sv}sa{sv}",
                (1024 * 1024, FAT_MAX if drive.size > FAT_MAX else 0, MS_BASIC_DATA, label, self._opts(), "vfat",
                 self._opts(label=label)), timeout=LONG)
            self._wait_iface(conn, part, I_FS)
            fstype = _s(_prop(self._objects(conn)[part], I_BLOCK, "IdType", ""))
            if fstype != "vfat":
                raise Lin2WinError(f"The new partition came out as {fstype or 'unknown'}, not FAT32.")
            root = self._mount(conn, part)
        return _UDisksTarget(self, part, root)

    # --- Windows: the ISO, loop-mounted read-only --------------------------------------------------

    def mount_image(self, path: str) -> MountedImage:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        try:
            with self._conn() as conn:
                (loop,) = self._call(conn, MANAGER, UD + ".Manager", "LoopSetup", "ha{sv}",
                                     (fd, self._opts(read_only=True)), timeout=LONG)
        finally:
            os.close(fd)

        def close():
            # Never fails the job: the ISO is read-only, and "autoclear" makes the loop device
            # go away by itself at the last unmount, even after a crash.
            for step in (lambda c: self._unmount(c, loop),
                         lambda c: self._call(c, loop, I_LOOP, "Delete", "a{sv}", (self._opts(),))):
                try:
                    with self._conn() as c:
                        if loop in self._objects(c):
                            step(c)
                except Lin2WinError:
                    pass

        try:
            with self._conn() as conn:
                self._wait_iface(conn, loop, I_FS, 20)
                root = self._mount(conn, loop)
                try:
                    self._call(conn, loop, I_LOOP, "SetAutoclear", "ba{sv}", (True, self._opts()))
                except Lin2WinError:
                    pass
        except Exception:
            close()
            raise
        return MountedImage(root, close)

    # --- raw -----------------------------------------------------------------------------------

    def open_raw(self, drive: Drive) -> BinaryIO:
        # One exclusive read-write handle for both the write and the read-back. If the drive were
        # closed in between, the desktop could mount the new partitions and change them (mounting
        # FAT32 sets a "dirty" bit), and a good stick would fail its check.
        def attempt():
            self.release(drive, tries=1)   # the retrying is done out here
            with self._conn() as conn:
                whole, _ = self._blocks_of(conn, drive)
                return self._call(conn, whole, I_BLOCK, "OpenDevice", "sa{sv}",
                                  ("rw", {"flags": ("i", os.O_EXCL | os.O_CLOEXEC)}), timeout=LONG)
        (fd,) = self._retry_busy(attempt)
        return os.fdopen(fd.to_raw_fd(), "r+b", buffering=0)

    def power_off(self, drive: Drive) -> None:
        def attempt():
            self.release(drive, tries=1)   # the retrying is done out here
            with self._conn() as conn:
                self._call(conn, drive.key, I_DRIVE, "PowerOff", "a{sv}", (self._opts(),), timeout=LONG)
        self._retry_busy(attempt)


class _UDisksTarget(Target):
    def __init__(self, backend: UDisksBackend, part: str, root: str):
        super().__init__(root)
        self.b, self.part = backend, part

    def remount(self) -> str:
        with self.b._conn() as conn:
            try:
                self.b._unmount(conn, self.part)
            except Lin2WinError as e:
                if not _is_busy(e):
                    raise
                return self.root   # someone is browsing it: the verify drops each file's cache
            self.root = self.b._mount(conn, self.part)
        return self.root

    def close(self) -> None:
        try:
            with self.b._conn() as conn:
                self.b._unmount(conn, self.part)
        except Lin2WinError:
            pass
