"""Simulated TI-Nspire calculator, for running the device and GUI test suites
without a real calculator (for example in CI).

The simulator replaces libusb, not the application: it is a pyusb backend
whose only device answers like a calculator connected via USB.  Everything
above libusb (pyusb, link/protocol.py, link/usb_device.py, the GUI) runs
unchanged.  It simulates:

- the USB device: descriptors, string descriptors, bulk endpoints, reset;
- the link layer: NavNet packets with their ACKs (TI-Nspire, CX, CX CAS) or
  NavNet packets inside NNSE frames (CX II, CX II CAS);
- the services: device info (0x4020), screenshot (0x4024), key presses and
  pointer events (0x4042), file system (0x4060);
- an in-memory file system with the behaviour seen on real calculators and
  documented in link/usb_device.py and link/protocol.py: case-insensitive
  names, only ".tns" files accepted, at most 10 nested folders, native copy
  limited to 32 KiB, native move limited to one top-level folder,
  NspireLogs.zip that never answers when read;
- a minimal screen: a Home menu whose selected row follows the arrow keys.

What it cannot tell: whether the real calculator answers in the same way.
The replies follow the comments of the application, which were checked on a
TI-Nspire CX CAS (OS 4.5.3); the CX II link layer follows libnspire's
cx2.cpp and was never compared with a real CX II.  The test suites still need
a real calculator now and then.

Usage, from the project root:

    TI_NSPIRE_SIMULATOR=cx  python test/test_device_ops.py
    TI_NSPIRE_SIMULATOR=cx2 python test/test_gui_ops.py

The test suites call install_from_env(), which installs the simulator when
TI_NSPIRE_SIMULATOR is set ("cx" for a CX CAS, "cx2" for a CX II CAS).
"""
import array
import errno
import os
import struct
import threading
import time
from collections import deque
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

import usb.backend
import usb.core
import usb.util

from link.protocol import (NNSE_ACK, NNSE_ACK_REQUESTED, NNSE_BROADCAST,
                           NNSE_DEVICE, NNSE_HEADER, NNSE_HOST, PID, PID_CX2,
                           SCREENSHOT_HEADER, VID, NNSEService, Packet,
                           _nnse_checksum)

ENV_VAR = "TI_NSPIRE_SIMULATOR"

MODELS = {
    # name, product ID, OS version, OS extension, NavNet "device" byte,
    # has a battery-backed clock
    "cx": SimpleNamespace(name="TI-Nspire CX CAS", pid=PID, version=(4, 5, 3, 14),
                          os_ext=".tcc", hw_type=0x0F, clock=False),
    "cx2": SimpleNamespace(name="TI-Nspire CX II CAS", pid=PID_CX2, version=(5, 3, 0, 564),
                           os_ext=".tcc2", hw_type=0x0F, clock=True),
}

# Status codes seen on real calculators (see link/protocol.py)
OK = 0xFF00
ERR_NO_FOLDER = 0xFF09       # write: the parent folder is missing
ERR_NOT_FOUND = 0xFF0A
ERR_IS_FOLDER = 0xFF0C       # delete_file on a folder
ERR_NOT_EMPTY = 0xFF0E
ERR_INVALID = 0xFF0F         # not observed: any other failure
ERR_END_OF_LIST = 0xFF11
ERR_EXISTS = 0xFF12
ERR_TOO_DEEP = 0xFF14

MAX_DEPTH = 10
NATIVE_COPY_LIMIT = 32 * 1024
TOTAL_STORAGE = 100 * 1024 * 1024
TOTAL_RAM = 64 * 1024 * 1024
FREE_RAM = 40 * 1024 * 1024
SCREENSHOT_DELAY = 0.3       # seconds

SID_DISCONNECT = 0x40DE
SID_DEVICE_INFO = 0x4020
SID_SCREENSHOT = 0x4024
SID_KEYPRESSES = 0x4042
SID_FILES = 0x4060


def _u16(value: int) -> bytes:
    return struct.pack('>H', value)


def _timeout_error() -> usb.core.USBError:
    return usb.core.USBError("Operation timed out", -7, errno.ETIMEDOUT)


# ---------------------------------------------------------------------------
# File system
# ---------------------------------------------------------------------------

class Node:
    def __init__(self, name: str, is_dir: bool, date: int, data: bytes = b''):
        self.name = name
        self.is_dir = is_dir
        self.date = date
        self.data = data
        self.children: Dict[str, 'Node'] = {}   # lower-case name -> node

    @property
    def size(self) -> int:
        return 0 if self.is_dir else len(self.data)

    def total_size(self) -> int:
        return self.size + sum(c.total_size() for c in self.children.values())


