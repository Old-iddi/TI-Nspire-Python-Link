#!/usr/bin/env python3
"""Offline tests (no calculator needed) for screenshots, settings, quick
save names, recording, backup archives, live view and clipboard.

Run with:
    python test/test_features_offline.py
"""
import atexit
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Keep the user's real settings untouched: use a throw-away config folder
_CONFIG_DIR = tempfile.mkdtemp(prefix="tinspire-offline-")
os.environ["TI_NSPIRE_LINK_CONFIG_DIR"] = _CONFIG_DIR
atexit.register(shutil.rmtree, _CONFIG_DIR, True)

from link import clipboard, recorder, settings as settings_mod
from link.live_view import LiveView
from link.remote import KeySender
from link import keys as keys_mod
from link.screenshot import Screen, decode_screen, has_jpeg_support
from link.usb_device import NspireDevice, NspireError, numbered_name
from link import gui


def gradient(width=320, height=240):
    rgb = bytearray()
    for y in range(height):
        for x in range(width):
            rgb += bytes((x * 255 // width, y * 255 // height, 128))
    return Screen(width, height, bytes(rgb))


class TestScreenDecoding(unittest.TestCase):

    def test_rgb565_to_rgb(self):
        pixels = struct.pack('<4H', 0xF800, 0x07E0, 0x001F, 0xFFFF)
        screen = decode_screen(4, 1, 16, bytes([255]) + pixels)
        self.assertEqual(screen.rgb, bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255]))

    def test_gray4_to_rgb(self):
        screen = decode_screen(4, 1, 4, bytes([255, 0x0F, 0xF0]))
        self.assertEqual(screen.rgb, bytes([0] * 3 + [255] * 3 + [255] * 3 + [0] * 3))

    def test_corrupted_data_raises(self):
        for bad in (b'', bytes([5]), bytes([200, 1])):
            with self.assertRaises(ValueError):
                decode_screen(4, 2, 4, bad)


@unittest.skipUnless(has_jpeg_support(), "Pillow not installed")
class TestImageFormats(unittest.TestCase):

    def setUp(self):
        from PIL import Image
        self.Image = Image
        self.screen = gradient()

    def open(self, data):
        return self.Image.open(io.BytesIO(data))

    def test_png_is_lossless_at_every_compression(self):
        sizes = []
        for level in (0, 6, 9):
            data = self.screen.to_png(level)
            image = self.open(data)
            self.assertEqual(image.format, 'PNG')
            self.assertEqual(image.convert('RGB').tobytes(), self.screen.rgb)
            sizes.append(len(data))
        self.assertGreater(sizes[0], sizes[2])  # 0 = no compression

    def test_jpeg_quality(self):
        small = self.screen.to_jpeg(20)
        default = self.screen.to_jpeg(80)
        best = self.screen.to_jpeg(100)
        for data in (small, default, best):
            image = self.open(data)
            self.assertEqual(image.format, 'JPEG')
            self.assertEqual(image.size, (320, 240))
        self.assertLess(len(small), len(default))
        self.assertLess(len(default), len(best))

    def test_encode_dispatch_and_ranges(self):
        self.assertTrue(self.screen.encode('jpg').startswith(b'\xff\xd8'))
        self.assertTrue(self.screen.encode('png').startswith(b'\x89PNG'))
        with self.assertRaises(ValueError):
            self.screen.encode('gif')
        with self.assertRaises(ValueError):
            self.screen.to_jpeg(0)
        with self.assertRaises(ValueError):
            self.screen.to_png(10)

    def test_ppm_for_tk(self):
        ppm = Screen(2, 1, bytes(6)).to_ppm()
        self.assertEqual(ppm, b'P6\n2 1\n255\n' + bytes(6))

    def test_jpeg_without_pillow_raises_clear_error(self):
        with mock.patch.dict(sys.modules, {'PIL': None}):
            with self.assertRaises(RuntimeError) as ctx:
                self.screen.to_jpeg()
        self.assertIn("Pillow", str(ctx.exception))


class TestSettings(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, 'sub', 'settings.json')

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_defaults(self):
        s = settings_mod.Settings(self.path)
        self.assertEqual(s.get('image_format'), 'jpg')
        self.assertEqual(s.get('jpeg_quality'), 80)
        self.assertFalse(s.get('copy_to_clipboard'))
        self.assertFalse(s.get('quick_save'))
        self.assertEqual(s.get('record_format'), 'mp4')
        self.assertFalse(s.get('record_microphone'))
        self.assertEqual(s.get('microphone_volume_db'), 0)

    def test_values_are_kept_between_sessions(self):
        s = settings_mod.Settings(self.path)
        s.update({'quick_save_folder': '/tmp/shots', 'quick_save_name': 'Lezione',
                  'image_format': 'png', 'microphone_volume_db': -12})
        s.save()
        again = settings_mod.Settings(self.path)
        self.assertEqual(again.get('quick_save_folder'), '/tmp/shots')
        self.assertEqual(again.get('quick_save_name'), 'Lezione')
        self.assertEqual(again.get('image_format'), 'png')
        self.assertEqual(again.get('microphone_volume_db'), -12)

    def test_invalid_stored_values_are_ignored(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, 'w') as f:
            json.dump({'jpeg_quality': 500, 'image_format': 'gif', 'unknown': 1,
                       'microphone_volume_db': 6, 'quick_save': 'yes',
                       'quick_save_name': 'ok'}, f)
        s = settings_mod.Settings(self.path)
        self.assertEqual(s.get('jpeg_quality'), 80)
        self.assertEqual(s.get('image_format'), 'jpg')
        self.assertEqual(s.get('microphone_volume_db'), 0)
        self.assertFalse(s.get('quick_save'))
        self.assertEqual(s.get('quick_save_name'), 'ok')

    def test_corrupted_file_gives_defaults(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, 'w') as f:
            f.write("{not json")
        self.assertEqual(settings_mod.Settings(self.path).get('jpeg_quality'), 80)

    def test_update_is_all_or_nothing(self):
        s = settings_mod.Settings(self.path)
        with self.assertRaises(ValueError):
            s.update({'jpeg_quality': 50, 'microphone_volume_db': 3})
        self.assertEqual(s.get('jpeg_quality'), 80)

    def test_volume_range(self):
        s = settings_mod.Settings(self.path)
        s.set('microphone_volume_db', -40)
        with self.assertRaises(ValueError):
            s.set('microphone_volume_db', 1)   # 0 dB is the maximum
        with self.assertRaises(ValueError):
            s.set('microphone_volume_db', -41)

    def test_file_view_settings(self):
        s = settings_mod.Settings(self.path)
        self.assertIs(s.get('dual_mode'), False)
        self.assertEqual(s.get('dual_orientation'), 'horizontal')
        s.update({'dual_mode': True, 'dual_orientation': 'vertical'})
        s.save()
        again = settings_mod.Settings(self.path)
        self.assertIs(again.get('dual_mode'), True)
        self.assertEqual(again.get('dual_orientation'), 'vertical')
        with self.assertRaises(ValueError):
            s.set('dual_orientation', 'diagonal')
        with self.assertRaises(ValueError):
            s.set('dual_mode', 'yes')

    def test_invalid_file_view_values_are_ignored(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, 'w') as f:
            json.dump({'dual_mode': 1, 'dual_orientation': 'single'}, f)
        s = settings_mod.Settings(self.path)
        self.assertIs(s.get('dual_mode'), False)
        self.assertEqual(s.get('dual_orientation'), 'horizontal')


