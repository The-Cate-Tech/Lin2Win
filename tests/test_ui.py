# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import time

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from lin2win.ui.window import ConfirmDialog, MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _wait(app, cond, t=5):
    end = time.time() + t
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.02)
    return cond()


def _pick(w, key="test-usb"):
    w.drive_box.setCurrentIndex(w.drive_box.findData(key))


def test_window_gets_ready_for_windows_and_linux(app, backend, made):
    w = MainWindow(backend, test_mode=True, samples=made)
    w._poll.stop()
    assert not w.write_btn.isEnabled()
    w.set_image(str(made[0]))
    assert _wait(app, lambda: w.tree is not None)
    assert not w.write_btn.isEnabled()   # two sticks: you choose, not Lin2Win
    _pick(w)
    assert w.write_btn.isEnabled() and "Ready" in w.hint_text.text()
    assert "Windows 11 Pro" in w.detail_lbl.text()
    w.set_image(str(made[1]))
    assert w.write_btn.isEnabled() and not w.label_edit.isEnabled()
    w.sum_edit.setText("nonsense")
    assert not w.write_btn.isEnabled()
    w.close()


def test_confirm_needs_the_tick(app, backend, made):
    from lin2win.core import iso
    d = next(x for x in backend.drives() if x.key == "test-usb")
    dlg = ConfirmDialog(None, iso.inspect(made[1]), None, d, "WINDOWS", True, False, True)
    assert not dlg.ok.isEnabled()
    dlg.chk.setChecked(True)
    assert dlg.ok.isEnabled()


@pytest.fixture
def win(app, backend, made):
    w = MainWindow(backend, test_mode=True, samples=made)
    w._poll.stop()
    _pick(w)
    yield w
    w.close()


HDD = dict(key="hdd", model="Backup HDD", vendor="WD", serial="B1", size=5 * 10**12, bus="usb")


def test_unplugging_the_chosen_stick_selects_nothing_else(win, backend):
    assert win.current_drive().key == "test-usb"
    backend._specs.append(HDD)
    win.refresh_drives()
    assert win.current_drive().key == "test-usb"
    backend._specs = [s for s in backend._specs if s["key"] != "test-usb"]
    win.set_image(str(win.samples[1]))
    win.refresh_drives()
    assert win.current_drive() is None and not win.write_btn.isEnabled()


def test_a_backup_sized_drive_is_never_picked_for_you(app, backend, made):
    backend._specs = [HDD]
    w = MainWindow(backend, test_mode=True, samples=made)
    w._poll.stop()
    assert w.current_drive() is None and w.drive_box.count() == 1
    w.drive_box.setCurrentIndex(0)
    assert "backup drive" in w.drive_detail.text()
    w.close()


def test_a_result_stays_until_you_change_something(app, win):
    win._cancelled()
    for _ in range(3):
        win.poll_drives()
        assert _wait(app, lambda: win.poll_job is None)
    assert win.hint_text.text().startswith("Cancelled")
    win.set_image(str(win.samples[1]))
    assert "Ready" in win.hint_text.text()


def test_closing_while_an_iso_is_opening_waits_for_it(app, backend, made):
    real, done = backend.mount_image, []

    def slow(path):
        time.sleep(0.4)
        done.append(1)
        return real(path)
    backend.mount_image = slow
    w = MainWindow(backend, test_mode=True, samples=made)
    w._poll.stop()
    w.set_image(str(made[0]))
    w.close()
    assert done and not any(j.isRunning() for j in w.jobs)


def test_the_buttons_and_byline_stay_on_a_small_screen(app, win):
    from lin2win import __version__
    win.set_image(str(win.samples[0]))
    assert _wait(app, lambda: win.tree is not None)
    win.show()
    win.resize(700, 480)
    _wait(app, lambda: False, 0.2)
    assert win.height() <= 480
    for part in (win.write_btn, win.byline, win.hint):
        bottom = part.mapTo(win, part.rect().bottomLeft()).y()
        assert part.isVisible() and bottom <= win.height()
    assert __version__ in win.byline.text()
    assert "By Dennis Godowsky, a.k.a. Cate-Tech" in win.byline.text()


def test_a_write_from_the_window_finishes(app, win, monkeypatch):
    from lin2win.ui import window as W
    monkeypatch.setattr(W.ConfirmDialog, "exec", lambda self: W.QDialog.Accepted)
    monkeypatch.setattr(W.QMessageBox, "information", lambda *a: None)
    win.set_image(str(win.samples[0]))
    assert _wait(app, lambda: win.tree is not None)
    win.start_write()
    assert _wait(app, lambda: win.job is None, 20)
    assert win.hint_text.text().startswith("Finished")