def _parts(path: str) -> List[str]:
    return [p for p in path.split('/') if p]


class FileSystem:
    """Case-insensitive, case-preserving tree of folders and files."""

    def __init__(self, clock):
        self.clock = clock
        self.root = Node('', True, 0)

    def lookup(self, path: str) -> Optional[Node]:
        node = self.root
        for part in _parts(path):
            if not node.is_dir:
                return None
            node = node.children.get(part.lower())
            if node is None:
                return None
        return node

    def parent_and_name(self, path: str) -> Tuple[Optional[Node], str]:
        parts = _parts(path)
        if not parts:
            return None, ''
        parent = self.lookup('/'.join(parts[:-1]))
        if parent is not None and not parent.is_dir:
            parent = None
        return parent, parts[-1]

    def add(self, path: str, node: Node):
        parent, name = self.parent_and_name(path)
        node.name = name
        parent.children[name.lower()] = node

    def remove(self, path: str) -> Node:
        parent, name = self.parent_and_name(path)
        return parent.children.pop(name.lower())

    def used(self) -> int:
        return self.root.total_size()

    # Helpers for seeding and for tests
    def mkdirs(self, path: str):
        node = self.root
        for part in _parts(path):
            child = node.children.get(part.lower())
            if child is None:
                child = node.children[part.lower()] = Node(part, True, self.clock())
            node = child

    def put(self, path: str, data: bytes):
        parent = '/'.join(_parts(path)[:-1])
        self.mkdirs(parent)
        self.add(path, Node('', False, self.clock(), data))


# ---------------------------------------------------------------------------
# Screen
# ---------------------------------------------------------------------------

def _rgb565(r: int, g: int, b: int) -> bytes:
    return struct.pack('<H', ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3))


class Screen:
    """A 320×240 screen showing a Home menu; UP / DOWN move the selection."""

    WIDTH, HEIGHT = 320, 240
    ROWS = 6
    ROW_TOP, ROW_HEIGHT = 40, 30
    WHITE = _rgb565(255, 255, 255)
    TITLE = _rgb565(60, 60, 60)
    TEXT = _rgb565(120, 120, 120)
    SELECTED = _rgb565(40, 90, 200)     # blue, as the calculator's selection

    def __init__(self):
        self.selected = 0
        self.pointer: Optional[Tuple[int, int]] = None

    def press(self, code: int):
        from link.keys import KEY_CODES
        if code == KEY_CODES['HOME']:
            self.selected = 0
        elif code == KEY_CODES['DOWN']:
            self.selected = (self.selected + 1) % self.ROWS
        elif code == KEY_CODES['UP']:
            self.selected = (self.selected - 1) % self.ROWS
        self.pointer = None     # a key press hides the pointer

    def pixels(self) -> bytes:
        """RGB565 little-endian pixels, as sent by a color calculator."""
        w = self.WIDTH
        rows = []
        for y in range(self.HEIGHT):
            if y < 24:
                row = self.TITLE * w
            else:
                index = (y - self.ROW_TOP) // self.ROW_HEIGHT
                inside = y >= self.ROW_TOP and index < self.ROWS
                if inside and index == self.selected:
                    row = self.SELECTED * w
                elif inside and (y - self.ROW_TOP) % self.ROW_HEIGHT in (12, 13, 14):
                    # A grey "text" line in each row, of a different length
                    length = 80 + 30 * index
                    row = self.WHITE * 20 + self.TEXT * length + self.WHITE * (w - 20 - length)
                else:
                    row = self.WHITE * w
            if self.pointer and abs(y - self.pointer[1]) < 3:
                x0 = max(0, self.pointer[0] - 2)
                x1 = min(w, self.pointer[0] + 3)
                row = row[:x0 * 2] + self.TITLE * (x1 - x0) + row[x1 * 2:]
            rows.append(row)
        return b''.join(rows)


def rle_compress(data: bytes, group: int) -> bytes:
    """Compress with the calculator's RLE (see link/screenshot._decode_rle)."""
    groups = [data[i:i + group] for i in range(0, len(data), group)]
    out = bytearray()
    literal: List[bytes] = []

    def flush():
        # A literal block holds 2-129 groups; a lone group is a run of one
        while literal:
            block = literal[:129]
            del literal[:129]
            out.append(257 - len(block) if len(block) > 1 else 0)
            out.extend(b''.join(block))

    i = 0
    while i < len(groups):
        run = 1
        while i + run < len(groups) and run < 128 and groups[i + run] == groups[i]:
            run += 1
        if run > 1:
            flush()
            out.append(run - 1)
            out.extend(groups[i])
        else:
            literal.append(groups[i])
        i += run
    flush()
    return bytes(out)


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------