class TestQuickSaveNames(unittest.TestCase):

    def setUp(self):
        gui.i18n.set_language('en')
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_clean_name(self):
        self.assertEqual(gui.clean_file_name("  Lezione 1 "), "Lezione 1")
        self.assertEqual(gui.clean_file_name("shot.JPG"), "shot")
        self.assertEqual(gui.clean_file_name("shot.png"), "shot")
        self.assertEqual(gui.clean_file_name("v1.2"), "v1.2")

    def test_invalid_names(self):
        for bad in ("", "   ", ".jpg", "a/b", "a\\b", "what?", "..", 'x"y', "a:b"):
            with self.assertRaises(ValueError, msg=bad):
                gui.clean_file_name(bad)

    def test_free_name(self):
        self.assertEqual(gui.free_file_name(self.dir, "TI", ".jpg"), "TI (2).jpg")
        for name in ("TI (2).jpg", "TI (3).jpg"):
            open(os.path.join(self.dir, name), 'w').close()
        self.assertEqual(gui.free_file_name(self.dir, "TI", ".jpg"), "TI (4).jpg")

    def test_calculator_dates(self):
        self.assertEqual(gui._format_calc_date(0), "—")
        self.assertEqual(gui._format_calc_date(7800), "—")  # CX: seconds since power-on
        self.assertEqual(gui._format_calc_date(1700000000), "2023-11-14 22:13")


PACTL = """Source #51
\tState: SUSPENDED
\tName: alsa_output.example.analog-stereo.monitor
\tDescription: Monitor of Built-in Audio
Source #52
\tName: alsa_input.example.analog-stereo
\tDescription: Built-in Audio Analog Stereo
Source #60
\tName: bluez_input.headset
\tDescription: Bluetooth Headset
"""

DSHOW_NEW = """[dshow @ 0001] "Integrated Camera" (video)
[dshow @ 0001]   Alternative name "@device_pnp_x"
[dshow @ 0001] "Microphone Array (Realtek)" (audio)
[dshow @ 0001]   Alternative name "@device_cm_y"
"""

DSHOW_OLD = """[dshow @ 0001] DirectShow video devices
[dshow @ 0001]  "Integrated Camera"
[dshow @ 0001] DirectShow audio devices
[dshow @ 0001]  "Microfono (USB Audio)"
[dshow @ 0001]     Alternative name "@device_cm_z"
"""

AVFOUNDATION = """[AVFoundation indev @ 0x1] AVFoundation video devices:
[AVFoundation indev @ 0x1] [0] FaceTime HD Camera
[AVFoundation indev @ 0x1] AVFoundation audio devices:
[AVFoundation indev @ 0x1] [0] MacBook Pro Microphone
[AVFoundation indev @ 0x1] [1] External Mic
"""


class TestMicrophoneParsing(unittest.TestCase):

    def test_pactl(self):
        self.assertEqual(recorder.parse_pactl_sources(PACTL), [
            ('alsa_input.example.analog-stereo', 'Built-in Audio Analog Stereo'),
            ('bluez_input.headset', 'Bluetooth Headset')])

    def test_dshow(self):
        self.assertEqual(recorder.parse_dshow_devices(DSHOW_NEW),
                         [('Microphone Array (Realtek)', 'Microphone Array (Realtek)')])
        self.assertEqual(recorder.parse_dshow_devices(DSHOW_OLD),
                         [('Microfono (USB Audio)', 'Microfono (USB Audio)')])

    def test_avfoundation(self):
        self.assertEqual(recorder.parse_avfoundation_devices(AVFOUNDATION),
                         [('0', 'MacBook Pro Microphone'), ('1', 'External Mic')])


