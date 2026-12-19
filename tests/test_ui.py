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


def test_window_gets_ready_for_windows_and_linux(app, backend, made):
    w = MainWindow(backend, test_mode=True, samples=made)
    w._poll.stop()
    assert not w.write_btn.isEnabled()
    w.set_image(str(made[0]))
    assert _wait(app, lambda: w.tree is not None)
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
