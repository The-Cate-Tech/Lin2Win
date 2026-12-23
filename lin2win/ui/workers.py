# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Run slow work off the window's thread, with progress and a Cancel."""

from __future__ import annotations

import threading
import traceback

from PySide6.QtCore import QThread, Signal

from ..core.util import Cancelled, Lin2WinError, explain_os_error


class Job(QThread):
    progress = Signal(str, object, object)   # stage, done, total (object: bigger than int32)
    finished_ok = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn
        self.cancel = threading.Event()

    def run(self) -> None:
        try:
            result = self.fn(progress=lambda s, d, t: self.progress.emit(s, d, t), cancel=self.cancel)
        except Cancelled:
            self.cancelled.emit()
        except Lin2WinError as e:
            self.failed.emit(str(e))
        except OSError as e:
            self.failed.emit(explain_os_error(e))
        except Exception as e:  # a bug: show it rather than vanish
            self.failed.emit(f"Unexpected error: {e}\n\n{traceback.format_exc(limit=6)}")
        else:
            self.finished_ok.emit(result)
