"""Copy images to the system clipboard.

Tk's clipboard only holds text, so images go through the copykitten
library (pip package, built on the Rust library arboard), which works on
Windows, macOS and Linux (X11) without any program of the operating system.

On Linux the clipboard content belongs to the program that copied it and
disappears when that program exits.  copykitten's "detach" mode leaves a
small background process (a fork) that keeps serving the image until
something else is copied, so the image stays available after the
application is closed.  The fork must not be made from the GUI process: the
child would share Tk's connection to the X server and break it (the GUI
crashed with "X connection broken").  So on Linux the copy runs in a fresh
Python process (python -m link.clipboard), which inherits nothing from the
GUI.  Windows and macOS keep the clipboard content themselves: there
copykitten is called directly.

If copykitten is missing or fails (e.g. a Wayland session without X11
support), the command-line tools are used when installed:
- Linux/Wayland: wl-copy (package wl-clipboard)
- Linux/X11:     xclip
"""
import os
import shutil
import subprocess
import sys
import tempfile

from .screenshot import Screen

try:
    import copykitten
except ImportError:  # optional at run time: the fallbacks are tried
    copykitten = None


class ClipboardError(Exception):
    """The image could not be copied; the message says why."""


class ClipboardToolMissing(ClipboardError):
    """Nothing able to copy images is installed; `command` installs it."""

    def __init__(self, tool: str, command: str):
        super().__init__(f"{tool} is not installed")
        self.tool = tool
        self.command = command


def _rgba(screen: Screen) -> bytes:
    """RGB pixels → RGBA (opaque), as copykitten wants them."""
    pixels = screen.width * screen.height
    rgba = bytearray(pixels * 4)
    rgb = screen.rgb
    rgba[0::4] = rgb[0::3]
    rgba[1::4] = rgb[1::3]
    rgba[2::4] = rgb[2::3]
    rgba[3::4] = b'\xff' * pixels
    return bytes(rgba)


def _copy_with_copykitten(screen: Screen):
    if not sys.platform.startswith('linux'):
        try:
            copykitten.copy_image(_rgba(screen), screen.width, screen.height)
        except Exception as e:  # copykitten.CopykittenError and arboard errors
            raise ClipboardError(str(e) or type(e).__name__) from e
        return
    # Linux: detached copy from a separate, clean process (see above)
    package_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ)
    env['PYTHONPATH'] = package_root + os.pathsep + env.get('PYTHONPATH', '')
    if getattr(sys, 'frozen', False):
        # Standalone build: main.py starts the helper when given this flag
        helper = [sys.executable, '--clipboard-helper']
    else:
        helper = [sys.executable, '-m', 'link.clipboard']
    # Errors go to a file, not a pipe: the background process inherits the
    # helper's output, and reading a pipe would wait until it exits.
    with tempfile.TemporaryFile() as errors:
        try:
            result = subprocess.run(
                helper + [str(screen.width), str(screen.height)],
                input=_rgba(screen), stdout=subprocess.DEVNULL, stderr=errors,
                timeout=15, env=env)
        except (OSError, subprocess.SubprocessError) as e:
            raise ClipboardError(str(e)) from e
        if result.returncode:
            errors.seek(0)
            lines = errors.read().decode(errors='replace').strip().splitlines()
            raise ClipboardError(lines[-1] if lines
                                 else f"copy failed ({result.returncode})")


def _linux_command():
    """Command-line tool for the current session, or None."""
    if os.environ.get('WAYLAND_DISPLAY') and shutil.which('wl-copy'):
        return ['wl-copy', '--type', 'image/png']
    if os.environ.get('DISPLAY') and shutil.which('xclip'):
        return ['xclip', '-selection', 'clipboard', '-t', 'image/png', '-i']
    return None


def _copy_with_command(command, png: bytes):
    try:
        # xclip and wl-copy stay in the background to serve the clipboard:
        # do not wait for them, only for the image to be read.
        process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        _, err = process.communicate(png, timeout=10)
    except subprocess.TimeoutExpired:
        return  # still serving the selection: the copy worked
    except OSError as e:
        raise ClipboardError(str(e))
    if process.returncode:
        raise ClipboardError(err.decode(errors='replace').strip()
                             or f"{command[0]} failed ({process.returncode})")


def copy_image(screen: Screen):
    """Put the screen image on the clipboard.

    Raises ClipboardToolMissing when nothing able to copy images is
    installed, ClipboardError for other failures.
    """
    error = None
    if copykitten is not None:
        try:
            _copy_with_copykitten(screen)
            return
        except ClipboardError as e:
            error = e
    command = _linux_command() if sys.platform.startswith('linux') else None
    if command:
        _copy_with_command(command, screen.to_png())
        return
    if error is not None:
        raise error
    raise ClipboardToolMissing('copykitten', 'pip install -r requirements.txt')


def _detached_copy_main():
    """Entry point of the helper process: RGBA pixels on stdin."""
    width, height = int(sys.argv[1]), int(sys.argv[2])
    data = sys.stdin.buffer.read()
    if len(data) != width * height * 4:
        sys.exit("wrong image size")
    try:
        copykitten.copy_image(data, width, height, detach=True)
    except Exception as e:
        sys.exit(str(e) or type(e).__name__)


if __name__ == '__main__':
    _detached_copy_main()
