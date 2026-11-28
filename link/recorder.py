"""Record the live view to MP4/MKV with ffmpeg, optionally with the microphone.

ffmpeg reads raw RGB frames from a pipe at a constant frame rate: the
calculator delivers only a few frames per second, so the latest frame is
repeated as needed.  The microphone is read by ffmpeg itself:
- Linux:   PulseAudio/PipeWire ("pulse" input), or ALSA if pulse is missing
- Windows: DirectShow ("dshow" input)
- macOS:   AVFoundation
"""
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable, List, Optional, Tuple

from .screenshot import Screen

FPS = 10      # frame rate of the video file
SCALE = 2     # the 320×240 screen is enlarged (sharp pixels) for readability

# On Windows, do not open a console window for ffmpeg/pactl
_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class RecorderError(Exception):
    """Recording could not start or failed; the message says why."""


class FfmpegMissing(RecorderError):
    def __init__(self):
        super().__init__("ffmpeg is not installed")


def ffmpeg_path() -> Optional[str]:
    return shutil.which('ffmpeg')


def _run(args: List[str], timeout: float = 10) -> str:
    result = subprocess.run(args, capture_output=True, timeout=timeout,
                            creationflags=_NO_WINDOW)
    return (result.stdout + result.stderr).decode(errors='replace')


_capabilities_cache = {}


def _ffmpeg_capabilities(ffmpeg: str):
    """Return (video encoders, input devices) supported by this ffmpeg."""
    if ffmpeg not in _capabilities_cache:
        encoders = _run([ffmpeg, '-hide_banner', '-encoders'])
        devices = _run([ffmpeg, '-hide_banner', '-devices'])
        has_x264 = bool(re.search(r'^\s*V\S*\s+libx264\s', encoders, re.M))
        inputs = set(re.findall(r'^\s*D\S*\s+(\w+)', devices, re.M))
        _capabilities_cache[ffmpeg] = (has_x264, inputs)
    return _capabilities_cache[ffmpeg]


# ---------------------------------------------------------------------------
# Microphones
# ---------------------------------------------------------------------------

def parse_pactl_sources(text: str) -> List[Tuple[str, str]]:
    """Parse `pactl list sources`: [(name, description)] without monitors."""
    mics = []
    name = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('Name:'):
            name = line.split(':', 1)[1].strip()
        elif line.startswith('Description:') and name:
            description = line.split(':', 1)[1].strip()
            if not name.endswith('.monitor'):
                mics.append((name, description or name))
            name = None
    return mics


def parse_dshow_devices(text: str) -> List[Tuple[str, str]]:
    """Parse `ffmpeg -list_devices true -f dshow -i dummy` audio devices."""
    mics = []
    in_audio = False
    for line in text.splitlines():
        if 'DirectShow audio devices' in line:
            in_audio = True
            continue
        if 'DirectShow video devices' in line:
            in_audio = False
            continue
        match = re.search(r'"([^"]+)"\s*\(audio\)', line)
        if not match and in_audio and 'Alternative name' not in line:
            match = re.search(r'\]\s+"([^"]+)"', line)
        if match and (match.group(1), match.group(1)) not in mics:
            mics.append((match.group(1), match.group(1)))
    return mics


def parse_avfoundation_devices(text: str) -> List[Tuple[str, str]]:
    """Parse `ffmpeg -f avfoundation -list_devices true -i ""` audio devices."""
    mics = []
    in_audio = False
    for line in text.splitlines():
        if 'audio devices' in line:
            in_audio = True
            continue
        if 'video devices' in line:
            in_audio = False
            continue
        match = re.search(r'\]\s+\[(\d+)\]\s+(.+)$', line)
        if in_audio and match:
            mics.append((match.group(1), match.group(2).strip()))
    return mics


def list_microphones() -> List[Tuple[str, str]]:
    """Return the available microphones as [(id, description)].

    An empty id means "system default"; it is not included in the list.
    """
    try:
        if sys.platform.startswith('linux'):
            if shutil.which('pactl'):
                return parse_pactl_sources(_run(['pactl', 'list', 'sources']))
            return []
        ffmpeg = ffmpeg_path()
        if not ffmpeg:
            return []
        if sys.platform.startswith('win'):
            return parse_dshow_devices(_run(
                [ffmpeg, '-hide_banner', '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy']))
        if sys.platform == 'darwin':
            return parse_avfoundation_devices(_run(
                [ffmpeg, '-hide_banner', '-f', 'avfoundation', '-list_devices', 'true',
                 '-i', '']))
    except (OSError, subprocess.SubprocessError):
        pass
    return []


