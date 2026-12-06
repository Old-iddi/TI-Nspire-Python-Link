#!/usr/bin/env python3
"""End-to-end GUI test suite: drives every FileBrowser/CalculatorInfo
feature through the real widgets (dialogs patched) against the real
calculator, verifying each operation's result on the device.

The tk mainloop runs in the main thread (as in the real app); the
unittest runner executes in a background thread and marshals all widget
access through root.after().

Run with the calculator connected via USB:
    python test/test_gui_ops.py
or against the simulated calculator of test/simulator.py ("cx" or "cx2"):
    TI_NSPIRE_SIMULATOR=cx python test/test_gui_ops.py
"""
import gc
import os
import sys
import time
import shutil
import tempfile
import threading
import tkinter as tk
import unittest

if os.getenv("LINK_DEBUG"):
    import logging
    logging.basicConfig(level=logging.DEBUG,
                        format="%(relativeCreated)8.0f %(message)s")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import simulator
SIMULATOR = simulator.install_from_env()

# Keep the user's real settings untouched: use a throw-away config folder
CONFIG_DIR = tempfile.mkdtemp(prefix="tinspire-guitest-")
os.environ["TI_NSPIRE_LINK_CONFIG_DIR"] = CONFIG_DIR

import json
import subprocess
import zipfile

from link import gui, recorder as recorder_mod, settings as settings_mod

# The default quick-save folder is inside the user's Pictures folder: the tests
# must never write there, whatever a test (or a failing one) enables
settings_mod.DEFAULTS['quick_save_folder'] = os.path.join(CONFIG_DIR, "quick-save")

SANDBOX = "/_guitest"


# ---------------------------------------------------------------------------
# Patched dialogs
# ---------------------------------------------------------------------------

class FakeMessageBox:
    def __init__(self):
        self.reset()

    def reset(self):
        self.infos, self.errors, self.warnings = [], [], []
        self.questions = []
        self.answer = True

    def showinfo(self, title, msg, **kw):
        self.infos.append((title, msg))

    def showerror(self, title, msg, **kw):
        self.errors.append((title, msg))

    def showwarning(self, title, msg, **kw):
        self.warnings.append((title, msg))

    def askyesno(self, title, msg, **kw):
        self.questions.append((title, msg))
        return self.answer


class FakeFileDialog:
    def __init__(self):
        self.open_filename = None
        self.directory = None
        self.save_filename = None

    def askopenfilename(self, **kw):
        return self.open_filename

    def askdirectory(self, **kw):
        return self.directory

    def asksaveasfilename(self, **kw):
        self.save_kw = kw
        return self.save_filename


class FakeSimpleDialog:
    def __init__(self):
        self.answers = []

    def askstring(self, *a, **kw):
        return self.answers.pop(0)


class FakeDropEvent:
    """Minimal stand-in for a tkinterdnd2 <<Drop>> event."""

    def __init__(self, data):
        self.data = data


class FakeChoiceDialog:
    """Replacement for the Replace / Keep both / Cancel question."""

    def __init__(self):
        self.answer = 'cancel'
        self.asked = []

    def ask(self, parent, title, message, choices, **kw):
        self.asked.append((title, message, [key for key, _ in choices]))
        return self.answer


class FakeClipboard:
    """Records what would be copied; can simulate a missing tool."""

    def __init__(self):
        self.copied = []
        self.error = None

    def copy_image(self, screen):
        if self.error:
            raise self.error
        self.copied.append(screen)


box = FakeMessageBox()
fdialog = FakeFileDialog()
sdialog = FakeSimpleDialog()
gui.messagebox = box
gui.filedialog = fdialog
gui.simpledialog = sdialog
choice = FakeChoiceDialog()
gui.choice_dialog = choice
fake_clipboard = FakeClipboard()
gui.clipboard.copy_image = fake_clipboard.copy_image

app = gui.MainWindow()


# ---------------------------------------------------------------------------
# Main-thread marshaling helpers
# ---------------------------------------------------------------------------

def ui(fn, timeout=10):
    """Run fn() in the tk main thread and return its result."""
    ev = threading.Event()
    res, err = [], []

    def cb():
        try:
            res.append(fn())
        except Exception as e:
            err.append(e)
        finally:
            ev.set()

    app.root.after(0, cb)
    if not ev.wait(timeout):
        raise AssertionError("UI call timed out")
    if err:
        raise err[0]
    return res[0]


def wait_until(cond, timeout=30, what="condition"):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.05)
    raise AssertionError(f"timeout waiting for {what}")


def setUpModule():
    wait_until(lambda: app.current_device and app.current_device.is_open,
               30, "device connection")
    wait_until(lambda: app.calc_info.info is not None, 30, "calculator info")
    wait_until(lambda: app.file_browser.files, 30, "root listing")


# ---------------------------------------------------------------------------
# Base test class
# ---------------------------------------------------------------------------

class GuiTest(unittest.TestCase):
    """Base class: clean sandbox dir on device + clean dialog state."""

    def setUp(self):
        box.reset()
        sdialog.answers.clear()
        ui(app.file_clipboard.clear)
        fdialog.open_filename = None
        fdialog.directory = None
        fdialog.save_filename = None
        choice.answer, choice.asked = 'cancel', []
        fake_clipboard.copied, fake_clipboard.error = [], None
        app.settings.update(dict(settings_mod.DEFAULTS))
        self.dev = app.current_device
        self.tmp = tempfile.mkdtemp()
        try:
            self.dev.delete_dir(SANDBOX, recursive=True)
        except Exception:
            pass
        self.dev.create_dir(SANDBOX)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        try:
            self.dev.delete_dir(SANDBOX, recursive=True)
        except Exception:
            pass

    # -- helpers ------------------------------------------------------------

    @staticmethod
    def browser():
        return app.file_browser

    def names(self, path):
        return {f["name"]: f for f in self.dev.list_dir(path)}

    def goto(self, path):
        def nav():
            b = self.browser()
            b.current_path = path
            b.path_entry.delete(0, 'end')
            b.path_entry.insert(0, path)
            b.refresh()
        ui(nav)
        self.wait_listing(path)

    def wait_listing(self, path):
        def loaded():
            def check():
                children = self.browser().file_list.get_children()
                if not children:
                    return True
                first = self.browser().file_list.item(children[0], 'text')
                return first not in ("Loading…", "Loading...")
            return ui(check)
        wait_until(loaded, 30, f"listing of {path}")

    def tree_item(self, name_display):
        def find():
            for iid in self.browser().file_list.get_children():
                if self.browser().file_list.item(iid, 'text') == name_display:
                    return iid
            return None
        iid = ui(find)
        self.assertIsNotNone(iid, f"{name_display!r} not shown in file list")
        return iid

    def select_rows(self, *display_names):
        iids = [self.tree_item(n) for n in display_names]
        ui(lambda: self.browser().file_list.selection_set(iids))

    def check_paths(self, *paths):
        """Select rows by their calc paths (using treeview selection)."""
        def do():
            b = self.browser()
            iids = []
            for iid in b.file_list.get_children():
                tags = b.file_list.item(iid, 'tags')
                if tags and len(tags) >= 2 and tags[1] in paths:
                    iids.append(iid)
            b.file_list.selection_set(iids)
        ui(do)

    def run_op(self, action, timeout=120):
        """Trigger a GUI button and wait for its completion dialog."""
        n = len(box.infos)
        ui(action)
        wait_until(lambda: len(box.infos) > n or box.errors,
                   timeout, "operation completion dialog")
        self.assertFalse(box.errors, f"GUI reported error: {box.errors}")

    def drop_local_paths(self, *paths):
        """Simulate dropping local files/folders from the desktop."""
        def do():
            b = self.browser()
            data = b.file_list.tk.call('list', *paths)
            b._on_external_drop(FakeDropEvent(data))
        ui(do)

    def make_local_file(self, name, data):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as f:
            f.write(data)
        return path


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestConnectionAndInfo(GuiTest):
    """Device connection and calculator info panel."""

    def test_device_connected(self):
        self.assertTrue(app.current_device.is_open)

    def test_calculator_info_loaded(self):
        # calc_info may be briefly None if _update_ui ran between setUpModule
        # and now (e.g. due to USB monitoring). Wait up to 15 s.
        wait_until(lambda: app.calc_info.info is not None, 15, "calc_info load")
        info = app.calc_info.info
        self.assertIsNotNone(info)
        for key in ("name", "battery", "free_storage", "total_storage"):
            self.assertIn(key, info)

    def test_info_refresh(self):
        app.calc_info.info = None
        ui(lambda: app.calc_info.refresh())
        wait_until(lambda: app.calc_info.info is not None, 30, "info refresh")
        self.assertGreater(app.calc_info.info["total_storage"], 0)


class TestNavigation(GuiTest):
    """Path entry, double-click, back button, refresh."""

    def test_path_entry_navigation(self):
        self.dev.write_file(f"{SANDBOX}/nav.tns", b"x")

        def nav():
            b = self.browser()
            b.path_entry.delete(0, 'end')
            b.path_entry.insert(0, SANDBOX)
            b._on_path_change()
        ui(nav)
        self.wait_listing(SANDBOX)
        self.assertEqual(ui(lambda: self.browser().current_path), SANDBOX)
        self.tree_item("nav.tns")

    def test_path_entry_invalid_shows_error(self):
        """Typing a non-existent path and pressing Enter shows an error popup."""
        bad_path = "/_does_not_exist_guitest_xyz"

        def nav():
            b = self.browser()
            b.path_entry.delete(0, 'end')
            b.path_entry.insert(0, bad_path)
            b._on_path_change()
        ui(nav)
        wait_until(lambda: box.errors, 15, "invalid path error popup")
        self.assertTrue(
            any("does not exist" in msg for _, msg in box.errors),
            f"Expected 'does not exist' in errors, got: {box.errors}"
        )

    def test_path_entry_is_normalized(self):
        """Relative paths / trailing slashes become absolute paths."""
        self.dev.write_file(f"{SANDBOX}/norm.tns", b"x")

        def nav():
            b = self.browser()
            b.path_entry.delete(0, 'end')
            b.path_entry.insert(0, SANDBOX.lstrip('/') + '//')
            b._on_path_change()
        ui(nav)
        wait_until(lambda: ui(lambda: self.browser().current_path) == SANDBOX,
                   15, "normalized navigation")
        self.wait_listing(SANDBOX)
        self.tree_item("norm.tns")

    def test_quick_navigation_shows_last_folder(self):
        """A slower, older listing must not replace the newest one."""
        self.dev.create_dir(f"{SANDBOX}/first")
        self.dev.write_file(f"{SANDBOX}/first/one.tns", b"1")
        self.dev.create_dir(f"{SANDBOX}/second")
        self.dev.write_file(f"{SANDBOX}/second/two.tns", b"2")

        def nav():
            b = self.browser()
            for path in (f"{SANDBOX}/first", f"{SANDBOX}/second"):
                b.current_path = path
                b.refresh()
        ui(nav)
        self.wait_listing(f"{SANDBOX}/second")
        time.sleep(1.5)
        self.tree_item("two.tns")
        self.assertEqual({f["name"] for f in ui(lambda: self.browser().files)},
                         {"two.tns"})

    def test_double_click_enters_directory(self):
        self.dev.create_dir(f"{SANDBOX}/sub")
        self.goto(SANDBOX)
        self.select_rows("[sub]")
        ui(lambda: self.browser()._on_file_double_click(None))
        wait_until(lambda: ui(lambda: self.browser().current_path)
                   == f"{SANDBOX}/sub", 10, "double-click navigation")
        self.wait_listing(f"{SANDBOX}/sub")

    def test_double_click_on_file_does_not_navigate(self):
        self.dev.write_file(f"{SANDBOX}/plain.tns", b"x")
        self.goto(SANDBOX)
        self.select_rows("plain.tns")
        ui(lambda: self.browser()._on_file_double_click(None))
        time.sleep(0.5)
        self.assertEqual(ui(lambda: self.browser().current_path), SANDBOX)

    def test_back_button(self):
        self.dev.create_dir(f"{SANDBOX}/sub")
        self.goto(f"{SANDBOX}/sub")
        ui(lambda: self.browser()._go_back())
        wait_until(lambda: ui(lambda: self.browser().current_path) == SANDBOX,
                   10, "back navigation")
        self.wait_listing(SANDBOX)

    def test_back_at_root_is_noop(self):
        self.goto("/")
        ui(lambda: self.browser()._go_back())
        time.sleep(0.3)
        self.assertEqual(ui(lambda: self.browser().current_path), "/")

    def test_refresh_shows_new_files(self):
        self.goto(SANDBOX)
        self.dev.write_file(f"{SANDBOX}/added.tns", b"x")
        ui(lambda: self.browser().refresh())
        self.wait_listing(SANDBOX)
        self.tree_item("added.tns")


class TestCreateDirectory(GuiTest):
    """New Folder button."""

    def test_create_directory(self):
        self.goto(SANDBOX)
        sdialog.answers.append("newdir")
        self.run_op(lambda: self.browser().create_directory())
        entry = self.names(SANDBOX).get("newdir")
        self.assertIsNotNone(entry, "directory not created on device")
        self.assertTrue(entry["is_dir"])
        self.tree_item("[newdir]")

    def test_create_duplicate_shows_error(self):
        self.dev.create_dir(f"{SANDBOX}/dup")
        self.goto(SANDBOX)
        sdialog.answers.append("dup")
        ui(lambda: self.browser().create_directory())
        wait_until(lambda: box.errors or box.infos, 60, "error dialog")
        self.assertTrue(box.errors, "duplicate dir should show an error")

    def test_create_directory_invalid_name(self):
        self.goto(SANDBOX)
        sdialog.answers.append("bad/name")
        ui(lambda: self.browser().create_directory())
        wait_until(lambda: box.errors, 10, "invalid name error")
        time.sleep(0.5)
        self.assertEqual(self.names(SANDBOX), {})

    def test_context_menu_new_folder(self):
        """Right-click on empty space → New Folder."""
        self.goto(SANDBOX)
        sdialog.answers.append("ctx_newdir")
        self.run_op(lambda: self.browser().create_directory())
        entry = self.names(SANDBOX).get("ctx_newdir")
        self.assertIsNotNone(entry, "folder not created via context menu")
        self.assertTrue(entry["is_dir"])


class TestUploadFile(GuiTest):
    """Upload File button."""

    def test_upload_file(self):
        payload = os.urandom(3000)
        fdialog.open_filename = self.make_local_file("sample.tns", payload)
        self.goto(SANDBOX)
        self.run_op(lambda: self.browser().upload_file())
        entry = self.names(SANDBOX).get("sample.tns")
        self.assertIsNotNone(entry, "uploaded file missing on device")
        self.assertEqual(entry["size"], 3000)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/sample.tns"), payload)

    def test_upload_cancelled(self):
        fdialog.open_filename = None
        self.goto(SANDBOX)
        ui(lambda: self.browser().upload_file())
        time.sleep(0.5)
        self.assertFalse(box.errors)
        self.assertEqual(self.names(SANDBOX), {})

    def test_dnd_upload_file(self):
        """Simulate dropping a file onto the treeview (_on_external_drop)."""
        payload = os.urandom(2000)
        local_path = self.make_local_file("dnd upload.tns", payload)
        self.goto(SANDBOX)

        self.drop_local_paths(local_path)

        wait_until(lambda: box.infos or box.errors, 60, "DnD upload completion")
        self.assertFalse(box.errors, f"DnD upload error: {box.errors}")
        entry = self.names(SANDBOX).get("dnd upload.tns")
        self.assertIsNotNone(entry, "DnD-uploaded file missing on device")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dnd upload.tns"), payload)

    def test_dnd_upload_several_files(self):
        """Several dropped files are uploaded by one worker, one final dialog."""
        payloads = {f"multi{i}.tns": os.urandom(700 + i) for i in range(3)}
        paths = [self.make_local_file(n, d) for n, d in payloads.items()]
        self.goto(SANDBOX)
        self.drop_local_paths(*paths)
        wait_until(lambda: box.infos or box.errors, 90, "multi upload completion")
        self.assertFalse(box.errors, f"multi upload error: {box.errors}")
        time.sleep(0.5)
        self.assertEqual(len(box.infos), 1, f"expected one dialog: {box.infos}")
        for name, data in payloads.items():
            self.assertEqual(self.dev.read_file(f"{SANDBOX}/{name}"), data)

    def test_upload_existing_asks_before_overwriting(self):
        self.dev.write_file(f"{SANDBOX}/keep.tns", b"original")
        fdialog.open_filename = self.make_local_file("keep.tns", b"replacement")
        self.goto(SANDBOX)
        box.answer = False
        ui(lambda: self.browser().upload_file())
        time.sleep(1)
        self.assertEqual(len(box.questions), 1, "no overwrite confirmation asked")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/keep.tns"), b"original")
        box.answer = True
        self.run_op(lambda: self.browser().upload_file())
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/keep.tns"), b"replacement")

    def test_upload_non_tns_file_shows_clear_error(self):
        fdialog.open_filename = self.make_local_file("notes.txt", b"plain text")
        self.goto(SANDBOX)
        ui(lambda: self.browser().upload_file())
        wait_until(lambda: box.infos or box.errors, 60, "upload result")
        self.assertTrue(box.errors, "non-.tns upload should fail")
        self.assertIn(".tns", box.errors[0][1])
        self.assertEqual(self.names(SANDBOX), {})


class TestUploadFolder(GuiTest):
    """Upload Folder button."""

    def test_upload_folder(self):
        folder = os.path.join(self.tmp, "myfolder")
        os.makedirs(os.path.join(folder, "inner"))
        top = os.urandom(500)
        deep = os.urandom(1200)
        with open(os.path.join(folder, "b.tns"), "wb") as f:
            f.write(top)
        with open(os.path.join(folder, "inner", "a.tns"), "wb") as f:
            f.write(deep)
        fdialog.directory = folder
        self.goto(SANDBOX)
        self.run_op(lambda: self.browser().upload_folder())
        # The folder keeps its name, like downloads do
        self.assertEqual(set(self.names(SANDBOX)), {"myfolder"})
        entries = self.names(f"{SANDBOX}/myfolder")
        self.assertIn("b.tns", entries)
        self.assertTrue(entries["inner"]["is_dir"])
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/myfolder/b.tns"), top)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/myfolder/inner/a.tns"), deep)

    def test_dnd_upload_folder(self):
        """Simulate dropping a folder onto the treeview (_on_external_drop)."""
        folder = os.path.join(self.tmp, "dnd_folder")
        os.makedirs(folder)
        payload = os.urandom(800)
        with open(os.path.join(folder, "f.tns"), "wb") as fh:
            fh.write(payload)
        self.goto(SANDBOX)

        self.drop_local_paths(folder)

        wait_until(lambda: box.infos or box.errors, 90, "DnD folder upload")
        self.assertFalse(box.errors, f"DnD folder upload error: {box.errors}")
        entry = self.names(f"{SANDBOX}/dnd_folder").get("f.tns")
        self.assertIsNotNone(entry, "DnD-uploaded folder file missing")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dnd_folder/f.tns"), payload)

    def test_upload_folder_skips_non_tns_files(self):
        folder = os.path.join(self.tmp, "mixed")
        os.makedirs(folder)
        with open(os.path.join(folder, "good.tns"), "wb") as fh:
            fh.write(b"good")
        with open(os.path.join(folder, ".DS_Store"), "wb") as fh:
            fh.write(b"junk")
        fdialog.directory = folder
        self.goto(SANDBOX)
        self.run_op(lambda: self.browser().upload_folder())
        self.assertEqual(set(self.names(f"{SANDBOX}/mixed")), {"good.tns"})
        self.assertIn(".DS_Store", box.infos[-1][1], "skipped file not reported")