def _read_string(data: bytes, offset: int) -> Tuple[str, int]:
    """Decode an 's' field (see Handle._encode_path_string); return the
    string and the offset after it."""
    end = data.index(b'\0', offset)
    raw = data[offset:end]
    return raw.decode('utf-8'), offset + max(len(raw), 8) + 1


def _top(path: str) -> str:
    """Top-level folder of a path ('' for items in the root)."""
    parts = _parts(path)
    return parts[0].lower() if len(parts) > 1 else ''


class NoReply(Exception):
    """The calculator does not answer (as when NspireLogs.zip is read)."""


class Calculator:
    """The calculator behind the USB link: services, file system, screen."""

    def __init__(self, model: str = "cx"):
        if model not in MODELS:
            raise ValueError(f"Unknown model {model!r}: choose one of {', '.join(MODELS)}")
        self.model = MODELS[model]
        self.is_cx2 = self.model.pid == PID_CX2
        self.max_data = 1440 if self.is_cx2 else 254
        self._boot = time.monotonic()
        self._clock_offset = 0.0        # CX II: set by the computer's time sync
        self.fs = FileSystem(self.now)
        self.screen = Screen()
        self.events: List[Tuple] = []   # key presses and pointer events received
        self._service_state: Optional[dict] = None
        self._seed()

    def now(self) -> int:
        """The calculator clock.  Models without a battery-backed clock count
        the seconds since they were switched on."""
        if self.model.clock:
            return int(time.time() + self._clock_offset)
        return int(time.monotonic() - self._boot) + 60

    def set_clock(self, timestamp: int):
        self._clock_offset = timestamp - time.time()

    def _seed(self):
        # A small, plausible calculator content (the full-backup tests read it all)
        self.fs.put("/Examples/Welcome.tns", b"TIPD" + bytes(range(256)) * 4)
        self.fs.put("/Examples/Geometry/triangles.tns", b"TIPD" + os.urandom(3000))
        self.fs.mkdirs("/MyLib")
        self.fs.put("/notes.tns", b"TIPD" + b"notes" * 100)
        # System file: listed with size 0, never answers when read
        self.fs.put("/NspireLogs.zip", b"")

    # Service sessions -----------------------------------------------------

    def end_session(self):
        self._service_state = None

    def handle(self, sid: int, data: bytes) -> List[bytes]:
        """Process one data packet sent to service sid; return the replies."""
        if self._service_state is None or self._service_state['sid'] != sid:
            self._service_state = {'sid': sid}
        state = self._service_state
        if sid == SID_DEVICE_INFO:
            return self._device_info(data)
        if sid == SID_SCREENSHOT:
            return self._screenshot(data)
        if sid == SID_KEYPRESSES:
            return self._keypress(state, data)
        if sid == SID_FILES:
            return self._files(state, data)
        return []   # unknown service: acknowledged, no reply

    def _device_info(self, data: bytes) -> List[bytes]:
        cmd = data[:1]
        if cmd == b'\x01':
            used = self.fs.used()
            major, minor, patch, build = self.model.version
            info = struct.pack('>QQQQ', TOTAL_STORAGE - used, TOTAL_STORAGE,
                               FREE_RAM, TOTAL_RAM)
            info += bytes([0x7F, 0, 0, 150])                    # battery ok, 150 MHz
            info += bytes([major, minor * 10 + patch]) + _u16(build)
            info += bytes([4, 0]) + _u16(0x0007)                # boot1 4.0.0.7
            info += bytes([major, minor * 10 + patch]) + _u16(build)
            info += struct.pack('>I', 0x01)                     # hardware version
            info += _u16(2)                                     # run level: OS
            info += _u16(0) + _u16(0) + _u16(Screen.WIDTH) + _u16(Screen.HEIGHT)
            info += bytes([16, 1, self.model.hw_type])
            info += b"1000ABCDEF012345\0"                      # electronic ID
            info += b"0F0800001000ABCDEF012345A1\0"
            return [b'\x01' + info]
        if cmd == b'\x02':
            return [b'\x02' + self.model.name.encode() + b'\0']
        if cmd == b'\x03':
            return [b'\x03.tns\0' + self.model.os_ext.encode() + b'\0']
        return [b'\xff\x00']

    def _screenshot(self, data: bytes) -> List[bytes]:
        if data[:1] != b'\x00':
            return []
        # A real CX sends 2-3 screens per second: the GUI relies on frames not
        # arriving at once (e.g. the remote control window measures itself)
        time.sleep(SCREENSHOT_DELAY)
        compressed = rle_compress(self.screen.pixels(), 4)
        replies = [SCREENSHOT_HEADER.pack(0x01, len(compressed), Screen.WIDTH,
                                          Screen.HEIGHT, 16, 0)]
        step = self.max_data - 1
        replies += [b'\x02' + compressed[i:i + step] for i in range(0, len(compressed), step)]
        return replies

    def _keypress(self, state: dict, data: bytes) -> List[bytes]:
        # Packet 1: 01 00 00 80; packet 2: 00 + the 25-byte event.  One event
        # per session: the calculator ignores the next ones.
        if data == b'\x01\x00\x00\x80':
            state['ready'] = True
        elif len(data) == 26 and data[0] == 0 and state.pop('ready', False):
            event = data[1:]
            if event[3] == 0x08 and event[4] == 0x02:
                code = (event[5] << 16) | (event[7] << 8) | event[23]
                self.events.append(('key', code))
                self.screen.press(code)
            elif event[4] == 0x01:
                x = struct.unpack_from('<H', event, 11)[0]
                y = struct.unpack_from('<H', event, 15)[0]
                kind = {0x01: 'move', 0x02: 'down', 0x04: 'up'}.get(event[3], 'unknown')
                self.events.append((kind, x, y))
                if kind == 'move':
                    self.screen.pointer = (x, y)
        return []

    # File service ---------------------------------------------------------

    def _files(self, state: dict, data: bytes) -> List[bytes]:
        mode = state.get('mode')
        if mode == 'write':
            return self._write_chunk(state, data)
        if mode == 'read':
            return self._read_step(state, data)
        cmd = data[0]
        if cmd == 0x0D:     # begin directory listing
            path, _ = _read_string(data, 1)
            node = self.fs.lookup(path)
            if node is None or not node.is_dir:
                return [_u16(ERR_NOT_FOUND)]
            state['mode'] = 'list'
            state['entries'] = list(node.children.values())
            return [_u16(OK)]
        if cmd == 0x0E:     # next entry
            entries = state.get('entries')
            if not entries:
                return [_u16(ERR_END_OF_LIST)]
            node = entries.pop(0)
            name = node.name.encode('utf-8')
            name_field = name.ljust(8, b'\0') + b'\0'
            return [b'\x10\x00\x00' + name_field + struct.pack('>II', node.size, node.date)
                    + bytes([1 if node.is_dir else 0, 0])]
        if cmd == 0x0F:     # end listing
            state.pop('mode', None)
            state.pop('entries', None)
            return [_u16(OK)]

        command = struct.unpack_from('>H', data)[0]
        if command == 0x2001:
            return self._attr(data)
        if command == 0x0701:
            return self._read_begin(state, data)
        if command == 0x0301:
            return self._write_begin(state, data)
        if command == 0x0901:
            return [_u16(self._delete_file(_read_string(data, 2)[0]))]
        if command == 0x0B03:
            return [_u16(self._delete_dir(_read_string(data, 2)[0]))]
        if command == 0x0A03:
            return [_u16(self._create_dir(_read_string(data, 2)[0]))]
        if command in (0x2101, 0x0C01):
            src, offset = _read_string(data, 2)
            dest, _ = _read_string(data, offset)
            if command == 0x2101:
                return [_u16(self._move(src, dest))]
            return [_u16(self._copy(src, dest))]
        return [_u16(ERR_INVALID)]

    def _attr(self, data: bytes) -> List[bytes]:
        node = self.fs.lookup(_read_string(data, 2)[0])
        if node is None:
            return [_u16(ERR_NOT_FOUND)]
        return [b'\x20' + struct.pack('>II', node.size, node.date)
                + bytes([1 if node.is_dir else 0])]

    def _read_begin(self, state: dict, data: bytes) -> List[bytes]:
        path = _read_string(data, 2)[0]
        node = self.fs.lookup(path)
        if node is None:
            return [_u16(ERR_NOT_FOUND)]
        if _parts(path)[-1].lower() == 'nspirelogs.zip':
            raise NoReply()
        # A folder is read as an empty file
        state.update(mode='read', data=node.data if not node.is_dir else b'')
        return [_u16(0x0301) + bytes(9) + struct.pack('>I', len(state['data']))]

    def _read_step(self, state: dict, data: bytes) -> List[bytes]:
        if data == b'\x04':
            content, step = state['data'], self.max_data - 1
            return [b'\x05' + content[i:i + step] for i in range(0, len(content), step)]
        state.clear()
        state['sid'] = SID_FILES
        return []   # 0xFF00: end of the transfer, no reply

    def _write_begin(self, state: dict, data: bytes) -> List[bytes]:
        path, offset = _read_string(data, 2)
        size = struct.unpack_from('>I', data, offset)[0]
        # Any name not ending in ".tns" (even ".TNS") is refused at once
        if not path.endswith('.tns') or size > TOTAL_STORAGE - self.fs.used():
            return [b'\xff\x00']
        state.update(mode='write', path=path, size=size, buffer=bytearray())
        if size == 0:
            return [b'\x04', self._write_end(state)]
        return [b'\x04']

    def _write_chunk(self, state: dict, data: bytes) -> List[bytes]:
        if data[:1] != b'\x05':
            state.clear()
            state['sid'] = SID_FILES
            return [_u16(ERR_INVALID)]
        state['buffer'].extend(data[1:])
        if len(state['buffer']) >= state['size']:
            return [self._write_end(state)]
        return []

    def _write_end(self, state: dict) -> bytes:
        path, content = state['path'], bytes(state['buffer'][:state['size']])
        state.clear()
        state['sid'] = SID_FILES
        parent, name = self.fs.parent_and_name(path)
        if parent is None:
            return _u16(ERR_NO_FOLDER)
        existing = parent.children.get(name.lower())
        if existing is not None and existing.is_dir:
            return _u16(ERR_EXISTS)
        if existing is not None:
            existing.data, existing.date = content, self.now()
        else:
            self.fs.add(path, Node(name, False, self.now(), content))
        return _u16(OK)

    def _delete_file(self, path: str) -> int:
        node = self.fs.lookup(path)
        if node is None or not _parts(path):
            return ERR_NOT_FOUND
        if node.is_dir:
            return ERR_IS_FOLDER
        self.fs.remove(path)
        return OK

    def _delete_dir(self, path: str) -> int:
        node = self.fs.lookup(path)
        if node is None or not _parts(path):
            return ERR_NOT_FOUND
        if not node.is_dir:
            return ERR_INVALID
        if node.children:
            return ERR_NOT_EMPTY
        self.fs.remove(path)
        return OK

    def _create_dir(self, path: str) -> int:
        parent, name = self.fs.parent_and_name(path)
        if parent is None:
            return ERR_NOT_FOUND
        if name.lower() in parent.children:
            return ERR_EXISTS
        if len(_parts(path)) > MAX_DEPTH:
            return ERR_TOO_DEEP
        self.fs.add(path, Node(name, True, self.now()))
        return OK

    def _move(self, src: str, dest: str) -> int:
        node = self.fs.lookup(src)
        if node is None or not _parts(src):
            return ERR_NOT_FOUND
        parent, name = self.fs.parent_and_name(dest)
        if parent is None:
            return ERR_NO_FOLDER
        # The names are compared ignoring case: renaming "a" to "A" is refused too
        if name.lower() in parent.children:
            return ERR_EXISTS
        # Moving between top-level folders is not supported natively
        if _top(src) != _top(dest):
            return ERR_INVALID
        src_low, dest_low = '/'.join(_parts(src)).lower(), '/'.join(_parts(dest)).lower()
        if dest_low.startswith(src_low + '/'):
            return ERR_INVALID
        self.fs.remove(src)
        self.fs.add(dest, node)
        return OK

    def _copy(self, src: str, dest: str) -> int:
        node = self.fs.lookup(src)
        if node is None:
            return ERR_NOT_FOUND
        if node.is_dir or node.size > NATIVE_COPY_LIMIT:
            return ERR_INVALID
        parent, name = self.fs.parent_and_name(dest)
        if parent is None:
            return ERR_NO_FOLDER
        existing = parent.children.get(name.lower())
        if existing is not None and existing.is_dir:
            return ERR_EXISTS
        # An existing file is overwritten
        if existing is not None:
            existing.data, existing.date = node.data, self.now()
        else:
            self.fs.add(dest, Node(name, False, self.now(), node.data))
        return OK