@unittest.skipUnless(recorder.ffmpeg_path(), "ffmpeg not installed")
class TestRecorder(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ffmpeg = recorder.ffmpeg_path()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def probe(self, path):
        out = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries',
             'stream=codec_type,width,height:format=duration,format_name', '-of', 'json', path],
            capture_output=True, check=True).stdout
        return json.loads(out)

    def test_command_video_only(self):
        cmd = recorder.build_command(self.ffmpeg, 'out.mp4', 'mp4', 320, 240)
        self.assertNotIn('-af', cmd)
        self.assertNotIn('1:a', cmd)
        self.assertIn('+faststart', cmd)
        self.assertEqual(cmd[-1], 'out.mp4')

    def test_command_with_microphone_and_volume(self):
        with mock.patch.object(recorder, '_audio_input',
                               return_value=['-f', 'pulse', '-i', 'mic1']):
            cmd = recorder.build_command(self.ffmpeg, 'out.mkv', 'mkv', 320, 240,
                                         microphone='mic1', volume_db=-12)
        self.assertIn('volume=-12dB', cmd)
        self.assertIn('mic1', cmd)
        self.assertIn('-shortest', cmd)
        self.assertNotIn('+faststart', cmd)

    def record(self, record_format, seconds=2.5, microphone=None):
        frames = [gradient(), Screen(320, 240, bytes(320 * 240 * 3))]
        count = [0]

        def get():
            count[0] += 1
            return frames[(count[0] // 5) % 2]

        path = os.path.join(self.dir, f"video.{record_format}")
        rec = recorder.Recorder(path, record_format, get, microphone=microphone)
        rec.start()
        time.sleep(seconds)
        self.assertIsNone(rec.stop())
        return self.probe(path)

    def test_record_mp4(self):
        info = self.record('mp4')
        video = [s for s in info['streams'] if s['codec_type'] == 'video']
        self.assertEqual((video[0]['width'], video[0]['height']), (640, 480))
        self.assertIn('mp4', info['format']['format_name'])
        self.assertAlmostEqual(float(info['format']['duration']), 2.5, delta=1.0)

    def test_record_mkv(self):
        info = self.record('mkv')
        self.assertIn('matroska', info['format']['format_name'])

    def test_missing_ffmpeg(self):
        with mock.patch.object(recorder, 'ffmpeg_path', return_value=None):
            rec = recorder.Recorder('x.mp4', 'mp4', lambda: gradient())
            with self.assertRaises(recorder.FfmpegMissing):
                rec.start()

    def test_bad_ffmpeg_input_reports_error(self):
        frames = gradient()
        path = os.path.join(self.dir, "bad.mkv")
        with mock.patch.object(recorder, '_audio_input',
                               return_value=['-f', 'no_such_input_format', '-i', 'x']):
            rec = recorder.Recorder(path, 'mkv', lambda: frames, microphone='x')
            with self.assertRaises(recorder.RecorderError):
                rec.start()

    @unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('pactl'),
                         "Linux with pactl only")
    def test_missing_microphone_is_reported(self):
        # PipeWire would silently record from the default microphone instead
        with mock.patch.object(recorder, 'list_microphones',
                               return_value=[('mic1', 'Microphone 1')]):
            with self.assertRaises(recorder.RecorderError) as ctx:
                recorder.build_command(self.ffmpeg, 'x.mkv', 'mkv', 320, 240,
                                       microphone='unplugged_headset')
            self.assertIn("not available", str(ctx.exception))
            cmd = recorder.build_command(self.ffmpeg, 'x.mkv', 'mkv', 320, 240,
                                         microphone='mic1')
            self.assertIn('mic1', cmd)


class TestBackupArchive(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def make_zip(self, entries):
        path = os.path.join(self.dir, 'b.zip')
        with zipfile.ZipFile(path, 'w') as z:
            for name, data in entries:
                z.writestr(name, data)
        return path

    def test_contents(self):
        path = self.make_zip([('a/', b''), ('a/b/c.tns', b'123'), ('top.tns', b'4'),
                              ('empty/', b'')])
        info = NspireDevice.inspect_backup(path)
        self.assertEqual(sorted(info['files']), [('a/b/c.tns', 3), ('top.tns', 1)])
        self.assertEqual(info['folders'], ['a', 'empty', 'a/b'])
        self.assertEqual(info['bytes'], 4)

    def test_unsafe_names_are_refused(self):
        for bad in ('../evil.tns', 'a/../../evil.tns', 'a/./b.tns'):
            path = self.make_zip([(bad, b'x')])
            with self.assertRaises(NspireError, msg=bad):
                NspireDevice.inspect_backup(path)

    def test_not_a_zip(self):
        path = os.path.join(self.dir, 'x.zip')
        with open(path, 'wb') as f:
            f.write(b'not a zip')
        with self.assertRaises(NspireError):
            NspireDevice.inspect_backup(path)


    def test_backup_skips_files_that_cannot_be_restored(self):
        # Reading NspireLogs.zip made the real calculator stop answering:
        # the backup must not even try to read non-.tns files.
        tree = {'/': [('NspireLogs.zip', False, 0), ('docs', True, 0), ('a.tns', False, 3)],
                '/docs': [('b.tns', False, 2), ('readme.txt', False, 5)]}
        device = NspireDevice.__new__(NspireDevice)
        device.list_dir = lambda path: [
            {'name': n, 'path': (path.rstrip('/') + '/' + n), 'is_dir': d, 'size': sz,
             'date': 0} for n, d, sz in tree[path]]
        read = []

        def read_file(path, progress_callback=None):
            read.append(path)
            if not path.endswith('.tns'):
                raise AssertionError(f"tried to read {path}")
            return b'x' * (3 if path == '/a.tns' else 2)
        device.read_file = read_file
        path = os.path.join(self.dir, 'full.zip')
        summary = device.backup_to_zip(path)
        self.assertEqual(sorted(read), ['/a.tns', '/docs/b.tns'])
        self.assertEqual(sorted(summary['skipped']), ['/NspireLogs.zip', '/docs/readme.txt'])
        self.assertEqual((summary['files'], summary['folders'], summary['bytes']), (2, 1, 5))
        with zipfile.ZipFile(path) as z:
            self.assertEqual(sorted(z.namelist()), ['a.tns', 'docs/', 'docs/b.tns'])


class TestSessionRecovery(unittest.TestCase):
    """After a failed transfer the USB session is restarted, not continued."""

    def test_broken_handle_is_reopened(self):
        device = NspireDevice.__new__(NspireDevice)
        device._lock = threading.RLock()
        old = mock.Mock(broken=True)
        new = mock.Mock(broken=False)
        device.handle, device.is_open = old, True

        def fake_open():
            device.handle, device.is_open = new, True
            return True
        device.open = fake_open
        with device._lock:
            self.assertIs(device._get_handle(), new)
        old.close.assert_called_once()
        with device._lock:
            self.assertIs(device._get_handle(), new)  # healthy: kept

    def test_usb_errors_mark_handle_broken(self):
        import errno
        import usb.core
        from link.protocol import Handle, ProtocolTimeoutError, ProtocolError, NoDeviceError
        usb_device = mock.Mock(idProduct=0xe012)
        for err, exc, broken in ((errno.ETIMEDOUT, ProtocolTimeoutError, True),
                                 (errno.EIO, ProtocolError, True),
                                 (errno.ENODEV, NoDeviceError, False)):
            handle = Handle(usb_device)
            handle._ensure_open = lambda: None
            handle.handle = mock.Mock()
            handle.handle.read.side_effect = usb.core.USBError('x', errno=err)
            with self.assertRaises(exc):
                handle._bulk_read(64)
            self.assertEqual(handle.broken, broken, err)


class TestProtectedFiles(unittest.TestCase):
    """NspireLogs.zip must never be read: it froze the calculator."""

    def device(self):
        device = NspireDevice.__new__(NspireDevice)
        device._lock = threading.RLock()
        device._get_handle = mock.Mock(side_effect=AssertionError("USB used"))
        return device

    def test_names(self):
        from link.usb_device import is_protected_file
        for path in ('/NspireLogs.zip', 'NspireLogs.zip', '/a/nspirelogs.ZIP'):
            self.assertTrue(is_protected_file(path), path)
        for path in ('/NspireLogs.zip.tns', '/logs.zip', '/NspireLogs'):
            self.assertFalse(is_protected_file(path), path)

    def test_read_and_copy_are_refused_without_touching_usb(self):
        from link.usb_device import ProtectedFileError
        device = self.device()
        with self.assertRaises(ProtectedFileError):
            device.read_file('/NspireLogs.zip')
        device._check_destination_free = lambda dest: None
        with self.assertRaises(ProtectedFileError):
            device.copy_file('/NspireLogs.zip', '/copy.zip')
        device._get_handle.assert_not_called()

    def test_folder_download_skips_them(self):
        device = self.device()
        device.list_dir = lambda path: [
            {'name': 'NspireLogs.zip', 'path': '/d/NspireLogs.zip', 'is_dir': False, 'size': 0},
            {'name': 'a.tns', 'path': '/d/a.tns', 'is_dir': False, 'size': 1}]
        device.read_file = lambda path, progress_callback=None: b'x'
        out = tempfile.mkdtemp()
        try:
            skipped = device.download_directory('/d', os.path.join(out, 'd'))
            self.assertEqual(skipped, ['/d/NspireLogs.zip'])
            self.assertEqual(os.listdir(os.path.join(out, 'd')), ['a.tns'])
        finally:
            shutil.rmtree(out)


class TestKeyPresses(unittest.TestCase):
    """Remote control: packet format, key table, keyboard mapping, sender."""

    def handle(self):
        from link.protocol import Handle
        handle = Handle(mock.Mock(idProduct=0xe012))
        handle._initialize = lambda: None
        handle.sent = []
        handle._data_write = lambda data: handle.sent.append((handle.device_sid, data))
        handle._service_disconnect = lambda: setattr(handle, 'connected', False)
        return handle

    def test_packets(self):
        # Format of libticalcs nsp_cmd_s_key, checked on a CX CAS (OS 4.5.3)
        handle = self.handle()
        handle.send_key(0x616600)  # 'a'
        self.assertEqual(len(handle.sent), 2)
        (sid1, first), (sid2, second) = handle.sent
        self.assertEqual((sid1, sid2), (0x4042, 0x4042))
        self.assertEqual(first, bytes.fromhex('01000080'))
        expected = bytearray(26)
        expected[4], expected[5] = 0x08, 0x02
        expected[6], expected[8], expected[24] = 0x61, 0x66, 0x00
        self.assertEqual(second, bytes(expected))
        self.assertFalse(handle.connected)

    def test_invalid_code(self):
        handle = self.handle()
        for code in (-1, 0x1000000):
            with self.assertRaises(ValueError):
                handle.send_key(code)
        self.assertEqual(handle.sent, [])

    def test_service_closed_after_error(self):
        handle = self.handle()
        def fail(data):
            raise RuntimeError("usb")
        handle._data_write = fail
        with self.assertRaises(RuntimeError):
            handle.send_key(0x0D1000)
        self.assertFalse(handle.connected)

    def test_key_table(self):
        from link import keys
        self.assertEqual(keys.KEY_CODES['ENTER'], 0x0D1000)
        self.assertEqual(keys.key_code('A'), 0x616600)
        self.assertEqual(keys.key_code('A', shift=True), 0x416600)
        self.assertEqual(keys.key_code('ENTER', ctrl=True), 0x00A600)  # approx
        self.assertEqual(keys.key_code('SEVEN', shift=True), keys.KEY_CODES['SEVEN'])
        self.assertEqual(keys.key_code('DOC'), 0x00FE00)
        self.assertEqual(keys.key_code('LN'), 0x00A900)
        self.assertEqual(keys.key_code('E_POWER'), 0x00A500)    # found on OS 4.5.3
        self.assertEqual(keys.key_code('TRIG'), 0x007600)
        self.assertEqual(keys.key_code('BACK_SPACE', ctrl=True), 0x00E300)  # clear
        # codes with a modifier byte would leave ctrl/shift held: never sent
        for name in ('CTRL', 'SHIFT', 'CTRL_SHIFT', 'SHIFT_HOLD_LEFT'):
            self.assertIsNone(keys.sendable(name), name)
        self.assertIsNone(keys.key_code('ON'))
        self.assertIsNone(keys.key_code('ON', ctrl=True))  # would switch it off
        self.assertIsNone(keys.key_code('NO_SUCH_KEY'))

    def test_computer_keyboard(self):
        from link import keys
        K = keys.KEY_CODES
        cases = [(('a', 'a'), {}, K['A']), (('A', 'A'), {'shift': True}, K['SHIFT_A']),
                 (('7', '7'), {}, K['SEVEN']), (('asterisk', '*'), {}, K['TIMES']),
                 (('slash', '/'), {}, K['SLASH']), (('minus', '-'), {}, K['MINUS']),
                 (('asciicircum', '^'), {}, K['POWER']), (('bar', '|'), {}, K['SUCH_THAT']),
                 (('space', ' '), {}, K['SPACE']), (('Return', '\r'), {}, K['ENTER']),
                 (('Return', '\r'), {'ctrl': True}, K['CTRL_ENTER']),
                 (('KP_Enter', '\r'), {}, K['ENTER']),
                 (('BackSpace', '\x08'), {}, K['BACK_SPACE']),
                 (('Escape', '\x1b'), {}, K['ESC']), (('Up', ''), {}, K['UP']),
                 (('Left', ''), {'shift': True}, K['SHIFT_LEFT']),
                 (('ISO_Left_Tab', ''), {'shift': True}, K['SHIFT_TAB'])]
        for (keysym, char), mods, code in cases:
            self.assertEqual(keys.keyboard_code(keysym, char, **mods), code, keysym)
        for keysym, char in (('numbersign', '#'), ('F5', ''), ('c', 'c')):
            ctrl = keysym == 'c'
            self.assertIsNone(keys.keyboard_code(keysym, char, ctrl=ctrl), keysym)
        for char in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-*/^()=,.':
            self.assertIn(char, keys.CHAR_CODES, char)

    def test_sender_keeps_the_order(self):
        sent = []
        sender = KeySender(lambda code: (time.sleep(0.01), sent.append(code)))
        for code in range(20):
            sender.press(code)
        deadline = time.monotonic() + 5
        while len(sent) < 20 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(sent, list(range(20)))
        self.assertEqual(sender.sent, 20)
        sender.stop()

    def test_sender_drops_the_rest_after_an_error(self):
        sent = []
        gate = threading.Event()

        def send(code):
            gate.wait(5)
            if code == 2:
                raise RuntimeError("unplugged")
            sent.append(code)
        sender = KeySender(send)
        for code in range(6):
            sender.press(code)
        gate.set()
        deadline = time.monotonic() + 5
        while sender.pending and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.1)
        self.assertEqual(sent, [0, 1])
        self.assertEqual(sender.take_errors(), ["unplugged"])
        self.assertEqual(sender.take_errors(), [])
        sender.press(9)  # works again afterwards
        deadline = time.monotonic() + 5
        while 9 not in sent and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(sent, [0, 1, 9])
        sender.stop()

    def test_pointer_packets(self):
        # Pointer events found by experiment on a CX CAS (OS 4.5.3):
        # x and y are 16-bit little-endian at event[11:13] and [15:17]
        from link import protocol
        handle = self.handle()
        handle.move_pointer(280, 239)
        self.assertEqual(len(handle.sent), 2)
        (sid1, first), (sid2, second) = handle.sent
        self.assertEqual((sid1, sid2), (0x4042, 0x4042))
        self.assertEqual(first, bytes.fromhex('01000080'))
        expected = bytearray(26)
        expected[4], expected[5] = 0x01, 0x01
        expected[12], expected[13] = 0x18, 0x01      # x = 280 = 0x0118
        expected[16] = 239
        self.assertEqual(second, bytes(expected))
        self.assertEqual(second[9:12], b'\0\0\0')   # event[8:11]: nothing
        self.assertFalse(handle.connected)

    def test_click_is_down_up_without_a_move(self):
        handle = self.handle()
        handle.click(280, 60)
        events = [data for sid, data in handle.sent if data[0] == 0 and len(data) == 26]
        self.assertEqual(len(handle.sent), 4)          # 2 packets for each event
        self.assertEqual([e[4] for e in events], [0x02, 0x04])
        for e in events:
            self.assertEqual(e[5], 0x01)
            self.assertEqual(int.from_bytes(e[12:14], 'little'), 280)
            self.assertEqual(int.from_bytes(e[16:18], 'little'), 60)

    def test_pointer_range_is_checked(self):
        for x, y in ((-1, 0), (320, 0), (0, 240), (0, -1)):
            handle = self.handle()
            with self.assertRaises(ValueError):
                handle.click(x, y)
            with self.assertRaises(ValueError):
                handle.move_pointer(x, y)
            self.assertEqual(handle.sent, [])
        with self.assertRaises(ValueError):
            self.handle()._send_pointer(0x08, 1, 1)
        handle = self.handle()
        handle.click(319, 239)
        handle.move_pointer(0, 0)
        self.assertEqual(len(handle.sent), 6)

    def test_sender_orders_keys_and_taps(self):
        log = []
        sender = KeySender(lambda code: log.append(('key', code)),
                           lambda x, y: log.append(('tap', x, y)))
        sender.press(1)
        sender.tap(10, 20)
        sender.press(2)
        sender.tap(30, 40)
        deadline = time.monotonic() + 5
        while len(log) < 4 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(log, [('key', 1), ('tap', 10, 20), ('key', 2), ('tap', 30, 40)])
        self.assertEqual(sender.sent, 4)
        sender.stop()

    def test_failed_tap_drops_the_rest(self):
        log = []
        gate = threading.Event()

        def tap(x, y):
            gate.wait(5)
            raise RuntimeError("unplugged")
        sender = KeySender(log.append, tap)
        sender.tap(1, 2)
        sender.press(5)
        sender.tap(3, 4)
        gate.set()
        time.sleep(0.3)
        self.assertEqual(log, [])
        self.assertEqual(sender.take_errors(), ["unplugged"])
        self.assertEqual(sender.pending, 0)
        sender.stop()

    def test_tap_needs_a_tap_function(self):
        sender = KeySender(lambda code: None)
        with self.assertRaises(RuntimeError):
            sender.tap(1, 1)

    def test_stop_discards_pending_keys(self):
        sent = []
        gate = threading.Event()
        sender = KeySender(lambda code: (gate.wait(5), sent.append(code)))
        for code in range(5):
            sender.press(code)
        time.sleep(0.05)
        sender.stop(timeout=0)
        gate.set()
        time.sleep(0.2)
        self.assertLessEqual(len(sent), 1)  # only the key being sent


class TestKeypads(unittest.TestCase):
    """Keypads of the remote control: same keys and places as the calculators."""

    def keypads(self):
        from link import keypads
        return keypads, {m: keypads.keypad(m) for m in keypads.KEYPADS}

    def test_every_key_can_be_pressed_or_is_marked_unavailable(self):
        K, pads = self.keypads()
        special = (None, K.SHIFT, K.CTRL, K.OFF, K.CAPS)
        unavailable = {}
        for model, pad in pads.items():
            for key in pad.keys:
                for action in (key.action, key.ctrl):
                    names = action if isinstance(action, tuple) else (action,)
                    for name in names:
                        if name in special:
                            continue
                        self.assertIsNotNone(keys_mod.sendable(name), f"{model} {key.id} {name}")
                if key.action is None:
                    unavailable.setdefault(model, set()).add(key.id)
        # no USB code is known for the scratchpad key; the Clickpad "on" key
        # only switches the calculator on (and off with ctrl): not sent
        for model in ('cx2_cas', 'cx2', 'cx_cas', 'cx', 'touchpad'):
            self.assertEqual(unavailable[model], {'scratchpad'}, model)
        self.assertEqual(unavailable['clickpad'], {'g50'})

    def test_layout_is_consistent(self):
        K, pads = self.keypads()
        for model, pad in pads.items():
            ids = [k.id for k in pad.keys]
            self.assertEqual(len(ids), len(set(ids)), model)
            for k in pad.keys:
                self.assertTrue(0 <= k.x and k.x + k.w <= pad.width, f"{model} {k.id}")
                self.assertTrue(10 <= k.y and k.y + k.h <= pad.height, f"{model} {k.id}")
            # no key outline enters another key (real shapes: octagons, circles)
            for a in pad.keys:
                for b in pad.keys:
                    if a is b:
                        continue
                    inside = [p for p in a.polygon() if b.contains(*p)]
                    self.assertFalse(inside, f"{model}: {a.id} overlaps {b.id}")

    def test_cx_layout(self):
        K, pads = self.keypads()
        for model in ('cx_cas', 'cx', 'cx2_cas', 'cx2', 'touchpad'):
            pad = pads[model]
            key = pad.key
            def row(*ids):
                ys = {key(i).y for i in ids}
                self.assertEqual(len(ys), 1, f"{model} {ids} not on one row")
                xs = [key(i).x for i in ids]
                self.assertEqual(xs, sorted(xs), f"{model} {ids} not in this order")
            row('esc', 'on'); row('scratchpad', 'doc'); row('tab', 'menu')
            row('ctrl', 'shift', 'var', 'del')
            row('f0', 'f1', 'n7', 'n8', 'n9', 'r0', 'r1')       # = trig 7 8 9 templates catalog
            row('f2', 'f3', 'n4', 'n5', 'n6', 'r2', 'r3')       # ^ x² 4 5 6 × ÷
            row('f4', 'f5', 'n1', 'n2', 'n3', 'r4', 'r5')       # eˣ 10ˣ 1 2 3 + −
            row('f6', 'f7', 'n0', 'n.', 'n(−)', 'enter')        # ( ) 0 . (−) enter
            row('lEXP', 'lA', 'lB', 'lC', 'lD', 'lE', 'lF', 'lG', 'lQUESTION_MARK')
            row('lPI', 'lH', 'lN', 'lFLAG'); row('lCOMMA', 'lO', 'lU', 'lNEW_LINE')
            row('lV', 'lW', 'lX', 'lY', 'lZ', 'space')
            labels = {k.id: (k.label, k.sub) for k in pad.keys}
            self.assertEqual(labels['f0'], ('=', '≠≥▸'))
            self.assertEqual(labels['f4'], ('eˣ', 'ln'))
            self.assertEqual(labels['n.'], ('.', 'capture'))
            self.assertEqual(labels['enter'], ('enter', '≈'))
            self.assertEqual(labels['del'], ('del ←', 'clear'))
            self.assertEqual(key('f4').ctrl, 'LN')
            self.assertEqual(key('r0').ctrl, ('COLON', 'EQUAL'))  # :=
            self.assertEqual(key('on').ctrl, K.OFF)
            self.assertEqual(key('shift').ctrl, K.CAPS)
        # colours: the CAS has grey number keys, the CX white ones
        self.assertNotEqual(pads['cx_cas'].theme['num'], pads['cx'].theme['num'])
        self.assertEqual(pads['cx_cas'].key('lX').style, 'xyz')

    def test_clickpad_layout(self):
        K, pads = self.keypads()
        pad = pads['clickpad']
        grid = [[pad.key(f'g{r}{c}').label for c in range(5)] for r in range(6)]
        self.assertEqual(grid[0], ['⇧', 'var', '(', ')', '📖'])
        self.assertEqual(grid[1], ['^', 'sin', 'cos', 'tan', '÷'])
        self.assertEqual(grid[2], ['x²', '7', '8', '9', '×'])
        self.assertEqual(grid[5], ['on', '0', '.', '(−)', 'enter'])
        letters = sorted(k.label for k in pad.keys if k.style == 'letter')
        self.assertEqual(letters, list('ABCDEFGHIJKLMNOPQRSTUVWXYZ'))
        self.assertTrue(all(k.sub_inside for k in pad.keys if k.id.startswith('g') and k.sub))

    def test_model_detection(self):
        K, _ = self.keypads()
        self.assertEqual(K.detect_model({'hw_type': 'CasCx', 'name': 'TI-Nspire CX CAS'}),
                         'cx_cas')
        self.assertEqual(K.detect_model({'hw_type': 'NonCasCx', 'name': 'TI-Nspire CX'}), 'cx')
        self.assertEqual(K.detect_model({'name': 'TI-Nspire CX II CAS'}, True), 'cx2_cas')
        self.assertEqual(K.detect_model({'name': 'TI-Nspire CX II'}, True), 'cx2')
        self.assertEqual(K.detect_model(None, True), 'cx2')
        self.assertEqual(K.detect_model({'hw_type': 'Cas'}), 'touchpad')
        self.assertEqual(K.detect_model(None), 'touchpad')


class TestLiveView(unittest.TestCase):

    def test_frames_and_fps(self):
        def capture():
            time.sleep(0.05)
            return gradient(4, 2)
        live = LiveView(capture, pause=0)
        live.start()
        time.sleep(0.6)
        frame_id, screen = live.latest()
        live.stop()
        self.assertFalse(live.running)
        self.assertGreater(frame_id, 5)
        self.assertEqual(screen.width, 4)
        self.assertGreater(live.fps(), 5)

    def test_error_stops_the_live_view(self):
        def capture():
            raise RuntimeError("unplugged")
        live = LiveView(capture)
        live.start()
        time.sleep(0.2)
        self.assertFalse(live.running)
        self.assertEqual(live.error, "unplugged")


class TestClipboard(unittest.TestCase):

    def test_rgba_conversion(self):
        screen = Screen(2, 1, bytes([1, 2, 3, 4, 5, 6]))
        self.assertEqual(clipboard._rgba(screen), bytes([1, 2, 3, 255, 4, 5, 6, 255]))

    def test_copykitten_is_used_first(self):
        kitten = mock.Mock()
        screen = gradient(4, 3)
        run = mock.Mock(return_value=mock.Mock(returncode=0))
        with mock.patch.object(clipboard, 'copykitten', kitten), \
                mock.patch.object(clipboard.subprocess, 'run', run), \
                mock.patch.object(clipboard, '_copy_with_command') as command:
            clipboard.copy_image(screen)
        command.assert_not_called()
        if sys.platform.startswith('linux'):
            # a fresh process makes the detached copy: never fork the GUI
            kitten.copy_image.assert_not_called()
            args, kwargs = run.call_args
            self.assertEqual(args[0][1:], ['-m', 'link.clipboard', '4', '3'])
            self.assertEqual(kwargs['input'], clipboard._rgba(screen))
            self.assertNotEqual(kwargs['stderr'], subprocess.PIPE)
        else:
            kitten.copy_image.assert_called_once_with(clipboard._rgba(screen), 4, 3)

    @unittest.skipUnless(sys.platform.startswith('linux'), "Linux helper process")
    def test_helper_error_is_reported(self):
        def failing_run(cmd, stderr=None, **kw):
            stderr.write(b"Traceback...\nclipboard not available\n")
            return mock.Mock(returncode=1)
        with mock.patch.object(clipboard, 'copykitten', mock.Mock()), \
                mock.patch.object(clipboard.subprocess, 'run', failing_run), \
                mock.patch.object(clipboard, '_linux_command', return_value=None):
            with self.assertRaises(clipboard.ClipboardError) as ctx:
                clipboard.copy_image(gradient(2, 2))
        self.assertEqual(str(ctx.exception), "clipboard not available")

    @unittest.skipUnless(sys.platform.startswith('linux'), "Linux fallbacks")
    def test_fallback_to_command_line_tools(self):
        kitten = mock.Mock()
        with mock.patch.object(clipboard, 'copykitten', kitten), \
                mock.patch.object(clipboard, '_copy_with_copykitten',
                                  side_effect=clipboard.ClipboardError("no X11")), \
                mock.patch.object(clipboard, '_linux_command', return_value=['xclip']), \
                mock.patch.object(clipboard, '_copy_with_command') as command:
            clipboard.copy_image(gradient(2, 2))
        command.assert_called_once()
        self.assertTrue(command.call_args[0][1].startswith(b'\x89PNG'))

    def test_copykitten_error_without_fallback(self):
        kitten = mock.Mock()
        with mock.patch.object(clipboard, 'copykitten', kitten), \
                mock.patch.object(clipboard, '_copy_with_copykitten',
                                  side_effect=clipboard.ClipboardError("clipboard busy")), \
                mock.patch.object(clipboard, '_linux_command', return_value=None):
            with self.assertRaises(clipboard.ClipboardError) as ctx:
                clipboard.copy_image(gradient(2, 2))
        self.assertNotIsInstance(ctx.exception, clipboard.ClipboardToolMissing)
        self.assertIn("clipboard busy", str(ctx.exception))

    def test_nothing_installed(self):
        with mock.patch.object(clipboard, 'copykitten', None), \
                mock.patch.object(clipboard, '_linux_command', return_value=None):
            with self.assertRaises(clipboard.ClipboardToolMissing) as ctx:
                clipboard.copy_image(gradient(2, 2))
        self.assertEqual(ctx.exception.tool, 'copykitten')
        self.assertIn('pip install', ctx.exception.command)

    def test_linux_tool_choice(self):
        with mock.patch.dict(os.environ, {'WAYLAND_DISPLAY': '', 'DISPLAY': ':0'}), \
                mock.patch.object(clipboard.shutil, 'which', return_value='/usr/bin/xclip'):
            self.assertEqual(clipboard._linux_command()[0], 'xclip')
        with mock.patch.dict(os.environ, {'WAYLAND_DISPLAY': 'wayland-0'}), \
                mock.patch.object(clipboard.shutil, 'which', return_value='/usr/bin/wl-copy'):
            self.assertEqual(clipboard._linux_command()[0], 'wl-copy')
        with mock.patch.dict(os.environ, {'WAYLAND_DISPLAY': '', 'DISPLAY': ':0'}), \
                mock.patch.object(clipboard.shutil, 'which', return_value=None):
            self.assertIsNone(clipboard._linux_command())

    @unittest.skipUnless(clipboard.copykitten is not None and sys.platform.startswith('linux')
                         and os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY'),
                         "needs copykitten and an X11 session")
    def test_image_stays_after_the_copying_program_exits(self):
        """Copy from a separate process, let it exit, then paste."""
        screen = gradient(16, 8)
        code = ("import sys; sys.path.insert(0, sys.argv[1]);"
                "from link import clipboard; from link.screenshot import Screen;"
                "clipboard.copy_image(Screen(16, 8, bytes.fromhex(sys.argv[2])))")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        start = time.monotonic()
        subprocess.run([sys.executable, '-c', code, root, screen.rgb.hex()],
                       check=True, timeout=20)
        self.assertLess(time.monotonic() - start, 5)  # no wait for the background copy
        time.sleep(0.5)
        data, width, height = clipboard.copykitten.paste_image()
        self.assertEqual((width, height), (16, 8))
        self.assertEqual(data, clipboard._rgba(screen))


def _tk_root():
    """A hidden Tk root, or None when there is no display."""
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError:
        return None
    root.geometry('+0+0')
    return root


def _pump(root, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


class TestButtonHover(unittest.TestCase):
    """Buttons refreshed by a periodic poll must keep their hover highlight.

    Regression: config(state=...) every 100 ms reset the "active" flag, so
    the buttons lit up only for an instant when the pointer was over them.
    """

    def setUp(self):
        self.root = _tk_root()
        if self.root is None:
            self.skipTest("no display")
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        if getattr(self, 'root', None) is not None:
            self.root.destroy()
        shutil.rmtree(getattr(self, 'tmp', ''), ignore_errors=True)

    def test_sync_button_keeps_active_flag(self):
        from tkinter import ttk
        btn = ttk.Button(self.root, text='a')
        btn.pack()
        self.root.update()
        btn.state(['active'])
        for _ in range(5):
            gui._sync_button(btn, text='a', enabled=True)
        self.assertTrue(btn.instate(['active']))
        gui._sync_button(btn, text='b', enabled=False)
        self.assertEqual(btn.cget('text'), 'b')
        self.assertTrue(btn.instate(['disabled']))
        gui._sync_button(btn, enabled=True)
        self.assertFalse(btn.instate(['disabled']))

    def test_screenshot_panel_keeps_hover_while_polling(self):
        session = gui.ScreenSession(settings_mod.Settings(os.path.join(self.tmp, 's.json')))
        panel = gui.ScreenshotPanel(self.root, session)
        panel.frame.pack()
        self.root.update()
        buttons = [panel.capture_btn, panel.live_btn, panel.record_btn, panel.options_btn]
        for b in buttons:
            b.state(['active'])
        _pump(self.root, 0.5)    # several polls (every 100 ms)
        for b in buttons:
            self.assertTrue(b.instate(['active']), b.cget('text'))
        self.assertTrue(panel.save_btn.instate(['disabled']))  # nothing captured yet
        panel._destroyed = True

    def test_remote_screen_click_taps_the_point(self):
        session = gui.ScreenSession(settings_mod.Settings(os.path.join(self.tmp, 's.json')))
        taps = []
        remote = gui.RemoteControlWindow(self.root, session)
        session.device = mock.Mock(is_open=True)   # after the window: no live view
        session.device.move_pointer = lambda x, y: taps.append(('move', x, y))
        session.device.click = lambda x, y: taps.append(('click', x, y))
        try:
            self.root.update()
            # no frame shown yet: the click is ignored
            remote.screen.event_generate('<Button-1>', x=200, y=100)
            self.root.update()
            time.sleep(0.1)
            self.assertEqual(taps, [])
            remote._photo = gui.tk.PhotoImage(master=remote.win, width=640, height=480)
            remote.screen.event_generate('<Button-1>', x=200, y=100)
            # the status is read right away: a real key typed on the display may follow
            remote.screen.event_generate('<Button-1>', x=639, y=479)
            status = remote.status.cget('text')
            self.root.update()
            deadline = time.monotonic() + 5
            while len(taps) < 4 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(taps, [('move', 100, 50), ('click', 100, 50),
                                    ('move', 319, 239), ('click', 319, 239)])
            self.assertEqual(status, gui._t('REMOTE_TAPPED', x=319, y=239))
            # a smaller image is centred in the label: the margin is outside it
            taps.clear()
            remote._photo = gui.tk.PhotoImage(master=remote.win, width=200, height=100)
            left, top = (remote.screen.winfo_width() - 200) // 2, \
                (remote.screen.winfo_height() - 100) // 2
            remote.screen.event_generate('<Button-1>', x=5, y=5)
            remote.screen.event_generate('<Button-1>', x=left + 20, y=top + 10)
            self.root.update()
            deadline = time.monotonic() + 5
            while len(taps) < 2 and time.monotonic() < deadline:
                time.sleep(0.01)
            time.sleep(0.1)
            self.assertEqual(taps, [('move', 10, 5), ('click', 10, 5)])
            # device closed: nothing is queued
            taps.clear()
            session.device.is_open = False
            remote.screen.event_generate('<Button-1>', x=left + 20, y=top + 10)
            status = remote.status.cget('text')
            self.root.update()
            time.sleep(0.1)
            self.assertEqual(taps, [])
            self.assertEqual(status, gui._t('REMOTE_NOT_CONNECTED'))
        finally:
            remote._destroyed = True
            remote.sender.stop()

    def test_remote_window_keeps_hover_while_polling(self):
        session = gui.ScreenSession(settings_mod.Settings(os.path.join(self.tmp, 's.json')))
        panel = gui.ScreenshotPanel(self.root, session)
        panel.frame.pack()
        remote = gui.RemoteControlWindow(self.root, session, controls=panel)
        self.root.update()
        buttons = [remote.capture_btn, remote.record_btn]
        for b in buttons:
            b.state(['active'])
        _pump(self.root, 0.5)
        for b in buttons:
            self.assertTrue(b.instate(['active']), b.cget('text'))
        remote._destroyed = True
        panel._destroyed = True


def _fi(name, size=0, date=0, is_dir=False, dir_size=None):
    fi = {'name': name, 'size': size, 'date': date, 'is_dir': is_dir}
    if dir_size is not None:
        fi['_dir_size'] = dir_size
    return fi


def _names(files):
    return [fi['name'] for fi in files]


class TestSortFileInfos(unittest.TestCase):

    def setUp(self):
        self.files = [
            _fi('banana.tns', 300, 30), _fi('Apple.tns', 100, 50),
            _fi('zeta', is_dir=True, dir_size=10), _fi('Alpha', is_dir=True, dir_size=500),
            _fi('cherry.tns', 200, 10), _fi('beta', is_dir=True),   # size not known yet
        ]

    def test_name_ascending_ignores_case_and_keeps_folders_first(self):
        result = gui.sort_file_infos(self.files, 'name', False)
        self.assertEqual(_names(result),
                         ['Alpha', 'beta', 'zeta', 'Apple.tns', 'banana.tns', 'cherry.tns'])

    def test_name_descending_inverts_inside_each_group(self):
        result = gui.sort_file_infos(self.files, 'name', True)
        self.assertEqual(_names(result),
                         ['zeta', 'beta', 'Alpha', 'cherry.tns', 'banana.tns', 'Apple.tns'])

    def test_size_with_unknown_folder_size_first(self):
        asc = gui.sort_file_infos(self.files, 'size', False)
        self.assertEqual(_names(asc),
                         ['beta', 'zeta', 'Alpha', 'Apple.tns', 'cherry.tns', 'banana.tns'])
        desc = gui.sort_file_infos(self.files, 'size', True)
        self.assertEqual(_names(desc),
                         ['Alpha', 'zeta', 'beta', 'banana.tns', 'cherry.tns', 'Apple.tns'])

    def test_date(self):
        files = [_fi('a', date=3), _fi('b', date=1), _fi('d', date=2, is_dir=True),
                 _fi('c', date=9, is_dir=True)]
        self.assertEqual(_names(gui.sort_file_infos(files, 'date', False)), ['d', 'c', 'b', 'a'])
        self.assertEqual(_names(gui.sort_file_infos(files, 'date', True)), ['c', 'd', 'a', 'b'])

    def test_ties_are_broken_by_name(self):
        files = [_fi('b', 5), _fi('A', 5), _fi('c', 1), _fi('a', 5)]
        for reverse in (False, True):
            result = _names(gui.sort_file_infos(files, 'size', reverse))
            group = [n for n in result if n in ('A', 'a', 'b')]
            self.assertEqual(group, ['A', 'a', 'b'])   # a-z in both directions

    def test_uses_real_name_not_display_text(self):
        files = [_fi('[z]'), _fi('a'), _fi('B')]
        self.assertEqual(_names(gui.sort_file_infos(files, 'name', False)), ['[z]', 'a', 'B'])

    def test_input_is_not_modified(self):
        before = list(self.files)
        gui.sort_file_infos(self.files, 'size', True)
        self.assertEqual(self.files, before)

    def test_empty(self):
        self.assertEqual(gui.sort_file_infos([], 'date', True), [])


class TestNumberedName(unittest.TestCase):

    def test_extension_and_stem(self):
        self.assertEqual(numbered_name("prog.tns", []), "prog (1).tns")
        self.assertEqual(numbered_name("a.b.tns", []), "a.b (1).tns")
        self.assertEqual(numbered_name(".hidden", []), ".hidden (1)")
        self.assertEqual(numbered_name("noext", []), "noext (1)")
        self.assertEqual(numbered_name("trailing.", []), "trailing (1).")

    def test_smallest_free_number(self):
        self.assertEqual(numbered_name("p.tns", ["p.tns", "p (1).tns"]), "p (2).tns")
        # a gap is filled
        self.assertEqual(numbered_name("p.tns", ["p (2).tns"]), "p (1).tns")
        self.assertEqual(numbered_name("p.tns", {"p (1).tns", "p (2).tns", "p (3).tns"}),
                         "p (4).tns")

    def test_taken_is_case_insensitive(self):
        self.assertEqual(numbered_name("Prog.tns", ["PROG (1).TNS"]), "Prog (2).tns")

    def test_folders_have_no_extension(self):
        self.assertEqual(numbered_name("my.folder", [], is_dir=True), "my.folder (1)")
        self.assertEqual(numbered_name("my.folder", ["my.folder (1)"], is_dir=True),
                         "my.folder (2)")

    def test_copy_of_a_copy(self):
        self.assertEqual(numbered_name("p (1).tns", ["p (1).tns"]), "p (1) (1).tns")


class TestFileClipboard(unittest.TestCase):

    def items(self, n=2):
        return [{'path': f'/d/f{i}.tns', 'name': f'f{i}.tns', 'is_dir': False}
                for i in range(n)]

    def test_starts_empty(self):
        clip = gui.FileClipboard()
        self.assertTrue(clip.is_empty)
        self.assertIsNone(clip.operation)

    def test_set_and_clear(self):
        clip = gui.FileClipboard()
        clip.set('copy', '/d', self.items())
        self.assertFalse(clip.is_empty)
        self.assertEqual((clip.operation, clip.source_dir, len(clip.items)),
                         ('copy', '/d', 2))
        clip.set('move', '/e', self.items(1))
        self.assertEqual((clip.operation, clip.source_dir, len(clip.items)),
                         ('move', '/e', 1))
        clip.clear()
        self.assertTrue(clip.is_empty)
        self.assertIsNone(clip.operation)

    def test_items_are_copied(self):
        clip = gui.FileClipboard()
        items = self.items()
        clip.set('copy', '/d', items)
        items[0]['name'] = 'changed'
        self.assertEqual(clip.items[0]['name'], 'f0.tns')

    def test_invalid_operation(self):
        with self.assertRaises(ValueError):
            gui.FileClipboard().set('cut', '/', self.items())

    def test_listeners(self):
        clip = gui.FileClipboard()
        calls = []
        listener = lambda: calls.append(clip.is_empty)
        clip.add_listener(listener)
        clip.add_listener(listener)        # added once
        clip.set('copy', '/d', self.items())
        clip.clear()
        clip.clear()                        # already empty: no notification
        self.assertEqual(calls, [False, True])
        clip.remove_listener(listener)
        clip.remove_listener(listener)      # harmless
        clip.set('copy', '/d', self.items())
        self.assertEqual(len(calls), 2)


class TestClipboardPruning(unittest.TestCase):

    def clip(self):
        c = gui.FileClipboard()
        c.set('move', '/d', [
            {'path': '/d/a.tns', 'name': 'a.tns', 'is_dir': False},
            {'path': '/d/Sub', 'name': 'Sub', 'is_dir': True},
            {'path': '/d/b.tns', 'name': 'b.tns', 'is_dir': False}])
        return c

    def test_discard_exact_and_inside(self):
        c = self.clip()
        calls = []
        c.add_listener(lambda: calls.append(c.last_change))
        c.discard(['/D/A.tns'])
        self.assertEqual([i['name'] for i in c.items], ['Sub', 'b.tns'])
        c.discard(['/d/other'])          # nothing: no notification
        c.discard(['/d'])                # the folder holding everything
        self.assertTrue(c.is_empty)
        self.assertIsNone(c.operation)
        self.assertEqual(calls, ['discard', 'discard'])

    def test_discard_item_inside_a_deleted_folder(self):
        c = gui.FileClipboard()
        c.set('copy', '/d/Sub', [{'path': '/d/Sub/x.tns', 'name': 'x.tns',
                                  'is_dir': False}])
        c.discard(['/d/sub'])
        self.assertTrue(c.is_empty)

    def test_retain_listed(self):
        c = self.clip()
        c.retain_listed('/other', [])                  # another folder: ignored
        self.assertEqual(len(c.items), 3)
        c.retain_listed('/D/', ['/d/a.tns', '/d/SUB'])   # source folder
        self.assertEqual([i['name'] for i in c.items], ['a.tns', 'Sub'])
        c.retain_listed('/d', [])
        self.assertTrue(c.is_empty)

    def test_last_change(self):
        c = gui.FileClipboard()
        c.set('copy', '/', [{'path': '/a.tns', 'name': 'a.tns', 'is_dir': False}])
        self.assertEqual(c.last_change, 'set')
        c.clear()
        self.assertEqual(c.last_change, 'clear')


class TestClipboardStatusLine(unittest.TestCase):
    """MainWindow._on_clipboard_change, with a stand-in for the window."""

    def setUp(self):
        from types import SimpleNamespace
        self.text = ['Connected']
        self.win = SimpleNamespace(
            file_clipboard=gui.FileClipboard(), _clipboard_status=None,
            status_bar=SimpleNamespace(cget=lambda k: self.text[0]),
            _set_status=lambda t: self.text.__setitem__(0, t),
            _normal_status=lambda: 'Connected')
        self.win._clipboard_message = lambda: gui.MainWindow._clipboard_message(self.win)
        self.win.file_clipboard.add_listener(
            lambda: gui.MainWindow._on_clipboard_change(self.win))

    def items(self, n):
        return [{'path': f'/d/{i}.tns', 'name': f'{i}.tns', 'is_dir': False}
                for i in range(n)]

    def test_message_follows_the_clipboard(self):
        clip = self.win.file_clipboard
        clip.set('copy', '/d', self.items(3))
        self.assertEqual(self.text[0], gui._t('STATUS_COPIED', count=3))
        clip.discard(['/d/0.tns'])
        self.assertEqual(self.text[0], gui._t('STATUS_COPIED', count=2))
        clip.set('move', '/d', self.items(1))
        self.assertEqual(self.text[0], gui._t('STATUS_CUT', count=1))
        clip.clear()
        self.assertEqual(self.text[0], 'Connected')
        self.assertIsNone(self.win._clipboard_status)

    def test_unrelated_message_is_kept(self):
        clip = self.win.file_clipboard
        clip.set('copy', '/d', self.items(3))
        self.text[0] = 'Something else'
        clip.discard(['/d/0.tns'])
        self.assertEqual(self.text[0], 'Something else')
        clip.clear()
        self.assertEqual(self.text[0], 'Something else')
        # a new Copy always shows its message
        clip.set('copy', '/d', self.items(1))
        self.assertEqual(self.text[0], gui._t('STATUS_COPIED', count=1))


class TestAlertStrings(unittest.TestCase):

    def test_both_languages(self):
        from link.languages import strings_en, strings_it
        for mod in (strings_en, strings_it):
            self.assertIn('{folder}', mod.COPY_SAME_FOLDER)
            self.assertNotIn('{', mod.COPY_ANYWAY)
            self.assertIn('{folder}', mod.COPY_CONFLICTS)
            self.assertIn('{count}', mod.COPY_CONFLICTS)
            for key in ('COPY_CONFLICTS_TITLE', 'BTN_KEEP_BOTH', 'BTN_REPLACE',
                        'CLIPBOARD_ITEMS_GONE', 'CANCEL'):
                self.assertTrue(getattr(mod, key), key)
            mod.COPY_CONFLICTS.format(folder='/x', count=2)
            mod.COPY_SAME_FOLDER.format(folder='/x')


class TestPasteButton(unittest.TestCase):

    def setUp(self):
        self.root = _tk_root()
        if self.root is None:
            self.skipTest("no display")

    def tearDown(self):
        if getattr(self, 'root', None) is not None:
            self.root.destroy()

    def make(self, three_rows, clipboard=None):
        from tkinter import ttk
        holder = ttk.Frame(self.root, width=600, height=400)
        holder.pack_propagate(False)
        holder.pack()
        browser = gui.FileBrowser(holder, None, None, three_button_rows=three_rows,
                                  clipboard=clipboard)
        browser.frame.pack(fill='both', expand=True)
        _pump(self.root, 0.3)
        return browser

    def rows(self, browser):
        frames = {}
        for name in ('upload_file_btn', 'upload_folder_btn', 'new_folder_btn',
                     'copy_btn', 'move_btn', 'paste_btn', 'download_btn',
                     'rename_btn', 'delete_btn'):
            frames.setdefault(str(getattr(browser, name).master), []).append(name)
        return sorted(frames.values(), key=lambda r: getattr(
            browser, r[0]).winfo_y())

    def test_three_rows_layout(self):
        self.assertEqual(self.rows(self.make(True)), [
            ['upload_file_btn', 'upload_folder_btn', 'new_folder_btn'],
            ['copy_btn', 'move_btn', 'paste_btn'],
            ['download_btn', 'rename_btn', 'delete_btn']])

    def test_two_rows_layout(self):
        self.assertEqual(self.rows(self.make(False)), [
            ['upload_file_btn', 'upload_folder_btn', 'new_folder_btn'],
            ['copy_btn', 'move_btn', 'paste_btn',
             'download_btn', 'rename_btn', 'delete_btn']])

    def test_paste_right_of_move(self):
        for three in (True, False):
            b = self.make(three)
            self.assertEqual(b.move_btn.winfo_y(), b.paste_btn.winfo_y())
            self.assertGreater(b.paste_btn.winfo_x(),
                               b.move_btn.winfo_x() + b.move_btn.winfo_width() - 1)

    def test_paste_follows_the_shared_clipboard(self):
        clip = gui.FileClipboard()
        a, b = self.make(False, clip), self.make(False, clip)
        self.assertTrue(a.paste_btn.instate(['disabled']))
        clip.set('copy', '/', [{'path': '/x.tns', 'name': 'x.tns', 'is_dir': False}])
        for browser in (a, b):
            self.assertFalse(browser.paste_btn.instate(['disabled']))
        clip.clear()
        for browser in (a, b):
            self.assertTrue(browser.paste_btn.instate(['disabled']))

    def test_private_clipboard_when_none_is_given(self):
        a, b = self.make(False), self.make(False)
        self.assertIsNot(a.clipboard, b.clipboard)

    def test_destroyed_pane_is_unregistered(self):
        clip = gui.FileClipboard()
        browser = self.make(False, clip)
        self.assertEqual(len(clip._listeners), 1)
        browser.frame.destroy()
        _pump(self.root, 0.1)
        self.assertEqual(clip._listeners, [])
        clip.set('copy', '/', [{'path': '/x.tns', 'name': 'x.tns', 'is_dir': False}])


class TestFlowFrame(unittest.TestCase):

    def setUp(self):
        self.root = _tk_root()
        if self.root is None:
            self.skipTest("no display")

    def tearDown(self):
        if getattr(self, 'root', None) is not None:
            self.root.destroy()

    def make(self, width):
        from tkinter import ttk
        holder = ttk.Frame(self.root, width=width, height=200)
        holder.pack_propagate(False)
        holder.pack()
        flow = gui.FlowFrame(holder)
        flow.pack(fill='x')
        buttons = [flow.add(ttk.Button(flow, text=f"Button number {i}")) for i in range(5)]
        _pump(self.root, 0.3)
        return flow, buttons

    def test_wide_container_keeps_one_row(self):
        flow, buttons = self.make(1200)
        self.assertEqual(len({b.winfo_y() for b in buttons}), 1)

    def test_narrow_container_wraps_and_nothing_is_clipped(self):
        flow, buttons = self.make(300)
        self.assertGreater(len({b.winfo_y() for b in buttons}), 1)
        for b in buttons:
            self.assertLessEqual(b.winfo_x() + b.winfo_width(), flow.winfo_width())
            self.assertLessEqual(b.winfo_y() + b.winfo_height(), flow.winfo_height())

    def test_file_browser_pane_buttons_fit_a_narrow_pane(self):
        """A pane of a split view (~300 px): no button is cut."""
        from tkinter import ttk
        from link.languages import i18n
        holder = ttk.Frame(self.root, width=300, height=400)
        holder.pack_propagate(False)
        holder.pack()
        browser = gui.FileBrowser(holder, None, None)
        browser.frame.pack(fill='both', expand=True)
        _pump(self.root, 0.4)
        for name in ('upload_file_btn', 'upload_folder_btn', 'new_folder_btn', 'copy_btn',
                     'move_btn', 'paste_btn', 'download_btn', 'rename_btn', 'delete_btn'):
            b = getattr(browser, name)
            self.assertTrue(b.winfo_ismapped(), name)
            self.assertLessEqual(b.winfo_rootx() + b.winfo_width(),
                                 holder.winfo_rootx() + holder.winfo_width(), name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
