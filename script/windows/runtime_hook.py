"""PyInstaller runtime hook of the Windows build: runs before main.py."""
import os
import sys

# The bundled ffmpeg comes before any installed one, as in the macOS app.
os.environ["PATH"] = sys._MEIPASS + os.pathsep + os.environ.get("PATH", "")

from usb.backend import libusb1

# PyUSB caches this backend for both discovery and hotplug monitoring.
libusb1.get_backend(find_library=lambda _: os.path.join(sys._MEIPASS, "libusb-1.0.dll"))
