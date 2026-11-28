"""Live view: capture the calculator screen continuously in a worker thread.

The worker only stores the latest frame; the GUI reads it from the Tk
thread (polling), so no Tk call is ever made from the worker.
"""
import threading
import time
from typing import Callable, Optional

from .screenshot import Screen


class LiveView:
    """Capture frames with capture() until stop() or the first error."""

    def __init__(self, capture: Callable[[], Screen], pause: float = 0.02):
        self._capture = capture
        # Pause between frames: lets other device operations (file transfers)
        # take the USB link between two captures.
        self._pause = pause
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._latest: Optional[Screen] = None
        self._frame_id = 0
        self._times = []
        self.error: Optional[str] = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, first_frame: Optional[Screen] = None):
        if self.running:
            return
        self.error = None
        self._stop.clear()
        if first_frame is not None:
            self._store(first_frame)
        self._thread = threading.Thread(target=self._run, name="live-view", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 15):
        """Stop capturing and wait for the frame being read to arrive."""
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    def latest(self):
        """Return (frame_id, screen) of the newest frame (screen may be None)."""
        with self._lock:
            return self._frame_id, self._latest

    def fps(self) -> float:
        """Frames per second over the last few seconds."""
        with self._lock:
            times = list(self._times)
        if len(times) < 2 or times[-1] - times[0] <= 0:
            return 0.0
        return (len(times) - 1) / (times[-1] - times[0])

    def _store(self, screen: Screen):
        now = time.monotonic()
        with self._lock:
            self._latest = screen
            self._frame_id += 1
            self._times.append(now)
            while self._times and now - self._times[0] > 5:
                self._times.pop(0)

    def _run(self):
        while not self._stop.is_set():
            try:
                screen = self._capture()
            except Exception as e:  # device unplugged, timeout...
                self.error = str(e) or type(e).__name__
                return
            self._store(screen)
            self._stop.wait(self._pause)
