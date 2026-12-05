"""User settings kept between sessions (JSON file in the user's config folder).

Location:
- Linux:   $XDG_CONFIG_HOME/ti-nspire-python-link/settings.json
           (default ~/.config/ti-nspire-python-link/settings.json)
- Windows: %APPDATA%\\TI-Nspire Python Link\\settings.json
- macOS:   ~/Library/Application Support/TI-Nspire Python Link/settings.json

The TI_NSPIRE_LINK_CONFIG_DIR environment variable overrides the folder
(used by the tests).
"""
import json
import os
import sys
import threading
from typing import Any, Dict

from .screenshot import (DEFAULT_JPEG_QUALITY, DEFAULT_PNG_COMPRESSION, FORMAT_JPEG,
                         IMAGE_FORMATS)

RECORD_FORMATS = ('mp4', 'mkv')
DUAL_ORIENTATIONS = ('horizontal', 'vertical')   # left/right, top/bottom
MIC_VOLUME_MIN_DB = -40
MIC_VOLUME_MAX_DB = 0

def default_pictures_dir() -> str:
    """The user's Pictures folder (localized on Linux, e.g. ~/Immagini)."""
    home = os.path.expanduser('~')
    if sys.platform.startswith('linux'):
        base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(home, '.config')
        try:
            with open(os.path.join(base, 'user-dirs.dirs'), encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith('XDG_PICTURES_DIR='):
                        value = line.split('=', 1)[1].strip().strip('"')
                        value = value.replace('$HOME', home)
                        if value and value != home:
                            return value
        except OSError:
            pass
    return os.path.join(home, 'Pictures')


DEFAULTS: Dict[str, Any] = {
    # Screenshots
    'image_format': FORMAT_JPEG,
    'jpeg_quality': DEFAULT_JPEG_QUALITY,
    'png_compression': DEFAULT_PNG_COMPRESSION,
    'copy_to_clipboard': False,
    'quick_save': False,
    'quick_save_folder': os.path.join(default_pictures_dir(), 'TI-Nspire'),
    'quick_save_name': 'TI-Nspire',
    # Recording of the live view
    'record_format': 'mp4',
    'record_microphone': False,
    'microphone': '',           # '' = system default
    'microphone_volume_db': 0,  # 0 dB = unchanged (maximum); negative lowers it
    # File system view
    'dual_mode': False,                 # two file panes side by side
    'dual_orientation': 'horizontal',   # 'horizontal' = left/right, 'vertical' = top/bottom
}


def _validators():
    def one_of(values):
        return lambda v: v in values

    def int_range(low, high):
        return lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high

    def is_bool(v):
        return isinstance(v, bool)

    def is_str(v):
        return isinstance(v, str)

    return {
        'image_format': one_of(IMAGE_FORMATS),
        'jpeg_quality': int_range(1, 100),
        'png_compression': int_range(0, 9),
        'copy_to_clipboard': is_bool,
        'quick_save': is_bool,
        'quick_save_folder': is_str,
        'quick_save_name': is_str,
        'record_format': one_of(RECORD_FORMATS),
        'record_microphone': is_bool,
        'microphone': is_str,
        'microphone_volume_db': int_range(MIC_VOLUME_MIN_DB, MIC_VOLUME_MAX_DB),
        'dual_mode': is_bool,
        'dual_orientation': one_of(DUAL_ORIENTATIONS),
    }


_VALID = _validators()


def config_dir() -> str:
    override = os.environ.get('TI_NSPIRE_LINK_CONFIG_DIR')
    if override:
        return override
    if sys.platform.startswith('win'):
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'TI-Nspire Python Link')
    if sys.platform == 'darwin':
        return os.path.join(os.path.expanduser('~'), 'Library', 'Application Support',
                            'TI-Nspire Python Link')
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, 'ti-nspire-python-link')


def settings_path() -> str:
    return os.path.join(config_dir(), 'settings.json')


class Settings:
    """Settings with defaults; invalid or unknown stored values are ignored."""

    def __init__(self, path: str = None):
        self.path = path or settings_path()
        self._lock = threading.Lock()
        self._values = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path, encoding='utf-8') as f:
                stored = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(stored, dict):
            return
        for key, value in stored.items():
            if key in _VALID and _VALID[key](value):
                self._values[key] = value

    def save(self):
        """Write the settings; errors are raised as OSError."""
        with self._lock:
            data = dict(self._values)
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    def get(self, key: str) -> Any:
        with self._lock:
            return self._values[key]

    def set(self, key: str, value: Any):
        if key not in _VALID:
            raise KeyError(key)
        if not _VALID[key](value):
            raise ValueError(f"Invalid value for {key}: {value!r}")
        with self._lock:
            self._values[key] = value

    def update(self, values: Dict[str, Any]):
        """Set several values at once: nothing changes if one is invalid."""
        for key, value in values.items():
            if key not in _VALID:
                raise KeyError(key)
            if not _VALID[key](value):
                raise ValueError(f"Invalid value for {key}: {value!r}")
        with self._lock:
            self._values.update(values)