class TestDownloadSelected(GuiTest):
    """Unified Download (files + folders)."""

    def test_download_file(self):
        payload = os.urandom(2500)
        self.dev.write_file(f"{SANDBOX}/dl.tns", payload)
        dldir = os.path.join(self.tmp, "dl")
        os.makedirs(dldir)
        self.goto(SANDBOX)
        self.select_rows("dl.tns")
        fdialog.directory = dldir
        self.run_op(lambda: self.browser().download_selected())
        with open(os.path.join(dldir, "dl.tns"), "rb") as f:
            self.assertEqual(f.read(), payload)

    def test_download_folder_via_unified_button(self):
        """Select a folder row and use Download to download it."""
        deep = os.urandom(1200)
        self.dev.create_dir(f"{SANDBOX}/inner")
        self.dev.write_file(f"{SANDBOX}/inner/a.tns", deep)
        dldir = os.path.join(self.tmp, "dl2")
        os.makedirs(dldir)
        self.goto(SANDBOX)
        self.select_rows("[inner]")
        fdialog.directory = dldir
        self.run_op(lambda: self.browser().download_selected())
        # Folder 'inner' must be created inside dldir, not its contents dumped directly
        inner_dir = os.path.join(dldir, "inner")
        self.assertTrue(os.path.isdir(inner_dir),
                        "downloaded folder not created at destination")
        out = os.path.join(inner_dir, "a.tns")
        self.assertTrue(os.path.exists(out),
                        "downloaded folder file missing locally")
        with open(out, "rb") as f:
            self.assertEqual(f.read(), deep)

    def test_context_download_file(self):
        """Context-menu Download on a single file."""
        payload = os.urandom(1500)
        self.dev.write_file(f"{SANDBOX}/ctx_dl.tns", payload)
        dldir = os.path.join(self.tmp, "ctxdl")
        os.makedirs(dldir)
        self.goto(SANDBOX)
        fdialog.directory = dldir

        # Find file_info then call _ctx_download directly
        def do_ctx():
            b = self.browser()
            for fi in b.files:
                if fi.get('name') == 'ctx_dl.tns':
                    b._ctx_download(fi)
                    return
        ui(do_ctx)
        wait_until(lambda: box.infos or box.errors, 60, "ctx download")
        self.assertFalse(box.errors, f"ctx download error: {box.errors}")
        with open(os.path.join(dldir, "ctx_dl.tns"), "rb") as f:
            self.assertEqual(f.read(), payload)


class TestDownloadFolder(GuiTest):
    """download_folder() shim → delegates to download_selected."""

    def test_download_folder(self):
        deep = os.urandom(1200)
        self.dev.create_dir(f"{SANDBOX}/inner")
        self.dev.write_file(f"{SANDBOX}/inner/a.tns", deep)
        dldir = os.path.join(self.tmp, "dl2")
        os.makedirs(dldir)
        self.goto(SANDBOX)
        self.select_rows("[inner]")
        fdialog.directory = dldir
        self.run_op(lambda: self.browser().download_folder())
        # Folder must be created as dldir/inner/a.tns
        inner_dir = os.path.join(dldir, "inner")
        with open(os.path.join(inner_dir, "a.tns"), "rb") as f:
            self.assertEqual(f.read(), deep)


class TestSizeCalculation(GuiTest):
    """Size column always visible; _calculate_file_sizes/_calculate_dir_sizes."""

    def test_size_column_from_listing(self):
        self.dev.write_file(f"{SANDBOX}/sized.tns", b"s" * 3000)
        self.goto(SANDBOX)
        iid = self.tree_item("sized.tns")
        self.assertEqual(ui(lambda: self.browser().file_list.set(iid, 'size')),
                         "2.9 KB")

    def test_dir_size_auto_calculated(self):
        """Directory sizes are auto-calculated after listing loads."""
        self.dev.create_dir(f"{SANDBOX}/autodir")
        self.dev.write_file(f"{SANDBOX}/autodir/a.tns", b"a" * 1200)
        self.goto(SANDBOX)
        iid = self.tree_item("[autodir]")
        # Wait for auto background calculation to finish
        wait_until(
            lambda: ui(lambda: self.browser().file_list.set(iid, 'size'))
                    not in ("…", "-", "Calculating…"),
            60, "auto dir size calculation"
        )
        self.assertEqual(
            ui(lambda: self.browser().file_list.set(iid, 'size')),
            "1.2 KB"
        )

    def test_calculate_file_sizes(self):
        self.dev.write_file(f"{SANDBOX}/sized.tns", b"s" * 3000)
        self.goto(SANDBOX)
        iid = self.tree_item("sized.tns")
        ui(lambda: self.browser()._calculate_file_sizes())
        time.sleep(1)
        self.assertEqual(ui(lambda: self.browser().file_list.set(iid, 'size')),
                         "2.9 KB")

    def test_calculate_dir_sizes(self):
        self.dev.create_dir(f"{SANDBOX}/inner")
        self.dev.write_file(f"{SANDBOX}/inner/a.tns", b"a" * 1200)
        self.goto(SANDBOX)
        iid = self.tree_item("[inner]")
        size = lambda: ui(lambda: self.browser().file_list.set(iid, 'size'))
        # Opening the folder calculates the sizes too: let that finish first,
        # or its result could be taken for the one asked here
        wait_until(lambda: size() == "1.2 KB", 60, "automatic dir size calculation")
        ui(lambda: self.browser().file_list.set(iid, 'size', "-"))
        ui(lambda: self.browser()._calculate_dir_sizes())
        wait_until(lambda: size() == "1.2 KB", 60, "dir size calculation")


class TestCopySelected(GuiTest):
    """Copy button + Paste (clipboard)."""

    def test_copy_file_and_folder(self):
        payload = os.urandom(800)
        deep = os.urandom(1100)
        self.dev.write_file(f"{SANDBOX}/sample.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/inner")
        self.dev.write_file(f"{SANDBOX}/inner/a.tns", deep)
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.check_paths(f"{SANDBOX}/sample.tns", f"{SANDBOX}/inner")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/dest")
        self.run_op(lambda: self.browser().paste())
        dest = self.names(f"{SANDBOX}/dest")
        self.assertIn("sample.tns", dest)
        self.assertIn("inner", dest)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/sample.tns"),
                         payload)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/inner/a.tns"),
                         deep)
        # Sources must remain
        src = self.names(SANDBOX)
        self.assertIn("sample.tns", src)
        self.assertIn("inner", src)

    def test_context_copy_file(self):
        """Context-menu Copy on a single file."""
        payload = os.urandom(600)
        self.dev.write_file(f"{SANDBOX}/orig.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/copydir")
        self.goto(SANDBOX)

        def do_ctx():
            b = self.browser()
            for fi in b.files:
                if fi.get('name') == 'orig.tns':
                    b._ctx_copy(fi)
                    return
        ui(do_ctx)
        self.assertEqual(ui(lambda: app.file_clipboard.operation), 'copy')
        self.goto(f"{SANDBOX}/copydir")
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.infos or box.errors, 60, "ctx copy completion")
        self.assertFalse(box.errors, f"ctx copy error: {box.errors}")
        dest = self.names(f"{SANDBOX}/copydir")
        self.assertIn("orig.tns", dest)
        # Source still there
        self.assertIn("orig.tns", self.names(SANDBOX))

    def test_copy_onto_existing_name_is_numbered(self):
        """The native copy command silently overwrites: must never be used."""
        self.dev.write_file(f"{SANDBOX}/dup.tns", b"new")
        self.dev.create_dir(f"{SANDBOX}/there")
        self.dev.write_file(f"{SANDBOX}/there/dup.tns", b"old")
        self.goto(SANDBOX)
        self.select_rows("dup.tns")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/there")
        choice.answer = 'keep'
        self.run_op(lambda: self.browser().paste())
        self.assertEqual(len(choice.asked), 1)
        # copy never overwrites: the new file gets a numbered name
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/there/dup.tns"), b"old")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/there/dup (1).tns"), b"new")

    def test_copy_large_file_fallback(self):
        """Files > 32 KiB cannot use native copy; read+write fallback must work."""
        payload = os.urandom(40000)
        self.dev.write_file(f"{SANDBOX}/big.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/bigdest")
        self.goto(SANDBOX)
        self.select_rows("big.tns")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/bigdest")
        self.run_op(lambda: self.browser().paste())
        self.assertFalse(box.errors, f"large copy error: {box.errors}")
        self.assertEqual(
            self.dev.read_file(f"{SANDBOX}/bigdest/big.tns"), payload)
        self.assertIn("big.tns", self.names(SANDBOX))


class TestMoveSelected(GuiTest):
    """Move button + Paste (clipboard)."""

    def test_move_file_and_folder(self):
        payload = os.urandom(800)
        deep = os.urandom(1100)
        self.dev.write_file(f"{SANDBOX}/sample.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/inner")
        self.dev.write_file(f"{SANDBOX}/inner/a.tns", deep)
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.check_paths(f"{SANDBOX}/sample.tns", f"{SANDBOX}/inner")
        ui(lambda: self.browser().move_selected())
        self.goto(f"{SANDBOX}/dest")
        self.run_op(lambda: self.browser().paste())
        dest = self.names(f"{SANDBOX}/dest")
        self.assertIn("sample.tns", dest)
        self.assertIn("inner", dest)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/sample.tns"),
                         payload)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/inner/a.tns"),
                         deep)
        # Sources must be gone
        src = self.names(SANDBOX)
        self.assertNotIn("sample.tns", src)
        self.assertNotIn("inner", src)

    def test_move_cross_directory(self):
        """Move a file between two different top-level dirs (native move fails → copy+delete fallback)."""
        sandbox2 = "/_guitest2"
        try:
            self.dev.delete_dir(sandbox2, recursive=True)
        except Exception:
            pass
        self.dev.create_dir(sandbox2)

        payload = os.urandom(256)
        self.dev.write_file(f"{SANDBOX}/cross.tns", payload)
        self.goto(SANDBOX)
        self.select_rows("cross.tns")
        ui(lambda: self.browser().move_selected())
        self.goto(sandbox2)
        self.run_op(lambda: self.browser().paste())

        try:
            names_dst = {f["name"] for f in self.dev.list_dir(sandbox2)}
            self.assertIn("cross.tns", names_dst,
                          "file not found in destination after cross-dir move")
            names_src = {f["name"] for f in self.dev.list_dir(SANDBOX)}
            self.assertNotIn("cross.tns", names_src,
                             "source file still present after cross-dir move")
        finally:
            try:
                self.dev.delete_dir(sandbox2, recursive=True)
            except Exception:
                pass

    def test_move_folder_into_itself_is_refused(self):
        self.dev.create_dir(f"{SANDBOX}/outer")
        self.dev.create_dir(f"{SANDBOX}/outer/inner")
        self.dev.write_file(f"{SANDBOX}/outer/inner/f.tns", b"f")
        self.goto(SANDBOX)
        self.select_rows("[outer]")
        ui(lambda: self.browser().move_selected())
        self.goto(f"{SANDBOX}/outer/inner")
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.errors or box.infos, 60, "move result")
        self.assertTrue(box.errors, "moving a folder into itself should fail")
        self.assertEqual(set(self.names(f"{SANDBOX}/outer/inner")), {"f.tns"})

    def test_move_onto_existing_name_is_refused(self):
        self.dev.write_file(f"{SANDBOX}/clash.tns", b"source")
        self.dev.create_dir(f"{SANDBOX}/target")
        self.dev.write_file(f"{SANDBOX}/target/clash.tns", b"target")
        self.goto(SANDBOX)
        self.select_rows("clash.tns")
        ui(lambda: self.browser().move_selected())
        self.goto(f"{SANDBOX}/target")
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.errors or box.infos, 60, "move result")
        self.assertTrue(box.errors, "move onto an existing file should fail")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/clash.tns"), b"source")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/target/clash.tns"), b"target")

    def test_context_cut_file(self):
        """Context-menu Cut (move) on a single file."""
        payload = os.urandom(600)
        self.dev.write_file(f"{SANDBOX}/tomove.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/movedir")
        self.goto(SANDBOX)

        def do_ctx():
            b = self.browser()
            for fi in b.files:
                if fi.get('name') == 'tomove.tns':
                    b._ctx_cut(fi)
                    return
        ui(do_ctx)
        self.assertEqual(ui(lambda: app.file_clipboard.operation), 'move')
        self.goto(f"{SANDBOX}/movedir")
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.infos or box.errors, 60, "ctx cut completion")
        self.assertFalse(box.errors, f"ctx cut error: {box.errors}")
        self.assertIn("tomove.tns", self.names(f"{SANDBOX}/movedir"))
        self.assertNotIn("tomove.tns", self.names(SANDBOX))


class TestRenameSelected(GuiTest):
    """Rename button (checkbox selection)."""

    def test_rename_file(self):
        payload = os.urandom(400)
        self.dev.write_file(f"{SANDBOX}/old.tns", payload)
        self.goto(SANDBOX)
        self.check_paths(f"{SANDBOX}/old.tns")
        sdialog.answers.append("renamed.tns")
        self.run_op(lambda: self.browser().rename_selected())
        entries = self.names(SANDBOX)
        self.assertIn("renamed.tns", entries)
        self.assertNotIn("old.tns", entries)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/renamed.tns"), payload)

    def test_rename_folder(self):
        self.dev.create_dir(f"{SANDBOX}/olddir")
        self.dev.write_file(f"{SANDBOX}/olddir/f.tns", b"f")
        self.goto(SANDBOX)
        self.check_paths(f"{SANDBOX}/olddir")
        sdialog.answers.append("newdir")
        self.run_op(lambda: self.browser().rename_selected())
        entries = self.names(SANDBOX)
        self.assertIn("newdir", entries)
        self.assertNotIn("olddir", entries)
        self.assertIn("f.tns", self.names(f"{SANDBOX}/newdir"))

    def test_rename_onto_existing_name_is_refused(self):
        """Renaming onto an existing file must not overwrite it (data loss)."""
        self.dev.write_file(f"{SANDBOX}/first.tns", b"first")
        self.dev.write_file(f"{SANDBOX}/second.tns", b"second")
        self.goto(SANDBOX)
        self.check_paths(f"{SANDBOX}/first.tns")
        sdialog.answers.append("second.tns")
        ui(lambda: self.browser().rename_selected())
        wait_until(lambda: box.errors or box.infos, 60, "rename result")
        self.assertTrue(box.errors, "rename onto an existing name should fail")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/first.tns"), b"first")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/second.tns"), b"second")

    def test_rename_case_only(self):
        """Changing only the letter case used to delete the file."""
        self.dev.write_file(f"{SANDBOX}/lower.tns", b"precious")
        self.goto(SANDBOX)
        self.check_paths(f"{SANDBOX}/lower.tns")
        sdialog.answers.append("LOWER.tns")
        self.run_op(lambda: self.browser().rename_selected())
        self.assertEqual(set(self.names(SANDBOX)), {"LOWER.tns"})
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/LOWER.tns"), b"precious")

    def test_context_rename_file(self):
        """Context-menu Rename on a single file."""
        self.dev.write_file(f"{SANDBOX}/ctxold.tns", b"r")
        self.goto(SANDBOX)
        sdialog.answers.append("ctxnew.tns")

        def do_ctx():
            b = self.browser()
            for fi in b.files:
                if fi.get('name') == 'ctxold.tns':
                    b._ctx_rename(fi)
                    return
        ui(do_ctx)
        wait_until(lambda: box.infos or box.errors, 60, "ctx rename completion")
        self.assertFalse(box.errors, f"ctx rename error: {box.errors}")
        entries = self.names(SANDBOX)
        self.assertIn("ctxnew.tns", entries)
        self.assertNotIn("ctxold.tns", entries)


class TestDeleteSelected(GuiTest):
    """Delete button."""

    def test_delete_file_and_non_empty_folder(self):
        self.dev.write_file(f"{SANDBOX}/doomed.tns", b"x")
        self.dev.create_dir(f"{SANDBOX}/doomdir")
        self.dev.write_file(f"{SANDBOX}/doomdir/f.tns", b"y")
        self.goto(SANDBOX)
        self.select_rows("doomed.tns", "[doomdir]")
        self.run_op(lambda: self.browser().delete_selected())
        self.assertEqual(self.names(SANDBOX), {},
                         "delete left items behind")

    def test_context_delete_file(self):
        """Context-menu Delete on a single file."""
        self.dev.write_file(f"{SANDBOX}/killme.tns", b"z")
        self.goto(SANDBOX)

        def do_ctx():
            b = self.browser()
            for fi in b.files:
                if fi.get('name') == 'killme.tns':
                    b._ctx_delete(fi)
                    return
        ui(do_ctx)
        wait_until(lambda: box.infos or box.errors, 60, "ctx delete completion")
        self.assertFalse(box.errors, f"ctx delete error: {box.errors}")
        self.assertNotIn("killme.tns", self.names(SANDBOX))

    def test_context_delete_folder(self):
        """Context-menu Delete on a non-empty folder."""
        self.dev.create_dir(f"{SANDBOX}/killdir")
        self.dev.write_file(f"{SANDBOX}/killdir/f.tns", b"w")
        self.goto(SANDBOX)

        def do_ctx():
            b = self.browser()
            for fi in b.files:
                if fi.get('name') == 'killdir':
                    b._ctx_delete(fi)
                    return
        ui(do_ctx)
        wait_until(lambda: box.infos or box.errors, 60, "ctx delete folder")
        self.assertFalse(box.errors, f"ctx delete folder error: {box.errors}")
        self.assertNotIn("killdir", self.names(SANDBOX))