def _audio_input(ffmpeg: str, microphone: str) -> List[str]:
    """ffmpeg arguments reading the given microphone ('' = default)."""
    _, inputs = _ffmpeg_capabilities(ffmpeg)
    if sys.platform.startswith('win'):
        name = microphone
        if not name:
            mics = list_microphones()
            if not mics:
                raise RecorderError("No microphone found")
            name = mics[0][0]
        return ['-f', 'dshow', '-i', f'audio={name}']
    if sys.platform == 'darwin':
        return ['-f', 'avfoundation', '-i', f':{microphone or "default"}']
    if 'pulse' in inputs:
        # PipeWire silently falls back to the default microphone when the
        # chosen one is missing (e.g. headset unplugged): check it first.
        if microphone and shutil.which('pactl'):
            if microphone not in [mic_id for mic_id, _ in list_microphones()]:
                raise RecorderError(f"The microphone is not available: {microphone}")
        return ['-f', 'pulse', '-i', microphone or 'default']
    if 'alsa' in inputs:
        return ['-f', 'alsa', '-i', 'default']
    raise RecorderError("This ffmpeg cannot read the microphone (no pulse/alsa input)")


def build_command(ffmpeg: str, path: str, record_format: str, width: int, height: int,
                  microphone: Optional[str] = None, volume_db: int = 0) -> List[str]:
    """ffmpeg command line; microphone None = video only, '' = default mic."""
    if record_format not in ('mp4', 'mkv'):
        raise RecorderError(f"Unknown video format: {record_format}")
    has_x264, _ = _ffmpeg_capabilities(ffmpeg)
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y',
           '-thread_queue_size', '64',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{width}x{height}',
           '-framerate', str(FPS), '-i', 'pipe:0']
    if microphone is not None:
        cmd += ['-thread_queue_size', '1024'] + _audio_input(ffmpeg, microphone)
    cmd += ['-map', '0:v']
    if microphone is not None:
        cmd += ['-map', '1:a']
    cmd += ['-vf', f'scale={width * SCALE}:{height * SCALE}:flags=neighbor,format=yuv420p']
    if has_x264:
        cmd += ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18']
    else:
        cmd += ['-c:v', 'mpeg4', '-q:v', '2']
    if microphone is not None:
        cmd += ['-af', f'volume={volume_db}dB', '-c:a', 'aac', '-b:a', '160k',
                '-shortest']
    if record_format == 'mp4':
        cmd += ['-movflags', '+faststart']
    cmd += [path]
    return cmd


class Recorder:
    """Write the frames returned by get_frame() to a video file."""

    def __init__(self, path: str, record_format: str,
                 get_frame: Callable[[], Optional[Screen]],
                 microphone: Optional[str] = None, volume_db: int = 0):
        self.path = path
        self.record_format = record_format
        self._get_frame = get_frame
        self.microphone = microphone
        self.volume_db = volume_db
        self._process: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._started_at = 0.0
        self._size: Optional[Tuple[int, int]] = None
        self._log = b''
        self.error: Optional[str] = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._started_at if self._started_at else 0.0

    def start(self):
        """Start ffmpeg; raises RecorderError (FfmpegMissing) on failure."""
        ffmpeg = ffmpeg_path()
        if not ffmpeg:
            raise FfmpegMissing()
        frame = self._get_frame()
        if frame is None:
            raise RecorderError("No frame to record yet")
        self._size = (frame.width, frame.height)
        cmd = build_command(ffmpeg, self.path, self.record_format, frame.width,
                            frame.height, self.microphone, self.volume_db)
        try:
            self._process = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                             stdout=subprocess.DEVNULL,
                                             stderr=subprocess.PIPE,
                                             creationflags=_NO_WINDOW)
        except OSError as e:
            raise RecorderError(f"Cannot start ffmpeg: {e}")
        threading.Thread(target=self._read_log, daemon=True).start()
        self._started_at = time.monotonic()
        self._thread = threading.Thread(target=self._write_frames, name="recorder",
                                        daemon=True)
        self._thread.start()
        # ffmpeg fails at once on wrong options or a missing microphone
        time.sleep(0.5)
        if self._process.poll() is not None:
            self._stop.set()
            self._thread.join(5)
            raise RecorderError(self._failure_message())

    def _read_log(self):
        process = self._process
        try:
            data = process.stderr.read()
        finally:
            process.stderr.close()
        self._log = data[-4000:]

    def _failure_message(self) -> str:
        time.sleep(0.2)
        text = self._log.decode(errors='replace').strip()
        lines = [line for line in text.splitlines() if line.strip()]
        return lines[-1] if lines else f"ffmpeg stopped (exit code {self._process.returncode})"

    def _write_frames(self):
        width, height = self._size
        frame_bytes = width * height * 3
        last = None
        next_time = time.monotonic()
        while not self._stop.is_set():
            frame = self._get_frame()
            if frame is not None and len(frame.rgb) == frame_bytes:
                last = frame.rgb
            if last is not None:
                try:
                    self._process.stdin.write(last)
                except (BrokenPipeError, OSError, ValueError):
                    if not self._stop.is_set():
                        self.error = self._failure_message()
                    return
            next_time += 1 / FPS
            delay = next_time - time.monotonic()
            if delay > 0:
                self._stop.wait(delay)
            else:
                next_time = time.monotonic()  # fell behind: do not burst

    def stop(self, timeout: float = 20) -> Optional[str]:
        """Finish the file; returns an error message or None."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(5)
        process = self._process
        if process is None:
            return self.error
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()
            self.error = self.error or "ffmpeg did not finish in time"
        if process.returncode not in (0, None) and not self.error:
            self.error = self._failure_message()
        return self.error
