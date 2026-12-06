#!/usr/bin/env python3
"""Integration test suite for every device-level operation (NspireDevice /
DeviceManager). Each test executes one functionality against the real
calculator and verifies the result.

Run with the calculator connected via USB:
    python test/test_device_ops.py
or against the simulated calculator of test/simulator.py ("cx" or "cx2"):
    TI_NSPIRE_SIMULATOR=cx python test/test_device_ops.py
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import simulator
SIMULATOR = simulator.install_from_env()

import threading
from link.usb_device import DeviceManager, NspireDevice, NspireError, NotFoundError
from link.usb_device import OperationCancelled, numbered_name, ProtectedFileError
from link import keys, recorder
from link.live_view import LiveView

SANDBOX = "/_devtest"

dm = None
dev = None


def setUpModule():
    global dm, dev
    dm = DeviceManager()
    devices = dm.enumerate_devices()
    if not devices:
        if SIMULATOR:
            # Skipping everything would pass without testing anything (in CI)
            raise RuntimeError("The simulated calculator was not found")
        raise unittest.SkipTest("No calculator connected")
    dev = dm.get_device(devices[0].bus_number, devices[0].address)
    if dev is None or not dev.open():
        raise RuntimeError("Could not open device")


def tearDownModule():
    if dev is not None:
        try:
            dev.delete_dir(SANDBOX, recursive=True)
        except NspireError:
            pass
        dev.close()


class DeviceTest(unittest.TestCase):
    """Base class: provides a clean sandbox directory on the calculator."""

    def setUp(self):
        try:
            dev.delete_dir(SANDBOX, recursive=True)
        except NspireError:
            pass
        dev.create_dir(SANDBOX)

    def tearDown(self):
        try:
            dev.delete_dir(SANDBOX, recursive=True)
        except NspireError:
            pass

    @staticmethod
    def names(path):
        return {f["name"]: f for f in dev.list_dir(path)}


class TestDeviceManager(unittest.TestCase):
    """DeviceManager: enumeration and device acquisition."""

    def test_enumerate_devices(self):
        devices = dm.enumerate_devices()
        self.assertGreaterEqual(len(devices), 1)
        d = devices[0]
        self.assertIsInstance(d.bus_number, int)
        self.assertIsInstance(d.address, int)
        self.assertTrue(d.name)

    def test_get_device(self):
        d = dm.enumerate_devices()[0]
        device = dm.get_device(d.bus_number, d.address)
        self.assertIsInstance(device, NspireDevice)
        self.assertTrue(device.is_open or device.open())

    def test_get_device_name(self):
        name = dev.get_device_name()
        self.assertIsInstance(name, str)
        self.assertTrue(name)


class TestCalculatorInfo(unittest.TestCase):
    """get_info: calculator status query."""

    def test_get_info_fields(self):
        info = dev.get_info()
        self.assertIsNotNone(info)
        for key in ("name", "version", "boot1_version", "boot2_version",
                    "hw_type", "lcd", "total_storage", "free_storage",
                    "total_ram", "free_ram", "battery", "is_charging"):
            self.assertIn(key, info)
        self.assertGreater(info["total_storage"], 0)
        self.assertGreater(info["free_storage"], 0)
        self.assertLessEqual(info["free_storage"], info["total_storage"])
        self.assertGreater(info["total_ram"], 0)
        self.assertGreater(info["lcd"]["width"], 0)
        self.assertGreater(info["lcd"]["height"], 0)
        v = info["version"]
        self.assertGreater(v["major"], 0)

    def test_get_info_decoding(self):
        """Fields that used to be decoded with the wrong offset/endianness."""
        info = dev.get_info()
        self.assertLessEqual(info["lcd"]["width"], 1024)
        self.assertLessEqual(info["lcd"]["height"], 1024)
        self.assertIn(info["run_level"], ("Os", "Recovery"))
        self.assertTrue(info["id"].isalnum(), repr(info["id"]))
        for key in ("version", "boot1_version", "boot2_version"):
            self.assertLess(info[key]["minor"], 10)
            self.assertLess(info[key]["patch"], 10)
        self.assertEqual(info["file_extension"], ".tns")


class TestListDir(DeviceTest):
    """list_dir: names, types, sizes, errors."""

    def test_list_entries_and_types(self):
        dev.create_dir(f"{SANDBOX}/adir")
        dev.write_file(f"{SANDBOX}/afile.tns", b"x" * 123)
        entries = self.names(SANDBOX)
        self.assertEqual(set(entries), {"adir", "afile.tns"})
        self.assertTrue(entries["adir"]["is_dir"])
        self.assertFalse(entries["afile.tns"]["is_dir"])
        self.assertEqual(entries["afile.tns"]["size"], 123)
        self.assertEqual(entries["afile.tns"]["path"], f"{SANDBOX}/afile.tns")

    def test_list_empty_dir(self):
        dev.create_dir(f"{SANDBOX}/empty")
        self.assertEqual(dev.list_dir(f"{SANDBOX}/empty"), [])

    def test_list_root(self):
        root = dev.list_dir("/")
        self.assertGreaterEqual(len(root), 1)
        self.assertIn("_devtest", {f["name"] for f in root})

    def test_list_then_delete(self):
        # listing must not leave the firmware enumeration handle open
        dev.create_dir(f"{SANDBOX}/locked")
        dev.list_dir(f"{SANDBOX}/locked")
        dev.delete_dir(f"{SANDBOX}/locked", recursive=False)
        self.assertNotIn("locked", self.names(SANDBOX))


class TestReadWriteFile(DeviceTest):
    """write_file / read_file / get_file_size."""

    def test_roundtrip_small(self):
        payload = os.urandom(300)
        dev.write_file(f"{SANDBOX}/small.tns", payload)
        self.assertEqual(dev.read_file(f"{SANDBOX}/small.tns"), payload)

    def test_roundtrip_large(self):
        payload = os.urandom(64 * 1024)
        dev.write_file(f"{SANDBOX}/large.tns", payload)
        self.assertEqual(dev.read_file(f"{SANDBOX}/large.tns"), payload)

    def test_write_progress_callback(self):
        payload = os.urandom(4000)
        seen = []
        dev.write_file(f"{SANDBOX}/prog.tns", payload, seen.append)
        self.assertTrue(seen)
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(seen[-1], len(payload))

    def test_read_progress_callback(self):
        payload = os.urandom(4000)
        dev.write_file(f"{SANDBOX}/prog.tns", payload)
        seen = []
        dev.read_file(f"{SANDBOX}/prog.tns", seen.append)
        self.assertTrue(seen)
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(seen[-1], len(payload))

    def test_overwrite_existing(self):
        dev.write_file(f"{SANDBOX}/ow.tns", b"old content")
        dev.write_file(f"{SANDBOX}/ow.tns", b"new")
        self.assertEqual(dev.read_file(f"{SANDBOX}/ow.tns"), b"new")
        self.assertEqual(self.names(SANDBOX)["ow.tns"]["size"], 3)

    def test_get_file_size(self):
        payload = os.urandom(1234)
        dev.write_file(f"{SANDBOX}/sized.tns", payload)
        self.assertEqual(dev.get_file_size(f"{SANDBOX}/sized.tns"), 1234)

    def test_read_nonexistent_raises(self):
        with self.assertRaises(NspireError):
            dev.read_file(f"{SANDBOX}/missing.tns")

    def test_roundtrip_empty_file(self):
        dev.write_file(f"{SANDBOX}/empty.tns", b"")
        self.assertEqual(dev.read_file(f"{SANDBOX}/empty.tns"), b"")

    def test_non_tns_file_rejected(self):
        with self.assertRaises(NspireError):
            dev.write_file(f"{SANDBOX}/notes.txt", b"text")
        self.assertNotIn("notes.txt", self.names(SANDBOX))

    def test_exists(self):
        dev.write_file(f"{SANDBOX}/here.tns", b"x")
        self.assertTrue(dev.exists(f"{SANDBOX}/here.tns"))
        self.assertTrue(dev.exists(f"{SANDBOX}/HERE.tns"))  # case-insensitive
        self.assertTrue(dev.exists(SANDBOX))
        self.assertFalse(dev.exists(f"{SANDBOX}/nothere.tns"))


class TestCreateDirectory(DeviceTest):
    """create_dir."""

    def test_create_dir(self):
        dev.create_dir(f"{SANDBOX}/newdir")
        entry = self.names(SANDBOX)["newdir"]
        self.assertTrue(entry["is_dir"])

    def test_create_nested_dir(self):
        dev.create_dir(f"{SANDBOX}/a")
        dev.create_dir(f"{SANDBOX}/a/b")
        self.assertTrue(self.names(f"{SANDBOX}/a")["b"]["is_dir"])

    def test_create_existing_raises(self):
        dev.create_dir(f"{SANDBOX}/dup")
        with self.assertRaises(NspireError):
            dev.create_dir(f"{SANDBOX}/dup")


class TestDelete(DeviceTest):
    """delete_file / delete_dir."""

    def test_delete_file(self):
        dev.write_file(f"{SANDBOX}/del.tns", b"x")
        dev.delete_file(f"{SANDBOX}/del.tns")
        self.assertNotIn("del.tns", self.names(SANDBOX))

    def test_delete_nonexistent_file_raises(self):
        with self.assertRaises(NspireError):
            dev.delete_file(f"{SANDBOX}/missing.tns")

    def test_delete_empty_dir_non_recursive(self):
        dev.create_dir(f"{SANDBOX}/empty")
        dev.delete_dir(f"{SANDBOX}/empty", recursive=False)
        self.assertNotIn("empty", self.names(SANDBOX))

    def test_delete_non_empty_dir_non_recursive_raises(self):
        dev.create_dir(f"{SANDBOX}/full")
        dev.write_file(f"{SANDBOX}/full/f.tns", b"x")
        with self.assertRaises(NspireError):
            dev.delete_dir(f"{SANDBOX}/full", recursive=False)

    def test_delete_missing_dir_raises_not_found(self):
        with self.assertRaises(NotFoundError):
            dev.delete_dir(f"{SANDBOX}/missing", recursive=False)
        dev.delete_dir(f"{SANDBOX}/missing", recursive=True)  # no error

    def test_delete_root_refused(self):
        with self.assertRaises(NspireError):
            dev.delete_dir("/", recursive=True)
        self.assertIn("_devtest", {f["name"] for f in dev.list_dir("/")})

    def test_delete_dir_recursive(self):
        dev.create_dir(f"{SANDBOX}/tree")
        dev.create_dir(f"{SANDBOX}/tree/sub")
        dev.write_file(f"{SANDBOX}/tree/f.tns", b"x")
        dev.write_file(f"{SANDBOX}/tree/sub/g.tns", b"y")
        dev.delete_dir(f"{SANDBOX}/tree", recursive=True)
        self.assertNotIn("tree", self.names(SANDBOX))


class TestDuplicateInPlace(DeviceTest):
    """duplicate_in_place: copy next to itself / merge a folder into itself."""

    def test_file_is_numbered(self):
        payload = os.urandom(300)
        dev.write_file(f"{SANDBOX}/x.tns", payload)
        dev.duplicate_in_place(f"{SANDBOX}/x.tns", False)
        dev.duplicate_in_place(f"{SANDBOX}/x.tns", False)
        self.assertEqual(set(self.names(SANDBOX)), {"x.tns", "x (1).tns", "x (2).tns"})
        for name in ("x.tns", "x (1).tns", "x (2).tns"):
            self.assertEqual(dev.read_file(f"{SANDBOX}/{name}"), payload)

    def test_large_file_uses_the_fallback(self):
        payload = os.urandom(40000)
        dev.write_file(f"{SANDBOX}/big.tns", payload)
        dev.duplicate_in_place(f"{SANDBOX}/big.tns", False)
        self.assertEqual(dev.read_file(f"{SANDBOX}/big (1).tns"), payload)

    def test_taken_number_is_skipped(self):
        dev.write_file(f"{SANDBOX}/y.tns", b"y")
        dev.write_file(f"{SANDBOX}/y (1).tns", b"other")
        dev.duplicate_in_place(f"{SANDBOX}/y.tns", False)
        self.assertEqual(dev.read_file(f"{SANDBOX}/y (1).tns"), b"other")
        self.assertEqual(dev.read_file(f"{SANDBOX}/y (2).tns"), b"y")

    def test_nested_folder_is_merged_into_itself(self):
        files = {
            "a.tns": os.urandom(200), "b.tns": os.urandom(250),
            "sub/c.tns": os.urandom(300), "sub/deep/d.tns": os.urandom(350),
            "sub/deep/e.tns": os.urandom(120),
        }
        dev.create_dir(f"{SANDBOX}/p")
        dev.create_dir(f"{SANDBOX}/p/sub")
        dev.create_dir(f"{SANDBOX}/p/sub/deep")
        dev.create_dir(f"{SANDBOX}/p/empty")
        for rel, data in files.items():
            dev.write_file(f"{SANDBOX}/p/{rel}", data)
        dev.write_file(f"{SANDBOX}/p/a (1).tns", b"pre-existing")
        calls = []
        dev.duplicate_in_place(f"{SANDBOX}/p", True,
                               lambda cur, total, src: calls.append((cur, total, src)))
        self.assertEqual(set(self.names(SANDBOX)), {"p"})
        self.assertEqual(set(self.names(f"{SANDBOX}/p")),
                         {"a.tns", "a (1).tns", "a (2).tns", "a (1) (1).tns",
                          "b.tns", "b (1).tns", "sub", "empty"})
        self.assertEqual(set(self.names(f"{SANDBOX}/p/sub")),
                         {"c.tns", "c (1).tns", "deep"})
        self.assertEqual(set(self.names(f"{SANDBOX}/p/sub/deep")),
                         {"d.tns", "d (1).tns", "e.tns", "e (1).tns"})
        self.assertEqual(self.names(f"{SANDBOX}/p/empty"), {})
        # originals intact, copies identical (the pre-existing "a (1)" is
        # itself duplicated, as "a (1) (1)": it was in the snapshot)
        for rel, data in files.items():
            self.assertEqual(dev.read_file(f"{SANDBOX}/p/{rel}"), data)
            stem, ext = rel.rsplit('.', 1)
            if rel == "a.tns":      # its copy is "a (2)": "a (1)" was taken
                self.assertEqual(dev.read_file(f"{SANDBOX}/p/a (2).tns"), data)
                continue
            self.assertEqual(dev.read_file(f"{SANDBOX}/p/{stem} (1).{ext}"), data)
        self.assertEqual(dev.read_file(f"{SANDBOX}/p/a (1).tns"), b"pre-existing")
        self.assertEqual(dev.read_file(f"{SANDBOX}/p/a (1) (1).tns"), b"pre-existing")
        # progress: the six snapshot files, once each
        self.assertEqual(len(calls), 6)
        self.assertEqual({t for _, t, _ in calls}, {6})

    def test_second_merge_numbers_further(self):
        dev.create_dir(f"{SANDBOX}/q")
        dev.write_file(f"{SANDBOX}/q/f.tns", b"f")
        dev.duplicate_in_place(f"{SANDBOX}/q", True)
        dev.duplicate_in_place(f"{SANDBOX}/q", True)
        # 2nd run duplicates f.tns and f (1).tns
        self.assertEqual(set(self.names(f"{SANDBOX}/q")),
                         {"f.tns", "f (1).tns", "f (2).tns", "f (1) (1).tns"})

    def test_empty_folder_does_nothing(self):
        dev.create_dir(f"{SANDBOX}/e")
        dev.duplicate_in_place(f"{SANDBOX}/e", True)
        self.assertEqual(self.names(f"{SANDBOX}/e"), {})
        self.assertEqual(set(self.names(SANDBOX)), {"e"})

    def test_protected_file_is_refused_before_writing(self):
        # NspireLogs.zip cannot be created in a sandbox: fake its listing
        from unittest import mock
        real = dev.list_dir
        fake = [{"path": f"{SANDBOX}/r/NspireLogs.zip", "name": "NspireLogs.zip",
                 "is_dir": False, "date": 0, "size": 0}]
        dev.create_dir(f"{SANDBOX}/r")
        with mock.patch.object(dev, "list_dir",
                               side_effect=lambda p: fake if p.endswith("/r") else real(p)), \
                mock.patch.object(dev, "_copy_file_data") as copy:
            with self.assertRaises(ProtectedFileError):
                dev.duplicate_in_place(f"{SANDBOX}/r", True)
            with self.assertRaises(ProtectedFileError):
                dev.duplicate_in_place(f"{SANDBOX}/r/NspireLogs.zip", False)
            copy.assert_not_called()


class TestCopyMerge(DeviceTest):
    """count_copy_conflicts and copy_merge (copy into a folder with same names)."""

    def item(self, path, is_dir=False):
        return {"path": path, "name": path.rsplit('/', 1)[1], "is_dir": is_dir}

    def mk(self, rel, data=b"x"):
        folder = rel.rsplit('/', 1)[0]
        parts = folder.split('/')
        for i in range(1, len(parts) + 1):
            try:
                dev.create_dir(f"{SANDBOX}/" + '/'.join(parts[:i]))
            except NspireError:
                pass
        dev.write_file(f"{SANDBOX}/{rel}", data)

    def test_no_conflicts(self):
        self.mk("src/a.tns")
        self.mk("src/sub/b.tns")
        dev.create_dir(f"{SANDBOX}/dest")
        self.mk("dest/other.tns")
        items = [self.item(f"{SANDBOX}/src/a.tns"), self.item(f"{SANDBOX}/src/sub", True)]
        self.assertEqual(dev.count_copy_conflicts(items, f"{SANDBOX}/dest"), (0, 0))

    def test_file_and_nested_conflicts(self):
        self.mk("src/a.tns")
        self.mk("src/proj/p1.tns")
        self.mk("src/proj/p2.tns")
        self.mk("src/proj/sub/s1.tns")
        self.mk("src/proj/sub/s2.tns")
        self.mk("dest/A.tns")                  # case-insensitive
        self.mk("dest/proj/p1.tns")
        self.mk("dest/proj/sub/s2.tns")
        self.mk("dest/proj/sub/new.tns")
        items = [self.item(f"{SANDBOX}/src/a.tns"),
                 self.item(f"{SANDBOX}/src/proj", True)]
        # files: a, p1, s2; merged folders: proj and proj/sub
        self.assertEqual(dev.count_copy_conflicts(items, f"{SANDBOX}/dest"), (3, 2))

    def test_file_folder_clash_counts_as_file(self):
        self.mk("src/x.tns")
        self.mk("src/dirname/f.tns")
        self.mk("dest/x.tns/inner.tns")        # a folder named like the file
        items = [self.item(f"{SANDBOX}/src/x.tns")]
        self.assertEqual(dev.count_copy_conflicts(items, f"{SANDBOX}/dest"), (1, 0))

    def test_missing_destination_has_no_conflicts(self):
        self.mk("src/a.tns")
        self.assertEqual(dev.count_copy_conflicts(
            [self.item(f"{SANDBOX}/src/a.tns")], f"{SANDBOX}/nowhere"), (0, 0))

    def test_copy_merge_file_numbers_conflicts(self):
        self.mk("src/a.tns", b"new")
        self.mk("dest/a.tns", b"old")
        dev.copy_merge(f"{SANDBOX}/src/a.tns", False, f"{SANDBOX}/dest")
        dev.copy_merge(f"{SANDBOX}/src/a.tns", False, f"{SANDBOX}/dest")
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")),
                         {"a.tns", "a (1).tns", "a (2).tns"})
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/a.tns"), b"old")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/a (1).tns"), b"new")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/a (2).tns"), b"new")
        self.assertEqual(dev.read_file(f"{SANDBOX}/src/a.tns"), b"new")

    def test_copy_merge_free_name_is_plain_copy(self):
        self.mk("src/a.tns", b"new")
        dev.create_dir(f"{SANDBOX}/dest")
        dev.copy_merge(f"{SANDBOX}/src/a.tns", False, f"{SANDBOX}/dest")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/a.tns"), b"new")

    def test_copy_merge_nested_folder(self):
        self.mk("src/proj/p1.tns", b"S-p1")
        self.mk("src/proj/p2.tns", b"S-p2")
        self.mk("src/proj/sub/s1.tns", b"S-s1")
        self.mk("src/proj/sub/s2.tns", b"S-s2")
        self.mk("src/proj/fresh/f.tns", b"S-f")
        self.mk("dest/proj/p1.tns", b"D-p1")
        self.mk("dest/proj/sub/s2.tns", b"D-s2")
        self.mk("dest/proj/sub/keep.tns", b"D-keep")
        calls = []
        dev.copy_merge(f"{SANDBOX}/src/proj", True, f"{SANDBOX}/dest",
                       lambda c, t, p: calls.append((c, t)))
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")), {"proj"})
        self.assertEqual(set(self.names(f"{SANDBOX}/dest/proj")),
                         {"p1.tns", "p1 (1).tns", "p2.tns", "sub", "fresh"})
        self.assertEqual(set(self.names(f"{SANDBOX}/dest/proj/sub")),
                         {"s1.tns", "s2.tns", "s2 (1).tns", "keep.tns"})
        read = lambda rel: dev.read_file(f"{SANDBOX}/dest/proj/{rel}")
        self.assertEqual(read("p1.tns"), b"D-p1")
        self.assertEqual(read("p1 (1).tns"), b"S-p1")
        self.assertEqual(read("p2.tns"), b"S-p2")
        self.assertEqual(read("sub/s1.tns"), b"S-s1")
        self.assertEqual(read("sub/s2.tns"), b"D-s2")
        self.assertEqual(read("sub/s2 (1).tns"), b"S-s2")
        self.assertEqual(read("sub/keep.tns"), b"D-keep")
        self.assertEqual(read("fresh/f.tns"), b"S-f")
        # source untouched, progress counted the 5 source files once each
        self.assertEqual(set(self.names(f"{SANDBOX}/src/proj")),
                         {"p1.tns", "p2.tns", "sub", "fresh"})
        self.assertEqual(len(calls), 5)
        self.assertEqual({t for _, t in calls}, {5})

    def test_copy_merge_folder_onto_a_file_of_the_same_name(self):
        self.mk("src/thing.tns/f.tns", b"F")
        self.mk("dest/thing.tns", b"i am a file")
        dev.copy_merge(f"{SANDBOX}/src/thing.tns", True, f"{SANDBOX}/dest")
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")),
                         {"thing.tns", "thing.tns (1)"})
        self.assertTrue(self.names(f"{SANDBOX}/dest")["thing.tns (1)"]["is_dir"])
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/thing.tns (1)/f.tns"), b"F")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/thing.tns"), b"i am a file")

    def test_copy_merge_file_onto_a_folder_of_the_same_name(self):
        self.mk("src/thing.tns", b"file")
        self.mk("dest/thing.tns/inner.tns")
        dev.copy_merge(f"{SANDBOX}/src/thing.tns", False, f"{SANDBOX}/dest")
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")),
                         {"thing.tns", "thing (1).tns"})
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/thing (1).tns"), b"file")

    def test_replace_file_overwrites_safely(self):
        self.mk("src/a.tns", b"new")
        self.mk("dest/a.tns", b"old")
        self.mk("dest/other.tns", b"other")
        dev.copy_merge(f"{SANDBOX}/src/a.tns", False, f"{SANDBOX}/dest",
                       on_conflict='replace')
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")), {"a.tns", "other.tns"})
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/a.tns"), b"new")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/other.tns"), b"other")
        self.assertEqual(dev.read_file(f"{SANDBOX}/src/a.tns"), b"new")

    def test_failed_replace_keeps_the_old_file(self):
        from unittest import mock
        self.mk("src/a.tns", b"new")
        self.mk("dest/a.tns", b"old")
        with mock.patch.object(dev, "_copy_file_data", side_effect=NspireError("boom")):
            with self.assertRaises(NspireError):
                dev.copy_merge(f"{SANDBOX}/src/a.tns", False, f"{SANDBOX}/dest",
                               on_conflict='replace')
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/a.tns"), b"old")
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")), {"a.tns"})

    def test_replace_merges_folders_and_replaces_files(self):
        self.mk("src/proj/p1.tns", b"S-p1")
        self.mk("src/proj/p2.tns", b"S-p2")
        self.mk("src/proj/sub/s2.tns", b"S-s2")
        self.mk("dest/proj/p1.tns", b"D-p1")
        self.mk("dest/proj/sub/s2.tns", b"D-s2")
        self.mk("dest/proj/sub/keep.tns", b"D-keep")
        dev.copy_merge(f"{SANDBOX}/src/proj", True, f"{SANDBOX}/dest",
                       on_conflict='replace')
        self.assertEqual(set(self.names(f"{SANDBOX}/dest/proj")),
                         {"p1.tns", "p2.tns", "sub"})
        self.assertEqual(set(self.names(f"{SANDBOX}/dest/proj/sub")),
                         {"s2.tns", "keep.tns"})
        read = lambda rel: dev.read_file(f"{SANDBOX}/dest/proj/{rel}")
        self.assertEqual(read("p1.tns"), b"S-p1")
        self.assertEqual(read("p2.tns"), b"S-p2")
        self.assertEqual(read("sub/s2.tns"), b"S-s2")
        self.assertEqual(read("sub/keep.tns"), b"D-keep")

    def test_replace_never_deletes_on_a_type_clash(self):
        self.mk("src/thing.tns/f.tns", b"F")
        self.mk("src/item.tns", b"file")
        self.mk("dest/thing.tns", b"i am a file")
        self.mk("dest/item.tns/inner.tns", b"inner")
        dev.copy_merge(f"{SANDBOX}/src/thing.tns", True, f"{SANDBOX}/dest",
                       on_conflict='replace')
        dev.copy_merge(f"{SANDBOX}/src/item.tns", False, f"{SANDBOX}/dest",
                       on_conflict='replace')
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")),
                         {"thing.tns", "thing.tns (1)", "item.tns", "item (1).tns"})
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/thing.tns"), b"i am a file")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/thing.tns (1)/f.tns"), b"F")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/item.tns/inner.tns"), b"inner")
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/item (1).tns"), b"file")

    def test_invalid_conflict_mode(self):
        self.mk("src/a.tns")
        with self.assertRaises(ValueError):
            dev.copy_merge(f"{SANDBOX}/src/a.tns", False, f"{SANDBOX}", on_conflict='x')

    def test_copy_merge_folder_into_its_own_subfolder_is_refused(self):
        self.mk("src/proj/sub/f.tns")
        with self.assertRaises(NspireError):
            dev.copy_merge(f"{SANDBOX}/src/proj", True, f"{SANDBOX}/src/proj/sub")
        self.assertEqual(set(self.names(f"{SANDBOX}/src/proj/sub")), {"f.tns"})


class TestMoveCopy(DeviceTest):
    """move_file / copy_file / move_directory / copy_directory."""

    def test_move_file(self):
        payload = os.urandom(200)
        dev.write_file(f"{SANDBOX}/src.tns", payload)
        dev.create_dir(f"{SANDBOX}/dest")
        dev.move_file(f"{SANDBOX}/src.tns", f"{SANDBOX}/dest/src.tns")
        self.assertNotIn("src.tns", self.names(SANDBOX))
        self.assertEqual(dev.read_file(f"{SANDBOX}/dest/src.tns"), payload)

    def test_rename_file_same_dir(self):
        payload = os.urandom(100)
        dev.write_file(f"{SANDBOX}/old.tns", payload)
        dev.move_file(f"{SANDBOX}/old.tns", f"{SANDBOX}/new.tns")
        entries = self.names(SANDBOX)
        self.assertNotIn("old.tns", entries)
        self.assertIn("new.tns", entries)
        self.assertEqual(dev.read_file(f"{SANDBOX}/new.tns"), payload)

    def test_copy_file(self):
        payload = os.urandom(500)
        dev.write_file(f"{SANDBOX}/orig.tns", payload)
        dev.copy_file(f"{SANDBOX}/orig.tns", f"{SANDBOX}/copy.tns")
        entries = self.names(SANDBOX)
        self.assertIn("orig.tns", entries)
        self.assertIn("copy.tns", entries)
        self.assertEqual(dev.read_file(f"{SANDBOX}/copy.tns"), payload)
        self.assertEqual(dev.read_file(f"{SANDBOX}/orig.tns"), payload)

    def test_move_directory_with_content(self):
        payload = os.urandom(300)
        dev.create_dir(f"{SANDBOX}/mdir")
        dev.create_dir(f"{SANDBOX}/mdir/sub")
        dev.write_file(f"{SANDBOX}/mdir/sub/f.tns", payload)
        dev.move_directory(f"{SANDBOX}/mdir", f"{SANDBOX}/mdir2")
        entries = self.names(SANDBOX)
        self.assertNotIn("mdir", entries)
        self.assertIn("mdir2", entries)
        self.assertEqual(dev.read_file(f"{SANDBOX}/mdir2/sub/f.tns"), payload)

    def test_copy_directory_with_content(self):
        payload = os.urandom(300)
        dev.create_dir(f"{SANDBOX}/cdir")
        dev.create_dir(f"{SANDBOX}/cdir/sub")
        dev.write_file(f"{SANDBOX}/cdir/sub/f.tns", payload)
        dev.copy_directory(f"{SANDBOX}/cdir", f"{SANDBOX}/cdir2")
        entries = self.names(SANDBOX)
        self.assertIn("cdir", entries)
        self.assertIn("cdir2", entries)
        self.assertEqual(dev.read_file(f"{SANDBOX}/cdir2/sub/f.tns"), payload)
        self.assertEqual(dev.read_file(f"{SANDBOX}/cdir/sub/f.tns"), payload)

    def test_move_nonexistent_raises(self):
        with self.assertRaises(NspireError):
            dev.move_file(f"{SANDBOX}/nope.tns", f"{SANDBOX}/nope2.tns")

    def test_move_onto_existing_file_refused(self):
        dev.write_file(f"{SANDBOX}/a.tns", b"A")
        dev.write_file(f"{SANDBOX}/b.tns", b"B")
        with self.assertRaises(NspireError):
            dev.move_file(f"{SANDBOX}/a.tns", f"{SANDBOX}/b.tns")
        self.assertEqual(dev.read_file(f"{SANDBOX}/a.tns"), b"A")
        self.assertEqual(dev.read_file(f"{SANDBOX}/b.tns"), b"B")

    def test_move_dir_onto_existing_dir_refused(self):
        for d, content in (("X", b"X"), ("Y", b"Y")):
            dev.create_dir(f"{SANDBOX}/{d}")
            dev.write_file(f"{SANDBOX}/{d}/same.tns", content)
        with self.assertRaises(NspireError):
            dev.move_directory(f"{SANDBOX}/X", f"{SANDBOX}/Y")
        self.assertEqual(dev.read_file(f"{SANDBOX}/X/same.tns"), b"X")
        self.assertEqual(dev.read_file(f"{SANDBOX}/Y/same.tns"), b"Y")

    def test_cross_top_level_move_onto_existing_refused(self):
        other = "/_devtest2"
        try:
            dev.delete_dir(other, recursive=True)
        except NspireError:
            pass
        dev.create_dir(other)
        try:
            dev.write_file(f"{SANDBOX}/c.tns", b"src")
            dev.write_file(f"{other}/c.tns", b"dst")
            with self.assertRaises(NspireError):
                dev.move_file(f"{SANDBOX}/c.tns", f"{other}/c.tns")
            self.assertEqual(dev.read_file(f"{other}/c.tns"), b"dst")
            self.assertEqual(dev.read_file(f"{SANDBOX}/c.tns"), b"src")
        finally:
            dev.delete_dir(other, recursive=True)

    def test_copy_onto_existing_file_refused(self):
        dev.write_file(f"{SANDBOX}/a.tns", b"A")
        dev.write_file(f"{SANDBOX}/b.tns", b"B")
        with self.assertRaises(NspireError):
            dev.copy_file(f"{SANDBOX}/a.tns", f"{SANDBOX}/b.tns")
        self.assertEqual(dev.read_file(f"{SANDBOX}/b.tns"), b"B")

    def test_copy_dir_onto_existing_dir_refused(self):
        dev.create_dir(f"{SANDBOX}/X")
        dev.create_dir(f"{SANDBOX}/Y")
        dev.write_file(f"{SANDBOX}/X/f.tns", b"X")
        dev.write_file(f"{SANDBOX}/Y/f.tns", b"Y")
        with self.assertRaises(NspireError):
            dev.copy_directory(f"{SANDBOX}/X", f"{SANDBOX}/Y")
        self.assertEqual(dev.read_file(f"{SANDBOX}/Y/f.tns"), b"Y")

    def test_case_only_rename_file(self):
        dev.write_file(f"{SANDBOX}/case.tns", b"keep me")
        dev.move_file(f"{SANDBOX}/case.tns", f"{SANDBOX}/CASE.tns")
        self.assertEqual(set(self.names(SANDBOX)), {"CASE.tns"})
        self.assertEqual(dev.read_file(f"{SANDBOX}/CASE.tns"), b"keep me")

    def test_case_only_rename_dir(self):
        dev.create_dir(f"{SANDBOX}/folder")
        dev.write_file(f"{SANDBOX}/folder/f.tns", b"f")
        dev.move_directory(f"{SANDBOX}/folder", f"{SANDBOX}/Folder")
        self.assertEqual(set(self.names(SANDBOX)), {"Folder"})
        self.assertEqual(dev.read_file(f"{SANDBOX}/Folder/f.tns"), b"f")

    def test_move_or_copy_dir_into_itself_refused(self):
        dev.create_dir(f"{SANDBOX}/A")
        dev.create_dir(f"{SANDBOX}/A/sub")
        with self.assertRaises(NspireError):
            dev.move_directory(f"{SANDBOX}/A", f"{SANDBOX}/A/sub/A")
        with self.assertRaises(NspireError):
            dev.copy_directory(f"{SANDBOX}/A", f"{SANDBOX}/a/sub/A")
        self.assertEqual(self.names(f"{SANDBOX}/A/sub"), {})

    def test_copy_large_file_fallback(self):
        payload = os.urandom(40000)
        dev.write_file(f"{SANDBOX}/big.tns", payload)
        dev.copy_file(f"{SANDBOX}/big.tns", f"{SANDBOX}/big2.tns")
        self.assertEqual(dev.read_file(f"{SANDBOX}/big2.tns"), payload)


class TestDirectoryTransfer(DeviceTest):
    """upload_directory / download_directory."""

    def _make_local_tree(self, base):
        os.makedirs(os.path.join(base, "inner"))
        files = {
            "top.tns": os.urandom(700),
            os.path.join("inner", "deep.tns"): os.urandom(1100),
        }
        for rel, data in files.items():
            with open(os.path.join(base, rel), "wb") as f:
                f.write(data)
        return files

    def test_upload_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = self._make_local_tree(tmp)
            dev.upload_directory(tmp, f"{SANDBOX}/up")
        entries = self.names(f"{SANDBOX}/up")
        self.assertIn("top.tns", entries)
        self.assertTrue(entries["inner"]["is_dir"])
        self.assertEqual(dev.read_file(f"{SANDBOX}/up/top.tns"),
                         files["top.tns"])
        self.assertEqual(dev.read_file(f"{SANDBOX}/up/inner/deep.tns"),
                         files[os.path.join("inner", "deep.tns")])

    def test_upload_directory_new_base_without_subdirs(self):
        """The destination folder is created even without subfolders."""
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "only.tns"), "wb") as f:
                f.write(b"only")
            self.assertEqual(dev.upload_directory(tmp, f"{SANDBOX}/fresh"), [])
        self.assertEqual(dev.read_file(f"{SANDBOX}/fresh/only.tns"), b"only")

    def test_upload_directory_skips_rejected_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("good.tns", "readme.txt"):
                with open(os.path.join(tmp, name), "wb") as f:
                    f.write(name.encode())
            skipped = dev.upload_directory(tmp, f"{SANDBOX}/mixed")
        self.assertEqual([os.path.basename(p) for p in skipped], ["readme.txt"])
        self.assertEqual(set(self.names(f"{SANDBOX}/mixed")), {"good.tns"})

    def test_download_directory(self):
        top = os.urandom(600)
        deep = os.urandom(900)
        dev.create_dir(f"{SANDBOX}/down")
        dev.create_dir(f"{SANDBOX}/down/inner")
        dev.write_file(f"{SANDBOX}/down/top.tns", top)
        dev.write_file(f"{SANDBOX}/down/inner/deep.tns", deep)
        with tempfile.TemporaryDirectory() as tmp:
            dev.download_directory(f"{SANDBOX}/down", tmp)
            with open(os.path.join(tmp, "top.tns"), "rb") as f:
                self.assertEqual(f.read(), top)
            with open(os.path.join(tmp, "inner", "deep.tns"), "rb") as f:
                self.assertEqual(f.read(), deep)


class TestReopen(unittest.TestCase):
    """Opening and closing the device without operations in between."""

    def test_open_close_without_operation_then_operation_is_fast(self):
        # Regression: an open() immediately followed by close() left the
        # calculator waiting for the reply to its address request, so the
        # first operation after the next open() hung for the 10 s USB timeout.
        for _ in range(2):
            dev.close()
            self.assertTrue(dev.open())
            dev.close()
            self.assertTrue(dev.open())
            start = time.time()
            dev.list_dir("/")
            self.assertLess(time.time() - start, 5)

    def test_screenshot_right_after_reopen(self):
        dev.close()
        self.assertTrue(dev.open())
        dev.close()
        self.assertTrue(dev.open())
        start = time.time()
        png = dev.capture_screenshot()
        self.assertLess(time.time() - start, 5)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))


class TestScreenshot(unittest.TestCase):
    """capture_screenshot."""

    def test_capture_returns_png_of_the_lcd_size(self):
        png = dev.capture_screenshot()
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        width, height = struct.unpack(">II", png[16:24])
        lcd = dev.get_info()["lcd"]
        self.assertEqual((width, height), (lcd["width"], lcd["height"]))

    def test_capture_repeatedly_and_between_file_operations(self):
        for _ in range(3):
            self.assertTrue(dev.capture_screenshot().startswith(b"\x89PNG"))
            self.assertIsInstance(dev.list_dir("/"), list)


class TestErrorReporting(DeviceTest):
    """Failures must raise clear errors, never return wrong data."""

    def test_read_directory_as_file_raises(self):
        dev.create_dir(f"{SANDBOX}/folder")
        with self.assertRaises(NspireError) as ctx:
            dev.read_file(f"{SANDBOX}/folder")
        self.assertIn("folder", str(ctx.exception).lower())

    def test_delete_file_on_a_folder_says_it_is_a_folder(self):
        dev.create_dir(f"{SANDBOX}/folder")
        with self.assertRaises(NspireError) as ctx:
            dev.delete_file(f"{SANDBOX}/folder")
        self.assertIn("is a folder", str(ctx.exception))
        self.assertTrue(self.names(SANDBOX)["folder"]["is_dir"])

    def test_create_existing_dir_says_it_exists(self):
        dev.create_dir(f"{SANDBOX}/dup")
        with self.assertRaises(NspireError) as ctx:
            dev.create_dir(f"{SANDBOX}/dup")
        self.assertIn("already exists", str(ctx.exception))

    def test_create_dir_over_existing_file_says_it_exists(self):
        dev.write_file(f"{SANDBOX}/item.tns", b"x")
        with self.assertRaises(NspireError) as ctx:
            dev.create_dir(f"{SANDBOX}/item.tns")
        self.assertIn("already exists", str(ctx.exception))

    def test_too_many_nested_folders_is_explained(self):
        # The calculator refuses folders nested more than 10 levels deep
        path = SANDBOX
        with self.assertRaises(NspireError) as ctx:
            for i in range(15):
                path += f"/d{i}"
                dev.create_dir(path)
        self.assertIn("nested", str(ctx.exception))

    def test_write_into_missing_folder_raises_not_found(self):
        with self.assertRaises(NotFoundError):
            dev.write_file(f"{SANDBOX}/missing/f.tns", b"data")

    def test_move_into_missing_folder_raises_not_found(self):
        dev.write_file(f"{SANDBOX}/f.tns", b"data")
        with self.assertRaises(NotFoundError):
            dev.move_file(f"{SANDBOX}/f.tns", f"{SANDBOX}/missing/f.tns")
        self.assertEqual(dev.read_file(f"{SANDBOX}/f.tns"), b"data")
        self.assertNotIn("missing", self.names(SANDBOX))

    def test_copy_into_missing_folder_raises_not_found(self):
        dev.write_file(f"{SANDBOX}/f.tns", b"data")
        with self.assertRaises(NotFoundError):
            dev.copy_file(f"{SANDBOX}/f.tns", f"{SANDBOX}/missing/f.tns")
        self.assertNotIn("missing", self.names(SANDBOX))


class TestBackupRestore(DeviceTest):
    """backup_to_zip / restore_from_zip."""

    def make_tree(self):
        files = {"top.tns": os.urandom(3000), "a/one.tns": os.urandom(700),
                 "a/b/two.tns": os.urandom(40000), "a/empty.tns": b""}
        dev.create_dir(f"{SANDBOX}/a")
        dev.create_dir(f"{SANDBOX}/a/b")
        dev.create_dir(f"{SANDBOX}/vuota")
        for rel, data in files.items():
            dev.write_file(f"{SANDBOX}/{rel}", data)
        return files

    def test_backup_and_restore_roundtrip(self):
        files = self.make_tree()
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "backup.zip")
            calls = []
            summary = dev.backup_to_zip(path, SANDBOX,
                                        progress_callback=lambda *a: calls.append(a))
            self.assertEqual(summary["files"], 4)
            self.assertEqual(summary["folders"], 3)
            self.assertFalse(os.path.exists(path + ".part"))
            self.assertTrue(calls)
            with zipfile.ZipFile(path) as z:
                for rel, data in files.items():
                    self.assertEqual(z.read(rel), data)
                self.assertIn("vuota/", z.namelist())

            # Restore into a fresh folder, replacing one changed file
            dev.delete_dir(SANDBOX, recursive=True)
            dev.create_dir(SANDBOX)
            dev.write_file(f"{SANDBOX}/top.tns", b"old content")
            dev.write_file(f"{SANDBOX}/keep.tns", b"untouched")
            skipped = dev.restore_from_zip(path, SANDBOX)
            self.assertEqual(skipped, [])
            for rel, data in files.items():
                self.assertEqual(dev.read_file(f"{SANDBOX}/{rel}"), data, rel)
            self.assertTrue(self.names(SANDBOX)["vuota"]["is_dir"])
            self.assertEqual(dev.read_file(f"{SANDBOX}/keep.tns"), b"untouched")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_restore_skips_files_the_calculator_refuses(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "b.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("ok.tns", b"fine")
                z.writestr("notes.txt", b"refused")
            self.assertEqual(dev.restore_from_zip(path, SANDBOX), ["notes.txt"])
            self.assertEqual(dev.read_file(f"{SANDBOX}/ok.tns"), b"fine")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_restore_checks_free_space_first(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "b.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("big.tns", b"x" * 5000)
            real = dev.get_info
            try:
                dev.get_info = lambda: dict(real(), free_storage=1000)
                with self.assertRaises(NspireError) as ctx:
                    dev.restore_from_zip(path, SANDBOX)
            finally:
                del dev.get_info
            self.assertIn("free space", str(ctx.exception))
            self.assertEqual(self.names(SANDBOX), {})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_failed_backup_leaves_no_file(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "b.zip")
            with self.assertRaises(NspireError):
                dev.backup_to_zip(path, f"{SANDBOX}/missing")
            self.assertEqual(os.listdir(tmp), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_stopped_backup_leaves_no_file(self):
        self.make_tree()
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "b.zip")
            cancel = threading.Event()
            started = []

            def progress(current, num, total, done, total_bytes):
                if num not in started:
                    started.append(num)
                if num == 2:
                    cancel.set()          # stop while the second file is read
            with self.assertRaises(OperationCancelled):
                dev.backup_to_zip(path, SANDBOX, progress_callback=progress, cancel=cancel)
            self.assertEqual(started, [1, 2])     # the file in transfer is finished
            self.assertEqual(os.listdir(tmp), [])  # no archive, no .part
            # the link is still in step
            self.assertEqual(dev.read_file(f"{SANDBOX}/top.tns")[:0], b"")
            self.assertIn("top.tns", self.names(SANDBOX))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_backup_stopped_before_starting(self):
        self.make_tree()
        tmp = tempfile.mkdtemp()
        try:
            cancel = threading.Event()
            cancel.set()
            with self.assertRaises(OperationCancelled):
                dev.backup_to_zip(os.path.join(tmp, "b.zip"), SANDBOX, cancel=cancel)
            self.assertEqual(os.listdir(tmp), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_stopped_restore_keeps_the_restored_files(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "b.zip")
            files = {f"f{i}.tns": os.urandom(5000 + i) for i in range(1, 6)}
            with zipfile.ZipFile(path, "w") as z:
                for name, data in files.items():
                    z.writestr(name, data)
            cancel = threading.Event()

            def progress(current, num, total, done, total_bytes):
                if num == 3:
                    cancel.set()          # stop while the third file is written
            with self.assertRaises(OperationCancelled) as ctx:
                dev.restore_from_zip(path, SANDBOX, progress_callback=progress,
                                     cancel=cancel)
            self.assertEqual(ctx.exception.done,
                             [f"{SANDBOX}/f1.tns", f"{SANDBOX}/f2.tns", f"{SANDBOX}/f3.tns"])
            names = self.names(SANDBOX)
            self.assertEqual(sorted(names), ["f1.tns", "f2.tns", "f3.tns"])
            for name in ("f1.tns", "f2.tns", "f3.tns"):   # complete, not half written
                self.assertEqual(dev.read_file(f"{SANDBOX}/{name}"), files[name])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_full_calculator_backup(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "full.zip")
            summary = dev.backup_to_zip(path)
            expected, skipped = [], []

            def walk(p, rel):
                for item in dev.list_dir(p):
                    r = f"{rel}/{item['name']}" if rel else item['name']
                    if item["is_dir"]:
                        expected.append(r + "/")
                        walk(item["path"], r)
                    elif r.lower().endswith(".tns"):
                        expected.append(r)
                    else:
                        skipped.append("/" + r)
            walk("/", "")
            with zipfile.ZipFile(path) as z:
                self.assertEqual(sorted(z.namelist()), sorted(expected))
            self.assertEqual(summary["files"] + summary["folders"], len(expected))
            self.assertEqual(sorted(summary["skipped"]), sorted(skipped))
            # the calculator still answers after the backup
            self.assertTrue(dev.list_dir("/"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestKeyPresses(unittest.TestCase):
    """Remote control: keys pressed through USB (service 0x4042).

    Only navigation keys on the Home screen: no document is touched.
    """

    @staticmethod
    def screen_after(*names, wait=1.0):
        for name in names:
            dev.send_key(keys.KEY_CODES[name])
            time.sleep(0.15)
        time.sleep(wait)
        return dev.capture_screen().rgb

    def tearDown(self):
        dev.send_key(keys.KEY_CODES['HOME'])
        time.sleep(1.0)   # the calculator ignores the USB file service while it redraws

    def test_arrow_moves_the_selection(self):
        home = self.screen_after('HOME')
        moved = self.screen_after('DOWN')
        self.assertNotEqual(home, moved, "the DOWN key changed nothing on screen")
        self.screen_after('UP')
        self.assertTrue(dev.list_dir("/"))  # file operations still work

    def test_many_keys_in_a_row(self):
        self.screen_after('HOME')
        start = time.monotonic()
        for _ in range(10):
            dev.send_key(keys.KEY_CODES['DOWN'])
            dev.send_key(keys.KEY_CODES['UP'])
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(dev.capture_screen().width, 320)
        self.assertTrue(dev.list_dir("/"))

    def test_keys_during_live_view(self):
        live = LiveView(dev.capture_screen)
        live.start()
        try:
            time.sleep(1)
            for name in ('HOME', 'DOWN', 'UP'):
                dev.send_key(keys.KEY_CODES[name])
            time.sleep(1.5)
            self.assertTrue(live.running)
            self.assertIsNone(live.error)
        finally:
            live.stop()

    def test_invalid_code_is_refused(self):
        with self.assertRaises(ValueError):
            dev.send_key(0x1000000)
        self.assertTrue(dev.list_dir("/"))

    @staticmethod
    def highlighted_band(x=305):
        """(first y, last y) of the blue selection bar in the Documents browser.

        Read near the right edge: a tooltip of the pointer can cover x < 290.
        """
        screen = dev.capture_screen()
        rows = []
        for y in range(screen.height):
            r, g, b = screen.rgb[(y * screen.width + x) * 3:][:3]
            if b > 150 and r < 100:
                rows.append(y)
        return (rows[0], rows[-1]) if rows else None

    @unittest.skipIf(SIMULATOR, "needs the Documents browser of a real calculator")
    def test_click_selects_the_row_under_the_pointer(self):
        # Documents browser: the "Documents" row and the sandbox folder under it
        # are always there; a click on a row selects it.  Pointer events found
        # on a CX CAS, OS 4.5.3 (see Handle._send_pointer).
        # From the Home screen: the browser shows a dialog for every document
        # received or deleted, so the sandbox is made and removed from there.
        self.screen_after('HOME')
        try:
            dev.create_dir(SANDBOX)
        except NspireError:
            pass  # exists
        try:
            self.screen_after('TWO', wait=1.5)    # Home screen: 2 = Documents
            previous = None
            for y in (78, 52, 78, 52):
                # A key press hides the pointer (the first one, TWO, did): a user's
                # first click happens in that state.  Up + down (or down + up)
                # leaves the selected row where it was.
                if previous is not None:
                    first, second = ('UP', 'DOWN') if previous == 78 else ('DOWN', 'UP')
                    dev.send_key(keys.KEY_CODES[first])
                    time.sleep(0.2)
                    dev.send_key(keys.KEY_CODES[second])
                    time.sleep(0.3)
                previous = y
                dev.move_pointer(150, y)
                time.sleep(0.05)
                dev.click(150, y)
                time.sleep(0.6)
                band = self.highlighted_band()
                self.assertIsNotNone(band, f"no selection after a click at y={y}")
                self.assertLessEqual(band[0], y)
                self.assertGreaterEqual(band[1], y)
                self.assertLess(band[1] - band[0], 40)
        finally:
            self.screen_after('HOME')
            try:
                dev.delete_dir(SANDBOX, recursive=True)
            except NspireError:
                pass
            self.assertTrue(dev.list_dir("/"))

    @unittest.skipIf(SIMULATOR, "needs the Documents browser of a real calculator")
    def test_click_at_x_over_255_hits_the_right_column(self):
        # Bug: x was sent as big-endian 32-bit, but the calculator reads a
        # 16-bit little-endian integer at event[11:13], so x >= 256 acted as
        # x - 256 ("Dimensione" header, x 280, sorted by "Nome").
        # Documents browser: the sort indicator is a triangle in the header.
        self.screen_after('HOME')
        self.screen_after('TWO', wait=1.5)    # Home screen: 2 = Documents

        def header():
            screen = dev.capture_screen()
            return [bytes(screen.rgb[(y * screen.width) * 3:(y * screen.width + 320) * 3])
                    for y in range(22, 38)]

        def dark(screen, x0, x1):
            return sum(1 for x in range(x0, x1)
                       if sum(screen.rgb[(30 * screen.width + x) * 3:][:3]) < 250)

        def sorted_by():
            screen = dev.capture_screen()
            return 'name' if dark(screen, 180, 196) else (
                'size' if dark(screen, 285, 305) else None)

        original = header()
        self.assertEqual(sorted_by(), 'name', "Documents browser sorted by name expected")
        try:
            for x in (280, 256, 300):
                dev.move_pointer(x, 30)
                time.sleep(0.05)
                dev.click(x, 30)
                time.sleep(1.0)
                self.assertEqual(sorted_by(), 'size', f"click at x={x}")
                dev.click(100, 30)    # no move: the pointer position is not needed
                time.sleep(1.0)
                self.assertEqual(sorted_by(), 'name', "click at x=100")
                if header() != original:     # a second click on Nome toggles direction
                    dev.click(100, 30)
                    time.sleep(1.0)
                self.assertEqual(header(), original, "original sort not restored")
        finally:
            self.screen_after('HOME')

    @unittest.skipIf(SIMULATOR, "needs the Documents browser of a real calculator")
    def test_click_at_x_over_255_selects_the_row(self):
        self.screen_after('HOME')
        self.screen_after('TWO', wait=1.5)
        try:
            for y in (78, 52):
                dev.move_pointer(290, y)
                time.sleep(0.05)
                dev.click(290, y)
                time.sleep(0.6)
                band = self.highlighted_band()
                self.assertIsNotNone(band, f"no selection after a click at y={y}")
                self.assertLessEqual(band[0], y)
                self.assertGreaterEqual(band[1], y)
                self.assertLess(band[1] - band[0], 40)
        finally:
            self.screen_after('HOME')

    @unittest.skipUnless(SIMULATOR, "checks what the simulated calculator received")
    def test_events_reach_the_calculator_as_sent(self):
        # The simulator decodes the events as found on a CX CAS (OS 4.5.3):
        # this catches encoding regressions such as x >= 256 sent big-endian
        del SIMULATOR.events[:]
        dev.send_key(keys.KEY_CODES['TWO'])
        dev.move_pointer(290, 78)
        dev.click(300, 239)
        self.assertEqual(SIMULATOR.events, [('key', keys.KEY_CODES['TWO']),
                                            ('move', 290, 78),
                                            ('down', 300, 239), ('up', 300, 239)])

    def test_pointer_outside_the_screen_is_refused(self):
        for x, y in ((-1, 0), (320, 0), (0, 240), (0, -1), (1000, 1000)):
            with self.assertRaises(ValueError):
                dev.move_pointer(x, y)
            with self.assertRaises(ValueError):
                dev.click(x, y)
        self.assertTrue(dev.list_dir("/"))


class TestLiveViewAndRecording(DeviceTest):
    """Live view and recording on the real calculator."""

    def test_live_view_delivers_frames(self):
        live = LiveView(dev.capture_screen)
        live.start()
        time.sleep(4)
        frame_id, screen = live.latest()
        live.stop()
        self.assertIsNone(live.error)
        self.assertGreaterEqual(frame_id, 5)
        self.assertEqual(len(screen.rgb), screen.width * screen.height * 3)

    def test_file_transfer_during_live_view(self):
        live = LiveView(dev.capture_screen)
        live.start()
        try:
            data = os.urandom(20000)
            start = time.time()
            dev.write_file(f"{SANDBOX}/during_live.tns", data)
            self.assertEqual(dev.read_file(f"{SANDBOX}/during_live.tns"), data)
            self.assertLess(time.time() - start, 20)
        finally:
            live.stop()
        self.assertIsNone(live.error)

    @unittest.skipUnless(recorder.ffmpeg_path(), "ffmpeg not installed")
    def test_record_live_view(self):
        tmp = tempfile.mkdtemp()
        live = LiveView(dev.capture_screen)
        live.start()
        try:
            while live.latest()[1] is None:
                time.sleep(0.05)
            # "" = the system's default microphone (only if the PC has one)
            default_mic = "" if recorder.list_microphones() else None
            for fmt, mic in (("mp4", None), ("mkv", default_mic)):
                path = os.path.join(tmp, f"rec.{fmt}")
                rec = recorder.Recorder(path, fmt, lambda: live.latest()[1],
                                        microphone=mic, volume_db=-6)
                rec.start()
                time.sleep(3)
                self.assertIsNone(rec.stop())
                out = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries",
                     "stream=codec_type:format=duration", "-of", "compact", path],
                    capture_output=True, text=True).stdout
                self.assertIn("codec_type=video", out)
                if mic is not None:
                    self.assertIn("codec_type=audio", out)
        finally:
            live.stop()
            shutil.rmtree(tmp, ignore_errors=True)


class TestSendOS(unittest.TestCase):
    @unittest.skip("send_os would reflash the calculator OS; not safe to "
                   "run automatically against real hardware")
    def test_send_os(self):
        pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