# ---------------------------------------------------------------------------
# Link layers
# ---------------------------------------------------------------------------

class NavNetLink:
    """NavNet over raw USB bulk transfers (TI-Nspire, CX, CX CAS).

    Every packet is acknowledged by the receiver.  Like the calculator, the
    link sends its next data packet only after the computer acknowledged the
    previous one.
    """

    ADDR_HOST, ADDR_DEVICE = 0x6400, 0x6401

    def __init__(self, calc: Calculator):
        self.calc = calc
        self.out: deque = deque()   # (bytes, needs ack)
        self.awaiting_ack: Optional[Packet] = None
        self.seq = 1
        self.initialized = False

    def reset(self):
        self.out.clear()
        self.awaiting_ack = None
        self.initialized = False
        self.calc.end_session()
        # After a reset the calculator asks for an address
        request = self._packet(0x4003, 0x4003, bytes([0x64, 0x01, 0xFF, 0x00]))
        self.out.append((request, False))

    def _packet(self, src_sid: int, dst_sid: int, data: bytes, seq: Optional[int] = None,
                ack: int = 0) -> Packet:
        pkt = Packet()
        pkt.src_addr, pkt.dst_addr = self.ADDR_DEVICE, self.ADDR_HOST
        pkt.src_sid, pkt.dst_sid = src_sid, dst_sid
        pkt.ack = ack
        if seq is None:
            seq = self.seq
            self.seq = (self.seq + 1) & 0xFF or 1
        pkt.seq = seq
        pkt.set_data(data)
        return pkt

    def receive(self, raw: bytes):
        if not raw:
            return      # zero-length packet that ends a transfer
        pkt = Packet.from_bytes(raw)
        data = bytes(pkt.data[:pkt.bigdatasize if pkt.bigdata else pkt.data_size])
        if pkt.src_sid in (0xFF, 0xFE):     # ACK of our data packet
            if self.awaiting_ack is not None and pkt.seq == self.awaiting_ack.seq:
                self.awaiting_ack = None
            return
        if pkt.src_sid == 0xD3:
            raise RuntimeError("the computer NACKed a packet of the simulator")
        if not self.initialized:
            # The reply to the address request: not acknowledged
            self.initialized = True
            return
        if pkt.src_sid == SID_DISCONNECT:
            host_sid = struct.unpack('>H', data[:2])[0]
            self.calc.end_session()
            self._ack(pkt, dst_sid=host_sid)
            return
        self._ack(pkt, dst_sid=pkt.src_sid)
        for reply in self.calc.handle(pkt.dst_sid, data):
            self.out.append((self._packet(pkt.dst_sid, pkt.src_sid, reply), True))

    def _ack(self, pkt: Packet, dst_sid: int):
        ack = self._packet(0xFF if pkt.seq else 0xFE, dst_sid, _u16(pkt.dst_sid),
                           seq=pkt.seq, ack=0x0A)
        self.out.append((ack, False))

    def read(self) -> Optional[bytes]:
        if not self.out:
            return None
        pkt, needs_ack = self.out[0]
        if needs_ack and self.awaiting_ack is not None:
            return None
        self.out.popleft()
        if needs_ack:
            self.awaiting_ack = pkt
        return pkt.to_bytes()


