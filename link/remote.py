"""Remote control: send key presses to the calculator in order.

The GUI must never wait for the USB link (a live-view frame may be in
transfer), so keys are queued and sent by one worker thread, in the order
they were pressed.  The worker never calls Tk: errors are stored and read
by the GUI from the Tk thread.
"""
import queue
import threading
from typing import Callable, Optional


class KeySender:
    """Send key codes with send(code) in a background thread."""

    def __init__(self, send: Callable[[int], None]):
        self._send = send
        self._queue: "queue.Queue[Optional[int]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._errors = []
        self.sent = 0

    def press(self, code: int):
        """Queue a key press."""
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="key-sender",
                                                daemon=True)
                self._thread.start()
        self._queue.put(code)

    @property
    def pending(self) -> int:
        return self._queue.qsize()

    def take_errors(self):
        """Error messages since the last call (oldest first)."""
        with self._lock:
            errors, self._errors = self._errors, []
        return errors

    def stop(self, timeout: float = 5):
        """Drop the keys not sent yet and stop the worker."""
        self._drain()
        thread = self._thread
        if thread is not None and thread.is_alive():
            self._queue.put(None)
            if thread is not threading.current_thread():
                thread.join(timeout)

    def _drain(self):
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass

    def _run(self):
        while True:
            code = self._queue.get()
            if code is None:
                return
            try:
                self._send(code)
                self.sent += 1
            except Exception as e:  # device unplugged, timeout...
                with self._lock:
                    self._errors.append(str(e) or type(e).__name__)
                # The keys typed after a failed one would make no sense
                self._drain()
