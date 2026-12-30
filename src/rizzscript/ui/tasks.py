"""Run blocking work off the UI thread."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal

from ..errors import Cancelled, UserFacingError

log = logging.getLogger(__name__)

Report = Callable[[object], None]
Work = Callable[[threading.Event, Report], Any]


class Task(QObject):
    """One background job. Signals are delivered on the thread that owns the task.

    ``work`` gets an event that is set on cancel and a callable for progress.
    After ``cancel()`` no more signals arrive, even if a network call that can't be
    interrupted is still finishing. The thread is a daemon, so it never blocks quitting.
    """

    progressed = Signal(object)
    succeeded = Signal(object)
    failed = Signal(object)  # UserFacingError

    _reported = Signal(object, object)  # kind signal name, payload

    def __init__(self, work: Work, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._work = work
        self._cancelled = threading.Event()
        self._reported.connect(self._deliver)

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self) -> None:
        self._cancelled.set()

    def _run(self) -> None:
        try:
            result = self._work(self._cancelled, lambda value: self._report("progressed", value))
        except Cancelled:
            return
        except UserFacingError as error:
            self._report("failed", error)
        except Exception as error:
            log.exception("Background task failed")
            self._report("failed", UserFacingError(f"Something unexpected went wrong: {error}"))
        else:
            self._report("succeeded", result)

    def _report(self, kind: str, payload: object) -> None:
        if self._cancelled.is_set():
            return
        try:
            self._reported.emit(kind, payload)
        except RuntimeError:
            log.debug("The window closed before the task finished")

    def _deliver(self, kind: str, payload: object) -> None:
        # Checked again here: cancel() may have run while this was queued.
        if not self._cancelled.is_set():
            getattr(self, kind).emit(payload)