class NNSELink:
    """NavNet packets inside NNSE frames (CX II, CX II CAS).

    NNSE frames are acknowledged when the sender asks for it; the NavNet
    packets inside them are not.  Frames whose length is a multiple of 64
    get one extra byte at the end of the USB transfer, as on a real CX II.
    """

    def __init__(self, calc: Calculator):
        self.calc = calc
        self.out: deque = deque()   # (frame, seq or None when no ack is needed)
        self.awaiting_ack: Optional[int] = None
        self.seq = 0
        self.state = 'reset'
        self.rx = bytearray()

    def reset(self):
        self.out.clear()
        self.awaiting_ack = None
        self.rx.clear()
        self.calc.end_session()
        self.state = 'address'
        # Address request: 65 bytes, the first one 0, sent to everybody
        self._send(NNSEService.ADDRESS, bytes(65), source=0x00, destination=NNSE_BROADCAST)

    def _send(self, service: int, payload: bytes, *, flags: int = 0, seq: Optional[int] = None,
              source: int = NNSE_DEVICE, destination: int = NNSE_HOST):
        if seq is None:
            seq = self.seq
            self.seq = (self.seq + 1) & 0xFFFF
        length = NNSE_HEADER.size + len(payload)
        header = NNSE_HEADER.pack(0, service, source, destination, 0, flags, length, seq, 0)
        checksum = _nnse_checksum(header + payload)
        frame = header[:-2] + _u16(checksum) + payload
        self.out.append((frame, seq if flags & NNSE_ACK_REQUESTED else None))

    def receive(self, raw: bytes):
        self.rx.extend(raw)
        while len(self.rx) >= NNSE_HEADER.size:
            length = NNSE_HEADER.unpack_from(self.rx)[6]
            if len(self.rx) < length:
                return
            frame = bytes(self.rx[:length])
            del self.rx[:length]
            self._frame(frame)

    def _frame(self, frame: bytes):
        if _nnse_checksum(frame) != 0:
            raise RuntimeError("NNSE frame checksum mismatch")
        _, service, source, destination, _, flags, _, seq, _ = NNSE_HEADER.unpack_from(frame)
        payload = frame[NNSE_HEADER.size:]
        if destination != NNSE_DEVICE:
            return
        if service & NNSE_ACK:
            if seq == self.awaiting_ack:
                self.awaiting_ack = None
            return
        if flags & NNSE_ACK_REQUESTED:
            self._send(service | NNSE_ACK, b'', seq=seq)
        if service == NNSEService.ADDRESS and self.state == 'address' and payload == b'\x80':
            self.state = 'time'
            self._send(NNSEService.TIME, b'\x00')
        elif service == NNSEService.TIME and self.state == 'time' and len(payload) == 21:
            self.calc.set_clock(struct.unpack_from('>I', payload, 1)[0])
            self.state = 'navnet-init'
        elif service == NNSEService.STREAM:
            self._navnet(Packet.from_bytes(payload))

    def _navnet(self, pkt: Packet):
        data = bytes(pkt.data[:pkt.bigdatasize if pkt.bigdata else pkt.data_size])
        if self.state == 'navnet-init':
            self.state = 'ready'    # the reply to the NavNet address request
            return
        if pkt.src_sid == SID_DISCONNECT:
            self.calc.end_session()
            return
        for reply in self.calc.handle(pkt.dst_sid, data):
            out = Packet()
            out.src_addr, out.dst_addr = NavNetLink.ADDR_DEVICE, NavNetLink.ADDR_HOST
            out.src_sid, out.dst_sid, out.seq = pkt.dst_sid, pkt.src_sid, 0
            out.set_data(reply)
            self._send(NNSEService.STREAM, out.to_bytes(), flags=NNSE_ACK_REQUESTED)

    def read(self) -> Optional[bytes]:
        if not self.out:
            return None
        frame, seq = self.out[0]
        if seq is not None and self.awaiting_ack is not None:
            return None
        self.out.popleft()
        if seq is not None:
            self.awaiting_ack = seq
        if len(frame) % 64 == 0:
            frame += b'\0'
        return frame


