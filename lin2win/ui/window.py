# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The window: pick an image, pick a USB drive, write, and see that it was checked."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QProgressBar, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from .. import __version__
from ..core import checksum, iso
from ..core import wimlib as wl
from ..core.backend import Backend
from ..core.drives import Drive, judge
from ..core.util import Lin2WinError, Rate, human, human_gib, sha256_file
from ..core.writer import SLACK, plan_windows, sanitize_label, write_raw, write_windows
from .theme import stylesheet
from .workers import Job

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BYLINE = "By Dennis Godowsky, a.k.a. Cate-Tech"


def card(step: str, title: str) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    head = QHBoxLayout()
    s = QLabel(step)
    s.setObjectName("step")
    t = QLabel(title)
    t.setObjectName("h")
    head.addWidget(s)
    head.addWidget(t)
    head.addStretch(1)
    lay.addLayout(head)
    return f, lay


def dim(text: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("dim")
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lab


class MainWindow(QMainWindow):
    def __init__(self, backend: Backend, look: str = "modern", test_mode: bool = False,
                 samples: tuple[Path, Path] | None = None):
        super().__init__()
        self.backend = backend
        self.test_mode = test_mode
        self.samples = samples
        self.image: iso.ImageInfo | None = None
        self.tree: iso.WindowsTree | None = None
        self.plan_error = ""
        self.planning = False
        self.wimlib: wl.Wimlib | None = None
        self.wimlib_checked = False
        self.drive_list: list[Drive] = []
        self.drive_error = ""
        self.job: Job | None = None
        self.jobs: set[Job] = set()          # every thread still running, so none outlives us
        self.poll_job: Job | None = None
        self.notice: tuple[str, str] | None = None   # a result that stays until you do something
        self._seen: set[str] = set()         # drives offered at the last look
        self.rate = Rate()
        self.setWindowTitle("Phosphor Lin2Win")
        icon = DATA_DIR / "lin2win.svg"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.setStyleSheet(stylesheet(look))
        self.resize(780, 740)
        self.setMinimumSize(560, 420)
        self._build()
        self._poll = QTimer(self)
        self._poll.timeout.connect(self.poll_drives)
        self._poll.start(3000)
        self.refresh_drives()
        self.update_state()

    # --- layout -------------------------------------------------------------------------------

    def _build(self) -> None:
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 16, 18, 10)
        outer.setSpacing(12)
        self.setCentralWidget(root)
        lay = outer

        head = QHBoxLayout()
        title = QLabel("Phosphor Lin2Win")
        title.setObjectName("title")
        sub = dim("Windows and Linux install USBs, made on Linux. Images are written unchanged.")
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(title)
        col.addWidget(sub)
        head.addLayout(col, 1)
        if self.test_mode:
            badge = QLabel("TEST MODE: no real drive is touched")
            badge.setObjectName("badge")
            head.addWidget(badge, 0, Qt.AlignTop)
        lay.addLayout(head)

        # The cards scroll on a small screen; the status, progress and buttons below never do.
        inner = QWidget()
        inner.setObjectName("cards")
        inner.setStyleSheet("QWidget#cards { background: transparent; }")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.scroll.viewport().setStyleSheet("background: transparent;")
        self.scroll.setWidget(inner)
        outer.addWidget(self.scroll, 1)

        # 1. image
        c, cl = card("1", "Image")
        row = QHBoxLayout()
        self.pick_btn = QPushButton("Choose ISO…")
        self.pick_btn.clicked.connect(self.choose_image)
        row.addWidget(self.pick_btn)
        if self.test_mode:
            self.folder_btn = QPushButton("Sample Windows ISO")
            self.folder_btn.setToolTip("A folder laid out like a Windows 11 ISO, with tiny files")
            self.folder_btn.clicked.connect(lambda: self.set_image(str(self.samples[0])))
            self.linux_btn = QPushButton("Sample Linux ISO")
            self.linux_btn.clicked.connect(lambda: self.set_image(str(self.samples[1])))
            row.addWidget(self.folder_btn)
            row.addWidget(self.linux_btn)
        self.path_lbl = dim("No image chosen.")
        row.addWidget(self.path_lbl, 1)
        cl.addLayout(row)
        self.kind_lbl = QLabel("")
        self.kind_lbl.setObjectName("kind")
        self.kind_lbl.setWordWrap(True)
        cl.addWidget(self.kind_lbl)
        self.detail_lbl = dim()
        cl.addWidget(self.detail_lbl)
        srow = QHBoxLayout()
        self.sum_edit = QLineEdit()
        self.sum_edit.setPlaceholderText("Expected SHA-256 (optional): paste the hash or a SHA256SUMS line")
        self.sum_edit.textChanged.connect(self._touched)
        self.sum_btn = QPushButton("Load SHA256SUMS…")
        self.sum_btn.clicked.connect(self.load_sums)
        srow.addWidget(self.sum_edit, 1)
        srow.addWidget(self.sum_btn)
        cl.addLayout(srow)
        lay.addWidget(c)

        # 2. drive
        c, cl = card("2", "USB drive")
        row = QHBoxLayout()
        self.drive_box = QComboBox()
        self.drive_box.setPlaceholderText("Choose a USB drive")
        self.drive_box.currentIndexChanged.connect(self._touched)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.poll_drives)
        row.addWidget(self.drive_box, 1)
        row.addWidget(self.refresh_btn)
        cl.addLayout(row)
        self.drive_detail = dim()
        cl.addWidget(self.drive_detail)
        self.hidden_lbl = dim()
        cl.addWidget(self.hidden_lbl)
        lay.addWidget(c)

        # 3. options
        c, cl = card("3", "Options")
        row = QHBoxLayout()
        self.label_lbl = QLabel("USB label")
        self.label_edit = QLineEdit("WINDOWS")
        self.label_edit.setMaxLength(11)
        self.label_edit.setFixedWidth(150)
        self.label_edit.setToolTip("The FAT32 volume name (Windows installers only): 11 characters")
        row.addWidget(self.label_lbl)
        row.addWidget(self.label_edit)
        row.addSpacing(16)
        self.verify_chk = QCheckBox("Read the USB back and check it")
        self.verify_chk.setChecked(True)
        self.power_chk = QCheckBox("Power off the drive when done")
        self.power_chk.setChecked(True)
        row.addWidget(self.verify_chk)
        row.addWidget(self.power_chk)
        row.addStretch(1)
        cl.addLayout(row)
        lay.addWidget(c)
        lay.addStretch(1)
        lay = outer

        # hint
        self.hint = QFrame()
        self.hint.setObjectName("hint")
        hl = QHBoxLayout(self.hint)
        hl.setContentsMargins(12, 9, 12, 9)
        self.hint_text = QLabel()
        self.hint_text.setObjectName("hinttext")
        self.hint_text.setWordWrap(True)
        self.hint_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hl.addWidget(self.hint_text, 1)
        lay.addWidget(self.hint)

        # progress
        self.stage_lbl = QLabel("")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.rate_lbl = dim()
        for w in (self.stage_lbl, self.bar, self.rate_lbl):
            w.setVisible(False)
            lay.addWidget(w)

        row = QHBoxLayout()
        self.byline = dim(f"Phosphor Lin2Win {__version__}  ·  {BYLINE}")
        self.byline.setStyleSheet("font-size: 11px;")
        self.byline.setToolTip("GPL-3.0-or-later. github.com/The-Cate-Tech/Lin2Win")
        row.addWidget(self.byline, 1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_job)
        self.cancel_btn.setVisible(False)
        self.write_btn = QPushButton("Write to USB")
        self.write_btn.setObjectName("primary")
        self.write_btn.clicked.connect(self.start_write)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.write_btn)
        lay.addLayout(row)

    # --- image --------------------------------------------------------------------------------

    def choose_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose an ISO or disk image", str(Path.home() / "Downloads"),
            "Images (*.iso *.ISO *.img *.IMG *.raw);;All files (*)")
        if path:
            self.set_image(path)

    def set_image(self, path: str) -> None:
        self.tree, self.plan_error, self.planning, self.notice = None, "", False, None
        try:
            self.image = iso.inspect(path)
        except OSError as e:
            self.image = None
            self.path_lbl.setText("No image chosen.")
            self.plan_error = f"Can't read {path}: {e.strerror or e}"
            self.update_state()
            return
        self.path_lbl.setText(path)
        self.path_lbl.setToolTip(path)
        if self.image.kind == iso.WINDOWS:
            self.start_plan()
        self._apply_drives(self.drive_list)

    def start_plan(self) -> None:
        image = self.image
        self.planning = True

        def work(progress, cancel):
            tree = plan_windows(self.backend, image)
            w = wl.find() if tree.needs_split else None
            return tree, w

        job = Job(work, self)
        # A second ISO picked while the first is still being checked: drop the first's answer.
        job.finished_ok.connect(lambda r: self._planned(r) if self.image is image else None)
        job.failed.connect(lambda m: self._plan_failed(m) if self.image is image else None)
        self._run(job)

    def _planned(self, result) -> None:
        self.tree, self.wimlib = result
        self.wimlib_checked = True
        self.planning = False
        self._apply_drives(self.drive_list)

    def _plan_failed(self, msg: str) -> None:
        self.planning = False
        self.plan_error = msg
        self.update_state()

    def load_sums(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load a checksum file",
                                              str(Path(self.image.path).parent if self.image else Path.home()),
                                              "Checksums (*SUM* *.sha256 *.txt);;All files (*)")
        if not path:
            return
        try:
            text = Path(path).read_text(errors="replace")
            h = checksum.expected_for(text, self.image.path if self.image else "")
        except (OSError, Lin2WinError) as e:
            QMessageBox.warning(self, "Phosphor Lin2Win", str(e))
            return
        self.sum_edit.setText(h)

    def expected_sum(self) -> tuple[str, str]:
        """(hash, error). Both empty when nothing was typed."""
        text = self.sum_edit.text().strip()
        if not text:
            return "", ""
        try:
            return checksum.expected_for(text, self.image.path if self.image else ""), ""
        except Lin2WinError as e:
            return "", str(e)

    # --- drives -------------------------------------------------------------------------------

    def need_bytes(self) -> int:
        if not self.image:
            return 0
        if self.tree:
            return self.tree.total + SLACK
        return self.image.size

    def refresh_drives(self) -> None:
        """Look now, and wait for the answer. The window's own polling uses poll_drives()."""
        if self.job is not None:
            return
        try:
            found, self.drive_error = self.backend.drives(self.need_bytes()), ""
        except Lin2WinError as e:
            found, self.drive_error = [], str(e)
        self._apply_drives(found)

    def poll_drives(self) -> None:
        """Look in the background, so a slow or waking drive never freezes the window."""
        if self.job is not None or self.poll_job is not None:
            return
        job = self.poll_job = Job(lambda progress, cancel: self.backend.drives(), self)

        def ok(found):
            self.poll_job, self.drive_error = None, ""
            self._apply_drives(found)

        def bad(msg):
            self.poll_job, self.drive_error = None, msg
            self._apply_drives([])

        job.finished_ok.connect(ok)
        job.failed.connect(bad)
        self._run(job)

    def _apply_drives(self, found: list[Drive]) -> None:
        if self.job is not None:
            return
        self.drive_list = [judge(d, self.need_bytes()) for d in found]
        keep_key = self.drive_box.currentData()
        offered = [d for d in self.drive_list if d.offered]
        shown = [(d.key, f"{d.name}  ·  {human(d.size)}  ·  {d.device}") for d in offered]
        current = [(self.drive_box.itemData(i), self.drive_box.itemText(i))
                   for i in range(self.drive_box.count())]
        if shown != current:
            idx = next((i for i, (k, _) in enumerate(shown) if k == keep_key), -1)
            # Picked for you only when there is no doubt: the one drive, just plugged in, and
            # not backup-drive sized. If yours is unplugged, nothing takes its place (D17).
            if idx < 0 and len(offered) == 1 and not offered[0].big and offered[0].key not in self._seen:
                idx = 0
            self.drive_box.blockSignals(True)
            self.drive_box.clear()
            for key, text in shown:
                self.drive_box.addItem(text, key)
            self.drive_box.setCurrentIndex(idx)
            self.drive_box.blockSignals(False)
        self._seen = {d.key for d in offered}
        hidden = [d for d in self.drive_list if not d.offered]
        self.hidden_lbl.setText(
            "Not offered: " + "; ".join(f"{d.name} ({d.device or 'no media'}): {d.hidden_reason}"
                                        for d in hidden) if hidden else "")
        self.update_state()

    def current_drive(self) -> Drive | None:
        key = self.drive_box.currentData()
        for d in self.drive_list:
            if d.key == key and d.offered:
                return d
        return None

    def _touched(self, *_) -> None:
        """You changed something, so the last result has been read."""
        self.notice = None
        self.update_state()

    def _run(self, job: Job) -> None:
        self.jobs.add(job)
        job.finished.connect(lambda: (self.jobs.discard(job), job.deleteLater()))
        job.start()

    # --- state --------------------------------------------------------------------------------

    def set_hint(self, text: str, kind: str = "") -> None:
        self.hint_text.setText(text)
        self.hint.setProperty("kind", kind)
        self.hint.style().unpolish(self.hint)
        self.hint.style().polish(self.hint)

    def update_state(self) -> None:
        img, tree, busy = self.image, self.tree, self.job is not None
        d = self.current_drive()
        # image description
        if img is None:
            self.kind_lbl.setText("")
            self.detail_lbl.setText("")
        else:
            self.kind_lbl.setText(f"{iso.KIND_TEXT[img.kind]}  ·  {human(img.size)}"
                                  + (f"  ·  {img.volume_id}" if img.volume_id else ""))
            lines = [img.reason]
            if tree:
                lines.append(f"{len(tree.files)} files, {human(tree.total)}, UEFI {tree.arch or '?'}.")
                if tree.editions:
                    lines.append("Editions: " + ", ".join(tree.editions))
                if tree.needs_split:
                    lines.append(f"install.wim is {human_gib(tree.install_size)}, over FAT32's "
                                 f"4 GiB limit: it will be split into {tree.parts} .swm parts "
                                 "(Microsoft's documented FAT32 method; the image is unchanged).")
            self.detail_lbl.setText("\n".join(lines))
        windows = bool(img and img.kind == iso.WINDOWS)
        self.label_lbl.setEnabled(windows and not busy)
        self.label_edit.setEnabled(windows and not busy)
        if d:
            parts = ", ".join(d.partitions) if d.partitions else "no partitions"
            self.drive_detail.setText(f"{d.name}, serial {d.serial or '?'}, {d.bus.upper() or '?'}. "
                                      f"Now on it: {parts}." + (" " + big_text(d) if d.big else ""))
        else:
            self.drive_detail.setText("")
        for w in (self.pick_btn, self.sum_btn, self.sum_edit, self.drive_box, self.refresh_btn,
                  self.verify_chk, self.power_chk):
            w.setEnabled(not busy)
        if self.test_mode:
            self.folder_btn.setEnabled(not busy)
            self.linux_btn.setEnabled(not busy)
        ok, text, kind = self._readiness(img, tree, d)
        self.write_btn.setEnabled(ok and not busy)
        if not busy:
            self.set_hint(*(self.notice or (text, kind)))

    def _readiness(self, img, tree, d) -> tuple[bool, str, str]:
        _, sum_err = self.expected_sum() if img else ("", "")
        if self.plan_error:
            return False, self.plan_error, "warn"
        if img is None:
            return False, ("Choose an image: a Windows ISO from Microsoft's download page, or a "
                           "Linux live ISO."), ""
        if img.kind == iso.UNSUPPORTED:
            return False, img.reason, "warn"
        if img.kind == iso.WINDOWS:
            if self.planning or tree is None:
                return False, ("Opening the ISO to check its files (read-only)… Newer systems ask for "
                               "your password here."), ""
            if tree.problems:
                return False, "\n".join(tree.problems), "warn"
            if tree.needs_split and self.wimlib is None:
                return False, (f"install.wim is {human_gib(tree.install_size)}, so it must be split "
                               "for FAT32, and wimlib-imagex wasn't found. " + wl.install_hint()), "warn"
        if sum_err:
            return False, sum_err, "warn"
        if self.drive_error:
            return False, self.drive_error, "warn"
        if d is None:
            if any(x.hidden_reason == "too small for this image" for x in self.drive_list):
                return False, "The USB drive plugged in is too small for this image.", "warn"
            if any(x.offered for x in self.drive_list):
                return False, "Choose the USB drive to write to.", ""
            return False, "Plug in a USB drive. It shows up here by itself.", ""
        what = "Windows installer USB" if img.kind == iso.WINDOWS else "bootable USB"
        return True, (f"Ready to make a {what} on {d.name} ({human(d.size)}). Everything on that "
                      "drive will be erased."), "ok"

    # --- writing ------------------------------------------------------------------------------

    def start_write(self) -> None:
        img, tree, d = self.image, self.tree, self.current_drive()
        if not img or not d:
            return
        expected, _ = self.expected_sum()
        dlg = ConfirmDialog(self, img, tree, d, sanitize_label(self.label_edit.text()),
                            self.verify_chk.isChecked(), bool(expected), self.test_mode)
        if dlg.exec() != QDialog.Accepted:
            return
        label = sanitize_label(self.label_edit.text())
        verify, power = self.verify_chk.isChecked(), self.power_chk.isChecked()
        backend, wimlib = self.backend, self.wimlib

        def work(progress, cancel):
            if expected:
                got = sha256_file(img.path, progress, cancel, "Checking the image's SHA-256") \
                    if not img.is_folder else ""
                if got and not checksum.matches(got, expected):
                    raise Lin2WinError(f"The image's SHA-256 is {got}, not the {expected} you "
                                       "gave. It is damaged or not the file you think. Nothing "
                                       "was written.")
            if img.kind == iso.WINDOWS:
                return write_windows(backend, d, img, label, verify, power, progress, cancel,
                                     finder=lambda: wimlib or wl.find())
            return write_raw(backend, d, img, verify, power, progress, cancel)

        self.job = Job(work, self)
        self.job.progress.connect(self._progress)
        self.job.finished_ok.connect(self._done)
        self.job.failed.connect(self._failed)
        self.job.cancelled.connect(self._cancelled)
        for w in (self.stage_lbl, self.bar, self.rate_lbl, self.cancel_btn):
            w.setVisible(True)
        self.cancel_btn.setEnabled(True)
        self.notice = None
        self.set_hint(f"Writing to {d.name}. Don't unplug it. Your system may ask for your password.",
                      "warn")
        self.update_state()
        self._run(self.job)

    def _progress(self, stage: str, done, total) -> None:
        self.stage_lbl.setText(stage)
        if total:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * min(done, total) / total))
            self.bar.setFormat(f"{100 * min(done, total) / total:.0f}%  ·  {human(done)} of {human(total)}")
            self.rate_lbl.setText(self.rate.text(stage, done, total))
        else:
            self.bar.setRange(0, 0)
            self.rate_lbl.setText("")

    def _end(self) -> None:
        self.job = None
        for w in (self.stage_lbl, self.bar, self.rate_lbl, self.cancel_btn):
            w.setVisible(False)
        self.bar.setRange(0, 1000)
        self.refresh_drives()
        self.update_state()

    def _done(self, res) -> None:
        self._end()
        text = "\n".join(res.lines + ([""] + res.notes if res.notes else []))
        self._say("Finished. " + res.lines[-1], "ok")
        QMessageBox.information(self, "Phosphor Lin2Win: done", text)

    def _failed(self, msg: str) -> None:
        self._end()
        self._say(msg, "warn")
        QMessageBox.warning(self, "Phosphor Lin2Win: stopped", msg)

    def _cancelled(self) -> None:
        self._end()
        msg = ("Cancelled. If the drive had already been erased it is now incomplete: write it "
               "again, or format it with your file manager.")
        self._say(msg, "warn")

    def _say(self, text: str, kind: str) -> None:
        self.notice = (text, kind)
        self.update_state()

    def cancel_job(self) -> None:
        if self.job:
            self.job.cancel.set()
            self.cancel_btn.setEnabled(False)
            self.stage_lbl.setText("Cancelling…")

    def running_jobs(self) -> bool:
        return self.job is not None

    def closeEvent(self, ev) -> None:
        if self.job is not None:
            QMessageBox.information(self, "Phosphor Lin2Win", "A drive is being written. Cancel it first, "
                                    "or wait for it to finish.")
            ev.ignore()
            return
        # An ISO may still be open for its first look: let it unmount before we go.
        self._poll.stop()
        for job in list(self.jobs):
            job.cancel.set()
            job.wait(30000)
        ev.accept()


