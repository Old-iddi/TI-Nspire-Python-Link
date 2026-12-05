#!/usr/bin/env python3
"""Offline tests for the packet layer and the reply parsers (no calculator
needed). The device-info bytes were captured from a real TI-Nspire CX CAS;
the calculator ID in them was replaced with a dummy one (same length).

Run with:
    python test/test_protocol_offline.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from link.protocol import Handle, Packet, FileInfo
from link.usb_device import _is_same_or_inside, _normalize_path, check_local_name, NspireError

# Reply to device-info command 0x01 (status byte + struct deviceinfo_01)
DEVINFO_CX_CAS = bytes.fromhex(
    "01 00 00 00 00 05 83 08 00 00 00 00 00 07 34 00"
    "00 00 00 00 00 01 e4 f1 10 00 00 00 00 02 1e ab"
    "38 ff 01 00 9c 04 35 00 0e 04 01 00 2b 04 32 00"
    "0e 00 00 00 00 00 02 00 00 00 00 01 40 00 f0 10"
    "01 0f 38 30 30 30 30 30 31 32 33 34 41 42 43 44"
    "45 46 00 30 46 30 38 30 30 30 30 30 31 32 33 34"
    "41 42 43 44 45 46 41 31 42 32 43 33 44 34 00")
NAME_REPLY = b"\x02TI-Nspire CX CAS\x00"
EXT_REPLY = b"\x03.tns\x00.tcc\x00"


class TestPacket(unittest.TestCase):

    def test_init_packet_matches_documented_bytes(self):
        p = Packet()
        p.seq = 1
        p.set_data(bytes([0x64, 0x01, 0xFF, 0x00]))
        self.assertEqual(p.to_bytes().hex(" "),
                         "54 fd 64 00 40 03 64 01 40 03 13 43 04 00 01 fb 64 01 ff 00")

    def test_roundtrip(self):
        p = Packet()
        p.src_sid, p.dst_sid, p.seq = 0x8000, 0x4060, 7
        p.set_data(bytes(range(200)))
        q = Packet.from_bytes(p.to_bytes())
        self.assertEqual((q.src_sid, q.dst_sid, q.seq, q.data_size), (0x8000, 0x4060, 7, 200))
        self.assertEqual(bytes(q.data[:200]), bytes(range(200)))

    def test_bigdata_size_is_big_endian(self):
        payload = os.urandom(1000)
        p = Packet()
        p.set_data(payload)
        raw = p.to_bytes()
        self.assertEqual(raw[12], 0xFF)
        self.assertEqual(raw[16:20], (1000).to_bytes(4, "big"))
        q = Packet.from_bytes(raw)
        self.assertTrue(q.bigdata)
        self.assertEqual(bytes(q.data[:q.bigdatasize]), payload)

    def test_corrupted_packet_rejected(self):
        raw = bytearray(Packet().to_bytes())
        raw[15] ^= 0xFF
        with self.assertRaises(Exception):
            Packet.from_bytes(bytes(raw))


class TestReplyParsers(unittest.TestCase):

    def test_device_info(self):
        info = Handle._parse_info(DEVINFO_CX_CAS, NAME_REPLY, EXT_REPLY)
        self.assertEqual(info.name, "TI-Nspire CX CAS")
        self.assertEqual(info.id, "8000001234ABCDEF")
        v = info.version
        self.assertEqual((v.major, v.minor, v.patch, v.build), (4, 5, 3, 14))
        self.assertEqual(info.hw_type, "CasCx")
        self.assertEqual((info.lcd.width, info.lcd.height, info.lcd.bpp), (320, 240, 16))
        self.assertEqual(info.run_level, "Os")
        self.assertEqual(info.file_extension, ".tns")
        self.assertEqual(info.os_extension, ".tcc")
        self.assertEqual(info.total_storage, 0x07340000)
        self.assertEqual(info.free_storage, 0x05830800)
        self.assertEqual(info.clock_speed, 156)
        self.assertFalse(info.is_charging)

    def test_short_device_info_does_not_invent_values(self):
        info = Handle._parse_info(DEVINFO_CX_CAS[:33], b"", b"")
        self.assertEqual(info.total_storage, 0x07340000)
        self.assertEqual(info.version.major, 0)
        self.assertEqual(info.hw_type, "Unknown")
        self.assertEqual(info.name, "TI-Nspire")

    def test_path_string_encoding(self):
        self.assertEqual(Handle._encode_path_string("/"), b"/" + bytes(8))
        self.assertEqual(Handle._encode_path_string("/abc"), b"/abc" + bytes(5))
        self.assertEqual(Handle._encode_path_string("/Examples"), b"/Examples\x00")

    def test_dir_entry(self):
        entry = (b"\x10\x00\x00" + b"short" + bytes(4)      # name padded to 8 + NUL
                 + (1234).to_bytes(4, "big") + (99).to_bytes(4, "big") + b"\x00\x00")
        self.assertEqual(Handle._parse_dir_entry(entry), FileInfo("short", 1234, 99, False))
        self.assertIsNone(Handle._parse_dir_entry(b"\xff\x00"))


class TestPathHelpers(unittest.TestCase):

    def test_normalize(self):
        self.assertEqual(_normalize_path(""), "/")
        self.assertEqual(_normalize_path("//a//b/"), "/a/b")
        self.assertEqual(_normalize_path("ndless"), "/ndless")

    def test_inside_is_case_insensitive(self):
        self.assertTrue(_is_same_or_inside("/A/sub/A", "/a"))
        self.assertTrue(_is_same_or_inside("/a", "/A"))
        self.assertFalse(_is_same_or_inside("/ab", "/a"))

    def test_local_names(self):
        self.assertEqual(check_local_name("x.tns"), "x.tns")
        for bad in ("", ".", "..", "a/b", "a\\b", "/etc"):
            with self.assertRaises(NspireError):
                check_local_name(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