# ---------------------------------------------------------------------------
# pyusb backend
# ---------------------------------------------------------------------------

EP_OUT, EP_IN = 0x01, 0x81
STRING_MANUFACTURER, STRING_PRODUCT = 1, 2


class SimulatedDevice:
    """The USB device: descriptors plus the calculator behind them."""

    def __init__(self, calc: Calculator, bus: int = 1, address: int = 7):
        self.calc = calc
        self.bus, self.address = bus, address
        self.link = NNSELink(calc) if calc.is_cx2 else NavNetLink(calc)
        self.lock = threading.RLock()
        self.configuration = 0
        self.unresponsive = False

    def reset(self):
        with self.lock:
            self.unresponsive = False
            self.link.reset()

    def write(self, data: bytes) -> int:
        with self.lock:
            if self.unresponsive:
                raise _timeout_error()
            try:
                self.link.receive(data)
            except NoReply:
                self.unresponsive = True
            return len(data)

    def read(self, size: int) -> bytes:
        with self.lock:
            data = None if self.unresponsive else self.link.read()
        if data is None:
            # Nothing will arrive: everything happens in write().  Fail now
            # instead of waiting for the timeout of the computer.
            raise _timeout_error()
        if len(data) > size:
            raise usb.core.USBError("Overflow", -8, errno.EOVERFLOW)
        return data


