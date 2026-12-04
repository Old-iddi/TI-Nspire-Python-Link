"""PyInstaller runtime hook of the Linux build: runs before main.py."""
import os
import sys

# The launcher points LD_LIBRARY_PATH at the bundled libraries. This process
# has already read it, but the system programs it starts (pactl, xclip...)
# must use the system libraries they were built for.
original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
if original is None:
    os.environ.pop("LD_LIBRARY_PATH", None)
else:
    os.environ["LD_LIBRARY_PATH"] = original

# The bundled ffmpeg comes before any installed one, as in the macOS app.
os.environ["PATH"] = sys._MEIPASS + os.pathsep + os.environ.get("PATH", "")

from usb.backend import libusb1

# PyUSB caches this backend for both discovery and hotplug monitoring.
libusb1.get_backend(find_library=lambda _: os.path.join(sys._MEIPASS, "libusb-1.0.so.0"))