def big_text(d: Drive) -> str:
    return f"At {human(d.size)} this is larger than most USB sticks: make sure it isn't a backup drive."


class ConfirmDialog(QDialog):
    """Say exactly what will happen, and make the person tick that the drive will be erased."""

    def __init__(self, parent, img, tree, d: Drive, label: str, verify: bool, check_sum: bool,
                 test_mode: bool):
        super().__init__(parent)
        self.setWindowTitle("Erase this drive?")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        box = QFrame()
        box.setObjectName("erase")
        bl = QVBoxLayout(box)
        head = QLabel(f"Everything on {d.name} will be erased")
        head.setObjectName("bad")
        head.setStyleSheet("font-weight: 700; font-size: 15px;")
        bl.addWidget(head)
        now = ", ".join(d.partitions) if d.partitions else "no partitions"
        bl.addWidget(dim(f"{human(d.size)}  ·  {d.device}  ·  serial {d.serial or '?'}\nNow on it: {now}"))
        if d.big:
            warn = QLabel(big_text(d))
            warn.setObjectName("bad")
            warn.setWordWrap(True)
            bl.addWidget(warn)
        lay.addWidget(box)
        steps = []
        if check_sum:
            steps.append("Check the image's SHA-256 against the one you gave.")
        if img.kind == iso.WINDOWS:
            steps += [f"Make a new GPT partition table with one FAT32 partition, labelled {label}.",
                      f"Copy the ISO's {len(tree.files) if tree else ''} files onto it, unchanged."]
            if tree and tree.needs_split:
                steps.append(f"Split install.wim ({human_gib(tree.install_size)}) into {tree.parts} "
                             ".swm parts, Microsoft's documented way to fit it on FAT32.")
            if verify:
                steps.append("Read every file back from the stick and compare it with the ISO.")
        else:
            steps.append(f"Write {Path(img.path).name} over the whole drive, byte for byte.")
            if verify:
                steps.append("Read it back from the drive and compare SHA-256.")
        steps_lbl = QLabel("\n".join(f"{i}.  {s}" for i, s in enumerate(steps, 1)))
        steps_lbl.setWordWrap(True)
        lay.addWidget(steps_lbl)
        if not test_mode:
            lay.addWidget(dim("Your system may ask for your password (through udisks2 and polkit) "
                              "before the drive is touched."))
        self.chk = QCheckBox(f"I understand everything on {d.name} ({human(d.size)}) will be erased.")
        lay.addWidget(self.chk)
        bb = QDialogButtonBox()
        self.ok = bb.addButton("Erase and write", QDialogButtonBox.AcceptRole)
        self.ok.setObjectName("primary")
        self.ok.setEnabled(False)
        bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.chk.toggled.connect(self.ok.setEnabled)
        lay.addWidget(bb)