class SimulatedBackend(usb.backend.IBackend):
    """A pyusb backend whose only device is a simulated calculator."""

    def __init__(self, device: SimulatedDevice):
        super().__init__()
        self.device = device

    def enumerate_devices(self):
        yield self.device

    def get_device_descriptor(self, dev):
        return SimpleNamespace(
            bLength=18, bDescriptorType=1, bcdUSB=0x0200, bDeviceClass=0xFF,
            bDeviceSubClass=0, bDeviceProtocol=0, bMaxPacketSize0=64,
            idVendor=VID, idProduct=dev.calc.model.pid, bcdDevice=0x0100,
            iManufacturer=STRING_MANUFACTURER, iProduct=STRING_PRODUCT, iSerialNumber=0,
            bNumConfigurations=1, address=dev.address, bus=dev.bus,
            port_number=1, port_numbers=(1,), speed=usb.util.SPEED_HIGH)

    def get_configuration_descriptor(self, dev, config):
        if config != 0:
            raise usb.core.USBError("Entity not found", -5, errno.ENOENT)
        return SimpleNamespace(
            bLength=9, bDescriptorType=2, wTotalLength=32, bNumInterfaces=1,
            bConfigurationValue=1, iConfiguration=0, bmAttributes=0x80, bMaxPower=50,
            extra_descriptors=[])

    def get_interface_descriptor(self, dev, intf, alt, config):
        if (intf, alt, config) != (0, 0, 0):
            raise IndexError("no such interface")
        return SimpleNamespace(
            bLength=9, bDescriptorType=4, bInterfaceNumber=0, bAlternateSetting=0,
            bNumEndpoints=2, bInterfaceClass=0xFF, bInterfaceSubClass=1,
            bInterfaceProtocol=0, iInterface=0, extra_descriptors=[])

    def get_endpoint_descriptor(self, dev, ep, intf, alt, config):
        if ep > 1:
            raise IndexError("no such endpoint")
        return SimpleNamespace(
            bLength=7, bDescriptorType=5, bEndpointAddress=(EP_OUT, EP_IN)[ep],
            bmAttributes=usb.util.ENDPOINT_TYPE_BULK, wMaxPacketSize=64,
            bInterval=0, bRefresh=0, bSynchAddress=0, extra_descriptors=[])

    def open_device(self, dev):
        return dev

    def close_device(self, dev_handle):
        pass

    def set_configuration(self, dev_handle, config_value):
        dev_handle.configuration = config_value

    def get_configuration(self, dev_handle):
        return dev_handle.configuration

    def set_interface_altsetting(self, dev_handle, intf, altsetting):
        pass

    def claim_interface(self, dev_handle, intf):
        pass

    def release_interface(self, dev_handle, intf):
        pass

    def bulk_write(self, dev_handle, ep, intf, data, timeout):
        return dev_handle.write(bytes(data))

    def bulk_read(self, dev_handle, ep, intf, buff, timeout):
        data = dev_handle.read(len(buff))
        buff[:len(data)] = array.array('B', data)
        return len(data)

    def ctrl_transfer(self, dev_handle, bmRequestType, bRequest, wValue, wIndex, data, timeout):
        # Only GET_DESCRIPTOR for strings is needed (usb.util.get_string)
        if bRequest != 0x06 or wValue >> 8 != usb.util.DESC_TYPE_STRING:
            raise usb.core.USBError("Pipe error", -9, errno.EPIPE)
        index = wValue & 0xFF
        if index == 0:
            payload = struct.pack('<H', 0x0409)     # English (United States)
        else:
            text = {STRING_MANUFACTURER: "Texas Instruments Inc.",
                    STRING_PRODUCT: dev_handle.calc.model.name}.get(index)
            if text is None:
                raise usb.core.USBError("Pipe error", -9, errno.EPIPE)
            payload = text.encode('utf-16-le')
        descriptor = bytes([2 + len(payload), usb.util.DESC_TYPE_STRING]) + payload
        descriptor = descriptor[:len(data)]
        data[:len(descriptor)] = array.array('B', descriptor)
        return len(descriptor)

    def clear_halt(self, dev_handle, ep):
        pass

    def reset_device(self, dev_handle):
        dev_handle.reset()

    def is_kernel_driver_active(self, dev_handle, intf):
        return False

    def detach_kernel_driver(self, dev_handle, intf):
        pass

    def attach_kernel_driver(self, dev_handle, intf):
        pass


# ---------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------

_installed: Optional[Calculator] = None


def install(model: str = "cx") -> Calculator:
    """Make pyusb see the simulated calculator instead of the real USB
    devices; return the calculator (its file system, screen and events)."""
    global _installed
    if _installed is not None:
        return _installed
    calc = Calculator(model)
    backend = SimulatedBackend(SimulatedDevice(calc))
    real_find = usb.core.find

    def find(*args, backend_=backend, **kwargs):
        if kwargs.get('backend') is None:
            kwargs['backend'] = backend_
        return real_find(*args, **kwargs)

    usb.core.find = find
    _installed = calc
    return calc


def install_from_env() -> Optional[Calculator]:
    """Install the simulator if TI_NSPIRE_SIMULATOR names a model."""
    model = os.environ.get(ENV_VAR, "").strip().lower()
    if not model or model in ("0", "no", "false"):
        return None
    return install("cx" if model in ("1", "yes", "true") else model)