class TestInternalDnD(GuiTest):
    """Internal DnD: drag file onto a directory → moves it."""

    def test_dnd_move_file_into_dir(self):
        payload = os.urandom(300)
        self.dev.write_file(f"{SANDBOX}/drag.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/dropdir")
        self.goto(SANDBOX)

        def do_dnd():
            b = self.browser()
            src_fi, tgt_fi = None, None
            for fi in b.files:
                if fi.get('name') == 'drag.tns':
                    src_fi = fi
                if fi.get('name') == 'dropdir':
                    tgt_fi = fi
            if src_fi and tgt_fi:
                tgt_path = b._get_item_path(tgt_fi)
                b._do_internal_dnd_move(src_fi, tgt_path)
        ui(do_dnd)
        wait_until(lambda: box.infos or box.errors, 60, "internal DnD move")
        self.assertFalse(box.errors, f"internal DnD error: {box.errors}")
        self.assertIn("drag.tns", self.names(f"{SANDBOX}/dropdir"))
        self.assertNotIn("drag.tns", self.names(SANDBOX))

    def test_dnd_outside_window_triggers_download(self):
        """Drag outside window → _ctx_download is called (tested via _ctx_download directly)."""
        payload = os.urandom(500)
        self.dev.write_file(f"{SANDBOX}/ext.tns", payload)
        dldir = os.path.join(self.tmp, "extdl")
        os.makedirs(dldir)
        self.goto(SANDBOX)
        fdialog.directory = dldir

        def do_ctx():
            b = self.browser()
            for fi in b.files:
                if fi.get('name') == 'ext.tns':
                    b._ctx_download(fi)
                    return
        ui(do_ctx)
        wait_until(lambda: box.infos or box.errors, 60, "dnd-outside download")
        self.assertFalse(box.errors, f"dnd-outside error: {box.errors}")
        with open(os.path.join(dldir, "ext.tns"), "rb") as f:
            self.assertEqual(f.read(), payload)


def switch_language(code):
    """Select a language in the combobox, as the user would."""
    def do():
        app.lang_combo.current(app._lang_codes.index(code))
        app._on_language_change()
    ui(do)
    wait_until(lambda: app._device_ui_alive() and app.file_browser.files is not None,
               30, "GUI rebuilt after language change")


class FakeMouseEvent:
    """Minimal stand-in for a Tk mouse event (the handlers read these fields)."""

    def __init__(self, x=0, y=0, x_root=0, y_root=0):
        self.x, self.y, self.x_root, self.y_root = x, y, x_root, y_root


def tree_rows(browser):
    """Texts of the rows shown by a pane (call inside ui())."""
    tree = browser.file_list
    return [tree.item(iid, 'text') for iid in tree.get_children()]


def pane_loaded(browser):
    """True when the pane shows a listing (not the Loading... placeholder)."""
    rows = tree_rows(browser)
    return bool(rows) and rows[0] not in ("Loading…", "Loading...")


def wait_pane(get_browser, what="pane listing"):
    wait_until(lambda: ui(lambda: get_browser() is not None
                          and pane_loaded(get_browser())), 30, what)


def goto_pane(get_browser, path):
    """Navigate a pane to path, as typing the path would."""
    def nav():
        b = get_browser()
        b.current_path = path
        b._set_path_entry(path)
        b.refresh()
    ui(nav)
    wait_pane(get_browser, f"listing of {path}")


def heading_click(browser, column):
    """Click a column heading ('#0', 'size' or 'date') through its command."""
    def click():
        command = browser.file_list.heading(column, 'command')
        browser.file_list.tk.eval(command)
    ui(click)


def heading_texts(browser):
    return ui(lambda: [browser.file_list.heading(c, 'text') for c in ('#0', 'size', 'date')])


class TestSorting(GuiTest):
    """Column sorting of the file list."""

    def setUp(self):
        super().setUp()
        d = self.dev
        for name, size in (("banana.tns", 300), ("Apple.tns", 100), ("cherry.tns", 200)):
            d.write_file(f"{SANDBOX}/{name}", b"x" * size)
        for name, size in (("zeta", 10), ("Alpha", 500), ("beta", 0)):
            d.create_dir(f"{SANDBOX}/{name}")
            if size:
                d.write_file(f"{SANDBOX}/{name}/content.tns", b"y" * size)
        self.goto(SANDBOX)

    def tearDown(self):
        # Leave the pane sorted by name for the other tests
        b = self.browser()
        if ui(lambda: (b.sort_column, b.sort_reverse)) != ('name', False):
            ui(lambda: (setattr(b, 'sort_column', 'name'),
                        setattr(b, 'sort_reverse', False), b._update_headings()))
        super().tearDown()

    def rows(self):
        return ui(lambda: tree_rows(self.browser()))

    def wait_dir_sizes(self):
        def known():
            b = self.browser()
            return all('_dir_size' in fi for fi in b.files if fi.get('is_dir'))
        wait_until(lambda: ui(known), 60, "folder sizes")

    def test_default_is_name_ascending_folders_first(self):
        self.assertEqual(self.rows(), ["[Alpha]", "[beta]", "[zeta]",
                                       "Apple.tns", "banana.tns", "cherry.tns"])
        name, size, date = gui._t('NAME'), gui._t('SIZE'), gui._t('DATE')
        self.assertEqual(heading_texts(self.browser()), [name + " ▲", size, date])

    def test_click_active_heading_toggles_direction(self):
        heading_click(self.browser(), '#0')
        self.assertEqual(self.rows(), ["[zeta]", "[beta]", "[Alpha]",
                                       "cherry.tns", "banana.tns", "Apple.tns"])
        self.assertEqual(heading_texts(self.browser())[0], gui._t('NAME') + " ▼")
        heading_click(self.browser(), '#0')
        self.assertEqual(self.rows()[0], "[Alpha]")
        self.assertEqual(heading_texts(self.browser())[0], gui._t('NAME') + " ▲")

    def test_size_sort_follows_folder_sizes_as_they_arrive(self):
        heading_click(self.browser(), 'size')
        self.assertEqual(heading_texts(self.browser()),
                         [gui._t('NAME'), gui._t('SIZE') + " ▲", gui._t('DATE')])
        self.wait_dir_sizes()
        self.assertEqual(self.rows(), ["[beta]", "[zeta]", "[Alpha]",
                                       "Apple.tns", "cherry.tns", "banana.tns"])
        heading_click(self.browser(), 'size')
        self.assertEqual(self.rows(), ["[Alpha]", "[zeta]", "[beta]",
                                       "banana.tns", "cherry.tns", "Apple.tns"])

    def test_size_arriving_while_sorted_by_size_does_not_reload(self):
        b = self.browser()
        gen = ui(lambda: b._list_gen)
        heading_click(b, 'size')
        self.wait_dir_sizes()
        self.assertEqual(ui(lambda: b._list_gen), gen, "the list was reloaded")

    def test_date_sort_matches_the_device_dates(self):
        heading_click(self.browser(), 'date')
        listing = self.dev.list_dir(SANDBOX)

        def expected(is_dir):
            items = [f for f in listing if bool(f.get('is_dir')) == is_dir]
            items.sort(key=lambda f: (f.get('date', 0), f['name'].casefold(), f['name']))
            return [f"[{f['name']}]" if is_dir else f['name'] for f in items]
        self.assertEqual(self.rows(), expected(True) + expected(False))

    def test_heading_click_keeps_selection_and_columns_of_other_headings_plain(self):
        self.select_rows("banana.tns", "[zeta]")
        before = ui(lambda: set(self.browser().file_list.selection()))
        heading_click(self.browser(), 'size')
        heading_click(self.browser(), 'date')
        self.assertEqual(ui(lambda: set(self.browser().file_list.selection())), before)
        self.assertEqual(heading_texts(self.browser()),
                         [gui._t('NAME'), gui._t('SIZE'), gui._t('DATE') + " ▲"])

    def test_sort_survives_refresh_and_navigation(self):
        heading_click(self.browser(), '#0')      # name descending
        ui(lambda: self.browser().refresh())
        self.wait_listing(SANDBOX)
        self.assertEqual(self.rows()[0], "[zeta]")
        self.goto(f"{SANDBOX}/Alpha")
        self.goto(SANDBOX)
        self.assertEqual(self.rows()[0], "[zeta]")
        self.assertEqual(heading_texts(self.browser())[0], gui._t('NAME') + " ▼")

    def test_sort_survives_language_change(self):
        heading_click(self.browser(), 'size')
        heading_click(self.browser(), 'size')    # size descending
        try:
            switch_language('it')
            wait_pane(lambda: app.file_browser)
            b = self.browser()
            self.assertEqual(ui(lambda: (b.sort_column, b.sort_reverse)), ('size', True))
            self.assertEqual(ui(lambda: b.file_list.heading('size', 'text')),
                             gui._t('SIZE') + " ▼")
            self.assertEqual(ui(lambda: b.current_path), SANDBOX)
        finally:
            switch_language('en')
            wait_pane(lambda: app.file_browser)

    def test_placeholder_rows_are_not_sorted(self):
        self.dev.create_dir(f"{SANDBOX}/hollow")
        self.goto(f"{SANDBOX}/hollow")
        self.assertEqual(self.rows(), [gui._t('EMPTY')])
        heading_click(self.browser(), 'size')
        heading_click(self.browser(), 'date')
        self.assertEqual(self.rows(), [gui._t('EMPTY')])

    def test_heading_events_do_not_start_drag_or_navigation(self):
        b = self.browser()
        self.select_rows("[zeta]")

        def on_heading():
            tree = b.file_list
            event = FakeMouseEvent(x=20, y=5)     # inside the heading row
            self.assertEqual(tree.identify_region(event.x, event.y), 'heading')
            b._dnd_press(event)
            self.assertIsNone(b._dnd_source_iid)
            b._on_file_double_click(event)
        ui(on_heading)
        time.sleep(0.4)
        self.assertEqual(ui(lambda: b.current_path), SANDBOX)


class TestDualMode(GuiTest):
    """Split file system view: two panes, each with its own folder and buttons."""

    BUTTONS = ('upload_file_btn', 'upload_folder_btn', 'new_folder_btn', 'copy_btn',
               'move_btn', 'paste_btn', 'download_btn', 'rename_btn', 'delete_btn')

    def setUp(self):
        super().setUp()
        self.set_orientation(0)
        self.set_dual(False)

    def tearDown(self):
        try:
            self.set_orientation(0)
            self.set_dual(False)
            if ui(lambda: app.lang_combo.current()) != 0:
                switch_language('en')
        finally:
            super().tearDown()

    # -- helpers --------------------------------------------------------------
    def left(self):
        return app.file_browser

    def right(self):
        return app.file_browser2

    def set_dual(self, on):
        def do():
            if app.dual_check.instate(['selected']) != on:
                app.dual_check.invoke()      # as the user's click
        ui(do)
        wait_until(lambda: ui(lambda: app._device_ui_alive()
                              and (app.file_browser2 is not None) == on), 15, "dual mode")
        wait_pane(self.left)
        if on:
            wait_pane(self.right)
        # The new layout is drawn by Tk's idle tasks: on a slow machine (CI)
        # the panes are not mapped yet
        ui(app.root.update_idletasks)

    def set_orientation(self, index):
        def do():
            app.orientation_combo.current(index)
            app.orientation_combo.event_generate('<<ComboboxSelected>>')
            app._on_orientation_change()
        ui(do)
        wait_pane(self.left)
        if ui(lambda: app.file_browser2 is not None):
            wait_pane(self.right)
        ui(app.root.update_idletasks)

    def select(self, get_browser, *display_names):
        def do():
            tree = get_browser().file_list
            iids = [i for i in tree.get_children() if tree.item(i, 'text') in display_names]
            self.assertEqual(len(iids), len(display_names), display_names)
            tree.selection_set(iids)
        ui(do)

    def rows(self, get_browser):
        return ui(lambda: tree_rows(get_browser()))

    def drag(self, get_browser, name, target, selection=()):
        """Drag the row `name` of a pane and release at `target`:
        ('row', get_browser, name) | ('blank', get_browser) | ('heading', get_browser)."""
        def do():
            src = get_browser()
            tree = src.file_list
            iid = next(i for i in tree.get_children() if tree.item(i, 'text') == name)
            if selection:
                tree.selection_set([i for i in tree.get_children()
                                    if tree.item(i, 'text') in selection])
            bx, by, bw, bh = tree.bbox(iid)
            x, y = bx + 10, by + bh // 2
            rx, ry = tree.winfo_rootx(), tree.winfo_rooty()
            src._dnd_press(FakeMouseEvent(x, y, rx + x, ry + y))
            src._dnd_motion(FakeMouseEvent(x + 30, y + 30, rx + x + 30, ry + y + 30))
            kind, other = target[0], target[1]()
            t = other.file_list
            if kind == 'row':
                iid2 = next(i for i in t.get_children() if t.item(i, 'text') == target[2])
                tx, ty, tw, th = t.bbox(iid2)
                px, py = tx + 10, ty + th // 2
            elif kind == 'blank':
                px, py = 20, t.winfo_height() - 10
            else:
                px, py = 20, 5
            release = FakeMouseEvent(0, 0, t.winfo_rootx() + px, t.winfo_rooty() + py)
            # winfo_containing needs the window on top of other applications
            app.root.attributes('-topmost', True)
            app.root.lift()
            time.sleep(0.3)
            app.root.update()
            self.assertIs(t.winfo_containing(release.x_root, release.y_root), t,
                          "the point is not over the target pane")
            src._dnd_release(release)
        try:
            ui(do)
        finally:
            ui(lambda: app.root.attributes('-topmost', False))

    def wait_move_done(self):
        wait_until(lambda: box.infos or box.errors, 60, "move completion")
        self.assertFalse(box.errors, f"error: {box.errors}")
        # both panes are reloaded after the move
        wait_pane(self.left)
        wait_pane(self.right)

    # -- tests ----------------------------------------------------------------
    def test_enable_shows_two_panes_with_all_buttons(self):
        self.dev.create_dir(f"{SANDBOX}/one")
        self.goto(SANDBOX)
        self.set_dual(True)
        self.assertIs(ui(lambda: self.left().peer), self.right())
        self.assertIs(ui(lambda: self.right().peer), self.left())
        self.assertEqual(ui(lambda: self.right().current_path), SANDBOX)
        for get in (self.left, self.right):
            for name in self.BUTTONS:
                self.assertTrue(ui(lambda: getattr(get(), name).winfo_ismapped()), name)
        self.assertEqual(ui(lambda: str(app.paned.cget('orient'))), 'horizontal')
        self.assertTrue(app.settings.get('dual_mode'))
        with open(os.path.join(CONFIG_DIR, "settings.json")) as f:
            self.assertTrue(json.load(f)['dual_mode'])
        self.set_dual(False)
        self.assertIsNone(ui(lambda: app.file_browser2))
        self.assertIsNone(ui(lambda: self.left().peer))
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)
        self.assertFalse(app.settings.get('dual_mode'))

    def test_combobox_entries(self):
        self.assertEqual(ui(lambda: list(app.orientation_combo['values'])),
                         ["Left / Right", "Top / Bottom"])
        self.assertEqual(ui(lambda: app.orientation_combo.current()), 0)

    def test_orientation_switch_keeps_paths_and_sorting(self):
        self.dev.create_dir(f"{SANDBOX}/sub")
        self.dev.write_file(f"{SANDBOX}/sub/in.tns", b"x")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/sub")
        heading_click(self.right(), 'size')
        heading_click(self.right(), 'size')
        self.set_orientation(1)
        self.assertEqual(ui(lambda: str(app.paned.cget('orient'))), 'vertical')
        self.assertEqual(app.settings.get('dual_orientation'), 'vertical')
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)
        self.assertEqual(ui(lambda: self.right().current_path), f"{SANDBOX}/sub")
        self.assertEqual(ui(lambda: (self.right().sort_column, self.right().sort_reverse)),
                         ('size', True))
        self.assertEqual(ui(lambda: (self.left().sort_column, self.left().sort_reverse)),
                         ('name', False))
        for name in self.BUTTONS:
            self.assertTrue(ui(lambda: getattr(self.right(), name).winfo_ismapped()), name)
        self.set_orientation(0)
        self.assertEqual(ui(lambda: str(app.paned.cget('orient'))), 'horizontal')
        self.assertEqual(ui(lambda: self.right().current_path), f"{SANDBOX}/sub")

    def test_language_change_keeps_dual_state(self):
        self.dev.create_dir(f"{SANDBOX}/sub")
        self.dev.write_file(f"{SANDBOX}/sub/in.tns", b"x")
        self.goto(SANDBOX)
        self.set_dual(True)
        self.set_orientation(1)
        goto_pane(self.right, f"{SANDBOX}/sub")
        heading_click(self.right(), 'date')
        switch_language('it')
        wait_pane(self.left)
        wait_pane(self.right)
        self.assertIsNotNone(ui(lambda: app.file_browser2))
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)
        self.assertEqual(ui(lambda: self.right().current_path), f"{SANDBOX}/sub")
        self.assertEqual(ui(lambda: str(app.paned.cget('orient'))), 'vertical')
        self.assertTrue(ui(lambda: app.dual_check.instate(['selected'])))
        self.assertEqual(ui(lambda: app.orientation_combo.get()), "Sopra / Sotto")
        self.assertEqual(ui(lambda: (self.right().sort_column, self.right().sort_reverse)),
                         ('date', False))
        self.assertEqual(ui(lambda: self.right().file_list.heading('date', 'text')),
                         gui._t('DATE') + " ▲")
        self.assertIs(ui(lambda: self.left().peer), self.right())

    def test_italian_buttons_are_not_clipped_in_a_split_view(self):
        self.set_dual(True)
        switch_language('it')
        wait_pane(self.left)
        wait_pane(self.right)

        def check():
            app.root.update_idletasks()
            problems = []
            for browser in (self.left(), self.right()):
                limit = browser.frame.winfo_rootx() + browser.frame.winfo_width()
                for name in self.BUTTONS:
                    b = getattr(browser, name)
                    if (not b.winfo_ismapped() or b.winfo_width() < b.winfo_reqwidth()
                            or b.winfo_rootx() + b.winfo_width() > limit):
                        problems.append(name)
            return problems
        self.assertEqual(ui(check), [])

    def test_drag_file_to_the_other_pane_moves_it(self):
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a" * 50)
        self.dev.write_file(f"{SANDBOX}/stay.tns", b"s")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/dest")
        self.drag(self.left, "a.tns", ('blank', self.right))
        self.wait_move_done()
        self.assertIn("a.tns", self.names(f"{SANDBOX}/dest"))
        self.assertNotIn("a.tns", self.names(SANDBOX))
        self.assertIn("stay.tns", self.names(SANDBOX))
        self.assertIn("a.tns", self.rows(self.right))
        self.assertNotIn("a.tns", self.rows(self.left))
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)
        self.assertEqual(ui(lambda: self.right().current_path), f"{SANDBOX}/dest")

    def test_drag_onto_a_folder_row_of_the_other_pane(self):
        self.dev.create_dir(f"{SANDBOX}/target")
        self.dev.create_dir(f"{SANDBOX}/there")
        self.dev.write_file(f"{SANDBOX}/there/f.tns", b"f")
        self.dev.write_file(f"{SANDBOX}/there/g.tns", b"g")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.left, f"{SANDBOX}/there")
        goto_pane(self.right, SANDBOX)
        # the dragged row is part of a 2-row selection: both are moved
        self.drag(self.left, "f.tns", ('row', self.right, "[target]"),
                  selection=("f.tns", "g.tns"))
        self.wait_move_done()
        self.assertEqual(set(self.names(f"{SANDBOX}/target")), {"f.tns", "g.tns"})
        self.assertEqual(self.names(f"{SANDBOX}/there"), {})

    def test_drag_inside_one_pane_and_noop_drops(self):
        self.dev.create_dir(f"{SANDBOX}/inner")
        self.dev.write_file(f"{SANDBOX}/f.tns", b"f")
        self.goto(SANDBOX)
        self.set_dual(True)
        # same folder on both sides: dropping on the other pane is a no-op
        self.drag(self.left, "f.tns", ('blank', self.right))
        # heading of the other pane: nothing
        self.drag(self.left, "f.tns", ('heading', self.right))
        time.sleep(1)
        self.assertFalse(box.infos or box.errors)
        self.assertIn("f.tns", self.names(SANDBOX))
        # onto a folder of the same pane: moved there
        self.drag(self.left, "f.tns", ('row', self.left, "[inner]"))
        self.wait_move_done()
        self.assertIn("f.tns", self.names(f"{SANDBOX}/inner"))

    def test_move_in_one_pane_paste_in_the_other(self):
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.dev.write_file(f"{SANDBOX}/m.tns", b"m")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/dest")
        self.select(self.left, "m.tns")
        ui(lambda: self.left().move_selected())
        self.run_op(lambda: self.right().paste())
        wait_pane(self.left)
        wait_pane(self.right)
        self.assertIn("m.tns", self.names(f"{SANDBOX}/dest"))
        self.assertNotIn("m.tns", self.names(SANDBOX))
        wait_until(lambda: "m.tns" in self.rows(self.right), 20, "right pane refresh")
        wait_until(lambda: "m.tns" not in self.rows(self.left), 20, "left pane refresh")
        # neither pane followed the files
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)
        self.assertEqual(ui(lambda: self.right().current_path), f"{SANDBOX}/dest")

    def test_copy_in_one_pane_paste_in_the_other(self):
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.dev.write_file(f"{SANDBOX}/c.tns", b"c")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/dest")
        self.select(self.left, "c.tns")
        ui(lambda: self.left().copy_selected())
        self.run_op(lambda: self.right().paste())
        wait_pane(self.right)
        self.assertIn("c.tns", self.names(f"{SANDBOX}/dest"))
        self.assertIn("c.tns", self.names(SANDBOX))
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)

    def test_single_mode_copy_does_not_open_a_picker(self):
        self.dev.write_file(f"{SANDBOX}/s.tns", b"s")
        self.goto(SANDBOX)
        self.select_rows("s.tns")
        ui(lambda: self.browser().copy_selected())
        time.sleep(0.5)
        self.assertEqual(box.infos + box.errors + box.warnings, [])
        self.assertEqual(ui(lambda: app.file_clipboard.operation), 'copy')

    def test_mutation_in_one_pane_refreshes_the_other(self):
        self.goto(SANDBOX)
        self.set_dual(True)
        sdialog.answers.append("newdir")
        self.run_op(lambda: self.right().create_directory())
        wait_pane(self.left)
        wait_until(lambda: "[newdir]" in self.rows(self.left), 20, "left pane refresh")
        self.assertIn("[newdir]", self.rows(self.right))

    def test_deleting_the_folder_shown_in_the_other_pane_goes_to_its_parent(self):
        self.dev.create_dir(f"{SANDBOX}/outer")
        self.dev.create_dir(f"{SANDBOX}/outer/inner")
        self.dev.write_file(f"{SANDBOX}/outer/inner/f.tns", b"f")
        self.goto(f"{SANDBOX}/outer")
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/outer/inner")
        self.select(self.left, "[inner]")
        self.run_op(lambda: self.left().delete_selected())
        wait_until(lambda: ui(lambda: self.right().current_path) == f"{SANDBOX}/outer",
                   30, "fallback to the parent")
        wait_pane(self.right)
        self.assertEqual(box.errors, [])
        self.assertEqual(ui(lambda: self.right().path_entry.get()), f"{SANDBOX}/outer")

    def test_renaming_an_ancestor_of_the_other_pane_goes_to_an_existing_folder(self):
        self.dev.create_dir(f"{SANDBOX}/old")
        self.dev.create_dir(f"{SANDBOX}/old/deep")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/old/deep")
        self.select(self.left, "[old]")
        sdialog.answers.append("fresh")
        self.run_op(lambda: self.left().rename_selected())
        wait_until(lambda: ui(lambda: self.right().current_path) == SANDBOX, 30,
                   "fallback to the nearest existing folder")
        wait_pane(self.right)
        self.assertEqual(box.errors, [])
        self.assertIn("[fresh]", self.rows(self.right))

    def test_device_reselect_keeps_dual_mode(self):
        """Rebuilding the UI for the same device (reconnection) keeps both panes."""
        self.dev.create_dir(f"{SANDBOX}/sub")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/sub")
        ui(app._update_ui)
        wait_pane(self.left)
        wait_pane(self.right)
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)
        self.assertEqual(ui(lambda: self.right().current_path), f"{SANDBOX}/sub")


