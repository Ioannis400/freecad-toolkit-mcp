"""Hands calls from the bridge thread to FreeCAD's Qt main thread.

FreeCAD's document and GUI APIs are only safe on the main thread. A QTimer living
on that thread drains a queue; each call owns its own result slot, so a timeout in
one call can never mix up the answer of another.
"""

import queue
import threading

from PySide import QtCore  # FreeCAD's shim, resolves to PySide2 or PySide6


class _Job:
    def __init__(self, fn):
        self.fn = fn
        self.done = threading.Event()
        self.result = None
        self.error = None


class Dispatcher:
    def __init__(self, interval_ms=25):
        self._jobs = queue.Queue()
        self._timer = QtCore.QTimer()
        self._timer.timeout.connect(self._drain)
        self._timer.start(interval_ms)

    def run(self, fn, timeout=600.0):
        """Run fn on the main thread and return its result."""
        job = _Job(fn)
        self._jobs.put(job)
        if not job.done.wait(timeout):
            raise TimeoutError(f"FreeCAD did not finish the call within {timeout:.0f}s")
        if job.error is not None:
            raise job.error
        return job.result

    def _drain(self):
        try:
            job = self._jobs.get_nowait()
        except queue.Empty:
            return
        try:
            job.result = job.fn()
        except BaseException as exc:  # never let a tool kill the timer
            job.error = exc
        finally:
            job.done.set()
