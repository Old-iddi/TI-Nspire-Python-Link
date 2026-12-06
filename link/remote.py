"""Remote control: send key presses and taps to the calculator in order.

The GUI must never wait for the USB link (a live-view frame may be in
transfer), so keys and taps are queued and sent by one worker thread, in the
order they were made.  The worker never calls Tk: errors are stored and read
by the GUI from the Tk thread.
"""
import queue
import threading
from typing import Callable, Optional, Tuple, Union


class KeySender:
    """Send key codes with send(code), and taps with send_tap(x, y), in a
    background thread.  A tap is one queue item: if it fails, the items after
    it are dropped like after a failed key."""

    def __init__(self, send: Callable[[int], None],
                 send_tap: Optional[Callable[[int, int], None]] = None):
        self._send = send
        self._send_tap = send_tap
        self._queue: "queue.Queue[Optional[Union[int, Tuple[int, int]]]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._errors = []
        self.sent = 0

    def press(self, code: int):
        """Queue a key press."""
        self._put(code)

    def tap(self, x: int, y: int):
        """Queue a click at a point of the calculator screen."""
        if self._send_tap is None:
            raise RuntimeError("This sender has no tap function")
        self._put((x, y))

    def _put(self, item):
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="key-sender",
                                                daemon=True)
                self._thread.start()
        self._queue.put(item)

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
            item = self._queue.get()
            if item is None:
                return
            try:
                if isinstance(item, tuple):
                    self._send_tap(*item)
                else:
                    self._send(item)
                self.sent += 1
            except Exception as e:  # device unplugged, timeout...
                with self._lock:
                    self._errors.append(str(e) or type(e).__name__)
                # The keys typed after a failed one would make no sense
                self._drain()
