"""Start the application with only its bundled dependencies."""
import os
import platform
import sys
from pathlib import Path

resources = Path(__file__).resolve().parent
sys.path[:0] = [str(resources / "packages" / platform.machine()), str(resources)]
frameworks = resources.parent / "Frameworks"
os.environ["PATH"] = str(frameworks) + os.pathsep + os.environ.get("PATH", "")

from usb.backend import libusb1

# PyUSB caches this backend for both discovery and hotplug monitoring.
libusb1.get_backend(find_library=lambda _: str(frameworks / "libusb-1.0.dylib"))

from main import main

main()