class RecordingMenu(tk.Menu):
    """tk.Menu that records instead of popping up (used to inspect menus)."""
    shown = []

    def tk_popup(self, x, y, entry=""):
        RecordingMenu.shown.append(self)

    def entries(self):
        end = self.index('end')
        result = []
        for i in range(0 if end is None else end + 1):
            if self.type(i) == 'command':
                result.append((self.entrycget(i, 'label'), self.entrycget(i, 'state')))
        return result


class TestClipboardPaste(GuiTest):
    """Copy / Move put items on the clipboard; Paste works in the current folder."""

    left = TestDualMode.left
    right = TestDualMode.right
    set_dual = TestDualMode.set_dual
    set_orientation = TestDualMode.set_orientation
    select = TestDualMode.select
    rows = TestDualMode.rows

    def setUp(self):
        super().setUp()
        self.set_orientation(0)
        self.set_dual(False)

    def tearDown(self):
        try:
            self.set_orientation(0)
            self.set_dual(False)
            if ui(lambda: app.lang_combo.current()) != 0:
                switch_language('en')
            ui(app.file_clipboard.clear)
        finally:
            super().tearDown()

    # -- helpers --------------------------------------------------------------
    def paste_enabled(self, get_browser=None):
        get_browser = get_browser or self.browser
        return ui(lambda: not get_browser().paste_btn.instate(['disabled']))

    def clip(self):
        return ui(lambda: (app.file_clipboard.operation,
                           app.file_clipboard.source_dir,
                           [i['path'] for i in app.file_clipboard.items]))

    def paste_and_wait(self, get_browser=None):
        get_browser = get_browser or self.browser
        self.run_op(lambda: get_browser().paste())
        wait_pane(get_browser)

    def make_tree(self):
        """SANDBOX/proj/{a.tns, b.tns, sub/c.tns}; returns the contents."""
        data = {"a.tns": os.urandom(300), "b.tns": os.urandom(400),
                "c.tns": os.urandom(500)}
        self.dev.create_dir(f"{SANDBOX}/proj")
        self.dev.create_dir(f"{SANDBOX}/proj/sub")
        self.dev.write_file(f"{SANDBOX}/proj/a.tns", data["a.tns"])
        self.dev.write_file(f"{SANDBOX}/proj/b.tns", data["b.tns"])
        self.dev.write_file(f"{SANDBOX}/proj/sub/c.tns", data["c.tns"])
        return data

    # -- basic flow -----------------------------------------------------------
    def test_paste_is_disabled_until_something_is_copied(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        self.assertFalse(self.paste_enabled())
        ui(lambda: self.browser().paste())        # does nothing
        self.assertEqual(box.infos + box.errors + box.warnings + box.questions, [])
        ui(lambda: self.browser().copy_selected())   # nothing selected
        self.assertEqual(len(box.warnings), 1)
        self.assertFalse(self.paste_enabled())
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        self.assertTrue(self.paste_enabled())
        self.assertEqual(ui(lambda: app.status_bar.cget('text')),
                         gui._t('STATUS_COPIED', count=1))
        self.assertEqual(self.clip(), ('copy', SANDBOX, [f"{SANDBOX}/a.tns"]))

    def test_copy_paste_keeps_clipboard_and_pastes_again(self):
        payload = os.urandom(500)
        self.dev.write_file(f"{SANDBOX}/a.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/d1")
        self.dev.create_dir(f"{SANDBOX}/d2")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/d1")
        self.paste_and_wait()
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/d1/a.tns"), payload)
        self.assertIn("a.tns", self.names(SANDBOX))
        self.assertEqual(self.clip()[0], 'copy')
        self.assertTrue(self.paste_enabled())
        box.reset()
        self.goto(f"{SANDBOX}/d2")
        self.paste_and_wait()
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/d2/a.tns"), payload)
        # the pane stayed where the user pasted
        self.assertEqual(ui(lambda: self.browser().current_path), f"{SANDBOX}/d2")

    def test_move_paste_clears_the_clipboard(self):
        payload = os.urandom(500)
        self.dev.write_file(f"{SANDBOX}/a.tns", payload)
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().move_selected())
        self.assertEqual(ui(lambda: app.status_bar.cget('text')),
                         gui._t('STATUS_CUT', count=1))
        self.assertEqual(self.clip()[0], 'move')
        self.goto(f"{SANDBOX}/dest")
        self.paste_and_wait()
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/a.tns"), payload)
        self.assertNotIn("a.tns", self.names(SANDBOX))
        self.assertEqual(self.clip()[0], None)
        self.assertFalse(self.paste_enabled())

    def test_paste_onto_an_existing_name_declined_changes_nothing(self):
        self.dev.write_file(f"{SANDBOX}/clash.tns", b"new")
        self.dev.create_dir(f"{SANDBOX}/there")
        self.dev.write_file(f"{SANDBOX}/there/clash.tns", b"old")
        self.goto(SANDBOX)
        self.select_rows("clash.tns")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/there")
        choice.answer = 'cancel'
        ui(lambda: self.browser().paste())
        wait_until(lambda: choice.asked, 30, "conflict question")
        time.sleep(0.5)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/there/clash.tns"), b"old")
        self.assertEqual(set(self.names(f"{SANDBOX}/there")), {"clash.tns"})

    # -- dual mode ------------------------------------------------------------
    def test_paste_state_follows_the_clipboard_in_both_panes(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        self.set_dual(True)
        self.assertFalse(self.paste_enabled(self.left))
        self.assertFalse(self.paste_enabled(self.right))
        self.select(self.left, "a.tns")
        ui(lambda: self.left().copy_selected())
        self.assertTrue(self.paste_enabled(self.left))
        self.assertTrue(self.paste_enabled(self.right))
        ui(app.file_clipboard.clear)
        self.assertFalse(self.paste_enabled(self.left))
        self.assertFalse(self.paste_enabled(self.right))

    def test_copy_left_paste_right_folder(self):
        data = self.make_tree()
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/dest")
        self.select(self.left, "[proj]")
        ui(lambda: self.left().copy_selected())
        self.paste_and_wait(self.right)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/proj/sub/c.tns"),
                         data["c.tns"])
        self.assertIn("proj", self.names(SANDBOX))
        self.assertEqual(ui(lambda: self.left().current_path), SANDBOX)

    def test_destroyed_panes_are_no_longer_notified(self):
        self.goto(SANDBOX)
        clip = app.file_clipboard
        before = ui(lambda: len(clip._listeners))
        self.set_dual(True)
        self.assertEqual(ui(lambda: len(clip._listeners)), before + 1)
        self.set_dual(False)
        self.assertEqual(ui(lambda: len(clip._listeners)), before)

    def test_clipboard_survives_dual_toggle_orientation_and_language(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        expected = self.clip()
        self.set_dual(True)
        self.assertEqual(self.clip(), expected)
        self.assertTrue(self.paste_enabled(self.left))
        self.assertTrue(self.paste_enabled(self.right))
        self.set_orientation(1)
        self.assertEqual(self.clip(), expected)
        self.assertTrue(self.paste_enabled(self.right))
        switch_language('it')
        wait_pane(self.left)
        wait_pane(self.right)
        self.assertEqual(self.clip(), expected)
        self.assertTrue(self.paste_enabled(self.left))
        self.assertEqual(ui(lambda: str(self.left().paste_btn.cget('text'))), "Incolla")
        switch_language('en')
        self.set_dual(False)
        self.assertEqual(self.clip(), expected)
        self.assertTrue(self.paste_enabled())
        ui(app._update_ui)
        wait_pane(lambda: app.file_browser)
        self.assertEqual(self.clip(), expected)

    def test_clipboard_is_cleared_when_the_device_changes(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        self.assertTrue(self.paste_enabled())
        # reselecting the same device keeps it; a forced reopen clears it
        ui(lambda: app._on_device_select())
        self.assertEqual(self.clip()[0], 'copy')
        ui(lambda: app._on_device_select(force_reopen=True))
        wait_until(lambda: ui(lambda: app._device_ui_alive()
                              and app.current_device.is_open), 30, "reconnection")
        self.assertEqual(self.clip()[0], None)
        wait_pane(lambda: app.file_browser)
        self.assertFalse(self.paste_enabled())

    # -- same folder ----------------------------------------------------------
    def test_move_into_the_same_folder_selects_the_items(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.dev.write_file(f"{SANDBOX}/b.tns", b"b")
        self.dev.write_file(f"{SANDBOX}/c.tns", b"c")
        self.goto(SANDBOX)
        self.select_rows("a.tns", "b.tns")
        ui(lambda: self.browser().move_selected())
        ui(lambda: self.browser().file_list.selection_set(()))   # deselect all
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.warnings, 30, "warning")
        self.assertEqual(len(box.warnings), 1)
        self.assertEqual(box.questions, [])
        selected = ui(lambda: sorted(
            self.browser().file_list.item(i, 'text')
            for i in self.browser().file_list.selection()))
        self.assertEqual(selected, ["a.tns", "b.tns"])
        self.assertEqual(set(self.names(SANDBOX)), {"a.tns", "b.tns", "c.tns"})
        self.assertEqual(self.clip()[0], 'move')      # kept
        self.assertTrue(self.paste_enabled())

    def test_move_into_the_same_folder_case_insensitive(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().move_selected())
        ui(lambda: setattr(app.file_clipboard, 'source_dir', SANDBOX.upper() + "/"))
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.warnings, 30, "warning")
        self.assertEqual(len(box.warnings), 1)
        self.assertIn("a.tns", self.names(SANDBOX))

    def test_copy_into_the_same_folder_can_be_declined(self):
        self.dev.write_file(f"{SANDBOX}/x.tns", b"x")
        self.goto(SANDBOX)
        self.select_rows("x.tns")
        ui(lambda: self.browser().copy_selected())
        box.answer = False
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.questions, 30, "question")
        self.assertEqual(len(box.questions), 1)
        time.sleep(1)
        self.assertEqual(box.infos + box.errors, [])
        self.assertEqual(set(self.names(SANDBOX)), {"x.tns"})
        self.assertEqual(self.clip()[0], 'copy')

    def test_copy_into_the_same_folder_numbers_the_files(self):
        self.dev.write_file(f"{SANDBOX}/prog.tns", b"prog")
        self.dev.write_file(f"{SANDBOX}/other.tns", b"other")
        self.goto(SANDBOX)
        self.select_rows("prog.tns")
        ui(lambda: self.browser().copy_selected())
        box.answer = True
        self.paste_and_wait()
        self.assertEqual(len(box.questions), 1)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/prog (1).tns"), b"prog")
        box.reset()
        self.paste_and_wait()
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/prog (2).tns"), b"prog")
        self.assertEqual(set(self.names(SANDBOX)),
                         {"prog.tns", "prog (1).tns", "prog (2).tns", "other.tns"})
        wait_until(lambda: "prog (2).tns" in self.rows(self.browser), 20, "list")

    def test_copy_folder_into_the_same_folder_merges_recursively(self):
        data = self.make_tree()
        self.goto(SANDBOX)
        self.select_rows("[proj]")
        ui(lambda: self.browser().copy_selected())
        box.answer = True
        self.paste_and_wait()
        proj = self.names(f"{SANDBOX}/proj")
        self.assertEqual(set(proj), {"a.tns", "b.tns", "sub", "a (1).tns", "b (1).tns"})
        sub = self.names(f"{SANDBOX}/proj/sub")
        self.assertEqual(set(sub), {"c.tns", "c (1).tns"})
        self.assertEqual(set(self.names(SANDBOX)), {"proj"})
        for name, folder in (("a", ""), ("b", "")):
            self.assertEqual(self.dev.read_file(f"{SANDBOX}/proj/{name}.tns"),
                             data[name + ".tns"])
            self.assertEqual(self.dev.read_file(f"{SANDBOX}/proj/{name} (1).tns"),
                             data[name + ".tns"])
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/proj/sub/c.tns"), data["c.tns"])
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/proj/sub/c (1).tns"),
                         data["c.tns"])

    # -- into itself ----------------------------------------------------------
    def test_folder_into_itself_or_a_descendant_is_refused(self):
        self.make_tree()
        before = {p: set(self.names(p)) for p in
                  (SANDBOX, f"{SANDBOX}/proj", f"{SANDBOX}/proj/sub")}
        for operation in ('copy_selected', 'move_selected'):
            self.goto(SANDBOX)
            self.select_rows("[proj]")
            ui(lambda: getattr(self.browser(), operation)())
            for inside in (f"{SANDBOX}/proj", f"{SANDBOX}/proj/sub"):
                box.reset()
                self.goto(inside)
                ui(lambda: self.browser().paste())
                wait_until(lambda: box.errors, 30, "error")
                self.assertEqual(len(box.errors), 1, (operation, inside))
                self.assertEqual(box.questions, [])
                self.assertEqual(self.clip()[0], operation.split('_')[0])
        after = {p: set(self.names(p)) for p in before}
        self.assertEqual(after, before)

    # -- context menu ---------------------------------------------------------
    def right_click(self, display_name):
        """Right-click a row; returns the (label, state) of the menu entries."""
        def do():
            b = self.browser()
            if True:
                iid = next(i for i in b.file_list.get_children()
                           if b.file_list.item(i, 'text') == display_name)
                x, y, w, h = b.file_list.bbox(iid)
                ev = FakeMouseEvent(x=x + 40, y=y + h // 2)
            RecordingMenu.shown = []
            original = tk.Menu
            tk.Menu = RecordingMenu
            try:
                b._show_context_menu(ev)
            finally:
                tk.Menu = original
            return [(l, st) for l, st in RecordingMenu.shown[-1].entries()]
        return ui(do)

    def test_context_menu_copy_cut_and_paste_entries(self):
        for n in "abc":
            self.dev.write_file(f"{SANDBOX}/{n}.tns", n.encode())
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        entries = dict(self.right_click("a.tns"))
        self.assertEqual(entries[gui._t('PASTE')], 'disabled')
        self.assertIn(gui._t('COPY'), entries)
        self.assertIn(gui._t('MOVE'), entries)
        # right-click on a selected row keeps the whole selection
        self.select_rows("a.tns", "b.tns")
        self.right_click("a.tns")
        self.assertEqual(ui(lambda: len(self.browser().file_list.selection())), 2)
        fis = ui(lambda: {f['name']: f for f in self.browser().files})
        ui(lambda: self.browser()._ctx_copy(fis['a.tns']))
        self.assertEqual(self.clip(),
                         ('copy', SANDBOX, [f"{SANDBOX}/a.tns", f"{SANDBOX}/b.tns"]))
        # ... a row outside the selection only applies to itself
        ui(lambda: self.browser()._ctx_cut(fis['c.tns']))
        self.assertEqual(self.clip(), ('move', SANDBOX, [f"{SANDBOX}/c.tns"]))
        # Paste entries: enabled now, on a row and on the empty area
        self.assertEqual(dict(self.right_click("a.tns"))[gui._t('PASTE')], 'normal')
        self.goto(f"{SANDBOX}/dest")
        self.assertEqual(dict(self.right_click(gui._t('EMPTY')))[gui._t('PASTE')],
                         'normal')
        self.run_op(lambda: self.browser().paste())     # what the entry calls
        self.assertIn("c.tns", self.names(f"{SANDBOX}/dest"))
        self.assertNotIn("c.tns", self.names(SANDBOX))
        self.goto(f"{SANDBOX}/dest")
        self.assertEqual(dict(self.right_click("c.tns"))[gui._t('PASTE')], 'disabled')

    # -- layout ---------------------------------------------------------------
    def button_rows(self, browser):
        """Names of the buttons on each FlowFrame row of a pane, in order."""
        names = ('upload_file_btn', 'upload_folder_btn', 'new_folder_btn', 'copy_btn',
                 'move_btn', 'paste_btn', 'download_btn', 'rename_btn', 'delete_btn')
        by_frame = {}
        for name in names:
            btn = getattr(browser, name)
            by_frame.setdefault(str(btn.master), []).append(name)
        # order of the frames: top to bottom as shown
        frames = sorted(by_frame, key=lambda f: browser.frame.nametowidget(f).winfo_y())
        return [by_frame[f] for f in frames]

    def test_layout_three_rows_in_left_right_dual_mode(self):
        self.set_dual(True)
        self.set_orientation(0)
        for get in (self.left, self.right):
            rows = ui(lambda: self.button_rows(get()))
            self.assertEqual(rows, [
                ['upload_file_btn', 'upload_folder_btn', 'new_folder_btn'],
                ['copy_btn', 'move_btn', 'paste_btn'],
                ['download_btn', 'rename_btn', 'delete_btn']])
            def geometry():
                b = get()
                return [(getattr(b, n).winfo_x(), getattr(b, n).winfo_y())
                        for n in ('move_btn', 'paste_btn')]
            (mx, my), (px, py) = ui(geometry)
            self.assertEqual(my, py)
            self.assertGreater(px, mx)

    def test_layout_paste_follows_move_in_single_and_top_bottom(self):
        expected = [['upload_file_btn', 'upload_folder_btn', 'new_folder_btn'],
                    ['copy_btn', 'move_btn', 'paste_btn',
                     'download_btn', 'rename_btn', 'delete_btn']]
        self.assertEqual(ui(lambda: self.button_rows(self.browser())), expected)
        self.set_orientation(1)
        self.set_dual(True)
        for get in (self.left, self.right):
            self.assertEqual(ui(lambda: self.button_rows(get())), expected)
            b = ui(lambda: get())
            items = ui(lambda: [str(w) for w in b.paste_btn.master._items])
            self.assertEqual(items.index(str(ui(lambda: b.paste_btn))),
                             items.index(str(ui(lambda: b.move_btn))) + 1)


class TestClipboardShortcuts(GuiTest):
    """Ctrl+C / Ctrl+X / Ctrl+V on the file list (not in the path entry)."""

    left = TestDualMode.left
    right = TestDualMode.right
    set_dual = TestDualMode.set_dual
    set_orientation = TestDualMode.set_orientation
    select = TestDualMode.select
    paste_enabled = TestClipboardPaste.paste_enabled
    clip = TestClipboardPaste.clip

    def setUp(self):
        super().setUp()
        self.set_orientation(0)
        self.set_dual(False)

    def tearDown(self):
        try:
            self.set_orientation(0)
            self.set_dual(False)
            ui(app.file_clipboard.clear)
        finally:
            super().tearDown()

    def press(self, get_browser, key, widget='list'):
        def do():
            b = get_browser()
            w = b.file_list if widget == 'list' else b.path_entry
            app.root.attributes('-topmost', True)
            app.root.lift()
            w.focus_force()
            app.root.update()
            w.event_generate(f'<Control-{key}>')
            app.root.update()
        try:
            ui(do)
        finally:
            ui(lambda: app.root.attributes('-topmost', False))

    def test_copy_paste_keys(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"aa")
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        self.press(self.browser, 'c')
        self.assertEqual(self.clip(), ('copy', SANDBOX, [f"{SANDBOX}/a.tns"]))
        self.assertEqual(ui(lambda: app.status_bar.cget('text')),
                         gui._t('STATUS_COPIED', count=1))
        self.goto(f"{SANDBOX}/dest")
        n = len(box.infos)
        self.press(self.browser, 'v')
        wait_until(lambda: len(box.infos) > n or box.errors, 60, "paste")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/a.tns"), b"aa")
        self.assertIn("a.tns", self.names(SANDBOX))
        self.assertEqual(self.clip()[0], 'copy')

    def test_uppercase_variants(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"aa")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        self.press(self.browser, 'C')
        self.assertEqual(self.clip()[0], 'copy')
        self.press(self.browser, 'X')
        self.assertEqual(self.clip()[0], 'move')

    def test_copy_with_nothing_selected_warns(self):
        self.goto(SANDBOX)
        self.press(self.browser, 'c')
        self.assertEqual(len(box.warnings), 1)
        self.assertEqual(self.clip()[0], None)

    def test_cut_paste_keys_move(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"aa")
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        self.press(self.browser, 'x')
        self.assertEqual(self.clip()[0], 'move')
        self.goto(f"{SANDBOX}/dest")
        n = len(box.infos)
        self.press(self.browser, 'v')
        wait_until(lambda: len(box.infos) > n or box.errors, 60, "move")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/a.tns"), b"aa")
        self.assertNotIn("a.tns", self.names(SANDBOX))
        self.assertEqual(self.clip()[0], None)
        self.assertFalse(self.paste_enabled())

    def test_paste_with_empty_clipboard_does_nothing(self):
        self.goto(SANDBOX)
        self.press(self.browser, 'v')
        time.sleep(0.5)
        self.assertEqual(box.infos + box.errors + box.warnings + box.questions, [])

    def test_cut_then_paste_in_same_folder_warns(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"aa")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        self.press(self.browser, 'x')
        self.press(self.browser, 'v')
        wait_until(lambda: box.warnings, 30, "warning")
        self.assertEqual(len(box.warnings), 1)
        self.assertIn("a.tns", self.names(SANDBOX))

    def test_dual_mode_copy_left_paste_right(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"aa")
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.set_dual(True)
        goto_pane(self.right, f"{SANDBOX}/dest")
        self.select(self.left, "a.tns")
        self.press(self.left, 'c')
        n = len(box.infos)
        self.press(self.right, 'v')
        wait_until(lambda: len(box.infos) > n or box.errors, 60, "paste")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/a.tns"), b"aa")
        self.assertIn("a.tns", self.names(SANDBOX))

    def test_path_entry_keeps_its_own_copy_paste(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"aa")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        self.press(self.browser, 'c')
        before = self.clip()
        self.select_rows("a.tns")
        self.press(self.browser, 'x', widget='entry')
        self.press(self.browser, 'v', widget='entry')
        self.press(self.browser, 'c', widget='entry')
        self.assertEqual(self.clip(), before)
        self.assertEqual(box.infos + box.errors + box.warnings + box.questions, [])


class TestClipboardStatusAndConflicts(GuiTest):
    """Status bar follows the clipboard; pruning; conflict dialog."""

    left = TestDualMode.left
    right = TestDualMode.right
    set_dual = TestDualMode.set_dual
    set_orientation = TestDualMode.set_orientation
    select = TestDualMode.select
    rows = TestDualMode.rows
    paste_enabled = TestClipboardPaste.paste_enabled
    clip = TestClipboardPaste.clip
    paste_and_wait = TestClipboardPaste.paste_and_wait

    def setUp(self):
        super().setUp()
        self.set_orientation(0)
        self.set_dual(False)

    def tearDown(self):
        try:
            self.set_orientation(0)
            self.set_dual(False)
            if ui(lambda: app.lang_combo.current()) != 0:
                switch_language('en')
            ui(app.file_clipboard.clear)
        finally:
            super().tearDown()

    def status(self):
        return ui(lambda: str(app.status_bar.cget('text')))

    def normal(self):
        return ui(app._normal_status)

    def mk(self, rel, data=b"x"):
        parts = rel.split('/')
        for i in range(1, len(parts)):
            try:
                self.dev.create_dir(f"{SANDBOX}/" + '/'.join(parts[:i]))
            except Exception:
                pass
        if not rel.endswith('/'):
            self.dev.write_file(f"{SANDBOX}/{rel}", data)

    # -- status bar -----------------------------------------------------------
    def test_status_after_copy_and_move_then_cleared_by_move_paste(self):
        self.mk("a.tns")
        self.mk("dest/z.tns")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        self.assertEqual(self.status(), gui._t('STATUS_COPIED', count=1))
        ui(lambda: self.browser().move_selected())
        self.assertEqual(self.status(), gui._t('STATUS_CUT', count=1))
        self.goto(f"{SANDBOX}/dest")
        self.paste_and_wait()
        self.assertEqual(self.clip()[0], None)
        self.assertEqual(self.status(), self.normal())
        self.assertNotIn(gui._t('STATUS_CUT', count=1), self.status())

    def test_status_updates_when_items_are_deleted_with_the_button(self):
        self.mk("a.tns")
        self.mk("b.tns")
        self.goto(SANDBOX)
        self.select_rows("a.tns", "b.tns")
        ui(lambda: self.browser().copy_selected())
        self.assertEqual(self.status(), gui._t('STATUS_COPIED', count=2))
        self.select_rows("a.tns")
        box.answer = True
        self.run_op(lambda: self.browser().delete_selected())
        self.assertEqual(self.status(), gui._t('STATUS_COPIED', count=1))
        self.assertEqual(self.clip()[2], [f"{SANDBOX}/b.tns"])
        wait_pane(self.browser)
        self.select_rows("b.tns")
        self.run_op(lambda: self.browser().delete_selected())
        self.assertEqual(self.clip()[0], None)
        self.assertFalse(self.paste_enabled())
        self.assertEqual(self.status(), self.normal())

    def test_deleting_a_folder_drops_items_inside_it(self):
        self.mk("dir/x.tns")
        self.goto(f"{SANDBOX}/dir")
        self.select_rows("x.tns")
        ui(lambda: self.browser().copy_selected())
        self.goto(SANDBOX)
        self.select_rows("[dir]")
        box.answer = True
        self.run_op(lambda: self.browser().delete_selected())
        self.assertEqual(self.clip()[0], None)
        self.assertEqual(self.status(), self.normal())

    def test_renaming_a_clipboard_item_drops_it(self):
        self.mk("a.tns")
        self.mk("b.tns")
        self.goto(SANDBOX)
        self.select_rows("a.tns", "b.tns")
        ui(lambda: self.browser().move_selected())
        self.select_rows("a.tns")
        sdialog.answers.append("c.tns")
        self.run_op(lambda: self.browser().rename_selected())
        self.assertEqual(self.clip()[2], [f"{SANDBOX}/b.tns"])
        self.assertEqual(self.status(), gui._t('STATUS_CUT', count=1))

    def test_listing_of_the_source_folder_prunes_the_clipboard(self):
        self.mk("a.tns")
        self.mk("b.tns")
        self.goto(SANDBOX)
        self.select_rows("a.tns", "b.tns")
        ui(lambda: self.browser().copy_selected())
        self.dev.delete_file(f"{SANDBOX}/a.tns")          # behind the app's back
        ui(lambda: self.browser().refresh())
        wait_until(lambda: len(self.clip()[2]) == 1, 20, "pruning")
        self.assertEqual(self.status(), gui._t('STATUS_COPIED', count=1))
        self.dev.delete_file(f"{SANDBOX}/b.tns")
        ui(lambda: self.browser().refresh())
        wait_until(lambda: self.clip()[0] is None, 20, "pruning")
        self.assertFalse(self.paste_enabled())
        self.assertEqual(self.status(), self.normal())

    def test_unrelated_status_message_is_not_erased(self):
        self.mk("a.tns")
        self.mk("b.tns")
        self.goto(SANDBOX)
        self.select_rows("a.tns", "b.tns")
        ui(lambda: self.browser().copy_selected())
        ui(lambda: app._set_status("Unrelated message"))
        self.dev.delete_file(f"{SANDBOX}/a.tns")
        ui(lambda: self.browser().refresh())
        wait_until(lambda: len(self.clip()[2]) == 1, 20, "pruning")
        self.assertEqual(self.status(), "Unrelated message")
        ui(app.file_clipboard.clear)
        self.assertEqual(self.status(), "Unrelated message")

    def test_status_is_rendered_again_after_a_language_change(self):
        self.mk("a.tns")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        switch_language('it')
        wait_pane(self.browser)
        self.assertEqual(self.status(), gui._t('STATUS_COPIED', count=1))
        self.assertIn("copiato", self.status())
        switch_language('en')
        wait_pane(self.browser)
        self.assertEqual(self.status(), gui._t('STATUS_COPIED', count=1))
        self.assertIn("copied", self.status())

    def test_paste_when_all_items_were_deleted_elsewhere(self):
        self.mk("a.tns")
        self.mk("dest/z.tns")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().move_selected())
        self.dev.delete_file(f"{SANDBOX}/a.tns")
        self.goto(f"{SANDBOX}/dest")        # the source listing is not reloaded
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.infos, 30, "info")
        self.assertEqual(box.infos[0][1], gui._t('CLIPBOARD_ITEMS_GONE'))
        self.assertEqual(self.clip()[0], None)
        self.assertFalse(self.paste_enabled())
        self.assertEqual(self.status(), self.normal())
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")), {"z.tns"})

    def test_paste_skips_items_deleted_elsewhere(self):
        self.mk("a.tns", b"A")
        self.mk("b.tns", b"B")
        self.dev.create_dir(f"{SANDBOX}/dest")
        self.goto(SANDBOX)
        self.select_rows("a.tns", "b.tns")
        ui(lambda: self.browser().copy_selected())
        self.dev.delete_file(f"{SANDBOX}/a.tns")
        self.goto(f"{SANDBOX}/dest")
        self.paste_and_wait()
        self.assertEqual(set(self.names(f"{SANDBOX}/dest")), {"b.tns"})
        self.assertEqual(self.clip()[2], [f"{SANDBOX}/b.tns"])

    # -- conflicts ------------------------------------------------------------
    def make_conflicts(self):
        self.mk("src/a.tns", b"S-a")
        self.mk("src/only.tns", b"S-only")
        self.mk("src/proj/p1.tns", b"S-p1")
        self.mk("src/proj/p2.tns", b"S-p2")
        self.mk("src/proj/sub/s1.tns", b"S-s1")
        self.mk("dest/a.tns", b"D-a")
        self.mk("dest/proj/p1.tns", b"D-p1")
        self.mk("dest/proj/sub/s1.tns", b"D-s1")
        self.mk("dest/proj/sub/keep.tns", b"D-keep")
        self.goto(f"{SANDBOX}/src")
        self.select_rows("a.tns", "only.tns", "[proj]")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/dest")

    def snapshot(self, folder):
        out = {}
        for name, fi in self.names(folder).items():
            path = f"{folder}/{name}"
            if fi["is_dir"]:
                out.update(self.snapshot(path))
            else:
                out[path] = self.dev.read_file(path)
        return out

    def test_conflict_dialog_content(self):
        self.make_conflicts()
        ui(lambda: self.browser().paste())
        wait_until(lambda: choice.asked, 30, "conflict dialog")
        title, message, keys = choice.asked[0]
        self.assertEqual(title, gui._t('COPY_CONFLICTS_TITLE'))
        self.assertEqual(keys, ['cancel', 'keep', 'replace'])
        self.assertEqual(message, gui._t('COPY_CONFLICTS', folder=f"{SANDBOX}/dest",
                                         count=3))    # a, p1, s1
        self.assertEqual(box.questions, [])

    def test_conflict_cancel_changes_nothing(self):
        self.make_conflicts()
        before = self.snapshot(SANDBOX)
        choice.answer = 'cancel'
        ui(lambda: self.browser().paste())
        wait_until(lambda: choice.asked, 30, "conflict dialog")
        time.sleep(1)
        self.assertEqual(self.snapshot(SANDBOX), before)
        self.assertEqual(box.infos + box.errors, [])
        self.assertEqual(self.clip()[0], 'copy')
        # closing the window (None) is a cancel too
        choice.answer = None
        ui(lambda: self.browser().paste())
        wait_until(lambda: len(choice.asked) == 2, 30, "second dialog")
        time.sleep(1)
        self.assertEqual(self.snapshot(SANDBOX), before)

    def test_conflict_keep_both(self):
        self.make_conflicts()
        choice.answer = 'keep'
        self.paste_and_wait()
        got = self.snapshot(f"{SANDBOX}/dest")
        d = f"{SANDBOX}/dest"
        self.assertEqual(got, {
            f"{d}/a.tns": b"D-a", f"{d}/a (1).tns": b"S-a",
            f"{d}/only.tns": b"S-only",
            f"{d}/proj/p1.tns": b"D-p1", f"{d}/proj/p1 (1).tns": b"S-p1",
            f"{d}/proj/p2.tns": b"S-p2",
            f"{d}/proj/sub/s1.tns": b"D-s1", f"{d}/proj/sub/s1 (1).tns": b"S-s1",
            f"{d}/proj/sub/keep.tns": b"D-keep"})
        self.assertEqual(self.clip()[0], 'copy')
        self.assertIn("a.tns", self.names(f"{SANDBOX}/src"))

    def test_conflict_replace(self):
        self.make_conflicts()
        choice.answer = 'replace'
        self.paste_and_wait()
        d = f"{SANDBOX}/dest"
        self.assertEqual(self.snapshot(d), {
            f"{d}/a.tns": b"S-a", f"{d}/only.tns": b"S-only",
            f"{d}/proj/p1.tns": b"S-p1", f"{d}/proj/p2.tns": b"S-p2",
            f"{d}/proj/sub/s1.tns": b"S-s1", f"{d}/proj/sub/keep.tns": b"D-keep"})

    def test_replace_with_a_type_clash_numbers_the_copy(self):
        self.mk("src/thing.tns/f.tns", b"F")
        self.mk("src/same.tns", b"S")
        self.mk("dest/thing.tns", b"i am a file")
        self.mk("dest/same.tns", b"D")
        self.goto(f"{SANDBOX}/src")
        self.select_rows("[thing.tns]", "same.tns")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/dest")
        choice.answer = 'replace'
        self.paste_and_wait()
        d = f"{SANDBOX}/dest"
        self.assertEqual(self.snapshot(d), {
            f"{d}/thing.tns": b"i am a file", f"{d}/thing.tns (1)/f.tns": b"F",
            f"{d}/same.tns": b"S"})

    def test_no_conflicts_copies_without_asking(self):
        self.mk("src/a.tns", b"S-a")
        self.mk("dest/other.tns", b"D")
        self.goto(f"{SANDBOX}/src")
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/dest")
        self.paste_and_wait()
        self.assertEqual(choice.asked, [])
        self.assertEqual(box.questions, [])
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/a.tns"), b"S-a")

    def test_folder_merge_without_file_conflicts_does_not_ask(self):
        self.mk("src/proj/new.tns", b"N")
        self.mk("dest/proj/old.tns", b"O")
        self.goto(f"{SANDBOX}/src")
        self.select_rows("[proj]")
        ui(lambda: self.browser().copy_selected())
        self.goto(f"{SANDBOX}/dest")
        self.paste_and_wait()
        self.assertEqual(choice.asked, [])
        self.assertEqual(set(self.names(f"{SANDBOX}/dest/proj")), {"new.tns", "old.tns"})

    def test_move_onto_existing_name_still_fails_without_dialog(self):
        self.mk("src/a.tns", b"S")
        self.mk("dest/a.tns", b"D")
        self.goto(f"{SANDBOX}/src")
        self.select_rows("a.tns")
        ui(lambda: self.browser().move_selected())
        self.goto(f"{SANDBOX}/dest")
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.errors, 60, "move error")
        self.assertEqual(choice.asked, [])
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/dest/a.tns"), b"D")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/src/a.tns"), b"S")

    def test_same_folder_alert_is_still_yes_no(self):
        self.mk("a.tns", b"A")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        ui(lambda: self.browser().copy_selected())
        box.answer = False
        ui(lambda: self.browser().paste())
        wait_until(lambda: box.questions, 30, "question")
        self.assertEqual(box.questions[0][1],
                         gui._t('COPY_SAME_FOLDER', folder=SANDBOX)
                         + "\n\n" + gui._t('COPY_ANYWAY'))
        self.assertEqual(choice.asked, [])
        self.assertEqual(set(self.names(SANDBOX)), {"a.tns"})


class TestDeleteShortcuts(GuiTest):
    """Delete / BackSpace on the file list (not in the path entry)."""

    press = TestClipboardShortcuts.press

    def key(self, name, widget='list'):
        def do():
            b = self.browser()
            w = b.file_list if widget == 'list' else b.path_entry
            app.root.attributes('-topmost', True)
            app.root.lift()
            w.focus_force()
            app.root.update()
            w.event_generate(f'<{name}>')
            app.root.update()
        try:
            ui(do)
        finally:
            ui(lambda: app.root.attributes('-topmost', False))

    def check_key(self, name):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        box.answer = False
        self.key(name)
        wait_until(lambda: box.questions, 30, "confirmation")
        time.sleep(0.5)
        self.assertEqual(len(box.questions), 1)
        self.assertIn("a.tns", self.names(SANDBOX))
        box.answer = True
        self.key(name)
        wait_until(lambda: box.infos or box.errors, 60, "deletion")
        self.assertEqual(box.errors, [])
        self.assertEqual(self.names(SANDBOX), {})

    def test_delete_key(self):
        self.check_key('Delete')

    def test_backspace_key(self):
        self.check_key('BackSpace')

    def test_nothing_selected_warns(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        for name in ('Delete', 'BackSpace'):
            box.reset()
            self.key(name)
            self.assertEqual(len(box.warnings), 1, name)
            self.assertEqual(box.questions, [])
        self.assertIn("a.tns", self.names(SANDBOX))

    def test_keys_in_the_path_entry_do_not_delete(self):
        self.dev.write_file(f"{SANDBOX}/a.tns", b"a")
        self.goto(SANDBOX)
        self.select_rows("a.tns")
        box.answer = True
        for name in ('Delete', 'BackSpace'):
            self.key(name, widget='entry')
        time.sleep(0.5)
        self.assertEqual(box.questions + box.warnings + box.infos + box.errors, [])
        self.assertIn("a.tns", self.names(SANDBOX))


class TestScreenshotPanel(GuiTest):
    """Screenshot panel: capture, preview, save."""

    def capture(self):
        panel = app.screenshot_panel
        n = len(box.errors)
        ui(panel.capture)
        wait_until(lambda: panel._png is not None or len(box.errors) > n,
                   30, "screenshot capture")
        self.assertFalse(box.errors, f"GUI reported error: {box.errors}")
        return panel

    def test_capture_shows_preview(self):
        panel = self.capture()
        self.assertTrue(panel._png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(ui(lambda: panel.save_btn.instate(['disabled'])), False)
        self.assertTrue(ui(lambda: panel.preview.winfo_ismapped()))
        self.assertEqual(ui(lambda: (panel._photo.width(), panel._photo.height())),
                         (320, 240))

    def test_save_writes_the_png(self):
        panel = self.capture()
        fdialog.save_filename = os.path.join(self.tmp, "shot.png")
        ui(panel.save)
        with open(fdialog.save_filename, "rb") as f:
            self.assertEqual(f.read(), panel._png)

    def test_save_error_is_reported(self):
        panel = self.capture()
        fdialog.save_filename = os.path.join(self.tmp, "missing", "shot.png")
        ui(panel.save)
        self.assertEqual(len(box.errors), 1)
        box.errors.clear()

    def test_preview_survives_language_change(self):
        png = self.capture()._png
        try:
            switch_language('it')
            panel = app.screenshot_panel
            self.assertEqual(panel._png, png)
            wait_until(lambda: ui(lambda: panel.preview.winfo_ismapped()),
                       10, "preview shown again")
        finally:
            switch_language('en')


class TestLanguage(GuiTest):
    """Language switch."""

    def test_path_bar_buttons_fully_visible_in_italian(self):
        try:
            switch_language('it')

            def widths():
                app.root.update_idletasks()
                b = app.file_browser
                return [(w.cget('text'), w.winfo_width(), w.winfo_reqwidth())
                        for w in (b.back_btn, b.refresh_btn)]
            for text, width, required in ui(widths):
                self.assertGreaterEqual(width, required, f"button {text!r} is cut")
        finally:
            switch_language('en')

    def test_cx2_status_does_not_claim_unsupported(self):
        info = gui.DeviceInfo(bus_number=1, address=1, name="TI-Nspire CX II",
                              is_cx_ii=True, needs_drivers=False)
        for code in ('en', 'it'):
            gui.i18n.set_language(code)
            try:
                text = app._connected_status(info).lower()
                self.assertNotIn("not supported", text)
                self.assertNotIn("non sono ancora supportati", text)
            finally:
                gui.i18n.set_language('en')



JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class TestInfoPanelAndDates(GuiTest):
    """Battery line and modification-date column."""

    def test_battery_line_is_shown(self):
        text = ui(lambda: app.calc_info.battery_label.cget('text'))
        self.assertEqual(text, ui(app.calc_info._battery_text))
        self.assertNotEqual(text, gui._t('BATTERY_LABEL'))

    def test_battery_text_for_every_status(self):
        info = app.calc_info
        saved = info.info
        try:
            for status, charging, key in (('Ok', False, 'BATTERY_OK'),
                                          ('Low', False, 'BATTERY_LOW'),
                                          ('Powered', False, 'BATTERY_POWERED'),
                                          ('Ok', True, 'BATTERY_OK')):
                info.info = dict(saved, battery=status, is_charging=charging)
                text = ui(info._battery_text)
                status = (gui._t('BATTERY_CHARGING', status=gui._t(key)) if charging
                          else gui._t(key))
                self.assertEqual(text, gui._t('BATTERY_VALUE', status=status))
        finally:
            info.info = saved

    def test_date_column(self):
        self.dev.write_file(f"{SANDBOX}/dated.tns", b"x" * 10)
        self.goto(SANDBOX)
        iid = self.tree_item("dated.tns")
        values = ui(lambda: self.browser().file_list.item(iid, 'values'))
        date = self.names(SANDBOX)["dated.tns"]["date"]
        self.assertEqual(values[1], gui._format_calc_date(date))
        heading = ui(lambda: self.browser().file_list.heading('date', 'text'))
        self.assertEqual(heading, gui._t('DATE'))

    def test_date_format(self):
        self.assertEqual(gui._format_calc_date(0), "—")
        self.assertEqual(gui._format_calc_date(12345), "—")  # no clock: since power-on
        self.assertEqual(gui._format_calc_date(1700000000), "2023-11-14 22:13")


class TestBackupRestoreGui(GuiTest):
    """Backup… / Restore… buttons of the calculator panel."""

    def make_backup(self, entries):
        path = os.path.join(self.tmp, "backup.zip")
        with zipfile.ZipFile(path, "w") as z:
            for name, data in entries:
                z.writestr(name, data)
        return path

    def test_backup_button(self):
        fdialog.save_filename = os.path.join(self.tmp, "full.zip")
        self.dev.write_file(f"{SANDBOX}/keep.tns", b"backup me")
        self.run_op(lambda: app.calc_info.backup_btn.invoke(), timeout=600)
        with zipfile.ZipFile(fdialog.save_filename) as z:
            self.assertEqual(z.read(SANDBOX.lstrip("/") + "/keep.tns"), b"backup me")
            names = z.namelist()
        self.assertFalse(any(not n.endswith("/") and not n.lower().endswith(".tns")
                             for n in names), names)
        message = box.infos[-1][1]
        others = [f["path"] for f in self.dev.list_dir("/")
                  if not f["is_dir"] and not f["name"].lower().endswith(".tns")]
        for path in others:
            self.assertIn(path, message)
        self.assertFalse(os.path.exists(fdialog.save_filename + ".part"))

    def test_backup_cancelled(self):
        fdialog.save_filename = ""
        ui(lambda: app.calc_info.backup_btn.invoke())
        self.assertEqual(os.listdir(self.tmp), [])
        self.assertFalse(box.infos or box.errors)

    def press_stop_when_running(self):
        browser = app.file_browser
        wait_until(lambda: getattr(browser, 'transfer_window', None) is not None
                   and ui(lambda: browser.transfer_window.winfo_exists()), 10,
                   "progress window")
        window = browser.transfer_window
        self.assertEqual(ui(lambda: window.stop_btn.cget('text')), gui._t('STOP_OPERATION'))
        wait_until(lambda: self.progress_started, 60, "first file in transfer")
        n = len(box.infos)
        ui(lambda: window.stop_btn.invoke())
        self.assertEqual(ui(lambda: str(window.stop_btn.cget('state'))), 'disabled')
        wait_until(lambda: len(box.infos) > n or box.errors, 120, "result dialog")
        self.assertFalse(box.errors, box.errors)
        self.assertFalse(ui(lambda: bool(window.winfo_exists())))
        return box.infos[-1][1]

    def watch_progress(self, method):
        """Note when the device reports progress (a file is in transfer)."""
        self.progress_started = False
        real = getattr(self.dev, method)

        def wrapped(*args, progress_callback=None, **kw):
            def progress(*a):
                self.progress_started = True
                time.sleep(0.05)   # small files go fast: leave time to press Stop
                if progress_callback:
                    progress_callback(*a)
            return real(*args, progress_callback=progress, **kw)
        setattr(self.dev, method, wrapped)
        self.addCleanup(delattr, self.dev, method)

    def test_backup_stop_button(self):
        fdialog.save_filename = os.path.join(self.tmp, "stopped.zip")
        self.dev.write_file(f"{SANDBOX}/keep.tns", b"x" * 2000)
        self.watch_progress('backup_to_zip')
        ui(lambda: app.calc_info.backup_btn.invoke())
        message = self.press_stop_when_running()
        self.assertEqual(message, gui._t('BACKUP_CANCELLED'))
        self.assertEqual(os.listdir(self.tmp), [])     # nothing written on the computer

    def test_restore_stop_button(self):
        root = SANDBOX.lstrip("/")
        entries = [(f"{root}/s{i:02d}.tns", os.urandom(20000)) for i in range(12)]
        fdialog.open_filename = self.make_backup(entries)
        box.answer = True
        self.watch_progress('restore_from_zip')
        ui(lambda: app.calc_info.restore_btn.invoke())
        message = self.press_stop_when_running()
        restored = sorted(n for n in self.names(SANDBOX) if n.startswith("s"))
        self.assertTrue(0 < len(restored) < len(entries), restored)
        self.assertEqual(message, gui._t('RESTORE_CANCELLED', count=len(restored)))
        data = dict(entries)
        for name in restored:            # the restored files stay, complete
            self.assertEqual(self.dev.read_file(f"{SANDBOX}/{name}"), data[f"{root}/{name}"])

    def test_restore_button(self):
        root = SANDBOX.lstrip("/")
        fdialog.open_filename = self.make_backup([
            (f"{root}/r/", b""), (f"{root}/r/a.tns", b"restored"),
            (f"{root}/empty/", b""), (f"{root}/top.tns", b"t")])
        box.answer = True
        self.run_op(lambda: app.calc_info.restore_btn.invoke())
        self.assertEqual(len(box.questions), 1)
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/r/a.tns"), b"restored")
        self.assertEqual(self.dev.read_file(f"{SANDBOX}/top.tns"), b"t")
        self.assertTrue(self.names(SANDBOX)["empty"]["is_dir"])

    def test_restore_declined_writes_nothing(self):
        fdialog.open_filename = self.make_backup([(SANDBOX.lstrip("/") + "/no.tns", b"x")])
        box.answer = False
        ui(lambda: app.calc_info.restore_btn.invoke())
        time.sleep(1)
        self.assertEqual(len(box.questions), 1)
        self.assertNotIn("no.tns", self.names(SANDBOX))

    def test_restore_invalid_archive(self):
        fdialog.open_filename = self.make_local_file("bad.zip", b"not a zip")
        ui(lambda: app.calc_info.restore_btn.invoke())
        self.assertEqual(len(box.errors), 1)
        self.assertFalse(box.questions)
        box.errors.clear()

    def test_restore_reports_refused_files(self):
        root = SANDBOX.lstrip("/")
        fdialog.open_filename = self.make_backup([(f"{root}/ok.tns", b"1"),
                                                  (f"{root}/notes.txt", b"2")])
        box.answer = True
        self.run_op(lambda: app.calc_info.restore_btn.invoke())
        self.assertIn("notes.txt", box.infos[-1][1])
        self.assertIn("ok.tns", self.names(SANDBOX))


class TestScreenOptionsDialog(GuiTest):
    """⚙ Options: visibility of the fields, Browse, validation, persistence."""

    def setUp(self):
        super().setUp()
        self.dlg = ui(lambda: gui.ScreenOptionsDialog(app.root, app.settings))

    def tearDown(self):
        ui(lambda: self.dlg.dlg.winfo_exists() and self.dlg.dlg.destroy())
        super().tearDown()

    def mapped(self, widget):
        return ui(lambda: (app.root.update_idletasks(), widget.winfo_ismapped())[1])

    def set_check(self, check, selected):
        def do():
            if check.instate(['selected']) != selected:
                check.invoke()
        ui(do)

    def saved_file(self):
        with open(settings_mod.settings_path(), encoding="utf-8") as f:
            return json.load(f)

    def test_defaults(self):
        values = ui(self.dlg.values)
        self.assertEqual(values["image_format"], "jpg")
        self.assertEqual(values["jpeg_quality"], 80)
        self.assertFalse(values["copy_to_clipboard"])
        self.assertFalse(values["quick_save"])
        self.assertEqual(values["record_format"], "mp4")
        self.assertFalse(values["record_microphone"])
        self.assertEqual(values["microphone_volume_db"], 0)
        self.assertTrue(self.mapped(self.dlg.quality_scale))
        self.assertFalse(self.mapped(self.dlg.compression_scale))
        self.assertFalse(self.mapped(self.dlg.quick_frame))
        self.assertFalse(self.mapped(self.dlg.mic_frame))

    def test_fields_follow_the_choices(self):
        self.set_check(self.dlg.quick_save_check, True)
        self.assertTrue(self.mapped(self.dlg.folder_entry))
        self.assertTrue(self.mapped(self.dlg.browse_btn))
        self.assertTrue(self.mapped(self.dlg.name_entry))
        self.assertEqual(ui(lambda: self.dlg.extension_label.cget('text')), ".jpg")
        ui(lambda: (self.dlg.format_combo.current(1), self.dlg._update_visibility()))
        self.assertFalse(self.mapped(self.dlg.quality_scale))
        self.assertTrue(self.mapped(self.dlg.compression_scale))
        self.assertEqual(ui(lambda: self.dlg.extension_label.cget('text')), ".png")
        self.set_check(self.dlg.quick_save_check, False)
        self.assertFalse(self.mapped(self.dlg.quick_frame))
        self.set_check(self.dlg.mic_check, True)
        self.assertTrue(self.mapped(self.dlg.mic_combo))
        self.assertTrue(self.mapped(self.dlg.volume_scale))
        self.assertEqual(ui(lambda: self.dlg.mic_combo.get()), gui._t('MIC_DEFAULT'))

    def test_volume_cannot_go_above_0_db(self):
        ui(lambda: self.dlg.volume_scale.set(12))
        self.assertEqual(ui(self.dlg.values)["microphone_volume_db"], 0)
        ui(lambda: self.dlg.volume_scale.set(-15))
        self.assertEqual(ui(self.dlg.values)["microphone_volume_db"], -15)
        self.assertIn("-15", ui(lambda: self.dlg.volume_value.cget('text')))

    def test_browse_updates_the_folder_field(self):
        self.set_check(self.dlg.quick_save_check, True)
        fdialog.directory = self.tmp
        ui(lambda: self.dlg.browse_btn.invoke())
        self.assertEqual(ui(lambda: self.dlg.folder_entry.get()), self.tmp)
        fdialog.directory = ""  # dialog cancelled: field unchanged
        ui(lambda: self.dlg.browse_btn.invoke())
        self.assertEqual(ui(lambda: self.dlg.folder_entry.get()), self.tmp)

    def fill_quick_save(self, folder, name):
        self.set_check(self.dlg.quick_save_check, True)
        def do():
            self.dlg.folder_entry.delete(0, 'end')
            self.dlg.folder_entry.insert(0, folder)
            self.dlg.name_entry.delete(0, 'end')
            self.dlg.name_entry.insert(0, name)
        ui(do)

    def test_ok_saves_and_the_next_session_finds_the_values(self):
        self.fill_quick_save(self.tmp, "lesson.png")
        self.set_check(self.dlg.clipboard_check, True)
        ui(lambda: (self.dlg.format_combo.current(1), self.dlg.video_combo.current(1),
                    self.dlg.compression_scale.set(9)))
        ui(self.dlg._ok)
        self.assertTrue(self.dlg.saved)
        self.assertFalse(box.errors)
        reloaded = settings_mod.Settings()
        for key, value in (("quick_save", True), ("quick_save_folder", self.tmp),
                           ("quick_save_name", "lesson"), ("copy_to_clipboard", True),
                           ("image_format", "png"), ("png_compression", 9),
                           ("record_format", "mkv")):
            self.assertEqual(reloaded.get(key), value, key)
            self.assertEqual(self.saved_file()[key], value, key)
        self.assertEqual(app.settings.get("quick_save_name"), "lesson")

    def test_missing_folder_is_created_when_accepted(self):
        folder = os.path.join(self.tmp, "new", "shots")
        self.fill_quick_save(folder, "x")
        box.answer = True
        ui(self.dlg._ok)
        self.assertEqual(len(box.questions), 1)
        self.assertIn(folder, box.questions[0][1])
        self.assertTrue(os.path.isdir(folder))
        self.assertTrue(self.dlg.saved)

    def test_missing_folder_declined_keeps_the_dialog_open(self):
        folder = os.path.join(self.tmp, "nope")
        self.fill_quick_save(folder, "x")
        box.answer = False
        ui(self.dlg._ok)
        self.assertFalse(os.path.exists(folder))
        self.assertFalse(self.dlg.saved)
        self.assertTrue(ui(self.dlg.dlg.winfo_exists))
        self.assertFalse(os.path.exists(settings_mod.settings_path())
                         and self.saved_file().get("quick_save_folder") == folder)

    def test_folder_that_is_a_file_is_refused(self):
        path = self.make_local_file("file", b"x")
        self.fill_quick_save(path, "x")
        ui(self.dlg._ok)
        self.assertEqual(len(box.errors), 1)
        self.assertFalse(self.dlg.saved)
        box.errors.clear()

    def test_invalid_or_empty_name_is_refused(self):
        for name in ("", "   ", ".jpg", "a/b", "what?"):
            self.fill_quick_save(self.tmp, name)
            ui(self.dlg._ok)
            self.assertEqual(len(box.errors), 1, name)
            self.assertFalse(self.dlg.saved, name)
            box.errors.clear()

    def test_cancel_saves_nothing(self):
        self.fill_quick_save(self.tmp, "cancelled")
        ui(self.dlg._cancel)
        self.assertFalse(self.dlg.saved)
        self.assertNotEqual(app.settings.get("quick_save_name"), "cancelled")


class ScreenTest(GuiTest):
    """Helpers for the screenshot panel tests."""

    def setUp(self):
        super().setUp()
        self.shots = os.path.join(self.tmp, "shots")
        ui(lambda: app.screenshot_panel._set_status(""))

    def tearDown(self):
        app.screen_session.stop_all()
        super().tearDown()

    @staticmethod
    def panel():
        return app.screenshot_panel

    def capture(self):
        panel = self.panel()
        session = app.screen_session
        before = session.last_screen
        n = len(box.errors) + len(box.warnings)
        ui(panel.capture)
        wait_until(lambda: (session.last_screen is not before and not panel._capturing)
                   or len(box.errors) + len(box.warnings) > n, 30, "screenshot capture")
        # last_screen is set at the start of the Tk callback that then copies
        # and saves the capture: wait for the end of that callback too
        ui(lambda: None)
        return panel

    def status(self):
        return ui(lambda: self.panel().status_label.cget('text'))

    def quick_save_settings(self, **extra):
        values = {"quick_save": True, "quick_save_folder": self.shots,
                  "quick_save_name": "shot"}
        values.update(extra)
        app.settings.update(values)

    def read(self, name):
        with open(os.path.join(self.shots, name), "rb") as f:
            return f.read()


class TestQuickSaveAndClipboard(ScreenTest):

    def test_quick_save_creates_the_folder_when_accepted(self):
        self.quick_save_settings()
        box.answer = True
        self.capture()
        self.assertEqual(len(box.questions), 1)
        self.assertTrue(self.read("shot.jpg").startswith(JPEG_MAGIC))
        self.assertIn("shot.jpg", self.status())

    def test_quick_save_declined_folder_saves_nothing(self):
        self.quick_save_settings()
        box.answer = False
        self.capture()
        self.assertFalse(os.path.exists(self.shots))
        self.assertEqual(self.status(), gui._t('SCREENSHOT_NOT_SAVED'))
        self.assertIsNotNone(app.screen_session.last_screen)  # preview still shown

    def test_existing_file_replace_keep_cancel(self):
        os.makedirs(self.shots)
        self.quick_save_settings()
        with open(os.path.join(self.shots, "shot.jpg"), "wb") as f:
            f.write(b"old")

        choice.answer = 'cancel'
        self.capture()
        self.assertEqual(self.read("shot.jpg"), b"old")
        self.assertEqual(choice.asked[-1][2], ['replace', 'keep', 'cancel'])
        self.assertIn("shot (2).jpg", ui(lambda: gui._t('KEEP_BOTH', name="shot (2).jpg")))

        choice.answer = 'keep'
        self.capture()
        self.assertTrue(self.read("shot (2).jpg").startswith(JPEG_MAGIC))
        self.assertEqual(self.read("shot.jpg"), b"old")
        choice.answer = 'keep'
        self.capture()
        self.assertTrue(os.path.exists(os.path.join(self.shots, "shot (3).jpg")))

        choice.answer = 'replace'
        self.capture()
        self.assertTrue(self.read("shot.jpg").startswith(JPEG_MAGIC))
        self.assertEqual(len(os.listdir(self.shots)), 3)

    def test_quick_save_png(self):
        os.makedirs(self.shots)
        self.quick_save_settings(image_format="png")
        self.capture()
        self.assertEqual(self.read("shot.png"), app.screen_session.last_screen.to_png(6))

    def test_jpeg_quality_changes_the_file(self):
        os.makedirs(self.shots)
        sizes = []
        for quality in (10, 95):
            self.quick_save_settings(jpeg_quality=quality, quick_save_name=f"q{quality}")
            self.capture()
            sizes.append(len(self.read(f"q{quality}.jpg")))
        self.assertLess(sizes[0], sizes[1])

    def test_copy_to_clipboard(self):
        app.settings.update({"copy_to_clipboard": True})
        self.capture()
        self.assertEqual(fake_clipboard.copied, [app.screen_session.last_screen])
        self.assertEqual(self.status(), gui._t('COPIED_TO_CLIPBOARD'))

    def test_copy_and_quick_save_together(self):
        os.makedirs(self.shots)
        self.quick_save_settings(copy_to_clipboard=True)
        self.capture()
        self.assertEqual(len(fake_clipboard.copied), 1)
        self.assertEqual(self.status(), gui._t('SAVED_AND_COPIED', name="shot.jpg"))

    def test_missing_clipboard_tool_is_explained(self):
        app.settings.update({"copy_to_clipboard": True})
        fake_clipboard.error = gui.clipboard.ClipboardToolMissing(
            'copykitten', 'pip install -r requirements.txt')
        self.capture()
        self.assertEqual(len(box.warnings), 1)
        self.assertIn("copykitten", box.warnings[0][1])
        self.assertIn("pip install -r requirements.txt", box.warnings[0][1])
        self.assertFalse(box.errors)

    def test_nothing_is_copied_or_saved_by_default(self):
        self.capture()
        self.assertFalse(fake_clipboard.copied)
        self.assertFalse(os.path.exists(self.shots))
        self.assertEqual(self.status(), "")

    def test_save_as_uses_jpg_by_default_and_the_typed_extension(self):
        self.capture()
        panel = self.panel()
        fdialog.save_filename = os.path.join(self.tmp, "a.jpg")
        ui(panel.save)
        with open(fdialog.save_filename, "rb") as f:
            self.assertTrue(f.read().startswith(JPEG_MAGIC))
        fdialog.save_filename = os.path.join(self.tmp, "b.png")
        ui(panel.save)
        with open(fdialog.save_filename, "rb") as f:
            self.assertTrue(f.read().startswith(PNG_MAGIC))


def ffprobe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,width,height:format=format_name,duration",
                          "-of", "json", path], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class TestLiveViewAndRecordingGui(ScreenTest):

    def test_live_view_updates_the_preview(self):
        panel = self.panel()
        ui(lambda: panel.live_btn.invoke())
        try:
            wait_until(lambda: panel._shown_frame and panel._shown_frame >= 3, 20,
                       "three live frames shown")
            self.assertEqual(ui(lambda: panel.live_btn.cget('text')), gui._t('LIVE_STOP'))
            self.assertIn("/s", self.status())
            # a screenshot during the live view takes the frame being shown
            start = time.monotonic()
            ui(panel.capture)
            self.assertLess(time.monotonic() - start, 0.3)
            self.assertIsNotNone(app.screen_session.last_screen)
        finally:
            ui(lambda: panel.live_btn.invoke())
        wait_until(lambda: not app.screen_session.live_running
                   and not app.screen_session.busy, 20, "live view stopped")
        wait_until(lambda: ui(lambda: panel.live_btn.cget('text')) == gui._t('LIVE_START'),
                   5, "button text reset")

    def record(self, file_name, seconds=3, **settings):
        app.settings.update(settings)
        panel = self.panel()
        fdialog.save_filename = os.path.join(self.tmp, file_name)
        session = app.screen_session
        ui(lambda: panel.record_btn.invoke())
        wait_until(lambda: session.recording or box.errors, 30, "recording started")
        self.assertFalse(box.errors, box.errors)
        wait_until(lambda: ui(lambda: panel.record_btn.cget('text'))
                   == gui._t('RECORD_STOP'), 5, "stop button")
        time.sleep(seconds)
        n = len(box.infos)
        ui(lambda: panel.record_btn.invoke())
        wait_until(lambda: len(box.infos) > n or box.errors, 30, "recording saved")
        self.assertFalse(box.errors, box.errors)
        return session

    @unittest.skipUnless(recorder_mod.ffmpeg_path(), "ffmpeg not installed")
    def test_record_video_only_mp4(self):
        self.record("video.mp4")
        info = ffprobe(os.path.join(self.tmp, "video.mp4"))
        self.assertIn("mp4", info["format"]["format_name"])
        self.assertEqual([s["codec_type"] for s in info["streams"]], ["video"])
        self.assertEqual((info["streams"][0]["width"], info["streams"][0]["height"]),
                         (640, 480))
        self.assertGreater(float(info["format"]["duration"]), 2)
        self.assertTrue(app.screen_session.live_running)  # live view goes on
        self.assertIn("video.mp4", box.infos[-1][1])

    @unittest.skipUnless(recorder_mod.ffmpeg_path(), "ffmpeg not installed")
    def test_typed_extension_decides_the_format(self):
        self.record("typed.mkv", seconds=2, record_format="mp4")
        info = ffprobe(os.path.join(self.tmp, "typed.mkv"))
        self.assertIn("matroska", info["format"]["format_name"])

    @unittest.skipUnless(recorder_mod.ffmpeg_path() and recorder_mod.list_microphones(),
                         "ffmpeg or microphone missing")
    def test_record_with_microphone_mkv(self):
        self.record("mic.mkv", record_format="mkv", record_microphone=True,
                    microphone_volume_db=-6)
        info = ffprobe(os.path.join(self.tmp, "mic.mkv"))
        self.assertIn("matroska", info["format"]["format_name"])
        self.assertEqual(sorted(s["codec_type"] for s in info["streams"]),
                         ["audio", "video"])

    # ffmpeg names the missing microphone only when an audio system runs
    @unittest.skipUnless(recorder_mod.ffmpeg_path() and recorder_mod.list_microphones(),
                         "ffmpeg not installed or no audio system")
    def test_missing_microphone_is_reported(self):
        app.settings.update({"record_microphone": True, "microphone": "no.such.mic"})
        fdialog.save_filename = os.path.join(self.tmp, "x.mp4")
        ui(lambda: self.panel().record_btn.invoke())
        wait_until(lambda: box.errors, 30, "error shown")
        self.assertIn("no.such.mic", box.errors[0][1])
        self.assertFalse(app.screen_session.recording)
        box.errors.clear()

    def test_missing_ffmpeg_is_explained(self):
        original = gui.ffmpeg_path
        gui.ffmpeg_path = lambda: None
        try:
            ui(lambda: self.panel().record_btn.invoke())
        finally:
            gui.ffmpeg_path = original
        self.assertEqual(len(box.errors), 1)
        self.assertIn("ffmpeg", box.errors[0][1])
        box.errors.clear()

    @unittest.skipUnless(recorder_mod.ffmpeg_path(), "ffmpeg not installed")
    def test_recording_survives_language_change(self):
        app.settings.update({})
        panel = self.panel()
        fdialog.save_filename = os.path.join(self.tmp, "lang.mp4")
        ui(lambda: panel.record_btn.invoke())
        wait_until(lambda: app.screen_session.recording or box.errors, 30, "recording")
        try:
            switch_language('it')
            self.assertTrue(app.screen_session.recording)
            switch_language('en')
            self.assertTrue(app.screen_session.recording)
            time.sleep(2)   # the language changes alone can take less than 1 s
        finally:
            n = len(box.infos)
            ui(lambda: app.screenshot_panel.record_btn.invoke())
            wait_until(lambda: len(box.infos) > n or box.errors, 30, "saved")
        self.assertFalse(box.errors, box.errors)
        self.assertGreater(float(ffprobe(fdialog.save_filename)["format"]["duration"]), 1)


class TestProtectedSystemFile(GuiTest):
    """NspireLogs.zip (calculator root) cannot be downloaded or copied:
    reading it makes the calculator stop responding."""

    def setUp(self):
        super().setUp()
        if "NspireLogs.zip" not in self.names("/"):
            self.skipTest("no NspireLogs.zip on this calculator")
        self.goto("/")
        self.fi = next(f for f in self.browser().files if f["name"] == "NspireLogs.zip")

    def tearDown(self):
        self.goto("/")
        super().tearDown()

    def asked_folder(self):
        asked = []
        original = fdialog.askdirectory
        fdialog.askdirectory = lambda **kw: asked.append(kw) or None
        return asked, lambda: setattr(fdialog, "askdirectory", original)

    def test_download_is_refused_with_explanation(self):
        asked, restore = self.asked_folder()
        try:
            self.select_rows("NspireLogs.zip")
            ui(lambda: self.browser().download_selected())
            ui(lambda: self.browser()._ctx_download(self.fi))
        finally:
            restore()
        self.assertEqual(len(box.warnings), 2)
        self.assertIn("NspireLogs.zip", box.warnings[0][1])
        self.assertEqual(asked, [])  # no folder chosen for nothing
        self.assertTrue(self.dev.list_dir("/"))  # the calculator still answers

    def test_copy_is_refused_with_explanation(self):
        self.select_rows("NspireLogs.zip")
        ui(lambda: self.browser().copy_selected())
        ui(lambda: self.browser()._ctx_copy(self.fi))
        self.assertEqual(len(box.warnings), 2)
        self.assertTrue(ui(lambda: app.file_clipboard.is_empty))  # nothing marked
        self.assertEqual(self.names(SANDBOX), {})

    def test_mixed_download_skips_it_and_says_so(self):
        self.dev.write_file(f"{SANDBOX}/ok.tns", b"fine")
        items = [("/NspireLogs.zip", self.fi),
                 (f"{SANDBOX}/ok.tns", {"name": "ok.tns", "is_dir": False})]
        self.run_op(lambda: self.browser()._run_download_items(items, self.tmp))
        self.assertEqual(os.listdir(self.tmp), ["ok.tns"])
        self.assertIn("NspireLogs.zip", box.infos[-1][1])



class FakeKeyEvent:
    """Stand-in for a Tk <KeyPress> event."""

    def __init__(self, keysym, char="", state=0):
        self.keysym, self.char, self.state = keysym, char, state


class TestRemoteControl(GuiTest):
    """🎮 Remote control: live screen + keypad + computer keyboard."""

    def setUp(self):
        super().setUp()
        self.pressed = []
        self.fail_with = None
        def record(code):
            if self.fail_with:
                raise self.fail_with
            self.pressed.append(code)
        self.dev.send_key = record

    def tearDown(self):
        remote = app.screenshot_panel.remote
        if remote is not None:
            ui(remote.close)
        del self.dev.send_key  # back to the class method
        app.screen_session.stop_all()
        super().tearDown()

    def open(self, model='cx_cas'):
        """Open the remote control. The tests of the keypad keys use the CX CAS
        keypad whatever the connected model is (model=None: keep the keypad
        chosen automatically for the connected calculator)."""
        ui(lambda: app.screenshot_panel.remote_btn.invoke())
        remote = app.screenshot_panel.remote
        self.assertIsNotNone(remote)
        if model is not None:
            ui(lambda: remote.set_model(model))
        return remote

    def wait_pressed(self, count):
        wait_until(lambda: len(self.pressed) >= count, 10, f"{count} key presses")

    def test_window_shows_the_live_screen(self):
        remote = self.open()
        self.assertTrue(remote.started_live)
        wait_until(lambda: remote._shown_frame and remote._shown_frame >= 2, 20,
                   "live frames in the remote window")
        size = ui(lambda: (remote._photo.width(), remote._photo.height()))
        self.assertEqual(size, (640, 480))
        ui(remote.close)
        wait_until(lambda: not app.screen_session.live_running, 20,
                   "live view stopped with the window")

    def test_live_view_already_running_is_left_on(self):
        ui(lambda: app.screenshot_panel.live_btn.invoke())
        remote = self.open()
        self.assertFalse(remote.started_live)
        ui(remote.close)
        time.sleep(1)
        self.assertTrue(app.screen_session.live_running)

    def test_screenshot_and_record_buttons_under_the_screen(self):
        remote = self.open()
        def layout():
            remote.win.update_idletasks()
            def top(w):
                return w.winfo_rooty()
            screen = remote.screen
            hint = [w for w in screen.master.master.winfo_children()
                    if isinstance(w, gui.ttk.Label) and w.cget('text') == gui._t('REMOTE_HINT')][0]
            buttons = [remote.capture_btn, remote.save_btn, remote.record_btn,
                       remote.options_btn]
            right = max(b.winfo_rootx() + b.winfo_width() for b in buttons)
            return (top(screen) + screen.winfo_height(), [top(b) for b in buttons],
                    top(hint), [b.cget('text') for b in buttons],
                    right <= screen.winfo_rootx() + screen.winfo_width())
        screen_bottom, tops, hint_y, texts, fits = ui(layout)
        self.assertLessEqual(screen_bottom, tops[0])
        self.assertEqual(len(set(tops)), 1)          # one row
        lefts = ui(lambda: [b.winfo_rootx() for b in (remote.capture_btn, remote.save_btn,
                                                      remote.record_btn, remote.options_btn)])
        self.assertEqual(lefts, sorted(lefts))       # Screenshot, Save, Record, Options
        self.assertLess(tops[0], hint_y)
        self.assertTrue(fits, "buttons wider than the screen")
        self.assertEqual(texts, [gui._t('TAKE_SCREENSHOT'), gui._t('SAVE'),
                                 gui._t('RECORD_START'), gui._t('SCREEN_OPTIONS')])

    def test_screenshot_button(self):
        remote = self.open()
        wait_until(lambda: remote._shown_frame and remote._shown_frame >= 2, 20, "live frames")
        app.screen_session.last_screen = None
        ui(lambda: remote.capture_btn.invoke())
        wait_until(lambda: app.screen_session.last_screen is not None or box.errors, 20,
                   "screenshot taken")
        self.assertFalse(box.errors, box.errors)
        panel = app.screenshot_panel
        self.assertEqual(ui(lambda: panel.save_btn.instate(['disabled'])), False)
        self.assertTrue(ui(lambda: panel.preview.winfo_ismapped()))

    def test_save_button(self):
        remote = self.open()
        app.screen_session.last_screen = None
        ui(remote._update_buttons)
        self.assertEqual(ui(lambda: remote.save_btn.instate(['disabled'])), True)
        ui(lambda: remote.capture_btn.invoke())
        wait_until(lambda: app.screen_session.last_screen is not None or box.errors, 20,
                   "screenshot taken")
        wait_until(lambda: not ui(lambda: remote.save_btn.instate(['disabled'])), 5,
                   "save enabled")
        fdialog.save_filename = os.path.join(self.tmp, "remote.png")
        ui(lambda: remote.save_btn.invoke())
        self.assertIs(fdialog.save_kw.get('parent'), remote.win)
        with open(fdialog.save_filename, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
        self.assertFalse(box.errors, box.errors)

    def test_options_button(self):
        remote = self.open()
        opened = []
        class FakeOptions:
            def __init__(self, parent, settings):
                opened.append((parent, settings))
            def show(self):
                return False
        original = gui.ScreenOptionsDialog
        gui.ScreenOptionsDialog = FakeOptions
        try:
            ui(lambda: remote.options_btn.invoke())
        finally:
            gui.ScreenOptionsDialog = original
        self.assertEqual(len(opened), 1)
        self.assertIs(opened[0][0], remote.win)          # over the remote window
        self.assertIs(opened[0][1], app.settings)

    @unittest.skipUnless(recorder_mod.ffmpeg_path(), "ffmpeg not installed")
    def test_record_button(self):
        remote = self.open()
        session = app.screen_session
        fdialog.save_filename = os.path.join(self.tmp, "remote.mp4")
        ui(lambda: remote.record_btn.invoke())
        self.assertIs(fdialog.save_kw.get('parent'), remote.win)  # dialog over the window
        wait_until(lambda: session.recording or box.errors, 30, "recording started")
        self.assertFalse(box.errors, box.errors)
        wait_until(lambda: ui(lambda: remote.record_btn.cget('text')) == gui._t('RECORD_STOP'),
                   5, "stop button in the remote window")
        wait_until(lambda: ui(lambda: remote.record_status.cget('text')).startswith('● REC'),
                   5, "recording time shown")
        # keys still go to the calculator while recording
        ui(lambda: remote.press('down'))
        self.wait_pressed(1)
        time.sleep(2)
        n = len(box.infos)
        ui(lambda: remote.record_btn.invoke())
        wait_until(lambda: len(box.infos) > n or box.errors, 30, "recording saved")
        self.assertFalse(box.errors, box.errors)
        self.assertGreater(float(ffprobe(fdialog.save_filename)["format"]["duration"]), 1)
        wait_until(lambda: ui(lambda: remote.record_btn.cget('text')) == gui._t('RECORD_START')
                   and ui(lambda: remote.record_status.cget('text')) == '', 5, "button reset")
        self.assertTrue(session.live_running)   # the window still shows the screen

    def test_window_opens_at_its_final_size(self):
        """No huge window before the first frame (Label sizes count characters)."""
        def open_and_measure():
            app.screenshot_panel.open_remote()
            remote = app.screenshot_panel.remote
            remote.win.update_idletasks()
            return (remote._shown_frame, remote.win.winfo_reqwidth(),
                    remote.win.winfo_reqheight(), remote.screen.winfo_reqwidth(),
                    remote.screen.master.winfo_reqwidth(), remote.screen.master.winfo_reqheight())
        shown, width, height, label_width, box_w, box_h = ui(open_and_measure)
        self.assertIsNone(shown)                     # measured before any frame
        self.assertEqual((box_w, box_h), (640, 480))
        self.assertLessEqual(label_width, 640)
        remote = app.screenshot_panel.remote
        wait_until(lambda: remote._shown_frame and remote._shown_frame >= 2, 20, "live frames")
        after = ui(lambda: (remote.win.update_idletasks(), remote.win.winfo_reqwidth(),
                            remote.win.winfo_reqheight())[1:])
        self.assertEqual(after, (width, height))     # the first frame changes nothing
        geometry = ui(lambda: (remote.win.winfo_rootx(), remote.win.winfo_rooty(),
                               remote.win.winfo_screenwidth(), remote.win.winfo_screenheight()))
        x, y, screen_w, screen_h = geometry
        self.assertTrue(0 <= x <= screen_w - width and 0 <= y <= screen_h - height, geometry)

    def test_second_click_reuses_the_window(self):
        first = self.open()
        second = self.open()
        self.assertIs(first, second)

    def press(self, remote, *ids):
        for key_id in ids:
            ui(lambda k=key_id: remote.press(k))

    def test_keypad_of_the_connected_model(self):
        remote = self.open(model=None)
        self.assertIn(remote.model, gui.nspire_keypads.KEYPADS)
        self.assertEqual(remote.model, gui.nspire_keypads.detect_model(app.calc_info.info))
        self.assertEqual(ui(lambda: remote.model_combo.get()), remote.keypad.name)
        size = ui(lambda: (int(remote.keypad_view.canvas.cget('width')),
                           int(remote.keypad_view.canvas.cget('height'))))
        self.assertEqual(size, (remote.keypad.width, remote.keypad.height))
        drawn = ui(lambda: {t[4:] for i in remote.keypad_view.canvas.find_all()
                            for t in remote.keypad_view.canvas.gettags(i) if t.startswith('key:')})
        self.assertEqual(drawn, {k.id for k in remote.keypad.keys})

    def test_other_models_can_be_chosen(self):
        remote = self.open()
        for model in gui.nspire_keypads.KEYPADS:
            index = list(gui.nspire_keypads.KEYPADS).index(model)
            ui(lambda i=index: (remote.model_combo.current(i), remote._on_model_selected()))
            self.assertEqual(remote.model, model)
            self.assertEqual(int(ui(lambda: remote.keypad_view.canvas.cget('width'))),
                             remote.keypad.width)
        self.press(remote, 'g11')   # Clickpad: sin
        self.wait_pressed(1)
        self.assertEqual(self.pressed, [gui.nspire_keys.KEY_CODES['SIN']])

    def test_keypad_keys(self):
        remote = self.open()
        K = gui.nspire_keys.KEY_CODES
        self.press(remote, 'on', 'n7', 'r2', 'n6', 'enter', 'doc', 'f1', 'f4', 'del',
                   'lA', 'lFLAG', 'space', 'up')
        self.wait_pressed(13)
        self.assertEqual(self.pressed, [K['HOME'], K['SEVEN'], K['TIMES'], K['SIX'],
                                        K['ENTER'], K['CTRL_HOME'], 0x007600, 0x00A500,
                                        K['BACK_SPACE'], K['A'], K['FLAG'], K['SPACE'],
                                        K['UP']])
        self.assertIn("▲", ui(lambda: remote.status.cget('text')))

    def test_ctrl_functions_printed_above_the_keys(self):
        remote = self.open()
        K = gui.nspire_keys.KEY_CODES
        for key_id in ('f4', 'f2', 'del', 'n(−)', 'enter', 'r0', 'scratchpad', 'esc'):
            self.press(remote, 'ctrl', key_id)
        self.wait_pressed(9)
        self.assertEqual(self.pressed, [K['CTRL_E_POWER'], K['CTRL_POWER'], 0x00E300,
                                        K['CTRL_NEG'], K['CTRL_ENTER'],
                                        K['COLON'], K['EQUAL'],          # :=
                                        K['CTRL_S'], K['CTRL_ESC']])
        self.assertIn("ctrl", ui(lambda: remote.status.cget('text')))

    def test_keys_without_a_usb_code_are_explained(self):
        remote = self.open()
        self.press(remote, 'scratchpad')
        self.assertIn("⊞", ui(lambda: remote.status.cget('text')))
        self.press(remote, 'ctrl', 'f1')                  # help (?)
        self.assertIn("?", ui(lambda: remote.status.cget('text')))
        self.press(remote, 'ctrl', 'on')                  # off: never sent
        self.assertIn(gui._t('REMOTE_OFF_BLOCKED')[:20], ui(lambda: remote.status.cget('text')))
        time.sleep(0.5)
        self.assertEqual(self.pressed, [])
        self.assertFalse(remote.ctrl)

    def test_shift_ctrl_and_caps(self):
        remote = self.open()
        K = gui.nspire_keys.KEY_CODES
        outline = lambda: ui(lambda: remote.keypad_view.canvas.itemcget(
            remote.keypad_view._outline['shift'], 'outline'))
        self.press(remote, 'shift')
        self.assertTrue(outline())                         # shift shown as on
        self.press(remote, 'lA', 'lA')                     # shift: next key only
        self.assertFalse(outline())
        self.press(remote, 'ctrl', 'shift', 'lB', 'lC')    # CAPS on
        self.assertTrue(remote.caps)
        self.press(remote, 'n7')                           # CAPS: digits unchanged
        self.press(remote, 'ctrl', 'shift', 'lD')          # CAPS off
        self.wait_pressed(6)
        self.assertEqual(self.pressed, [K['SHIFT_A'], K['A'], K['SHIFT_B'], K['SHIFT_C'],
                                        K['SEVEN'], K['D']])
        self.press(remote, 'ctrl', 'ctrl', 'enter')        # ctrl twice: off again
        self.wait_pressed(7)
        self.assertEqual(self.pressed[-1], K['ENTER'])

    def test_click_on_the_drawn_key(self):
        remote = self.open()
        key = remote.keypad.key('n8')
        canvas = remote.keypad_view.canvas
        wait_until(lambda: ui(canvas.winfo_viewable), 10, "window shown")
        x, y = int(key.x + key.w / 2), int(key.y + key.h / 2)
        ui(lambda: (canvas.event_generate('<Motion>', x=x, y=y),
                    canvas.event_generate('<Button-1>', x=x, y=y)))
        self.wait_pressed(1)
        self.assertEqual(self.pressed, [gui.nspire_keys.KEY_CODES['EIGHT']])

    def test_computer_keyboard(self):
        remote = self.open()
        K = gui.nspire_keys.KEY_CODES
        events = [FakeKeyEvent('2', '2'), FakeKeyEvent('plus', '+'), FakeKeyEvent('3', '3'),
                  FakeKeyEvent('Return', '\r', state=0x4),  # Ctrl+Enter
                  FakeKeyEvent('Shift_L'),                    # modifier alone: nothing
                  FakeKeyEvent('X', 'X', state=0x1), FakeKeyEvent('Left', '', state=0x1),
                  FakeKeyEvent('BackSpace', '\x08'), FakeKeyEvent('Escape', '\x1b')]
        for event in events:
            self.assertEqual(ui(lambda e=event: remote._on_key(e)), 'break')
        self.wait_pressed(8)
        self.assertEqual(self.pressed, [K['TWO'], K['PLUS'], K['THREE'], K['CTRL_ENTER'],
                                        K['SHIFT_X'], K['SHIFT_LEFT'], K['BACK_SPACE'],
                                        K['ESC']])

    def test_real_key_events_reach_the_handler(self):
        remote = self.open()
        ui(lambda: (remote.win.focus_force(), remote.win.update()))
        ui(lambda: remote.win.event_generate('<KeyPress-Escape>', when='tail'))
        self.wait_pressed(1)
        self.assertEqual(self.pressed, [gui.nspire_keys.KEY_CODES['ESC']])

    def test_unknown_character_is_explained(self):
        remote = self.open()
        ui(lambda: remote._on_key(FakeKeyEvent('numbersign', '#')))
        ui(lambda: remote._on_key(FakeKeyEvent('F5', '')))  # ignored silently
        time.sleep(0.5)
        self.assertEqual(self.pressed, [])
        self.assertIn("#", ui(lambda: remote.status.cget('text')))

    def test_send_error_is_shown(self):
        remote = self.open()
        self.fail_with = gui.NoDeviceError("Device disconnected")
        self.press(remote, 'up')
        wait_until(lambda: "Device disconnected" in ui(lambda: remote.status.cget('text')),
                   10, "error in the status line")

    def test_closed_when_the_panel_is_rebuilt(self):
        remote = self.open()
        try:
            switch_language('it')
            self.assertTrue(remote._destroyed)
            self.assertIsNone(app.screenshot_panel.remote)
        finally:
            switch_language('en')

    def test_real_keys_move_the_selection(self):
        del self.dev.send_key  # this test uses the calculator
        try:
            remote = self.open()
            self.press(remote, 'on')     # ⌂on: home
            time.sleep(2)
            wait_until(lambda: app.screen_session.latest_frame() is not None, 20, "frame")
            time.sleep(1.5)
            before = app.screen_session.latest_frame().rgb
            self.press(remote, 'down')
            wait_until(lambda: app.screen_session.latest_frame().rgb != before, 15,
                       "screen changed after DOWN")
            self.press(remote, 'up', 'on')
            wait_until(lambda: remote.sender.pending == 0, 10, "keys sent")
            time.sleep(0.5)
            self.assertEqual(remote.sender.take_errors(), [])
        finally:
            self.dev.send_key = lambda code: self.pressed.append(code)



class TestNoTkObjectsInGarbageCycles(GuiTest):
    """Regression: the GUI froze for good when starting an upload.

    Tk variables and images unset themselves in Tcl when they are destroyed.
    If they end up in a reference cycle, Python's cyclic garbage collector
    may destroy them in any thread, e.g. inside a worker thread that is just
    starting while the Tk thread waits in Thread.start(): the worker then
    waits for the Tk thread and the Tk thread for the worker, forever.
    No Tk variable or image may therefore become cyclic garbage.
    """

    def tk_objects_in_cyclic_garbage(self):
        def check():
            gc.set_debug(gc.DEBUG_SAVEALL)
            try:
                gc.collect()
                found = [type(o).__name__ for o in gc.garbage
                         if isinstance(o, (tk.Variable, tk.Image))]
            finally:
                gc.set_debug(0)
                gc.garbage.clear()
            return found
        return ui(check)

    def test_operations_leave_no_tk_objects_in_cycles(self):
        ui(gc.collect)
        gc.disable()  # leave every cycle for the check below
        try:
            payload = os.urandom(3000)
            self.dev.create_dir(f"{SANDBOX}/dest")
            fdialog.open_filename = self.make_local_file("up.tns", payload)
            self.goto(SANDBOX)
            self.run_op(lambda: self.browser().upload_file())

            dldir = os.path.join(self.tmp, "dl")
            os.makedirs(dldir)
            self.goto(SANDBOX)
            self.select_rows("up.tns")
            fdialog.directory = dldir
            self.run_op(lambda: self.browser().download_selected())

            self.check_paths(f"{SANDBOX}/up.tns")
            ui(lambda: self.browser().copy_selected())
            self.goto(f"{SANDBOX}/dest")
            self.run_op(lambda: self.browser().paste())

            self.dev.create_dir(f"{SANDBOX}/dest2")
            self.goto(SANDBOX)
            self.check_paths(f"{SANDBOX}/up.tns")
            ui(lambda: self.browser().move_selected())
            self.goto(f"{SANDBOX}/dest2")
            self.run_op(lambda: self.browser().paste())

            self.goto(SANDBOX)
            self.select_rows("[dest]", "[dest2]")
            self.run_op(lambda: self.browser().delete_selected())

            panel = app.screenshot_panel
            ui(panel.capture)
            wait_until(lambda: panel._png is not None, 30, "screenshot")

            # live view, options dialog and quick save
            ui(lambda: panel.live_btn.invoke())
            wait_until(lambda: panel._shown_frame and panel._shown_frame >= 3, 20,
                       "live frames")
            ui(lambda: panel.live_btn.invoke())
            wait_until(lambda: not app.screen_session.live_running
                       and not app.screen_session.busy, 20, "live stopped")
            ui(lambda: panel.remote_btn.invoke())
            remote = panel.remote
            wait_until(lambda: remote._shown_frame and remote._shown_frame >= 2, 20,
                       "remote frames")
            ui(lambda: remote.press('on'))
            ui(remote.close)
            wait_until(lambda: not app.screen_session.live_running
                       and remote.sender.pending == 0, 20, "remote closed")
            dlg = ui(lambda: gui.ScreenOptionsDialog(app.root, app.settings))
            ui(lambda: (dlg.quick_save_check.invoke(), dlg.mic_check.invoke(),
                        dlg.format_combo.current(1), dlg._update_visibility()))
            ui(dlg._cancel)
            app.settings.update({"quick_save": True, "quick_save_folder": self.tmp})
            ui(panel.capture)
            wait_until(lambda: os.path.exists(os.path.join(self.tmp, "TI-Nspire.jpg")),
                       30, "quick save")

            switch_language('it')
            switch_language('en')

            self.assertEqual(self.tk_objects_in_cyclic_garbage(), [])
        finally:
            gc.enable()


class TestUploadOS(unittest.TestCase):
    @unittest.skip("upload_os would reflash the calculator OS; not safe to "
                   "run automatically against real hardware")
    def test_upload_os(self):
        pass


# ---------------------------------------------------------------------------
# Runner: unittest in background thread, tk mainloop in main thread
# ---------------------------------------------------------------------------

exit_code = [1]


def driver():
    try:
        loader = unittest.TestLoader()
        # Optional name patterns, e.g.: test/test_gui_ops.py Screenshot Language
        loader.testNamePatterns = [f"*{p}*" for p in sys.argv[1:]] or None
        suite = loader.loadTestsFromModule(sys.modules[__name__])
        runner = unittest.TextTestRunner(verbosity=2, stream=sys.stdout)
        result = runner.run(suite)
        exit_code[0] = 0 if result.wasSuccessful() else 1
    finally:
        try:
            app.root.after(0, app.root.destroy)
        except Exception:
            pass


threading.Thread(target=driver, daemon=True).start()
app.root.mainloop()
app.screen_session.stop_all()
shutil.rmtree(CONFIG_DIR, ignore_errors=True)
sys.exit(exit_code[0])
