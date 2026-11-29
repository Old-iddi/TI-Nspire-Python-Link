"""
GUI for TI-Nspire Python Link using tkinter
"""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import os
import threading
import time
from typing import Callable, Optional, List, Dict, Tuple

from .usb_device import (PID_CX2, DeviceManager, DeviceInfo, NspireDevice, NoDeviceError,
                         ProtocolTimeoutError, WriteRejectedError, check_local_name,
                         is_protected_file, OperationCancelled)
from .languages import i18n
from . import clipboard
from .live_view import LiveView
from . import keys as nspire_keys
from . import keypads as nspire_keypads
from .remote import KeySender
from .recorder import FfmpegMissing, Recorder, RecorderError, ffmpeg_path, list_microphones
from .screenshot import IMAGE_EXTENSIONS, Screen, has_jpeg_support
from .settings import MIC_VOLUME_MAX_DB, MIC_VOLUME_MIN_DB, Settings


def _t(key: str, **kwargs) -> str:
    return i18n.tr(key, **kwargs)


# Threads and Tk objects: this module never uses tk.StringVar/DoubleVar and
# releases screenshot images explicitly from the Tk thread. Tk variables and
# images unset themselves in Tcl when destroyed; when they end up in a
# reference cycle (e.g. captured by a progress callback) Python's garbage
# collector may destroy them in a worker thread that is just starting, while
# the Tk thread waits for it in Thread.start(): the two threads then wait for
# each other forever and the whole GUI freezes.


# Calculator dates before this are not real: models without a battery-backed
# clock (e.g. the CX) count the seconds since they were switched on.
_FIRST_VALID_DATE = 946684800  # 2000-01-01


def _format_calc_date(timestamp: int) -> str:
    """Modification date as shown in the file list ("—" when unknown).

    The calculator stores the time of its own clock, so it is shown as is
    (no time zone conversion).
    """
    if not timestamp or timestamp < _FIRST_VALID_DATE:
        return "—"
    try:
        return time.strftime('%Y-%m-%d %H:%M', time.gmtime(timestamp))
    except (OverflowError, OSError, ValueError):
        return "—"


def _format_bytes(size: float) -> str:
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


def _grab_set(w) -> None:
    """Call grab_set(); silently skip if another grab is already active (X11 race)."""
    try:
        w.grab_set()
    except tk.TclError:
        pass


def _is_connection_error(error: Exception) -> bool:
    """True for errors caused by a disconnected or unresponsive device."""
    return isinstance(error, (NoDeviceError, ProtocolTimeoutError))


def _normalize_calc_path(path: str) -> str:
    """Absolute calculator path without duplicate or trailing slashes."""
    return '/' + '/'.join(part for part in path.split('/') if part)


def _calc_parent(path: str) -> str:
    """Folder containing a calculator path."""
    path = path.rstrip('/')
    return (path.rsplit('/', 1)[0] or '/') if '/' in path else '/'


def _is_valid_name(name: str) -> bool:
    """True if name can be used for a single calculator file or folder."""
    return bool(name) and name not in ('.', '..') and '/' not in name and '\\' not in name


try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except ImportError:
    HAS_DND = False


# ---------------------------------------------------------------------------
# CalcFolderPickerDialog  –  navigate the calculator's FS and pick a folder
# ---------------------------------------------------------------------------

class CalcFolderPickerDialog:
    """Modal dialog to browse and select a folder on the calculator."""

    def __init__(self, parent, device: NspireDevice,
                 initial_path: str = "/", title: str = None):
        if title is None:
            title = _t('SELECT_FOLDER')
        self.device = device
        self.result: Optional[str] = None
        self._current_path = initial_path

        self.dlg = tk.Toplevel(parent)
        self.dlg.title(title)
        self.dlg.geometry("500x440")
        self.dlg.transient(parent)
        self.dlg.update_idletasks()
        _grab_set(self.dlg)
        self.dlg.resizable(True, True)
        self.dlg.protocol("WM_DELETE_WINDOW", self._cancel)

        # Center
        self.dlg.update_idletasks()
        sw, sh = self.dlg.winfo_screenwidth(), self.dlg.winfo_screenheight()
        self.dlg.geometry(f"500x440+{sw//2-250}+{sh//2-220}")

        # Navigation bar
        nav = ttk.Frame(self.dlg)
        nav.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(nav, text=_t('PATH')).pack(side=tk.LEFT)
        self._path_entry = ttk.Entry(nav)
        self._path_entry.insert(0, initial_path)
        self._path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self._path_entry.bind('<Return>', lambda e: self._navigate_to_entry())
        self._back_btn = ttk.Button(nav, text=_t('BACK'), command=self._go_back)
        self._back_btn.pack(side=tk.LEFT, padx=2)

        # Directory tree
        frm = ttk.Frame(self.dlg)
        frm.pack(fill=tk.BOTH, expand=True, padx=5)
        self._tree = ttk.Treeview(frm, show='tree', selectmode='browse')
        sb = ttk.Scrollbar(frm, orient=tk.VERTICAL, command=self._tree.yview)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self._tree.bind('<Double-Button-1>', self._on_dbl_click)

        # Info label
        self._sel_label = ttk.Label(
            self.dlg,
            text=_t('DESTINATION', path=initial_path),
            font=('TkDefaultFont', 9, 'italic')
        )
        self._sel_label.pack(padx=5, pady=2, anchor=tk.W)

        # Action buttons
        btns = ttk.Frame(self.dlg)
        btns.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(btns, text=_t('SELECT_THIS_FOLDER'),
                   command=self._ok).pack(side=tk.RIGHT, padx=2)
        ttk.Button(btns, text=_t('CANCEL'),
                   command=self._cancel).pack(side=tk.RIGHT, padx=2)

        self._load()

    # -- navigation ----------------------------------------------------------

    def _go_back(self):
        if self._current_path in ('/', ''):
            return
        parts = self._current_path.rstrip('/').split('/')
        new = '/'.join(parts[:-1]) or '/'
        self._navigate(new)

    def _navigate_to_entry(self):
        self._navigate(_normalize_calc_path(self._path_entry.get().strip()))

    def _navigate(self, path: str):
        self._current_path = path
        self._path_entry.delete(0, tk.END)
        self._path_entry.insert(0, path)
        self._sel_label.config(text=_t('DESTINATION', path=path))
        self._load()

    def _load(self):
        for item in self._tree.get_children():
            self._tree.delete(item)
        self._tree.insert('', tk.END, text=_t('LOADING'), tags=('_loading',))
        path = self._current_path

        def do():
            try:
                files = self.device.list_dir(path)
                dirs = sorted(
                    [f for f in files if f.get('is_dir', False)],
                    key=lambda x: (x.get('name') or '').lower()
                )
                result = lambda: self._show(dirs, path)
            except Exception as e:
                result = lambda msg=str(e): self._show_err(msg, path)
            try:
                self.dlg.after(0, result)
            except (tk.TclError, RuntimeError):
                pass  # dialog already closed

        threading.Thread(target=do, daemon=True).start()

    def _show(self, dirs: list, path: str):
        if path != self._current_path:
            return  # the user navigated elsewhere meanwhile
        for item in self._tree.get_children():
            self._tree.delete(item)
        if not dirs:
            self._tree.insert('', tk.END, text=_t('NO_SUBFOLDERS'),
                              tags=('_empty',))
            return
        for d in dirs:
            name = d.get('name') or d.get('path', '').split('/')[-1]
            p = d.get('path') or (
                f"/{name}" if self._current_path in ('/', '')
                else f"{self._current_path.rstrip('/')}/{name}"
            )
            self._tree.insert('', tk.END, text=f"[{name}]", tags=(p,))

    def _show_err(self, msg: str, path: str):
        if path != self._current_path:
            return
        for item in self._tree.get_children():
            self._tree.delete(item)
        self._tree.insert('', tk.END, text=_t('ERROR_PREFIX', msg=msg))

    def _on_dbl_click(self, _event):
        sel = self._tree.selection()
        if not sel:
            return
        tags = self._tree.item(sel[0], 'tags')
        if not tags or tags[0] in ('_loading', '_empty'):
            return
        self._navigate(tags[0])

    # -- result --------------------------------------------------------------

    def _ok(self):
        self.result = self._current_path
        self.dlg.grab_release()
        self.dlg.destroy()

    def _cancel(self):
        self.result = None
        self.dlg.grab_release()
        self.dlg.destroy()

    def show(self) -> Optional[str]:
        self.dlg.wait_window()
        return self.result


class CalcFolderDialogProvider:
    """Thin wrapper around CalcFolderPickerDialog – replaceable in tests."""

    def show(self, parent, device: NspireDevice,
             initial_path: str = "/",
             title: str = None) -> Optional[str]:
        if title is None:
            title = _t('SELECT_FOLDER')
        dlg = CalcFolderPickerDialog(parent, device, initial_path, title)
        return dlg.show()


calc_folder_dialog = CalcFolderDialogProvider()


# ---------------------------------------------------------------------------
# FileBrowser
# ---------------------------------------------------------------------------

class FileBrowser:
    """File browser widget for calculator files"""

    def __init__(self, parent, device_manager: DeviceManager,
                 device: NspireDevice,
                 on_storage_change=None):
        self.parent = parent
        self.device_manager = device_manager
        self.device = device
        self.on_storage_change = on_storage_change
        self.current_path = "/"
        self.show_hidden = False
        self._destroyed = False
        # Incremented for every new listing: results of older listings (and
        # their folder-size calculations) are discarded.
        self._list_gen = 0

        # Internal DnD state
        self._dnd_source_iid: Optional[str] = None
        self._dnd_start_xy: Optional[Tuple[int, int]] = None
        self._dnd_in_progress = False

        # Create frame
        self.frame = ttk.Frame(parent)
        self.frame.bind('<Destroy>', self._on_destroy, add='+')

        # ---- Path bar (top) -----------------------------------------------
        self.path_frame = ttk.Frame(self.frame)
        self.path_frame.pack(fill=tk.X, padx=5, pady=(5, 2))

        self.path_label = ttk.Label(self.path_frame, text=_t('PATH'))
        self.path_label.pack(side=tk.LEFT)

        # The buttons are packed before the entry: when the window is narrow
        # (or the labels are long, e.g. in Italian) the entry shrinks
        # instead of the buttons being cut.
        self.refresh_btn = ttk.Button(self.path_frame, text=_t('REFRESH'),
                                      command=self.refresh)
        self.refresh_btn.pack(side=tk.RIGHT, padx=2)

        self.back_btn = ttk.Button(self.path_frame, text=_t('BACK'),
                                   command=self._go_back)
        self.back_btn.pack(side=tk.RIGHT, padx=2)

        self.path_entry = ttk.Entry(self.path_frame, width=20)
        self.path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.path_entry.insert(0, self.current_path)
        self.path_entry.bind('<Return>', self._on_path_change)

        # ---- File list -------------------------------------------------------
        list_frame = ttk.Frame(self.frame)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.file_list = ttk.Treeview(
            list_frame,
            columns=('size', 'date'),
            show='tree headings',
            selectmode='extended'
        )
        self.file_list.heading('#0', text=_t('NAME'))
        self.file_list.heading('size', text=_t('SIZE'))
        self.file_list.heading('date', text=_t('DATE'))
        self.file_list.column('#0', width=330, anchor=tk.W)
        self.file_list.column('size', width=100, anchor=tk.E)
        self.file_list.column('date', width=130, anchor=tk.CENTER)
        self.file_list['show'] = 'tree headings'

        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL,
                                  command=self.file_list.yview)
        self.file_list.configure(yscrollcommand=scrollbar.set)
        self.file_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.file_list.bind('<Double-Button-1>', self._on_file_double_click)
        self.file_list.bind('<<TreeviewSelect>>', self._on_file_select)
        self.file_list.bind('<Button-3>', self._show_context_menu)

        # Internal DnD (within treeview)
        self.file_list.bind('<ButtonPress-1>', self._dnd_press, add='+')
        self.file_list.bind('<B1-Motion>', self._dnd_motion, add='+')
        self.file_list.bind('<ButtonRelease-1>', self._dnd_release, add='+')

        # External DnD (drag from PC → calculator drop target only)
        self._setup_external_dnd()

        # ---- Action buttons -----------------------------------------------
        btn_frame = ttk.Frame(self.frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=(0, 2))

        self.upload_file_btn = ttk.Button(btn_frame, text=_t('UPLOAD_FILE'),
                   command=self.upload_file)
        self.upload_file_btn.pack(side=tk.LEFT, padx=2)
        self.upload_folder_btn = ttk.Button(btn_frame, text=_t('UPLOAD_FOLDER'),
                   command=self.upload_folder)
        self.upload_folder_btn.pack(side=tk.LEFT, padx=2)
        self.new_folder_btn = ttk.Button(btn_frame, text=_t('NEW_FOLDER'),
                   command=self.create_directory)
        self.new_folder_btn.pack(side=tk.LEFT, padx=2)

        # ---- Secondary buttons (selection-based multi-op) ------------------
        op_frame = ttk.Frame(self.frame)
        op_frame.pack(fill=tk.X, padx=5, pady=(0, 5))

        self.copy_btn = ttk.Button(op_frame, text=_t('COPY'),
                   command=self.copy_selected)
        self.copy_btn.pack(side=tk.LEFT, padx=2)
        self.move_btn = ttk.Button(op_frame, text=_t('MOVE'),
                   command=self.move_selected)
        self.move_btn.pack(side=tk.LEFT, padx=2)
        self.download_btn = ttk.Button(op_frame, text=_t('DOWNLOAD'),
                   command=self.download_selected)
        self.download_btn.pack(side=tk.LEFT, padx=2)
        self.rename_btn = ttk.Button(op_frame, text=_t('RENAME'),
                   command=self.rename_selected)
        self.rename_btn.pack(side=tk.LEFT, padx=2)
        self.delete_btn = ttk.Button(op_frame, text=_t('DELETE'),
                   command=self.delete_selected)
        self.delete_btn.pack(side=tk.LEFT, padx=2)

        self.selected_files: List[Dict] = []
        self.files: List[Dict] = []

        self._update_back_button()

    def _on_destroy(self, event):
        # Stops background threads from touching (or popping up dialogs
        # for) a browser that was replaced, e.g. after a language change.
        if event.widget is self.frame:
            self._destroyed = True

    def _set_path_entry(self, path: str):
        self.path_entry.delete(0, tk.END)
        self.path_entry.insert(0, path)

    # -----------------------------------------------------------------------
    # External DnD setup
    # -----------------------------------------------------------------------

    def _setup_external_dnd(self):
        """Register drop target (PC → calculator) via tkinterdnd2."""
        if not HAS_DND:
            return
        try:
            self.file_list.drop_target_register(DND_FILES)
            self.file_list.dnd_bind('<<Drop>>', self._on_external_drop)
        except Exception as e:
            print(f"DnD setup error: {e}")

    def _on_external_drop(self, event):
        """Files dragged from PC onto the calculator tree → upload."""
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return
        try:
            paths = self.file_list.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]

        # Runs in the Tk thread: all dropped items are uploaded one after
        # the other by a single worker, with one progress window.
        paths = [p.strip() for p in paths]
        self._upload_paths([p for p in paths
                            if p and (os.path.isfile(p) or os.path.isdir(p))])

    # -----------------------------------------------------------------------
    # Internal DnD (drag within treeview → move to another directory)
    # -----------------------------------------------------------------------

    def _dnd_press(self, event):
        iid = self.file_list.identify_row(event.y)
        txt = self.file_list.item(iid, 'text') if iid else ''
        if iid and txt not in (_t('LOADING'), _t('EMPTY')):
            self._dnd_source_iid = iid
            self._dnd_start_xy = (event.x, event.y)
            self._dnd_in_progress = False

    def _dnd_motion(self, event):
        if self._dnd_source_iid and self._dnd_start_xy:
            dx = abs(event.x - self._dnd_start_xy[0])
            dy = abs(event.y - self._dnd_start_xy[1])
            if dx > 5 or dy > 5:
                self._dnd_in_progress = True
                self.file_list.config(cursor='fleur')

    def _dnd_release(self, event):
        if self._dnd_in_progress and self._dnd_source_iid:
            # Detect whether mouse was released outside the application window
            root_w = self.parent.winfo_toplevel()
            wx = root_w.winfo_rootx()
            wy = root_w.winfo_rooty()
            ww = root_w.winfo_width()
            wh = root_w.winfo_height()
            outside = (event.x_root < wx or event.x_root > wx + ww
                       or event.y_root < wy or event.y_root > wy + wh)

            if outside:
                # Drag outside window → download to PC
                fi = self._get_file_info_by_iid(self._dnd_source_iid)
                if fi and self.device and self.device.is_open:
                    self.parent.after(0, lambda: self._ctx_download(fi))
            else:
                # Internal DnD – drop on a directory → move
                target_iid = self.file_list.identify_row(event.y)
                if target_iid and target_iid != self._dnd_source_iid:
                    target_text = self.file_list.item(target_iid, 'text')
                    if target_text.startswith('[') and target_text.endswith(']'):
                        src_fi = self._get_file_info_by_iid(self._dnd_source_iid)
                        tgt_fi = self._get_file_info_by_iid(target_iid)
                        if src_fi and tgt_fi:
                            tgt_path = self._get_item_path(tgt_fi)
                            if tgt_path:
                                self._do_internal_dnd_move(src_fi, tgt_path)

        self.file_list.config(cursor='')
        self._dnd_source_iid = None
        self._dnd_start_xy = None
        self._dnd_in_progress = False

    def _do_internal_dnd_move(self, src_fi: Dict, dest_dir: str):
        """Move a file/folder into dest_dir (internal DnD)."""
        path = self._get_item_path(src_fi)
        if not path:
            return
        name = src_fi.get('name', path.split('/')[-1])
        if dest_dir in ('/', ''):
            dest_path = f"/{name}"
        else:
            dest_path = f"{dest_dir.rstrip('/')}/{name}"

        def do():
            try:
                if src_fi.get('is_dir', False):
                    self.device.move_directory(path, dest_path)
                else:
                    self.device.move_file(path, dest_path)
                if not self._destroyed:
                    self.parent.after(0, lambda: (
                        messagebox.showinfo(
                            _t('SUCCESS'), _t('MOVED_INTO', name=name, dest_dir=dest_dir)),
                        self._refresh_after_mutation()
                    ))
            except Exception as e:
                if not self._destroyed:
                    # A failed fallback (copy + delete) may have done part of the work
                    self.parent.after(0, lambda msg=str(e): (
                        messagebox.showerror(
                            _t('ERROR'), _t('FAILED_MOVE', name=name, msg=msg)),
                        self._refresh_after_mutation()
                    ))

        threading.Thread(target=do, daemon=True).start()

    # -----------------------------------------------------------------------
    # Context menu
    # -----------------------------------------------------------------------

    def _show_context_menu(self, event):
        """Show right-click context menu."""
        item_id = self.file_list.identify_row(event.y)
        item_txt = self.file_list.item(item_id, 'text') if item_id else ''
        is_real_item = bool(
            item_id and item_txt not in (_t('LOADING'), _t('EMPTY'))
        )

        if is_real_item:
            self.file_list.selection_set(item_id)
            self.file_list.focus(item_id)
        else:
            self.file_list.selection_remove(self.file_list.selection())

        menu = tk.Menu(self.parent, tearoff=0)

        if is_real_item:
            fi = self._get_file_info_by_iid(item_id)
            if fi:
                menu.add_command(
                    label=_t('COPY'),
                    command=lambda: self._ctx_copy(fi))
                menu.add_command(
                    label=_t('MOVE'),
                    command=lambda: self._ctx_cut(fi))
                menu.add_separator()
                menu.add_command(
                    label=_t('DOWNLOAD'),
                    command=lambda: self._ctx_download(fi))
                menu.add_separator()
                menu.add_command(
                    label=_t('RENAME'),
                    command=lambda: self._ctx_rename(fi))
                menu.add_separator()
                menu.add_command(
                    label=_t('DELETE'),
                    command=lambda: self._ctx_delete(fi))
        else:
            menu.add_command(
                label=_t('NEW_FOLDER'),
                command=self.create_directory)

        menu.add_separator()
        menu.add_command(
            label=_t('CTX_PRESS_ESC'),
            state='disabled')

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _ctx_copy(self, fi: Dict):
        """Context-menu Copy: pick destination and copy this item."""
        path = self._get_item_path(fi)
        if not path or not self._check_copy_allowed([fi]):
            return
        name = fi.get('name', path.split('/')[-1])
        dest = calc_folder_dialog.show(
            self.parent, self.device,
            initial_path=self.current_path,
            title=_t('COPY_TO', name=name)
        )
        if not dest:
            return
        dest_path = (f"/{name}" if dest in ('/', '')
                     else f"{dest.rstrip('/')}/{name}")
        self._run_copy_items([(path, fi, dest_path)])

    def _ctx_cut(self, fi: Dict):
        """Context-menu Cut: pick destination and move this item."""
        path = self._get_item_path(fi)
        if not path:
            return
        name = fi.get('name', path.split('/')[-1])
        dest = calc_folder_dialog.show(
            self.parent, self.device,
            initial_path=self.current_path,
            title=_t('MOVE_TO', name=name)
        )
        if not dest:
            return
        dest_path = (f"/{name}" if dest in ('/', '')
                     else f"{dest.rstrip('/')}/{name}")
        self._run_move_items([(path, fi, dest_path)])

    def _ctx_download(self, fi: Dict):
        """Context-menu Download: download this file or folder."""
        path = self._get_item_path(fi)
        if not path:
            return
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return
        if not self._download_allowed([(path, fi)]):
            return
        dest_dir = filedialog.askdirectory(title=_t('SELECT_DOWNLOAD_FOLDER'))
        if not dest_dir:
            return
        self._run_download_items([(path, fi)], dest_dir)

    def _ctx_rename(self, fi: Dict):
        """Context-menu Rename."""
        path = self._get_item_path(fi)
        if not path:
            return
        old_name = fi.get('name', path.split('/')[-1])
        item_type = _t('ITEM_FOLDER') if fi.get('is_dir', False) else _t('ITEM_FILE')
        new_name = simpledialog.askstring(
            _t('RENAME'),
            _t('RENAME_PROMPT', item_type=item_type, old_name=old_name),
            initialvalue=old_name
        )
        if not new_name or not new_name.strip() or new_name.strip() == old_name:
            if new_name and new_name.strip() == old_name:
                messagebox.showinfo(_t('INFO'), _t('NAME_NOT_CHANGED'))
            return
        new_name = new_name.strip()
        if not _is_valid_name(new_name):
            messagebox.showerror(_t('ERROR'), _t('INVALID_NAME', name=new_name))
            return
        parent = _calc_parent(path)
        new_path = f"/{new_name}" if parent == '/' else f"{parent}/{new_name}"
        self._run_rename(fi, path, new_path, old_name, new_name, item_type)

    # -----------------------------------------------------------------------
    # Navigation
    # -----------------------------------------------------------------------

    def _go_back(self):
        if self.current_path in ('/', ''):
            return
        self.current_path = _calc_parent(self.current_path)
        self._set_path_entry(self.current_path)
        self._update_back_button()
        self.refresh()

    def _update_back_button(self):
        if self._destroyed:
            return
        try:
            if not hasattr(self, 'back_btn') or not self.back_btn.winfo_exists():
                return
            state = (tk.DISABLED
                     if self.current_path in ('/', '') else tk.NORMAL)
            self.back_btn.config(state=state)
        except tk.TclError:
            self._destroyed = True
        except Exception:
            pass

    def _on_path_change(self, event=None):
        """Validate typed path; navigate if it exists, error popup otherwise."""
        typed = _normalize_calc_path(self.path_entry.get().strip())
        if not self.device or not self.device.is_open:
            # No device – just navigate anyway (refresh will show error)
            self.current_path = typed
            self._set_path_entry(typed)
            self._update_back_button()
            self.refresh()
            return

        # Show loading immediately
        try:
            self._list_gen += 1
            for item in self.file_list.get_children():
                self.file_list.delete(item)
            self.file_list.insert('', tk.END, text=_t('LOADING'), values=("",))
        except tk.TclError:
            return

        gen = self._list_gen
        prev_path = self.current_path

        def validate():
            try:
                files = self.device.list_dir(typed)
                if not self._destroyed:
                    self.parent.after(0, lambda: self._enter_validated_path(gen, typed, files))
            except Exception as e:
                if not self._destroyed:
                    self.parent.after(0, lambda err=e: self._path_change_failed(
                        gen, typed, prev_path, err))

        threading.Thread(target=validate, daemon=True).start()

    def _enter_validated_path(self, gen: int, path: str, files: List[Dict]):
        if self._destroyed or gen != self._list_gen:
            return
        self.current_path = path
        self._set_path_entry(path)
        self._show_listing(gen, files)

    def _path_change_failed(self, gen: int, typed: str, prev_path: str,
                            error: Exception):
        if self._destroyed or gen != self._list_gen:
            return
        if not _is_connection_error(error):
            messagebox.showerror(_t('ERROR'), _t('FOLDER_NOT_EXISTS', path=typed))
        self._set_path_entry(prev_path)
        self._restore_list_after_error()

    def _restore_list_after_error(self):
        """Re-show current (valid) listing after a bad path entry."""
        self.refresh()

    def _on_file_double_click(self, event):
        selection = self.file_list.selection()
        if not selection:
            return
        item_id = selection[0]
        item_text = self.file_list.item(item_id, 'text')
        for file_info in self.files:
            name = (file_info.get('name')
                    or file_info.get('path', '').split('/')[-1])
            display_name = (f"[{name}]" if file_info.get('is_dir', False)
                            else name)
            if display_name == item_text and file_info.get('is_dir', False):
                self.current_path = self._get_item_path(file_info)
                self._set_path_entry(self.current_path)
                self._update_back_button()
                self.refresh()
                break

    def _on_file_select(self, event):
        selection = self.file_list.selection()
        self.selected_files = []
        for item_id in selection:
            tags = self.file_list.item(item_id, 'tags')
            if tags:
                file_info_id = tags[0]
                for fi in self.files:
                    if str(id(fi)) == file_info_id:
                        self.selected_files.append(fi)
                        break

    # -----------------------------------------------------------------------
    # Refresh / file list update
    # -----------------------------------------------------------------------

    def _refresh_after_mutation(self):
        """Refresh file list and calculator info after a device-side change."""
        if self._destroyed:
            return
        self.refresh()
        if self.on_storage_change:
            self.on_storage_change()

    def refresh(self):
        if self._destroyed:
            return
        try:
            if not self.file_list.winfo_exists():
                self._destroyed = True
                return
            self._list_gen += 1
            for item in self.file_list.get_children():
                self.file_list.delete(item)
            self.files = []
            if not self.device or not self.device.is_open:
                self.file_list.insert('', tk.END,
                                      text=_t('DEVICE_NOT_CONNECTED'), values=("",))
                self._update_back_button()
                return
            self.file_list.insert('', tk.END, text=_t('LOADING'), values=("",))
        except tk.TclError:
            self._destroyed = True
            return

        gen = self._list_gen
        path = self.current_path

        def load_files():
            try:
                files = self.device.list_dir(path)
                if not self._destroyed:
                    self.parent.after(0, lambda: self._show_listing(gen, files))
            except Exception as e:
                if not self._destroyed:
                    self.parent.after(0, lambda err=e: self._show_listing_error(gen, err))

        threading.Thread(target=load_files, daemon=True).start()

    def _show_listing(self, gen: int, files: List[Dict]):
        """Show a listing, unless a newer one was requested meanwhile."""
        if self._destroyed or gen != self._list_gen:
            return
        self.files = files
        self._update_file_list()
        self._update_back_button()

    def _show_listing_error(self, gen: int, error: Exception):
        if self._destroyed or gen != self._list_gen:
            return
        self._update_file_list_error(error)
        self._update_back_button()
        if not _is_connection_error(error):
            messagebox.showerror(_t('ERROR'), _t('FAILED_LIST_FOLDER', msg=str(error)))

    def _update_file_list(self):
        if self._destroyed:
            return
        try:
            if not self.file_list.winfo_exists():
                self._destroyed = True
                return
            for item in self.file_list.get_children():
                self.file_list.delete(item)

            if not self.files:
                self.file_list.insert('', tk.END, text=_t('EMPTY'), values=("",))
                return

            dir_items = []
            for file_info in self.files:
                try:
                    display_name = (file_info.get('name')
                                    or file_info.get('path', 'Unknown').split('/')[-1])
                    if not display_name or display_name == 'Unknown':
                        continue

                    is_dir = file_info.get('is_dir', False)
                    if is_dir:
                        display_name = f"[{display_name}]"
                        size_str = "…"
                    else:
                        size_str = self._format_size(file_info.get('size', 0))

                    item_path = file_info.get('path', '')
                    if not item_path:
                        name = file_info.get('name', '')
                        item_path = (f"/{name}" if self.current_path in ('/', '')
                                     else f"{self.current_path.rstrip('/')}/{name}")

                    item_id = self.file_list.insert(
                        '', tk.END,
                        text=display_name,
                        values=(size_str, _format_calc_date(file_info.get('date', 0))),
                        tags=(str(id(file_info)), item_path)
                    )

                    if is_dir:
                        dir_items.append((item_id, item_path))

                except Exception as e:
                    print(f"DEBUG: Error processing file_info {file_info}: {e}")
                    continue

            # Auto-calculate directory sizes in background
            if dir_items:
                threading.Thread(
                    target=self._calculate_dir_sizes_in_background,
                    args=(self._list_gen, dir_items),
                    daemon=True
                ).start()
        except tk.TclError:
            self._destroyed = True
        except Exception as e:
            print(f"Error updating file list: {e}")

    def _update_file_list_error(self, error: Optional[Exception] = None):
        if self._destroyed:
            return
        try:
            if not self.file_list.winfo_exists():
                self._destroyed = True
                return
            for item in self.file_list.get_children():
                self.file_list.delete(item)
            if error is None or _is_connection_error(error):
                text = _t('ERROR_DISCONNECTED')
            else:
                text = _t('ERROR_PREFIX', msg=str(error))
            self.file_list.insert('', tk.END, text=text, values=("",))
        except tk.TclError:
            self._destroyed = True

    # -----------------------------------------------------------------------
    # Size helpers
    # -----------------------------------------------------------------------

    def _format_size(self, size: int) -> str:
        if size == 0:
            return "0 B"
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

    def _start_in_progress_animation(self, window: tk.Toplevel,
                                     label: ttk.Label):
        """Show localized 'operation in progress' text with animated dots."""
        anim = {'active': True, 'step': 0, 'after_id': None}
        base = _t('OPERATION_IN_PROGRESS')

        def tick():
            if not anim['active'] or self._destroyed:
                return
            try:
                if not window.winfo_exists():
                    return
            except tk.TclError:
                return
            anim['step'] = (anim['step'] + 1) % 5
            dots = '.' * (anim['step'] + 1)
            label.config(text=f"{base}{dots}")
            anim['after_id'] = window.after(400, tick)

        label.config(text=f"{base}.")
        anim['after_id'] = window.after(400, tick)

        def stop():
            anim['active'] = False
            aid = anim['after_id']
            if aid is not None:
                try:
                    if window.winfo_exists():
                        window.after_cancel(aid)
                except tk.TclError:
                    pass

        return stop

    def _calculate_dir_size(self, path: str, gen: Optional[int] = None) -> int:
        """Total size of the files below path.

        With gen, gives up (returning 0) as soon as a newer listing replaced
        the one the size was requested for.
        """
        try:
            total = 0
            files = self.device.list_dir(path)
            for fi in files:
                if self._destroyed or (gen is not None and gen != self._list_gen):
                    return 0
                if fi.get('is_dir', False):
                    sub = fi.get('path', '')
                    if not sub:
                        n = fi.get('name', '')
                        sub = (f"/{n}" if path in ('/', '')
                               else f"{path.rstrip('/')}/{n}")
                    try:
                        total += self._calculate_dir_size(sub, gen)
                    except Exception:
                        pass
                else:
                    total += fi.get('size', 0)
            return total
        except Exception:
            return 0

    def _calculate_dir_sizes_in_background(self, gen: int,
                                           dir_items: List[Tuple[str, str]]):
        """Fill the size column of the listed folders, one at a time.

        A single sequential worker per listing keeps the USB link free for
        the user's operations, and stops when the listing changes.
        """
        for item_id, path in dir_items:
            size = self._calculate_dir_size(path, gen)
            if self._destroyed or gen != self._list_gen:
                return
            size_str = self._format_size(size)
            try:
                self.parent.after(
                    0, lambda iid=item_id, s=size_str: self._update_item_size(iid, s))
            except (tk.TclError, RuntimeError):
                return

    def _calculate_file_sizes(self):
        """Calculate sizes of files (kept for backward compatibility / tests)."""
        if not self.device or not self.device.is_open:
            messagebox.showwarning(_t('WARNING'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return

        def calculate_sizes():
            try:
                items = self.file_list.get_children()
                for item_id in items:
                    try:
                        item_text = self.file_list.item(item_id, 'text')
                        if item_text.startswith('[') and item_text.endswith(']'):
                            continue
                        fi = next((
                            f for f in self.files
                            if not f.get('is_dir', False)
                            and f.get('name', '') == item_text
                        ), None)
                        if fi and not self._destroyed:
                            sz = self._format_size(fi.get('size', 0))
                            self.parent.after(
                                0,
                                lambda iid=item_id, s=sz:
                                    self._update_item_size(iid, s)
                            )
                    except Exception as e:
                        print(f"Error processing item {item_id}: {e}")
            except Exception as e:
                print(f"Error calculating file sizes: {e}")

        threading.Thread(target=calculate_sizes, daemon=True).start()

    def _calculate_dir_sizes(self):
        """Calculate directory sizes (kept for backward compatibility / tests)."""
        if not self.device or not self.device.is_open:
            messagebox.showwarning(_t('WARNING'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return

        def calculate_dir_sizes():
            try:
                items = self.file_list.get_children()
                for item_id in items:
                    try:
                        item_text = self.file_list.item(item_id, 'text')
                        if not (item_text.startswith('[')
                                and item_text.endswith(']')):
                            continue
                        dir_name = item_text[1:-1]
                        dir_path = None
                        for fi in self.files:
                            if (fi.get('name', '') == dir_name
                                    and fi.get('is_dir', False)):
                                dir_path = fi.get('path', '')
                                if not dir_path:
                                    dir_path = (
                                        f"/{dir_name}"
                                        if self.current_path in ('/', '')
                                        else f"{self.current_path.rstrip('/')}/{dir_name}"
                                    )
                                break
                        if dir_path:
                            if not self._destroyed:
                                self.parent.after(
                                    0,
                                    lambda iid=item_id:
                                        self._update_item_size(iid, _t('CALCULATING'))
                                )
                            try:
                                total = self._calculate_dir_size(dir_path)
                                if not self._destroyed:
                                    sz = self._format_size(total)
                                    self.parent.after(
                                        0,
                                        lambda iid=item_id, s=sz:
                                            self._update_item_size(iid, s)
                                    )
                            except Exception as e:
                                print(f"Error calculating dir size for {dir_path}: {e}")
                                if not self._destroyed:
                                    self.parent.after(
                                        0,
                                        lambda iid=item_id:
                                            self._update_item_size(iid, _t('ERROR'))
                                    )
                    except Exception as e:
                        print(f"Error processing item {item_id}: {e}")
            except Exception as e:
                print(f"Error calculating directory sizes: {e}")

        threading.Thread(target=calculate_dir_sizes, daemon=True).start()

    def _update_item_size(self, item_id: str, size_str: str):
        if self._destroyed:
            return
        try:
            if not self.file_list.winfo_exists():
                return
            try:
                self.file_list.item(item_id)
            except Exception:
                return
            self.file_list.set(item_id, 'size', size_str)
        except tk.TclError:
            self._destroyed = True
        except Exception as e:
            print(f"Error updating item size: {e}")

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------

    def _get_file_info_by_iid(self, item_id: str) -> Optional[Dict]:
        tags = self.file_list.item(item_id, 'tags')
        if tags:
            fid = tags[0]
            for fi in self.files:
                if str(id(fi)) == fid:
                    return fi
        return None

    def _get_item_path(self, file_info: Dict) -> str:
        path = file_info.get('path', '')
        if not path:
            name = file_info.get('name', '')
            if name:
                path = (f"/{name}" if self.current_path in ('/', '')
                        else f"{self.current_path.rstrip('/')}/{name}")
        return path

    def _get_selected_items(self) -> List[Dict]:
        """Return file_info dicts for all currently selected treeview rows."""
        result = []
        for iid in self.file_list.selection():
            fi = self._get_file_info_by_iid(iid)
            if fi is not None:
                result.append(fi)
        return result

    # -----------------------------------------------------------------------
    # Upload
    # -----------------------------------------------------------------------

    def upload_file(self):
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return
        file_path = filedialog.askopenfilename(
            title=_t('SELECT_FILE_UPLOAD'),
            filetypes=[(_t('FILETYPE_TNS'), "*.tns"), (_t('FILETYPE_ALL'), "*.*")]
        )
        if not file_path:
            return
        self._upload_file_path(file_path)

    def _upload_file_path(self, file_path: str):
        """Upload a local file to the current directory."""
        self._upload_paths([file_path])

    def upload_folder(self):
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return
        folder_path = filedialog.askdirectory(
            title=_t('SELECT_FOLDER_UPLOAD'))
        if not folder_path:
            return
        self._upload_folder_path(folder_path)

    def _upload_folder_path(self, folder_path: str):
        """Upload a local folder, keeping its name, into the current directory."""
        self._upload_paths([folder_path])

    def _upload_paths(self, paths: List[str]):
        """Upload local files and folders into the current directory.

        A folder keeps its name (``<current>/<folder>/...``), as downloads
        do.  Must run in the Tk thread; the transfer runs in a worker.
        """
        if not paths:
            return
        dest_dir = self.current_path or '/'

        # (local path, remote path, is_dir, number of files, bytes)
        jobs = []
        for local in paths:
            local = os.path.normpath(local)
            name = os.path.basename(local)
            remote = (f"/{name}" if dest_dir in ('/', '')
                      else f"{dest_dir.rstrip('/')}/{name}")
            if os.path.isdir(local):
                count = size = 0
                for root, dirs, files in os.walk(local):
                    for fn in files:
                        fp = os.path.join(root, fn)
                        try:
                            if os.path.isfile(fp):
                                size += os.path.getsize(fp)
                                count += 1
                        except OSError:
                            pass
                jobs.append((local, remote, True, count, size))
            else:
                try:
                    jobs.append((local, remote, False, 1, os.path.getsize(local)))
                except OSError as e:
                    messagebox.showerror(_t('ERROR'), _t('FAILED_UPLOAD_FILE', msg=str(e)))
                    return
        total_files = sum(job[3] for job in jobs)
        total_size = sum(job[4] for job in jobs)

        # Uploading replaces calculator files with the same name: ask first
        existing = {(fi.get('name') or '').lower() for fi in self.files}
        conflicts = [os.path.basename(job[0]) for job in jobs
                     if os.path.basename(job[0]).lower() in existing]
        if conflicts and not messagebox.askyesno(
                _t('CONFIRM'),
                _t('UPLOAD_OVERWRITE_CONFIRM', names='\n'.join(conflicts))):
            return

        single_file = len(jobs) == 1 and not jobs[0][2]
        if single_file:
            title = _t('UPLOADING_FILE')
            status = _t('UPLOADING', filename=os.path.basename(jobs[0][0]))
        elif len(jobs) == 1:
            title = _t('UPLOADING_FOLDER')
            status = _t('UPLOADING_FOLDER_STATUS', name=os.path.basename(jobs[0][0]))
        else:
            title = _t('UPLOADING_FOLDER')
            status = _t('UPLOADING_ITEMS', count=len(jobs))

        window, current_label, progress_bar, stop_animation = \
            self._make_transfer_window(title, status)
        state = {'label': '', 'bytes': 0}

        def render(st):
            current_label.config(text=st['label'])
            if total_size > 0:
                progress_bar.configure(value=min(st['bytes'] / total_size * 100, 100))

        self._poll_progress(window, state, render)

        def upload():
            done_files = done_bytes = 0
            skipped = []
            try:
                for local, remote, is_dir, count, size in jobs:
                    # Runs while the device lock is held: only update state
                    def progress(current_file, file_num, _total_files, bytes_now,
                                 _total_bytes, base_files=done_files, base_bytes=done_bytes):
                        state['label'] = _t('FILE_PROGRESS', num=base_files + file_num,
                                            total=total_files,
                                            filename=os.path.basename(current_file))
                        state['bytes'] = base_bytes + bytes_now

                    if is_dir:
                        skipped += self.device.upload_directory(
                            local, remote, progress_callback=progress)
                    else:
                        with open(local, 'rb') as f:
                            data = f.read()
                        progress(remote, 1, 1, 0, size)
                        try:
                            self.device.write_file(
                                remote, data,
                                progress_callback=lambda sent, cb=progress, r=remote:
                                    cb(r, 1, 1, sent, size))
                        except WriteRejectedError:
                            if single_file:
                                raise
                            skipped.append(local)
                    done_files += count
                    done_bytes += size

                uploaded = total_files - len(skipped)
                if single_file:
                    msg = _t('FILE_UPLOADED')
                elif len(jobs) == 1:
                    msg = _t('FOLDER_UPLOADED', count=uploaded)
                else:
                    msg = _t('ITEMS_UPLOADED', count=uploaded)
                if skipped:
                    names = [os.path.basename(p) for p in skipped[:10]]
                    if len(skipped) > 10:
                        names.append('…')
                    msg += "\n\n" + _t('FILES_SKIPPED', count=len(skipped),
                                       names='\n'.join(names))
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showinfo(_t('SUCCESS'), msg))
            except Exception as e:
                err = str(e)
                key = 'FAILED_UPLOAD_FILE' if single_file else 'FAILED_UPLOAD_FOLDER'
                # Refresh anyway: part of the items may have been uploaded
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showerror(
                                          _t('ERROR'), _t(key, msg=err)))

        threading.Thread(target=upload, daemon=True).start()

    # -----------------------------------------------------------------------
    # Backup and restore of the whole calculator
    # -----------------------------------------------------------------------

    def backup_calculator(self):
        """Save every file and folder of the calculator into a ZIP archive."""
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return
        name = time.strftime('TI-Nspire-backup-%Y-%m-%d_%H-%M.zip')
        path = filedialog.asksaveasfilename(
            title=_t('SAVE_BACKUP_AS'), initialfile=name, defaultextension='.zip',
            filetypes=[(_t('FILETYPE_ZIP'), '*.zip')])
        if not path:
            return

        cancel = threading.Event()
        window, current_label, progress_bar, stop_animation = \
            self._make_transfer_window(_t('BACKUP_TITLE'), _t('BACKING_UP'), cancel)
        state = {'label': '', 'pct': 0.0}

        def render(st):
            current_label.config(text=_t('STOPPING_OPERATION') if cancel.is_set()
                                 else st['label'])
            progress_bar.configure(value=st['pct'])

        self._poll_progress(window, state, render)
        self.transfer_window = window   # for the tests

        def progress(current, num, total, done, total_bytes):
            state['label'] = _t('FILE_PROGRESS', num=num, total=total,
                                filename=current.rsplit('/', 1)[-1])
            if total_bytes:
                state['pct'] = min(done / total_bytes * 100, 100)

        def backup():
            try:
                summary = self.device.backup_to_zip(path, progress_callback=progress,
                                                    cancel=cancel)
                msg = _t('BACKUP_DONE', files=summary['files'],
                         folders=summary['folders'], path=path)
                if summary['skipped']:
                    shown = summary['skipped'][:10]
                    if len(summary['skipped']) > 10:
                        shown.append('…')
                    msg += _t('BACKUP_SKIPPED', count=len(summary['skipped']),
                              files='\n'.join(shown))
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showinfo(_t('SUCCESS'), msg),
                                      refresh=False)
            except OperationCancelled:
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showinfo(
                                          _t('INFO'), _t('BACKUP_CANCELLED')),
                                      refresh=False)
            except Exception as e:
                err = str(e)
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showerror(
                                          _t('ERROR'), _t('BACKUP_FAILED', msg=err)),
                                      refresh=False)

        threading.Thread(target=backup, daemon=True).start()

    def restore_backup(self):
        """Copy the contents of a backup archive back to the calculator."""
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return
        path = filedialog.askopenfilename(
            title=_t('SELECT_BACKUP'),
            filetypes=[(_t('FILETYPE_ZIP'), '*.zip'), (_t('FILETYPE_ALL'), '*.*')])
        if not path:
            return
        try:
            contents = NspireDevice.inspect_backup(path)
        except Exception as e:
            messagebox.showerror(_t('ERROR'), _t('INVALID_BACKUP', msg=str(e)))
            return
        if not contents['files'] and not contents['folders']:
            messagebox.showinfo(_t('INFO'), _t('RESTORE_EMPTY'))
            return
        if not messagebox.askyesno(
                _t('RESTORE_TITLE'),
                _t('RESTORE_CONFIRM', path=path, files=len(contents['files']),
                   folders=len(contents['folders']),
                   size=_format_bytes(contents['bytes']))):
            return

        cancel = threading.Event()
        window, current_label, progress_bar, stop_animation = \
            self._make_transfer_window(_t('RESTORE_TITLE'), _t('RESTORING'), cancel)
        state = {'label': '', 'pct': 0.0}

        def render(st):
            current_label.config(text=_t('STOPPING_OPERATION') if cancel.is_set()
                                 else st['label'])
            progress_bar.configure(value=st['pct'])

        self._poll_progress(window, state, render)
        self.transfer_window = window   # for the tests

        def progress(current, num, total, done, total_bytes):
            state['label'] = _t('FILE_PROGRESS', num=num, total=total,
                                filename=current.rsplit('/', 1)[-1])
            if total_bytes:
                state['pct'] = min(done / total_bytes * 100, 100)

        def restore():
            try:
                skipped = self.device.restore_from_zip(path, progress_callback=progress,
                                                       cancel=cancel)
                msg = _t('RESTORE_DONE', count=len(contents['files']) - len(skipped))
                if skipped:
                    names = [p.rsplit('/', 1)[-1] for p in skipped[:10]]
                    if len(skipped) > 10:
                        names.append('…')
                    msg += "\n\n" + _t('FILES_SKIPPED', count=len(skipped),
                                       names='\n'.join(names))
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showinfo(_t('SUCCESS'), msg))
            except OperationCancelled as stopped:
                msg = _t('RESTORE_CANCELLED', count=len(stopped.done))
                # Refresh: the files already restored stay on the calculator
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showinfo(_t('INFO'), msg))
            except Exception as e:
                err = str(e)
                # Refresh anyway: part of the backup may have been restored
                self._finish_transfer(window, stop_animation,
                                      lambda: messagebox.showerror(
                                          _t('ERROR'), _t('RESTORE_FAILED', msg=err)))

        threading.Thread(target=restore, daemon=True).start()

    def _make_transfer_window(self, title: str, status_text: str,
                              cancel: Optional[threading.Event] = None):
        """Modal progress window used by uploads and downloads.

        With cancel, a Stop button sets it (the worker stops before the next
        file) and window.stop_btn is that button.
        """
        window = tk.Toplevel(self.parent)
        window.title(title)
        window.geometry("500x180")
        window.transient(self.parent)
        window.update_idletasks()
        _grab_set(window)
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", lambda: None)
        window.update_idletasks()
        x = (window.winfo_screenwidth() // 2) - 250
        y = (window.winfo_screenheight() // 2) - 90
        window.geometry(f"500x180+{x}+{y}")

        ttk.Label(window, text=status_text).pack(pady=5)
        current_label = ttk.Label(window, text="", font=('TkDefaultFont', 9))
        current_label.pack(pady=2)
        progress_bar = ttk.Progressbar(window, maximum=100, length=450)
        progress_bar.pack(pady=5)
        activity_label = ttk.Label(window, text="")
        activity_label.pack(pady=2)
        stop_animation = self._start_in_progress_animation(window, activity_label)
        if cancel is not None:
            def stop():
                cancel.set()
                window.stop_btn.config(state=tk.DISABLED)
                current_label.config(text=_t('STOPPING_OPERATION'))
            window.stop_btn = ttk.Button(window, text=_t('STOP_OPERATION'), command=stop)
            window.stop_btn.pack(pady=(4, 0))
        return window, current_label, progress_bar, stop_animation

    def _poll_progress(self, window: tk.Toplevel, state: Dict, render):
        """Show, from the Tk thread, the progress a worker stores in state.

        Progress callbacks run while the device lock is held, so they must
        not call Tk: the Tk thread may itself be waiting for that lock (e.g.
        when switching device), which would deadlock both threads.
        """
        def tick():
            try:
                if self._destroyed or not window.winfo_exists():
                    return
                render(state)
                window.after(100, tick)
            except tk.TclError:
                pass

        tick()

    def _finish_transfer(self, window: tk.Toplevel, stop_animation, show_result,
                         refresh: bool = True):
        """Called by a worker: close the progress window and show the outcome."""
        if self._destroyed:
            return

        def done():
            stop_animation()
            try:
                window.destroy()
            except tk.TclError:
                pass
            show_result()
            if refresh:
                self._refresh_after_mutation()

        try:
            self.parent.after(0, done)
        except (tk.TclError, RuntimeError):
            pass

    # -----------------------------------------------------------------------
    # Download (unified)
    # -----------------------------------------------------------------------

    @staticmethod
    def _split_protected(items, path_of):
        """Separate the calculator system files that must not be read
        (see usb_device.PROTECTED_FILES) from the other items."""
        allowed, protected = [], []
        for item in items:
            fi = item[1]
            path = path_of(item)
            if not fi.get('is_dir', False) and is_protected_file(path):
                protected.append(path.rsplit('/', 1)[-1])
            else:
                allowed.append(item)
        return allowed, protected

    def download_selected(self):
        """Download everything selected in the treeview (files + folders)."""
        selection = self.file_list.selection()
        saved_selection = []
        for item_id in selection:
            item_text = self.file_list.item(item_id, 'text')
            for fi in self.files:
                name = (fi.get('name')
                        or fi.get('path', '').split('/')[-1])
                disp = f"[{name}]" if fi.get('is_dir', False) else name
                if disp == item_text:
                    saved_selection.append(fi)
                    break

        if not saved_selection:
            messagebox.showwarning(_t('WARNING'), _t('NO_ITEMS_SELECTED'))
            return
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return

        items = []
        for fi in saved_selection:
            p = self._get_item_path(fi)
            if p:
                items.append((p, fi))
        if not self._download_allowed(items):
            return

        dest_dir = filedialog.askdirectory(title=_t('SELECT_DOWNLOAD_FOLDER'))
        if not dest_dir:
            return

        self._run_download_items(items, dest_dir)

    def _download_allowed(self, items: List[Tuple[str, Dict]]) -> bool:
        """False (after explaining why) when only protected files are chosen;
        protected files among others are skipped by _run_download_items."""
        allowed, protected = self._split_protected(items, lambda item: item[0])
        if protected and not allowed:
            messagebox.showwarning(_t('WARNING'),
                                   _t('PROTECTED_FILE', names=', '.join(protected)))
            return False
        return True

    def download_folder(self):
        """Backward-compatible shim → delegates to download_selected."""
        self.download_selected()

    def _run_download_items(self, items: List[Tuple[str, Dict]],
                            dest_dir: str):
        """Download a list of (path, file_info) to dest_dir."""
        items, protected = self._split_protected(items, lambda item: item[0])
        if protected and not items:
            messagebox.showwarning(_t('WARNING'),
                                   _t('PROTECTED_FILE', names=', '.join(protected)))
            return
        if not items:
            messagebox.showwarning(_t('WARNING'), _t('NOTHING_TO_DOWNLOAD'))
            return
        note = (_t('PROTECTED_SKIPPED', names=', '.join(protected)) if protected else '')

        n_total = len(items)
        window, current_label, progress_bar, stop_animation = \
            self._make_transfer_window(_t('DOWNLOADING'),
                                       _t('DOWNLOADING_ITEMS', count=n_total))
        state = {'label': '', 'pct': 0.0}

        def render(st):
            current_label.config(text=st['label'])
            progress_bar.configure(value=st['pct'])

        self._poll_progress(window, state, render)

        def download():
            done = 0
            try:
                for idx, (path, fi) in enumerate(items):
                    name = check_local_name(fi.get('name', path.split('/')[-1]))
                    state['label'] = _t('DOWNLOAD_ITEM', num=idx + 1, total=n_total, name=name)
                    state['pct'] = idx / n_total * 100
                    if fi.get('is_dir', False):
                        # Runs while the device lock is held: only update state
                        def dir_progress(cur_file, fn, tf, bd, tb):
                            state['label'] = _t('DOWNLOAD_SUBFILE', name=cur_file.split('/')[-1])

                        # Create a subfolder at destination preserving the name
                        self.device.download_directory(
                            path, os.path.join(dest_dir, name),
                            progress_callback=dir_progress
                        )
                    else:
                        data = self.device.read_file(path)
                        with open(os.path.join(dest_dir, name), 'wb') as f:
                            f.write(data)
                    done += 1

                # Downloads do not change the calculator: no refresh needed
                self._finish_transfer(
                    window, stop_animation,
                    lambda: messagebox.showinfo(
                        _t('SUCCESS'), _t('ITEMS_DOWNLOADED', count=done) + note),
                    refresh=False)
            except Exception as e:
                err = str(e)
                self._finish_transfer(
                    window, stop_animation,
                    lambda: messagebox.showerror(
                        _t('ERROR'), _t('FAILED_DOWNLOAD', msg=err)),
                    refresh=False)

        threading.Thread(target=download, daemon=True).start()

    # -----------------------------------------------------------------------
    # Delete
    # -----------------------------------------------------------------------

    def delete_selected(self):
        selection = self.file_list.selection()
        saved_selection = []
        for item_id in selection:
            item_text = self.file_list.item(item_id, 'text')
            for fi in self.files:
                name = (fi.get('name')
                        or fi.get('path', '').split('/')[-1])
                disp = f"[{name}]" if fi.get('is_dir', False) else name
                if disp == item_text:
                    saved_selection.append(fi)
                    break

        if not saved_selection:
            messagebox.showwarning(_t('WARNING'), _t('NO_FILES_SELECTED'))
            return
        if not messagebox.askyesno(
                _t('CONFIRM'), _t('DELETE_ITEMS_CONFIRM', count=len(saved_selection))):
            return

        progress_window = tk.Toplevel(self.parent)
        progress_window.title(_t('DELETING_ITEMS'))
        progress_window.geometry("500x150")
        progress_window.transient(self.parent)
        progress_window.update_idletasks()
        _grab_set(progress_window)
        progress_window.resizable(False, False)
        progress_window.protocol("WM_DELETE_WINDOW", lambda: None)
        progress_window.update_idletasks()
        x = (progress_window.winfo_screenwidth() // 2) - 250
        y = (progress_window.winfo_screenheight() // 2) - 75
        progress_window.geometry(f"500x150+{x}+{y}")

        status_label = ttk.Label(
            progress_window,
            text=_t('DELETING_N_ITEMS', count=len(saved_selection))
        )
        status_label.pack(pady=10)
        current_item_label = ttk.Label(progress_window, text="",
                                       font=('TkDefaultFont', 9))
        current_item_label.pack(pady=2)
        progress_bar = ttk.Progressbar(progress_window,
                                       maximum=100, length=450)
        progress_bar.pack(pady=5)
        progress_label = ttk.Label(progress_window, text="0 / 0")
        progress_label.pack(pady=5)

        self.selected_files = saved_selection

        def delete():
            try:
                deleted_count = 0

                def sort_key(fi):
                    p = fi.get('path', '')
                    return (1 if fi.get('is_dir', False) else 0,
                            -p.count('/'), p)

                items_to_delete = sorted(self.selected_files, key=sort_key)
                total_items = len(items_to_delete)

                for idx, fi in enumerate(items_to_delete):
                    path = self._get_item_path(fi)
                    if not path:
                        continue
                    item_name = fi.get('name', path.split('/')[-1])
                    item_type = (_t('ITEM_FOLDER') if fi.get('is_dir', False)
                                 else _t('ITEM_FILE'))
                    cur = idx + 1

                    def upd():
                        if not self._destroyed and progress_window.winfo_exists():
                            current_item_label.config(
                                text=_t('DELETING_ITEM', item_type=item_type, name=item_name))
                            progress_label.config(
                                text=f"{cur} / {total_items}")
                            if total_items > 0:
                                progress_bar.configure(value=cur / total_items * 100)

                    if not self._destroyed and progress_window.winfo_exists():
                        progress_window.after(0, upd)

                    if fi.get('is_dir', False):
                        self.device.delete_dir(path, recursive=True)
                    else:
                        self.device.delete_file(path)
                    deleted_count += 1

                if not self._destroyed and progress_window.winfo_exists():
                    progress_window.after(0, lambda: (
                        progress_window.destroy(),
                        messagebox.showinfo(
                            _t('SUCCESS'),
                            _t('ITEMS_DELETED', count=deleted_count)
                        ),
                        self._refresh_after_mutation()
                    ))
            except Exception as e:
                err = str(e)
                if not self._destroyed and progress_window.winfo_exists():
                    # Some items may have been deleted before the error
                    progress_window.after(0, lambda msg=err: (
                        progress_window.destroy(),
                        messagebox.showerror(
                            _t('ERROR'), _t('FAILED_DELETE_FILES', msg=msg)),
                        self._refresh_after_mutation()
                    ))

        threading.Thread(target=delete, daemon=True).start()

    # -----------------------------------------------------------------------
    # Create directory
    # -----------------------------------------------------------------------

    def create_directory(self):
        name = simpledialog.askstring(
            _t('NEW_FOLDER'), _t('NEW_FOLDER_PROMPT'))
        if not name or not name.strip():
            return
        name = name.strip()
        if not _is_valid_name(name):
            messagebox.showerror(_t('ERROR'), _t('INVALID_NAME', name=name))
            return
        new_path = (f"/{name}" if self.current_path in ('/', '')
                    else f"{self.current_path.rstrip('/')}/{name}")

        def create():
            try:
                self.device.create_dir(new_path)
                if not self._destroyed:
                    self.parent.after(0, lambda: (
                        messagebox.showinfo(
                            _t('SUCCESS'), _t('FOLDER_CREATED')),
                        self._refresh_after_mutation()
                    ))
            except Exception as e:
                if not self._destroyed:
                    self.parent.after(0, lambda msg=str(e): messagebox.showerror(
                        _t('ERROR'), _t('FAILED_CREATE_FOLDER', msg=msg)))

        threading.Thread(target=create, daemon=True).start()

    # -----------------------------------------------------------------------
    # Copy / Move (checkbox-selection based)
    # -----------------------------------------------------------------------

    def copy_selected(self):
        selected = self._get_selected_items()
        if not selected:
            messagebox.showwarning(_t('WARNING'), _t('NO_ITEMS_SELECTED_DOT'))
            return
        if not self._check_copy_allowed(selected):
            return

        dest = calc_folder_dialog.show(
            self.parent, self.device,
            initial_path=self.current_path,
            title=_t('COPY_N_TO', count=len(selected))
        )
        if not dest:
            return

        dest = dest.strip().rstrip('/') or '/'
        if not dest.startswith('/'):
            dest = '/' + dest

        triples = []
        for fi in selected:
            path = self._get_item_path(fi)
            name = fi.get('name', path.split('/')[-1])
            dest_path = (f"/{name}" if dest in ('/', '')
                         else f"{dest.rstrip('/')}/{name}")
            triples.append((path, fi, dest_path))

        self._run_copy_items(triples, navigate_to=dest)

    def _check_copy_allowed(self, selected: List[Dict]) -> bool:
        """Refuse to copy calculator system files that must not be read."""
        _, protected = self._split_protected(
            [(None, fi) for fi in selected], lambda item: self._get_item_path(item[1]) or '')
        if protected:
            messagebox.showwarning(_t('WARNING'),
                                   _t('PROTECTED_FILE', names=', '.join(protected)))
            return False
        return True

    def _run_copy_items(self, triples: List[Tuple[str, Dict, str]],
                        navigate_to: Optional[str] = None):
        progress_window = tk.Toplevel(self.parent)
        progress_window.title(_t('COPYING'))
        progress_window.geometry("400x150")
        progress_window.transient(self.parent)
        progress_window.update_idletasks()
        _grab_set(progress_window)
        progress_window.protocol("WM_DELETE_WINDOW", lambda: None)
        progress_window.update_idletasks()
        x = (progress_window.winfo_screenwidth() // 2) - 200
        y = (progress_window.winfo_screenheight() // 2) - 75
        progress_window.geometry(f"400x150+{x}+{y}")

        current_item_label = ttk.Label(progress_window, text=_t('PREPARING'))
        current_item_label.pack(pady=10)
        activity_label = ttk.Label(progress_window, text="")
        activity_label.pack(pady=5)
        stop_animation = self._start_in_progress_animation(
            progress_window, activity_label)
        progress_bar = ttk.Progressbar(progress_window, maximum=100)
        progress_bar.pack(pady=10, padx=20, fill=tk.X)

        def copy():
            copied = 0
            total = len(triples)
            try:
                for idx, (path, fi, dest_path) in enumerate(triples):
                    name = fi.get('name', path.split('/')[-1])
                    item_type = (_t('ITEM_FOLDER') if fi.get('is_dir', False)
                                 else _t('ITEM_FILE'))
                    cur = idx + 1

                    def upd():
                        if not self._destroyed and progress_window.winfo_exists():
                            current_item_label.config(
                                text=_t('COPYING_ITEM', item_type=item_type, name=name))
                            if total:
                                progress_bar.configure(value=cur / total * 100)

                    if not self._destroyed and progress_window.winfo_exists():
                        progress_window.after(0, upd)

                    if fi.get('is_dir', False):
                        self.device.copy_directory(
                            path, dest_path, lambda *a: None)
                    else:
                        self.device.copy_file(path, dest_path)
                    copied += 1

                if navigate_to and navigate_to != self.current_path:
                    self.current_path = navigate_to
                    if not self._destroyed:
                        self.parent.after(0, lambda: (
                            self.path_entry.delete(0, tk.END),
                            self.path_entry.insert(0, navigate_to)
                        ))

                if not self._destroyed and progress_window.winfo_exists():
                    progress_window.after(0, lambda: (
                        stop_animation(),
                        progress_window.destroy(),
                        messagebox.showinfo(
                            _t('SUCCESS'), _t('ITEMS_COPIED', count=copied)),
                        self._refresh_after_mutation()
                    ))
            except Exception as e:
                err = str(e)
                if not self._destroyed and progress_window.winfo_exists():
                    # Some items may have been copied before the error
                    progress_window.after(0, lambda msg=err: (
                        stop_animation(),
                        progress_window.destroy(),
                        messagebox.showerror(
                            _t('ERROR'), _t('FAILED_COPY_ITEMS', msg=msg)),
                        self._refresh_after_mutation()
                    ))

        threading.Thread(target=copy, daemon=True).start()

    def move_selected(self):
        selected = self._get_selected_items()
        if not selected:
            messagebox.showwarning(_t('WARNING'), _t('NO_ITEMS_SELECTED_DOT'))
            return

        dest = calc_folder_dialog.show(
            self.parent, self.device,
            initial_path=self.current_path,
            title=_t('MOVE_N_TO', count=len(selected))
        )
        if not dest:
            return

        dest = dest.strip().rstrip('/') or '/'
        if not dest.startswith('/'):
            dest = '/' + dest

        triples = []
        for fi in selected:
            path = self._get_item_path(fi)
            name = fi.get('name', path.split('/')[-1])
            dest_path = (f"/{name}" if dest in ('/', '')
                         else f"{dest.rstrip('/')}/{name}")
            triples.append((path, fi, dest_path))

        self._run_move_items(triples, navigate_to=dest)

    def _run_move_items(self, triples: List[Tuple[str, Dict, str]],
                        navigate_to: Optional[str] = None):
        progress_window = tk.Toplevel(self.parent)
        progress_window.title(_t('MOVING'))
        progress_window.geometry("400x150")
        progress_window.transient(self.parent)
        progress_window.update_idletasks()
        _grab_set(progress_window)
        progress_window.protocol("WM_DELETE_WINDOW", lambda: None)
        progress_window.update_idletasks()
        x = (progress_window.winfo_screenwidth() // 2) - 200
        y = (progress_window.winfo_screenheight() // 2) - 75
        progress_window.geometry(f"400x150+{x}+{y}")

        current_item_label = ttk.Label(progress_window, text=_t('PREPARING'))
        current_item_label.pack(pady=10)
        progress_label = ttk.Label(progress_window, text="0 / 0")
        progress_label.pack(pady=5)
        progress_bar = ttk.Progressbar(progress_window, maximum=100)
        progress_bar.pack(pady=10, padx=20, fill=tk.X)

        def move():
            moved = 0
            total = len(triples)
            try:
                for idx, (path, fi, dest_path) in enumerate(triples):
                    name = fi.get('name', path.split('/')[-1])
                    item_type = (_t('ITEM_FOLDER') if fi.get('is_dir', False)
                                 else _t('ITEM_FILE'))
                    cur = idx + 1

                    def upd():
                        if not self._destroyed and progress_window.winfo_exists():
                            current_item_label.config(
                                text=_t('MOVING_ITEM', item_type=item_type, name=name))
                            progress_label.config(text=f"{cur} / {total}")
                            if total:
                                progress_bar.configure(value=cur / total * 100)

                    if not self._destroyed and progress_window.winfo_exists():
                        progress_window.after(0, upd)

                    if fi.get('is_dir', False):
                        self.device.move_directory(path, dest_path)
                    else:
                        self.device.move_file(path, dest_path)
                    moved += 1

                if navigate_to and navigate_to != self.current_path:
                    self.current_path = navigate_to
                    if not self._destroyed:
                        self.parent.after(0, lambda: (
                            self.path_entry.delete(0, tk.END),
                            self.path_entry.insert(0, navigate_to)
                        ))

                if not self._destroyed and progress_window.winfo_exists():
                    progress_window.after(0, lambda: (
                        progress_window.destroy(),
                        messagebox.showinfo(
                            _t('SUCCESS'), _t('ITEMS_MOVED', count=moved)),
                        self._refresh_after_mutation()
                    ))
            except Exception as e:
                err = str(e)
                if not self._destroyed and progress_window.winfo_exists():
                    # Some items may have been moved before the error
                    progress_window.after(0, lambda msg=err: (
                        progress_window.destroy(),
                        messagebox.showerror(
                            _t('ERROR'), _t('FAILED_MOVE_ITEMS', msg=msg)),
                        self._refresh_after_mutation()
                    ))

        threading.Thread(target=move, daemon=True).start()

    # -----------------------------------------------------------------------
    # Rename
    # -----------------------------------------------------------------------

    def rename_selected(self):
        selected = self._get_selected_items()
        if not selected:
            messagebox.showwarning(_t('WARNING'), _t('NO_ITEMS_SELECTED_DOT'))
            return
        if len(selected) > 1:
            messagebox.showwarning(_t('WARNING'), _t('SELECT_ONE_TO_RENAME'))
            return

        fi = selected[0]
        path = self._get_item_path(fi)
        old_name = fi.get('name', path.split('/')[-1])
        item_type = _t('ITEM_FOLDER') if fi.get('is_dir', False) else _t('ITEM_FILE')
        new_name = simpledialog.askstring(
            _t('RENAME'),
            _t('RENAME_PROMPT', item_type=item_type, old_name=old_name),
            initialvalue=old_name
        )
        if not new_name or not new_name.strip():
            return
        new_name = new_name.strip()
        if new_name == old_name:
            messagebox.showinfo(_t('INFO'), _t('NAME_NOT_CHANGED'))
            return
        if not _is_valid_name(new_name):
            messagebox.showerror(_t('ERROR'), _t('INVALID_NAME', name=new_name))
            return

        parent = _calc_parent(path)
        new_path = f"/{new_name}" if parent == '/' else f"{parent}/{new_name}"
        self._run_rename(fi, path, new_path, old_name, new_name, item_type)

    def _ctx_delete(self, fi: Dict):
        """Context-menu Delete: delete this file or folder."""
        path = self._get_item_path(fi)
        if not path:
            return
        name = fi.get('name', path.split('/')[-1])
        item_type = _t('ITEM_FOLDER') if fi.get('is_dir', False) else _t('ITEM_FILE')
        if not messagebox.askyesno(
                _t('CONFIRM'), _t('DELETE_ITEM_CONFIRM', item_type=item_type, name=name)):
            return
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return

        def do():
            try:
                if fi.get('is_dir', False):
                    self.device.delete_dir(path, recursive=True)
                else:
                    self.device.delete_file(path)
                if not self._destroyed:
                    self.parent.after(0, lambda: (
                        messagebox.showinfo(
                            _t('SUCCESS'), _t('ITEM_DELETED', name=name)),
                        self._refresh_after_mutation()
                    ))
            except Exception as e:
                if not self._destroyed:
                    # A folder may have been partially deleted
                    self.parent.after(0, lambda msg=str(e): (
                        messagebox.showerror(
                            _t('ERROR'), _t('FAILED_DELETE_ITEM', name=name, msg=msg)),
                        self._refresh_after_mutation()
                    ))

        threading.Thread(target=do, daemon=True).start()

    def _run_rename(self, fi: Dict, path: str, new_path: str,
                    old_name: str, new_name: str, item_type: str):
        progress_window = tk.Toplevel(self.parent)
        progress_window.title(_t('RENAMING'))
        progress_window.geometry("400x120")
        progress_window.transient(self.parent)
        progress_window.update_idletasks()
        _grab_set(progress_window)
        progress_window.protocol("WM_DELETE_WINDOW", lambda: None)

        ttk.Label(
            progress_window,
            text=_t('RENAMING_ITEM', item_type=item_type,
                    old_name=old_name, new_name=new_name)
        ).pack(pady=20)

        def rename():
            try:
                if fi.get('is_dir', False):
                    self.device.move_directory(path, new_path)
                else:
                    self.device.move_file(path, new_path)
                if not self._destroyed and progress_window.winfo_exists():
                    progress_window.after(0, lambda: (
                        progress_window.destroy(),
                        messagebox.showinfo(
                            _t('SUCCESS'),
                            (_t('FOLDER_RENAMED') if fi.get('is_dir', False)
                             else _t('FILE_RENAMED'))
                        ),
                        self._refresh_after_mutation()
                    ))
            except Exception as e:
                err = str(e)
                if not self._destroyed and progress_window.winfo_exists():
                    # A failed fallback (copy + delete) may have done part of the work
                    progress_window.after(0, lambda msg=err: (
                        progress_window.destroy(),
                        messagebox.showerror(
                            _t('ERROR'), _t('FAILED_RENAME', item_type=item_type, msg=msg)),
                        self._refresh_after_mutation()
                    ))

        threading.Thread(target=rename, daemon=True).start()


# ---------------------------------------------------------------------------
# CalculatorInfo
# ---------------------------------------------------------------------------

class CalculatorInfo:
    """Display calculator information"""

    def __init__(self, parent, device_manager: DeviceManager,
                 device: NspireDevice, on_backup: Optional[Callable[[], None]] = None,
                 on_restore: Optional[Callable[[], None]] = None):
        self.parent = parent
        self.device_manager = device_manager
        self.device = device
        self._destroyed = False

        self.frame = ttk.LabelFrame(parent, text=_t('CALCULATOR_INFO'))
        self.frame.bind('<Destroy>', self._on_destroy, add='+')

        self.name_label = ttk.Label(self.frame, text=_t('NAME_LABEL'),
                                    font=('Arial', 12, 'bold'))
        self.name_label.pack(pady=5)

        self.version_label = ttk.Label(self.frame, text=_t('OS_VERSION_LABEL'))
        self.version_label.pack(pady=2)

        self.storage_label = ttk.Label(self.frame, text=_t('STORAGE_LABEL'))
        self.storage_label.pack(pady=2)

        self.ram_label = ttk.Label(self.frame, text=_t('RAM_LABEL'))
        self.ram_label.pack(pady=2)

        self.battery_label = ttk.Label(self.frame, text=_t('BATTERY_LABEL'))
        self.battery_label.pack(pady=2)

        buttons = ttk.Frame(self.frame)
        buttons.pack(pady=5)
        self.refresh_btn = ttk.Button(buttons, text=_t('REFRESH'),
                                      command=self.refresh)
        self.refresh_btn.pack(side=tk.LEFT, padx=2)
        self.backup_btn = ttk.Button(buttons, text=_t('BACKUP'),
                                     command=on_backup or (lambda: None))
        self.backup_btn.pack(side=tk.LEFT, padx=2)
        self.restore_btn = ttk.Button(buttons, text=_t('RESTORE'),
                                      command=on_restore or (lambda: None))
        self.restore_btn.pack(side=tk.LEFT, padx=2)

        # self.upload_os_btn = ttk.Button(self.frame, text="Upload OS",
        #                                 command=self.upload_os)
        # self.upload_os_btn.pack(pady=5)
        # self.upload_os_btn.config(state=tk.DISABLED)

        self.info: Optional[Dict] = None
        self.refresh()

    def _on_destroy(self, event):
        if event.widget is self.frame:
            self._destroyed = True

    def refresh(self):
        if self._destroyed:
            return
        if not self.device or not self.device.is_open:
            self.name_label.config(text=_t('NAME_NOT_CONNECTED'))
            return

        def load_info():
            try:
                info = self.device.get_info()
                self.info = info
                if not self._destroyed:
                    self.parent.after(0, self._update_info)
            except Exception as e:
                if not self._destroyed:
                    err = str(e)
                    if ("disconnected" not in err.lower()
                            and "timeout" not in err.lower()):
                        self.parent.after(0, lambda msg=err: messagebox.showerror(
                            _t('ERROR'), _t('FAILED_GET_INFO', msg=msg)))

        threading.Thread(target=load_info, daemon=True).start()

    def _update_info(self):
        if self._destroyed:
            return
        try:
            if not self.name_label.winfo_exists():
                self._destroyed = True
                return
            if not self.info:
                # try:
                #     self.upload_os_btn.config(state=tk.DISABLED)
                # except tk.TclError:
                #     self._destroyed = True
                return
            try:
                # self.upload_os_btn.config(state=tk.NORMAL)
                name = self.info.get('name', 'Unknown')
                self.name_label.config(text=_t('NAME_VALUE', name=name))
                version = self.info.get('version', {})
                vs = (f"{version.get('major', 0)}.{version.get('minor', 0)}"
                      f".{version.get('patch', 0)}.{version.get('build', 0)}")
                self.version_label.config(text=_t('OS_VERSION_VALUE', version=vs))
                total_s = self.info.get('total_storage', 0)
                free_s = self.info.get('free_storage', 0)
                used_s = total_s - free_s
                self.storage_label.config(
                    text=_t('STORAGE_VALUE',
                            used=self._format_size(used_s),
                            total=self._format_size(total_s))
                )
                total_r = self.info.get('total_ram', 0)
                free_r = self.info.get('free_ram', 0)
                used_r = total_r - free_r
                self.ram_label.config(
                    text=_t('RAM_VALUE',
                            used=self._format_size(used_r),
                            total=self._format_size(total_r))
                )
                self.battery_label.config(text=self._battery_text())
            except tk.TclError:
                self._destroyed = True
        except Exception as e:
            print(f"Error updating info: {e}")

    _BATTERY_TEXT = {'Ok': 'BATTERY_OK', 'Low': 'BATTERY_LOW',
                     'Powered': 'BATTERY_POWERED'}

    def _battery_text(self) -> str:
        """Battery line. The calculator only reports a status (OK, low,
        external power), not a percentage; some models report nothing."""
        status = _t(self._BATTERY_TEXT.get(self.info.get('battery'), 'BATTERY_UNKNOWN'))
        if self.info.get('is_charging'):
            status = _t('BATTERY_CHARGING', status=status)
        return _t('BATTERY_VALUE', status=status)

    def _format_size(self, size: int) -> str:
        return _format_bytes(size)

    # ATTUALMENTE NON USATA (NON TESTATA!)
    def upload_os(self):
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'))
            return
        file_path = filedialog.askopenfilename(
            title=_t('SELECT_OS_FILE'),
            filetypes=[(_t('FILETYPE_OS'), "*.tcc"), (_t('FILETYPE_ALL'), "*.*")]
        )
        if not file_path:
            return
        if not messagebox.askyesno(
                _t('CONFIRM'),
                _t('UPLOAD_OS_CONFIRM')):
            return

        def upload():
            try:
                with open(file_path, 'rb') as f:
                    os_data = f.read()
                self.device.send_os(os_data)
                if not self._destroyed:
                    self.parent.after(0, lambda: (
                        messagebox.showinfo(_t('SUCCESS'), _t('OS_UPLOADED')),
                        self.refresh() if not self._destroyed else None
                    ))
            except Exception as e:
                if not self._destroyed:
                    self.parent.after(0, lambda msg=str(e): messagebox.showerror(
                        _t('ERROR'), _t('FAILED_UPLOAD_OS', msg=msg)))

        threading.Thread(target=upload, daemon=True).start()




# ---------------------------------------------------------------------------
# ScreenshotPanel
# ---------------------------------------------------------------------------

class ScreenSession:
    """Screenshots, live view and recording of the device in use.

    Owned by MainWindow, it outlives the panels (which are rebuilt, e.g.
    when the language changes), so a recording is not interrupted.
    Workers never call Tk: messages for the user are queued and shown by
    the panel from the Tk thread.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self.device: Optional[NspireDevice] = None
        self.live: Optional[LiveView] = None
        self.recorder: Optional[Recorder] = None
        self.last_screen: Optional[Screen] = None
        self.busy = False            # a recording is starting or stopping
        self._messages: List[Tuple[str, str]] = []
        self._lock = threading.Lock()

    def post(self, kind: str, text: str):
        """Queue a message ('info' or 'error') for the Tk thread."""
        with self._lock:
            self._messages.append((kind, text))

    def take_messages(self) -> List[Tuple[str, str]]:
        with self._lock:
            messages, self._messages = self._messages, []
        return messages

    def set_device(self, device: Optional[NspireDevice]):
        """Called when the device in use changes or is reopened."""
        self.stop_all()
        if device is not self.device:
            self.last_screen = None
        self.device = device

    @property
    def live_running(self) -> bool:
        return self.live is not None and self.live.running

    @property
    def recording(self) -> bool:
        return self.recorder is not None and self.recorder.running

    def start_live(self):
        if self.live_running or not self.device:
            return
        self.live = LiveView(self.device.capture_screen)
        self.live.start()

    def latest_frame(self) -> Optional[Screen]:
        return self.live.latest()[1] if self.live else None

    def stop_live(self):
        """Stop the live view (and the recording, which needs it)."""
        if self.recorder is not None:
            self.stop_recording()
        if self.live is not None:
            self.live.stop()

    def start_recording(self, path: str, record_format: Optional[str] = None):
        """Start the live view if needed, then the recorder (worker thread)."""
        settings = self.settings
        record_format = record_format or settings.get('record_format')
        microphone = settings.get('microphone') if settings.get('record_microphone') else None
        self.start_live()
        deadline = time.monotonic() + 15
        while self.latest_frame() is None:
            if not self.live_running or time.monotonic() > deadline:
                raise RecorderError(self.live.error if self.live and self.live.error
                                    else "no image from the calculator")
            time.sleep(0.05)
        recorder = Recorder(path, record_format, self.latest_frame,
                            microphone=microphone,
                            volume_db=settings.get('microphone_volume_db'))
        recorder.start()
        self.recorder = recorder

    def stop_recording(self) -> Optional[str]:
        """Finish the video file; returns an error message or None."""
        recorder, self.recorder = self.recorder, None
        if recorder is None:
            return None
        error = recorder.stop()
        if error:
            self.post('error', _t('RECORDING_ERROR', msg=error, path=recorder.path))
        else:
            self.post('info', _t('RECORDING_SAVED', path=recorder.path))
        return error

    def stop_all(self):
        self.stop_live()


class ChoiceDialog:
    """Modal question with one button per choice (replaced in the tests)."""

    def ask(self, parent, title: str, message: str,
            choices: List[Tuple[str, str]]) -> Optional[str]:
        """Return the key of the chosen button, None if the window is closed."""
        result = {'key': None}
        dlg = tk.Toplevel(parent)
        dlg.title(title)
        dlg.transient(parent.winfo_toplevel())
        dlg.resizable(False, False)
        ttk.Label(dlg, text=message, wraplength=420, justify=tk.LEFT).pack(
            padx=15, pady=(15, 10), anchor=tk.W)
        buttons = ttk.Frame(dlg)
        buttons.pack(padx=10, pady=(0, 12), anchor=tk.E)

        def choose(key):
            result['key'] = key
            dlg.destroy()

        for i, (key, label) in enumerate(choices):
            btn = ttk.Button(buttons, text=label, command=lambda k=key: choose(k))
            btn.pack(side=tk.LEFT, padx=3)
            if i == 0:
                btn.focus_set()
        dlg.protocol("WM_DELETE_WINDOW", dlg.destroy)
        dlg.bind('<Escape>', lambda e: dlg.destroy())
        dlg.update_idletasks()
        top = parent.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - dlg.winfo_reqwidth()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - dlg.winfo_reqheight()) // 3
        dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        _grab_set(dlg)
        dlg.wait_window()
        return result['key']


choice_dialog = ChoiceDialog()

# Characters not allowed in file names (Windows forbids the most)
INVALID_FILE_NAME_CHARS = '\\/:*?"<>|'


def clean_file_name(name: str) -> str:
    """Validate a screenshot base name; raise ValueError(message) if invalid.

    An image extension typed by the user is removed: the format chosen in
    the options decides it.
    """
    name = name.strip()
    root, ext = os.path.splitext(name)
    if ext.lower() in ('.png', '.jpg', '.jpeg'):
        name = root.strip()
    elif name.lower() in ('.png', '.jpg', '.jpeg'):
        name = ''  # only an extension
    if not name:
        raise ValueError(_t('QS_EMPTY_NAME'))
    if any(c in INVALID_FILE_NAME_CHARS for c in name) or name in ('.', '..'):
        raise ValueError(_t('QS_INVALID_NAME', name=name,
                            chars=' '.join(INVALID_FILE_NAME_CHARS)))
    return name


def free_file_name(folder: str, name: str, ext: str) -> str:
    """First "name (n)ext" (n = 2, 3, ...) that does not exist in folder."""
    n = 2
    while os.path.exists(os.path.join(folder, f"{name} ({n}){ext}")):
        n += 1
    return f"{name} ({n}){ext}"


def _checkbutton(parent, text: str, selected: bool, command=None) -> ttk.Checkbutton:
    """A ttk.Checkbutton without a Python tk variable (see the note at the
    top of this module); read it with .instate(['selected'])."""
    cb = ttk.Checkbutton(parent, text=text, command=command)
    cb.state(['!alternate', 'selected' if selected else '!selected'])
    return cb


class ScreenOptionsDialog:
    """Options for screenshots (format, clipboard, quick save) and recording."""

    _FORMAT_LABELS = [('jpg', 'JPG'), ('png', 'PNG')]
    _VIDEO_LABELS = [('mp4', 'MP4'), ('mkv', 'MKV')]

    def __init__(self, parent, settings: Settings):
        self.settings = settings
        self.saved = False
        self.dlg = tk.Toplevel(parent)
        self.dlg.title(_t('SCREEN_OPTIONS_TITLE'))
        self.dlg.transient(parent.winfo_toplevel())
        self.dlg.resizable(False, False)
        self.dlg.protocol("WM_DELETE_WINDOW", self._cancel)
        body = ttk.Frame(self.dlg, padding=10)
        body.pack(fill=tk.BOTH, expand=True)

        # ---- Screenshots -------------------------------------------------
        image = ttk.LabelFrame(body, text=_t('IMAGE_SECTION'), padding=8)
        image.pack(fill=tk.X)
        image.columnconfigure(1, weight=1)
        ttk.Label(image, text=_t('IMAGE_FORMAT')).grid(row=0, column=0, sticky=tk.W)
        self.format_combo = ttk.Combobox(image, state='readonly', width=8,
                                         values=[label for _, label in self._FORMAT_LABELS])
        self.format_combo.current([k for k, _ in self._FORMAT_LABELS].index(
            settings.get('image_format')))
        self.format_combo.grid(row=0, column=1, sticky=tk.W, pady=2)
        self.format_combo.bind('<<ComboboxSelected>>', lambda e: self._update_visibility())

        self.quality_label = ttk.Label(image, text=_t('JPEG_QUALITY'))
        self.quality_scale = ttk.Scale(image, from_=1, to=100, length=220,
                                       command=lambda v: self._show_value(
                                           self.quality_value, 'PERCENT_VALUE', v))
        self.quality_value = ttk.Label(image, width=6)
        self.quality_scale.set(settings.get('jpeg_quality'))
        self.compression_label = ttk.Label(image, text=_t('PNG_COMPRESSION'))
        self.compression_scale = ttk.Scale(image, from_=0, to=9, length=220,
                                           command=lambda v: self._show_value(
                                               self.compression_value,
                                               'PNG_COMPRESSION_VALUE', v))
        self.compression_value = ttk.Label(image)
        self.compression_scale.set(settings.get('png_compression'))
        self._show_value(self.quality_value, 'PERCENT_VALUE', settings.get('jpeg_quality'))
        self._show_value(self.compression_value, 'PNG_COMPRESSION_VALUE',
                         settings.get('png_compression'))
        self.pillow_note = ttk.Label(image, text=_t('JPEG_NEEDS_PILLOW'), foreground='#b00000')

        # ---- After each capture -----------------------------------------
        after = ttk.LabelFrame(body, text=_t('AFTER_CAPTURE'), padding=8)
        after.pack(fill=tk.X, pady=(8, 0))
        self.clipboard_check = _checkbutton(after, _t('COPY_TO_CLIPBOARD'),
                                            settings.get('copy_to_clipboard'))
        self.clipboard_check.pack(anchor=tk.W)
        self.quick_save_check = _checkbutton(after, _t('QUICK_SAVE'),
                                             settings.get('quick_save'),
                                             command=self._update_visibility)
        self.quick_save_check.pack(anchor=tk.W)

        self.quick_frame = ttk.Frame(after)
        self.quick_frame.columnconfigure(1, weight=1)
        ttk.Label(self.quick_frame, text=_t('QS_FOLDER')).grid(row=0, column=0, sticky=tk.W)
        self.folder_entry = ttk.Entry(self.quick_frame, width=40)
        self.folder_entry.insert(0, settings.get('quick_save_folder'))
        self.folder_entry.grid(row=0, column=1, sticky=tk.EW, padx=4, pady=2)
        self.browse_btn = ttk.Button(self.quick_frame, text=_t('BROWSE'),
                                     command=self._browse)
        self.browse_btn.grid(row=0, column=2, pady=2)
        ttk.Label(self.quick_frame, text=_t('QS_NAME')).grid(row=1, column=0, sticky=tk.W)
        self.name_entry = ttk.Entry(self.quick_frame, width=40)
        self.name_entry.insert(0, settings.get('quick_save_name'))
        self.name_entry.grid(row=1, column=1, sticky=tk.EW, padx=4, pady=2)
        self.extension_label = ttk.Label(self.quick_frame, width=5)
        self.extension_label.grid(row=1, column=2, sticky=tk.W)
        ttk.Label(self.quick_frame, text=_t('QS_NAME_HINT'), font=('TkDefaultFont', 8),
                  foreground='#555555').grid(row=2, column=1, columnspan=2, sticky=tk.W)

        # ---- Recording -------------------------------------------------
        record = ttk.LabelFrame(body, text=_t('RECORDING_SECTION'), padding=8)
        record.pack(fill=tk.X, pady=(8, 0))
        record.columnconfigure(1, weight=1)
        ttk.Label(record, text=_t('VIDEO_FORMAT')).grid(row=0, column=0, sticky=tk.W)
        self.video_combo = ttk.Combobox(record, state='readonly', width=8,
                                        values=[label for _, label in self._VIDEO_LABELS])
        self.video_combo.current([k for k, _ in self._VIDEO_LABELS].index(
            settings.get('record_format')))
        self.video_combo.grid(row=0, column=1, sticky=tk.W, pady=2)
        self.mic_check = _checkbutton(record, _t('RECORD_MICROPHONE'),
                                      settings.get('record_microphone'),
                                      command=self._update_visibility)
        self.mic_check.grid(row=1, column=0, columnspan=3, sticky=tk.W, pady=(4, 0))

        self.mic_frame = ttk.Frame(record)
        self.mic_frame.grid(row=2, column=0, columnspan=3, sticky=tk.EW)
        self.mic_frame.columnconfigure(1, weight=1)
        ttk.Label(self.mic_frame, text=_t('MICROPHONE')).grid(row=0, column=0, sticky=tk.W)
        self.mic_combo = ttk.Combobox(self.mic_frame, state='readonly', width=36)
        self.mic_combo.grid(row=0, column=1, sticky=tk.EW, padx=4, pady=2)
        ttk.Button(self.mic_frame, text=_t('REFRESH'),
                   command=self._load_microphones).grid(row=0, column=2, pady=2)
        ttk.Label(self.mic_frame, text=_t('MIC_VOLUME')).grid(row=1, column=0, sticky=tk.W)
        self.volume_scale = ttk.Scale(self.mic_frame, from_=MIC_VOLUME_MIN_DB,
                                      to=MIC_VOLUME_MAX_DB, length=220,
                                      command=lambda v: self._show_value(
                                          self.volume_value, 'VOLUME_VALUE', v))
        self.volume_scale.grid(row=1, column=1, sticky=tk.W, padx=4)
        self.volume_value = ttk.Label(self.mic_frame, width=8)
        self.volume_value.grid(row=1, column=2, sticky=tk.W)
        self.volume_scale.set(settings.get('microphone_volume_db'))
        self._show_value(self.volume_value, 'VOLUME_VALUE',
                         settings.get('microphone_volume_db'))
        self._microphones: List[Tuple[str, str]] = []
        self._load_microphones(selected=settings.get('microphone'))

        # ---- Buttons -----------------------------------------------------
        buttons = ttk.Frame(body)
        buttons.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(buttons, text=_t('OK'), command=self._ok).pack(side=tk.RIGHT, padx=2)
        ttk.Button(buttons, text=_t('CANCEL'), command=self._cancel).pack(side=tk.RIGHT, padx=2)
        self.dlg.bind('<Escape>', lambda e: self._cancel())

        self._update_visibility()

    # -- helpers ---------------------------------------------------------------

    @staticmethod
    def _show_value(label, key, value):
        label.config(text=_t(key, value=int(round(float(value)))))

    def _image_format(self) -> str:
        return self._FORMAT_LABELS[max(self.format_combo.current(), 0)][0]

    def _update_visibility(self):
        jpeg = self._image_format() == 'jpg'
        for widget in (self.quality_label, self.quality_scale, self.quality_value,
                       self.compression_label, self.compression_scale,
                       self.compression_value, self.pillow_note):
            widget.grid_remove()
        if jpeg:
            self.quality_label.grid(row=1, column=0, sticky=tk.W)
            self.quality_scale.grid(row=1, column=1, sticky=tk.W, pady=2)
            self.quality_value.grid(row=1, column=2, sticky=tk.W)
            if not has_jpeg_support():
                self.pillow_note.grid(row=2, column=0, columnspan=3, sticky=tk.W)
        else:
            self.compression_label.grid(row=1, column=0, sticky=tk.W)
            self.compression_scale.grid(row=1, column=1, sticky=tk.W, pady=2)
            self.compression_value.grid(row=1, column=2, sticky=tk.W)
        self.extension_label.config(text=IMAGE_EXTENSIONS[self._image_format()])
        if self.quick_save_check.instate(['selected']):
            self.quick_frame.pack(fill=tk.X, pady=(4, 0))
        else:
            self.quick_frame.pack_forget()
        if self.mic_check.instate(['selected']):
            self.mic_frame.grid()
        else:
            self.mic_frame.grid_remove()

    def _load_microphones(self, selected: Optional[str] = None):
        if selected is None:
            index = self.mic_combo.current()
            selected = self._microphones[index - 1][0] if index > 0 else ''
        self._microphones = list_microphones()
        self.mic_combo['values'] = [_t('MIC_DEFAULT')] + [d for _, d in self._microphones]
        ids = [mic_id for mic_id, _ in self._microphones]
        self.mic_combo.current(ids.index(selected) + 1 if selected in ids else 0)

    def _browse(self):
        current = os.path.expanduser(self.folder_entry.get().strip())
        start = current
        while start and not os.path.isdir(start):
            parent = os.path.dirname(start)
            start = parent if parent != start else ''
        folder = filedialog.askdirectory(parent=self.dlg, title=_t('CHOOSE_FOLDER'),
                                         initialdir=start or os.path.expanduser('~'),
                                         mustexist=False)
        if folder:
            self.folder_entry.delete(0, tk.END)
            self.folder_entry.insert(0, folder)

    # -- result --------------------------------------------------------------------

    def values(self) -> Dict:
        index = self.mic_combo.current()
        return {
            'image_format': self._image_format(),
            'jpeg_quality': int(round(float(self.quality_scale.get()))),
            'png_compression': int(round(float(self.compression_scale.get()))),
            'copy_to_clipboard': self.clipboard_check.instate(['selected']),
            'quick_save': self.quick_save_check.instate(['selected']),
            'quick_save_folder': self.folder_entry.get().strip(),
            'quick_save_name': self.name_entry.get().strip(),
            'record_format': self._VIDEO_LABELS[max(self.video_combo.current(), 0)][0],
            'record_microphone': self.mic_check.instate(['selected']),
            'microphone': self._microphones[index - 1][0] if index > 0 else '',
            'microphone_volume_db': int(round(float(self.volume_scale.get()))),
        }

    def _ok(self):
        values = self.values()
        if values['quick_save']:
            try:
                values['quick_save_name'] = clean_file_name(values['quick_save_name'])
            except ValueError as e:
                messagebox.showerror(_t('ERROR'), str(e), parent=self.dlg)
                return
            if not check_screenshot_folder(values['quick_save_folder'], self.dlg):
                return
        try:
            self.settings.update(values)
            self.settings.save()
        except (OSError, ValueError) as e:
            messagebox.showerror(_t('ERROR'), _t('SETTINGS_SAVE_FAILED', msg=str(e)),
                                 parent=self.dlg)
            return
        self.saved = True
        self.dlg.destroy()

    def _cancel(self):
        self.dlg.destroy()

    def show(self) -> bool:
        """Wait until the dialog is closed; True if the options were saved."""
        _grab_set(self.dlg)
        self.dlg.wait_window()
        return self.saved


def check_screenshot_folder(folder: str, parent) -> bool:
    """Make sure the screenshot folder exists, offering to create it."""
    folder = os.path.expanduser(folder.strip())
    if not folder:
        messagebox.showerror(_t('ERROR'), _t('QS_NO_FOLDER'), parent=parent)
        return False
    if os.path.exists(folder) and not os.path.isdir(folder):
        messagebox.showerror(_t('ERROR'), _t('QS_NOT_A_FOLDER', folder=folder), parent=parent)
        return False
    if not os.path.isdir(folder):
        if not messagebox.askyesno(_t('QS_FOLDER_MISSING_TITLE'),
                                   _t('QS_FOLDER_MISSING', folder=folder), parent=parent):
            return False
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            messagebox.showerror(_t('ERROR'),
                                 _t('QS_FOLDER_CREATE_FAILED', folder=folder, msg=str(e)),
                                 parent=parent)
            return False
    return True


class KeypadView:
    """Draw a calculator keypad (link/keypads.py) on a canvas.

    Flat shapes and colours only: a schematic copy of the layout and
    labels, not a picture of the real keypad.
    """

    def __init__(self, parent, on_press):
        self.on_press = on_press
        self.canvas = tk.Canvas(parent, highlightthickness=0, bd=0, takefocus=0)
        self.keypad: Optional['nspire_keypads.Keypad'] = None
        self._fill: Dict[str, Tuple[int, str]] = {}   # key id → (shape item, colour)
        self._outline: Dict[str, int] = {}

    # -- drawing -----------------------------------------------------------------

    def _colour(self, role: str) -> str:
        theme = self.keypad.theme
        return theme.get(role) or theme.get('key')

    def _text_colour(self, style: str) -> str:
        theme = self.keypad.theme
        return theme.get(f'{style}_text') or theme.get('key_text')

    def _rounded(self, x, y, w, h, r, **kw):
        r = max(1, min(r, w / 2, h / 2))
        points = [x + r, y, x + w - r, y, x + w, y, x + w, y + r, x + w, y + h - r,
                  x + w, y + h, x + w - r, y + h, x + r, y + h, x, y + h, x, y + h - r,
                  x, y + r, x, y]
        return self.canvas.create_polygon(points, smooth=True, **kw)

    def show(self, keypad: 'nspire_keypads.Keypad'):
        c = self.canvas
        c.delete('all')
        self._fill.clear()
        self._outline.clear()
        self.keypad = keypad
        c.config(width=keypad.width, height=keypad.height, bg=keypad.theme['body'])
        for d in keypad.decorations:
            colour = self._colour(d.style)
            if d.shape == 'oval':
                c.create_oval(d.x, d.y, d.x + d.w, d.y + d.h, fill=colour, outline='')
            elif d.shape == 'round':
                self._rounded(d.x, d.y, d.w, d.h, 26, fill=colour, outline='')
            else:
                c.create_rectangle(d.x, d.y, d.x + d.w, d.y + d.h, fill=colour, outline='')
        for note in keypad.notes:
            c.create_text(note.x, note.y, text=note.text, fill=self._colour(note.style),
                          font=('TkDefaultFont', 9))
        for key in keypad.keys:
            self._draw_key(key)

    def _draw_key(self, key: 'nspire_keypads.Key'):
        c = self.canvas
        tag = f'key:{key.id}'
        x, y, w, h = key.x, key.y, key.w, key.h
        line = self.keypad.theme['line']
        if key.shape in ('up', 'down', 'left', 'right'):
            # Arrow of the touchpad: an invisible hit area with a triangle
            fill = self._colour('pad')
            item = c.create_rectangle(x, y, x + w, y + h, fill=fill, outline='', tags=tag)
            cx, cy = x + w / 2, y + h / 2
            a = min(w, h) / 3
            points = {'up': [cx - a, cy + a / 2, cx + a, cy + a / 2, cx, cy - a / 2 - 2],
                      'down': [cx - a, cy - a / 2, cx + a, cy - a / 2, cx, cy + a / 2 + 2],
                      'left': [cx + a / 2, cy - a, cx + a / 2, cy + a, cx - a / 2 - 2, cy],
                      'right': [cx - a / 2, cy - a, cx - a / 2, cy + a, cx + a / 2 + 2, cy]}
            c.create_polygon(points[key.shape], fill=self._colour('pad_text'), tags=tag)
            self._fill[key.id] = (item, fill)
        else:
            fill = self._colour(key.style)
            if key.shape == 'circle':
                item = c.create_oval(x, y, x + w, y + h, fill=fill, outline=line, tags=tag)
            elif key.shape == 'oct':
                points = [v for point in key.polygon() for v in point]
                item = c.create_polygon(points, fill=fill, outline=line, tags=tag)
            else:
                radius = h / 2 if key.shape == 'round' else 6
                item = self._rounded(x, y, w, h, radius, fill=fill, outline=line, tags=tag)
            self._fill[key.id] = (item, fill)
            text = self._text_colour(key.style)
            big = 12 if h >= 40 else 11 if w >= 40 else 10
            if key.sub and key.sub_inside:
                c.create_text(x + w / 2, y + h * 0.3, text=key.sub, tags=tag,
                              fill=self._colour('sub'), font=('TkDefaultFont', 8))
                c.create_text(x + w / 2, y + h * 0.68, text=key.label, fill=text, tags=tag,
                              font=('TkDefaultFont', big, 'bold'))
            else:
                c.create_text(x + w / 2, y + h / 2, text=key.label, fill=text, tags=tag,
                              font=('TkDefaultFont', big, 'bold'))
        if key.sub and not key.sub_inside:
            role = 'sub_top' if y < 172 else 'sub'
            c.create_text(x + w / 2, y - 8, text=key.sub, fill=self._colour(role),
                          font=('TkDefaultFont', 8, 'bold'))
        self._outline[key.id] = c.create_rectangle(x - 2, y - 2, x + w + 2, y + h + 2,
                                                   outline='', width=3, tags=tag)
        c.tag_bind(tag, '<Button-1>', lambda e, k=key: self.on_press(k))
        c.tag_bind(tag, '<Enter>', lambda e: c.config(cursor='hand2'))
        c.tag_bind(tag, '<Leave>', lambda e: c.config(cursor=''))

    # -- feedback ------------------------------------------------------------------

    def flash(self, key_id: str):
        """Show a key as pressed for a moment."""
        item, fill = self._fill.get(key_id, (None, None))
        if item is None:
            return
        self.canvas.itemconfig(item, fill=self.keypad.theme['pressed'])
        self.canvas.after(140, lambda: self._restore(item, fill))

    def _restore(self, item, fill):
        try:
            self.canvas.itemconfig(item, fill=fill)
        except tk.TclError:
            pass

    def set_active(self, states: Dict[str, bool]):
        """Outline the modifier keys that are on (ctrl, shift)."""
        if self.keypad is None:
            return
        for key in self.keypad.keys:
            if key.action in (nspire_keypads.CTRL, nspire_keypads.SHIFT):
                on = states.get(key.action, False)
                self.canvas.itemconfig(self._outline[key.id],
                                       outline=self.keypad.theme['active'] if on else '')


class RemoteControlWindow:
    """Remote control: live screen plus a virtual keypad.

    Keys clicked on the keypad or typed on the computer keyboard are
    pressed on the calculator (USB service 0x4042).  The calculator only
    knows keys, not positions: clicking the screen image cannot touch a
    point of the calculator screen.
    """

    SCALE = 2          # the 320×240 screen shown at 640×480
    POLL_MS = 100

    def __init__(self, parent, session: 'ScreenSession', info_provider=None,
                 controls: Optional['ScreenshotPanel'] = None):
        self.session = session
        self.controls = controls   # the main window's screenshot/recording logic
        self._photo: Optional[tk.PhotoImage] = None
        self._shown_frame = None
        self._destroyed = False
        self.shift = False
        self.ctrl = False
        self.caps = False
        self.model = ''
        self.sender = KeySender(self._send)
        self.started_live = False

        self.win = tk.Toplevel(parent)
        # Hidden until built and placed: shown at once at its final size
        self.win.withdraw()
        self.win.title(_t('REMOTE_TITLE'))
        self.win.resizable(False, False)
        self.win.bind('<Destroy>', self._on_destroy, add='+')
        self.win.bind('<KeyPress>', self._on_key)
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        body = ttk.Frame(self.win, padding=8)
        body.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(body)
        left.pack(side=tk.LEFT, anchor=tk.N)
        # A box of the screen size in pixels (the width and height of a Label
        # with text count characters and lines, not pixels)
        screen_box = tk.Frame(left, width=320 * self.SCALE, height=240 * self.SCALE,
                              bg='#202020')
        screen_box.pack_propagate(False)
        screen_box.pack()
        self.screen = tk.Label(screen_box, bg='#202020', fg='#dddddd', borderwidth=0,
                               text=_t('REMOTE_WAITING'), takefocus=0)
        self.screen.pack(fill=tk.BOTH, expand=True)
        # The calculator has no pointer position: a click only gives focus
        self.screen.bind('<Button-1>', lambda e: self.win.focus_set())
        # Same screenshot and recording buttons as the main window
        buttons = ttk.Frame(left)
        buttons.pack(anchor=tk.W, pady=(6, 0))
        self.capture_btn = ttk.Button(buttons, text=_t('TAKE_SCREENSHOT'), takefocus=0,
                                      command=self.capture)
        self.capture_btn.pack(side=tk.LEFT)
        self.save_btn = ttk.Button(buttons, text=_t('SAVE'), takefocus=0,
                                   command=self.save)
        self.save_btn.pack(side=tk.LEFT, padx=(4, 0))
        self.record_btn = ttk.Button(buttons, text=_t('RECORD_START'), takefocus=0,
                                     command=self.toggle_recording)
        self.record_btn.pack(side=tk.LEFT, padx=(4, 0))
        self.options_btn = ttk.Button(buttons, text=_t('SCREEN_OPTIONS'), takefocus=0,
                                      command=self.open_options)
        self.options_btn.pack(side=tk.LEFT, padx=(4, 0))
        self.record_status = ttk.Label(buttons, text='', foreground='#b00000')
        self.record_status.pack(side=tk.LEFT, padx=(8, 0))
        if controls is None:
            for button in (self.capture_btn, self.record_btn, self.save_btn,
                           self.options_btn):
                button.config(state=tk.DISABLED)
        ttk.Label(left, text=_t('REMOTE_HINT'), wraplength=320 * self.SCALE,
                  justify=tk.LEFT).pack(anchor=tk.W, pady=(6, 0))
        self.status = ttk.Label(left, text='', wraplength=320 * self.SCALE,
                                justify=tk.LEFT, foreground='#1a4d8f')
        self.status.pack(anchor=tk.W, pady=(2, 0))

        right = ttk.Frame(body)
        right.pack(side=tk.LEFT, anchor=tk.N, padx=(10, 0))
        chooser = ttk.Frame(right)
        chooser.pack(anchor=tk.W, pady=(0, 4))
        ttk.Label(chooser, text=_t('REMOTE_KEYPAD')).pack(side=tk.LEFT)
        self._model_ids = list(nspire_keypads.KEYPADS)
        self.model_combo = ttk.Combobox(
            chooser, state='readonly', width=24,
            values=[nspire_keypads.KEYPAD_NAMES[m] for m in self._model_ids])
        self.model_combo.pack(side=tk.LEFT, padx=4)
        self.model_combo.bind('<<ComboboxSelected>>', self._on_model_selected)
        self.model_combo.bind('<KeyPress>', lambda e: None)  # keep its own keys
        self.keypad_view = KeypadView(right, self.press_key)
        self.keypad_view.canvas.pack(anchor=tk.W)
        self.set_model(nspire_keypads.detect_model(*self._model_info(info_provider)))

        if not session.live_running:
            if session.device is not None and session.device.is_open:
                session.start_live()
                self.started_live = True
            else:
                self._set_status(_t('REMOTE_NOT_CONNECTED'), error=True)
        self._place(parent)
        self.win.deiconify()
        self.win.focus_force()
        self._poll()

    def _place(self, parent):
        """Put the window over the main window, inside the screen."""
        win = self.win
        win.update_idletasks()
        width, height = win.winfo_reqwidth(), win.winfo_reqheight()
        main = parent.winfo_toplevel()
        x = main.winfo_rootx() + (main.winfo_width() - width) // 2
        y = main.winfo_rooty() + (main.winfo_height() - height) // 3
        x = max(0, min(x, win.winfo_screenwidth() - width))
        y = max(0, min(y, win.winfo_screenheight() - height - 40))
        win.geometry(f'+{x}+{y}')

    # -- keypad -----------------------------------------------------------------

    def _model_info(self, info_provider):
        """(calculator info, is CX II) of the device in use, without USB I/O."""
        info = None
        if info_provider is not None:
            try:
                info = info_provider()
            except Exception:
                info = None
        device = self.session.device
        usb_dev = getattr(device, 'device', None)
        is_cx_ii = getattr(usb_dev, 'idProduct', None) == PID_CX2
        return info, is_cx_ii

    def set_model(self, model_id: str):
        """Show the keypad of a calculator model."""
        self.model = model_id
        self.keypad = nspire_keypads.keypad(model_id)
        self.model_combo.current(self._model_ids.index(model_id))
        self.keypad_view.show(self.keypad)
        self._update_modifiers()

    def _on_model_selected(self, event=None):
        self.set_model(self._model_ids[self.model_combo.current()])
        self.win.focus_set()

    def _update_modifiers(self):
        self.keypad_view.set_active({
            'ctrl': self.ctrl, 'shift': self.shift or self.caps})
        mods = [name for name, on in (('ctrl', self.ctrl), ('shift', self.shift),
                                      ('CAPS', self.caps)) if on]
        if mods:
            self._set_status(_t('REMOTE_MODIFIERS', mods=' + '.join(mods)))

    def press(self, key_id: str):
        """Press a key of the keypad shown, by its id (see link/keypads.py)."""
        self.press_key(self.keypad.key(key_id))

    def press_key(self, key: 'nspire_keypads.Key'):
        """A key of the drawn keypad: modifiers toggle, other keys are pressed."""
        K = nspire_keypads
        if key.action == K.SHIFT:
            if self.ctrl:                     # ctrl + shift = CAPS
                self.caps = not self.caps
                self.ctrl = False
                if not self.caps:
                    self._set_status('')
            else:
                self.shift = not self.shift
            self._update_modifiers()
            return
        if key.action == K.CTRL:
            self.ctrl = not self.ctrl
            self._update_modifiers()
            return
        label = key.sub if self.ctrl and key.sub else key.label
        if self.ctrl:
            action, shift = key.ctrl, False
            label = 'ctrl ' + (key.sub or key.label)
        else:
            action = key.action
            letter = isinstance(action, str) and len(action) == 1 and action.isalpha()
            shift = self.shift or (self.caps and letter)
        self.ctrl = self.shift = False
        self._update_modifiers()
        if action == K.OFF:
            self._set_status(_t('REMOTE_OFF_BLOCKED'), error=True)
            return
        names = action if isinstance(action, tuple) else (action,)
        codes = [nspire_keys.key_code(n, shift=shift) if len(names) == 1
                 else nspire_keys.sendable(n) for n in names if n]
        if not names[0] or None in codes or not codes:
            self._set_status(_t('REMOTE_NO_CODE', name=label), error=True)
            return
        self.keypad_view.flash(key.id)
        for code in codes:
            self._queue(code, label)

    def _on_key(self, event):
        """A key of the computer keyboard."""
        if event.keysym in ('Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L',
                            'Alt_R', 'Caps_Lock', 'Super_L', 'Super_R', 'ISO_Level3_Shift'):
            return 'break'
        shift = bool(event.state & 0x1) or self.shift
        ctrl = bool(event.state & 0x4) or self.ctrl
        code = nspire_keys.keyboard_code(event.keysym, event.char, shift=shift, ctrl=ctrl)
        typed = event.char if event.char and event.char.isprintable() else ''
        if code is None:
            if typed:  # other keys (F1, Page Up...) are ignored silently
                self._set_status(_t('REMOTE_NO_SUCH_KEY', name=typed), error=True)
            return 'break'
        self.shift = self.ctrl = False
        self._update_modifiers()
        self._queue(code, typed or event.keysym)
        return 'break'

    def _queue(self, code: int, label: str):
        device = self.session.device
        if device is None or not device.is_open:
            self._set_status(_t('REMOTE_NOT_CONNECTED'), error=True)
            return
        self.sender.press(code)
        self._set_status(_t('REMOTE_PRESSED', name=label))

    def _send(self, code: int):
        """Worker thread: press the key on the device in use."""
        device = self.session.device
        if device is None:
            raise NoDeviceError(_t('REMOTE_NOT_CONNECTED'))
        device.send_key(code)

    # -- screenshot and recording ---------------------------------------------------

    def capture(self):
        if self.controls is not None:
            self.controls.capture(parent=self.win)
            self._update_buttons()
        self.win.focus_set()

    def toggle_recording(self):
        if self.controls is not None:
            self.controls.toggle_recording(parent=self.win)
            self._update_buttons()
        self.win.focus_set()

    def save(self):
        if self.controls is not None:
            self.controls.save(parent=self.win)
        self.win.focus_set()

    def open_options(self):
        if self.controls is not None:
            self.controls.open_options(parent=self.win)
        try:
            self.win.focus_set()
        except tk.TclError:
            pass

    def _update_buttons(self):
        controls, session = self.controls, self.session
        if controls is None:
            return
        capturing = controls.capturing
        self.capture_btn.config(
            text=_t('CAPTURING_SCREENSHOT') if capturing else _t('TAKE_SCREENSHOT'),
            state=tk.DISABLED if capturing else tk.NORMAL)
        self.save_btn.config(state=tk.NORMAL if session.last_screen is not None
                             else tk.DISABLED)
        self.record_btn.config(
            text=_t('RECORD_STOP') if session.recording else _t('RECORD_START'),
            state=tk.DISABLED if session.busy else tk.NORMAL)
        if session.recording and session.recorder is not None:
            elapsed = int(session.recorder.elapsed)
            self.record_status.config(text=f"● REC {elapsed // 60:02d}:{elapsed % 60:02d}")
        else:
            self.record_status.config(text='')

    # -- display ---------------------------------------------------------------

    def _set_status(self, text: str, error: bool = False):
        self.status.config(text=text, foreground='#b00000' if error else '#1a4d8f')

    def _poll(self):
        if self._destroyed:
            return
        try:
            live = self.session.live
            if live is not None:
                frame_id, screen = live.latest()
                if screen is not None and frame_id != self._shown_frame:
                    self._shown_frame = frame_id
                    photo = tk.PhotoImage(master=self.win, data=screen.to_ppm(), format='ppm')
                    if self.SCALE != 1:
                        photo = photo.zoom(self.SCALE)
                    self.screen.config(image=photo, text='')
                    self._photo = photo
                if live.error and not live.running:
                    self._set_status(_t('LIVE_STOPPED', msg=live.error), error=True)
            for error in self.sender.take_errors():
                self._set_status(_t('REMOTE_KEY_FAILED', msg=error), error=True)
            self._update_buttons()
            self.win.after(self.POLL_MS, self._poll)
        except tk.TclError:
            self._destroyed = True

    # -- closing ------------------------------------------------------------------

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def _on_destroy(self, event):
        if event.widget is not self.win:
            return
        self._destroyed = True
        self._photo = None  # released in the Tk thread (see the top of this module)
        self.sender.stop(timeout=0)
        session = self.session
        if self.started_live and not session.recording and session.live_running:
            # Stopping waits for the frame in transfer: not in the Tk thread
            threading.Thread(target=session.stop_live, daemon=True).start()


class ScreenshotPanel:
    """Screenshot, live view and recording controls with a preview."""

    POLL_MS = 100

    def __init__(self, parent, session: ScreenSession, info_provider=None):
        self.session = session
        self.info_provider = info_provider   # calculator info, for the remote keypad
        self.device = session.device
        self._photo: Optional[tk.PhotoImage] = None
        self._shown_frame = None
        self._capturing = False
        self._destroyed = False
        self.frame = ttk.LabelFrame(parent, text=_t('SCREENSHOT'))
        self.frame.bind('<Destroy>', self._on_destroy, add='+')

        row1 = ttk.Frame(self.frame)
        row1.pack(padx=5, pady=(5, 2))
        self.capture_btn = ttk.Button(row1, text=_t('TAKE_SCREENSHOT'), command=self.capture)
        self.capture_btn.pack(side=tk.LEFT, padx=2)
        self.save_btn = ttk.Button(row1, text=_t('SAVE'), command=self.save, state=tk.DISABLED)
        self.save_btn.pack(side=tk.LEFT, padx=2)
        self.options_btn = ttk.Button(row1, text=_t('SCREEN_OPTIONS'), command=self.open_options)
        self.options_btn.pack(side=tk.LEFT, padx=2)

        row2 = ttk.Frame(self.frame)
        row2.pack(padx=5, pady=(0, 2))
        self.live_btn = ttk.Button(row2, text=_t('LIVE_START'), command=self.toggle_live)
        self.live_btn.pack(side=tk.LEFT, padx=2)
        self.record_btn = ttk.Button(row2, text=_t('RECORD_START'), command=self.toggle_recording)
        self.record_btn.pack(side=tk.LEFT, padx=2)
        self.remote_btn = ttk.Button(row2, text=_t('REMOTE_CONTROL'), command=self.open_remote)
        self.remote_btn.pack(side=tk.LEFT, padx=2)
        self.remote: Optional[RemoteControlWindow] = None
        # Window the dialogs of a capture or recording belong to: the remote
        # control window when its buttons were used, else this panel
        self.dialog_parent = None

        self.status_label = ttk.Label(self.frame, text="", font=('TkDefaultFont', 9),
                                      wraplength=320, justify=tk.CENTER)
        self.status_label.pack(padx=5)
        self.preview = ttk.Label(self.frame, anchor=tk.CENTER)

        if session.last_screen is not None:
            self._show_screen(session.last_screen)
        self._update_controls()
        self._poll()

    # -- display ---------------------------------------------------------------

    @property
    def _png(self) -> Optional[bytes]:
        """PNG of the last capture (None before the first one)."""
        screen = self.session.last_screen
        return screen.to_png() if screen is not None else None

    def _on_destroy(self, event):
        if event.widget is not self.frame:
            return
        self._destroyed = True
        # Release the image now, in the Tk thread: see the note at the top
        # of this module about Tk objects and threads.
        self._photo = None

    def _show_screen(self, screen: Screen):
        photo = tk.PhotoImage(master=self.frame, data=screen.to_ppm(), format='ppm')
        self.preview.configure(image=photo)
        if not self.preview.winfo_ismapped():
            self.preview.pack(padx=5, pady=(2, 5))
        self._photo = photo

    def _set_status(self, text: str):
        self.status_label.config(text=text)

    def _update_controls(self):
        session = self.session
        live = session.live_running
        recording = session.recording
        self.live_btn.config(text=_t('LIVE_STOP') if live else _t('LIVE_START'),
                             state=tk.DISABLED if session.busy else tk.NORMAL)
        self.record_btn.config(text=_t('RECORD_STOP') if recording else _t('RECORD_START'),
                               state=tk.DISABLED if session.busy else tk.NORMAL)
        self.capture_btn.config(state=tk.DISABLED if self._capturing else tk.NORMAL)
        self.save_btn.config(state=tk.NORMAL if session.last_screen is not None
                             else tk.DISABLED)

    def _poll(self):
        """Show live frames, status and the messages of the workers."""
        if self._destroyed:
            return
        try:
            session = self.session
            if session.live is not None:
                frame_id, screen = session.live.latest()
                if screen is not None and frame_id != self._shown_frame and session.live_running:
                    self._shown_frame = frame_id
                    self._show_screen(screen)
                if session.live.error and not session.live_running:
                    error, session.live.error = session.live.error, None
                    if session.recorder is not None:
                        threading.Thread(target=session.stop_recording, daemon=True).start()
                    self._set_status("")
                    messagebox.showerror(_t('ERROR'), _t('LIVE_STOPPED', msg=error))
            if session.recording:
                elapsed = int(session.recorder.elapsed)
                self._set_status(_t('RECORDING_STATUS',
                                    time=f"{elapsed // 60:02d}:{elapsed % 60:02d}",
                                    fps=session.live.fps() if session.live else 0))
            elif session.live_running:
                self._set_status(_t('LIVE_STATUS', fps=session.live.fps()))
            self._update_controls()
            for kind, text in session.take_messages():
                if kind == 'error':
                    messagebox.showerror(_t('ERROR'), text)
                else:
                    self._set_status(text.replace('\n', ' '))
                    messagebox.showinfo(_t('SUCCESS'), text)
            self.frame.after(self.POLL_MS, self._poll)
        except tk.TclError:
            self._destroyed = True

    # -- screenshots ----------------------------------------------------------------

    @property
    def _parent(self):
        parent = self.dialog_parent
        try:
            if parent is not None and parent.winfo_exists():
                return parent
        except tk.TclError:
            pass
        return self.frame

    @property
    def capturing(self) -> bool:
        return self._capturing

    def capture(self, parent=None):
        """Take a screenshot; dialogs open over parent (default: this panel)."""
        self.dialog_parent = parent
        session = self.session
        if session.live_running:
            screen = session.latest_frame()
            if screen is not None:
                self._after_capture(screen)
                return
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'), parent=self._parent)
            return

        self._capturing = True
        self.capture_btn.configure(text=_t('CAPTURING_SCREENSHOT'), state=tk.DISABLED)
        result = {}

        def capture_in_background():
            try:
                result['screen'] = self.device.capture_screen()
            except Exception as exc:
                result['error'] = str(exc) or type(exc).__name__

        worker = threading.Thread(target=capture_in_background, daemon=True)
        worker.start()

        def wait():
            if self._destroyed:
                return
            if worker.is_alive():
                self.frame.after(50, wait)
                return
            self._capturing = False
            self.capture_btn.configure(text=_t('TAKE_SCREENSHOT'))
            self._update_controls()
            if 'error' in result:
                messagebox.showerror(_t('ERROR'), _t('SCREENSHOT_FAILED', msg=result['error']),
                                     parent=self._parent)
            else:
                self._after_capture(result['screen'])

        wait()

    def _after_capture(self, screen: Screen):
        """Show the capture, then copy and/or save it as set in the options."""
        session = self.session
        settings = session.settings
        session.last_screen = screen
        try:
            self._show_screen(screen)
        except tk.TclError as exc:
            messagebox.showerror(_t('ERROR'), _t('SCREENSHOT_FAILED', msg=str(exc)),
                                 parent=self._parent)
            return
        self._update_controls()

        copied = False
        if settings.get('copy_to_clipboard'):
            try:
                clipboard.copy_image(screen)
                copied = True
            except clipboard.ClipboardToolMissing as exc:
                messagebox.showwarning(_t('WARNING'), _t('CLIPBOARD_TOOL_MISSING',
                                                         tool=exc.tool, command=exc.command),
                                       parent=self._parent)
            except clipboard.ClipboardError as exc:
                messagebox.showerror(_t('ERROR'), _t('CLIPBOARD_FAILED', msg=str(exc)),
                                     parent=self._parent)
        saved_name = None
        if settings.get('quick_save'):
            saved_name = self.quick_save(screen)
            if saved_name is None:
                self._set_status(_t('SCREENSHOT_NOT_SAVED'))
        if saved_name and copied:
            self._set_status(_t('SAVED_AND_COPIED', name=saved_name))
        elif saved_name:
            self._set_status(_t('SCREENSHOT_SAVED_AS', name=saved_name))
        elif copied:
            self._set_status(_t('COPIED_TO_CLIPBOARD'))

    def _encode(self, screen: Screen, image_format: str) -> Optional[bytes]:
        settings = self.session.settings
        try:
            return screen.encode(image_format, settings.get('jpeg_quality'),
                                 settings.get('png_compression'))
        except (RuntimeError, ValueError) as exc:
            messagebox.showerror(_t('ERROR'), _t('SCREENSHOT_SAVE_FAILED', msg=str(exc)),
                                 parent=self._parent)
            return None

    def quick_save(self, screen: Screen) -> Optional[str]:
        """Save without asking for a name; returns the file name or None."""
        settings = self.session.settings
        try:
            name = clean_file_name(settings.get('quick_save_name'))
        except ValueError as exc:
            messagebox.showerror(_t('ERROR'), str(exc), parent=self._parent)
            return None
        folder = os.path.expanduser(settings.get('quick_save_folder').strip())
        if not check_screenshot_folder(folder, self._parent):
            return None
        image_format = settings.get('image_format')
        ext = IMAGE_EXTENSIONS[image_format]
        file_name = name + ext
        if os.path.exists(os.path.join(folder, file_name)):
            alternative = free_file_name(folder, name, ext)
            choice = choice_dialog.ask(
                self._parent, _t('FILE_EXISTS_TITLE'), _t('FILE_EXISTS', name=file_name),
                [('replace', _t('REPLACE_FILE')),
                 ('keep', _t('KEEP_BOTH', name=alternative)),
                 ('cancel', _t('CANCEL'))])
            if choice == 'keep':
                file_name = alternative
            elif choice != 'replace':
                return None
        data = self._encode(screen, image_format)
        if data is None:
            return None
        try:
            with open(os.path.join(folder, file_name), 'wb') as output:
                output.write(data)
        except OSError as exc:
            messagebox.showerror(_t('ERROR'), _t('SCREENSHOT_SAVE_FAILED', msg=str(exc)),
                                 parent=self._parent)
            return None
        return file_name

    def save(self, parent=None):
        """Save the last capture choosing name and folder."""
        self.dialog_parent = parent
        screen = self.session.last_screen
        if screen is None:
            return
        settings = self.session.settings
        image_format = settings.get('image_format')
        ext = IMAGE_EXTENSIONS[image_format]
        types = [('JPG', '*.jpg *.jpeg'), ('PNG', '*.png')]
        if image_format == 'png':
            types.reverse()
        try:
            initial = clean_file_name(settings.get('quick_save_name')) + ext
        except ValueError:
            initial = 'TI-Nspire' + ext
        initialdir = os.path.expanduser(settings.get('quick_save_folder'))
        path = filedialog.asksaveasfilename(
            parent=self._parent, title=_t('SAVE_SCREENSHOT'), initialfile=initial,
            initialdir=initialdir if os.path.isdir(initialdir) else None,
            defaultextension=ext, filetypes=types,
        )
        if not path:
            return
        chosen = os.path.splitext(path)[1].lower()
        if chosen in ('.jpg', '.jpeg'):
            image_format = 'jpg'
        elif chosen == '.png':
            image_format = 'png'
        data = self._encode(screen, image_format)
        if data is None:
            return
        try:
            with open(path, 'wb') as output:
                output.write(data)
        except OSError as exc:
            messagebox.showerror(_t('ERROR'), _t('SCREENSHOT_SAVE_FAILED', msg=str(exc)),
                                 parent=self._parent)
            return
        self._set_status(_t('SCREENSHOT_SAVED_AS', name=os.path.basename(path)))

    def open_remote(self):
        """Open the remote control window (or bring it to the front)."""
        remote = self.remote
        if remote is not None and not remote._destroyed:
            remote.win.deiconify()
            remote.win.lift()
            remote.win.focus_force()
            return
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'), parent=self.frame)
            return
        self.remote = RemoteControlWindow(self.frame, self.session, self.info_provider,
                                          controls=self)
        self._update_controls()

    def open_options(self, parent=None):
        ScreenOptionsDialog(parent or self.frame, self.session.settings).show()

    # -- live view and recording ------------------------------------------------

    def toggle_live(self):
        session = self.session
        if session.live_running:
            self._run_busy(session.stop_live)
            self._set_status("")
            return
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'), parent=self.frame)
            return
        session.start_live()
        self._update_controls()

    def _run_busy(self, work):
        """Run work() in a worker thread with the live/record buttons disabled."""
        session = self.session
        session.busy = True
        self._update_controls()

        def run():
            try:
                work()
            finally:
                session.busy = False

        threading.Thread(target=run, daemon=True).start()

    def toggle_recording(self, parent=None):
        """Start or stop recording; dialogs open over parent (default: this panel)."""
        self.dialog_parent = parent
        session = self.session
        if session.recording:
            self._run_busy(session.stop_recording)
            return
        if not self.device or not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'), parent=self._parent)
            return
        if ffmpeg_path() is None:
            messagebox.showerror(_t('ERROR'), _t('FFMPEG_MISSING'), parent=self._parent)
            return
        record_format = session.settings.get('record_format')
        types = [(_t('FILETYPE_MP4'), '*.mp4'), (_t('FILETYPE_MKV'), '*.mkv')]
        if record_format == 'mkv':
            types.reverse()
        initialdir = os.path.expanduser(session.settings.get('quick_save_folder'))
        path = filedialog.asksaveasfilename(
            parent=self._parent, title=_t('SAVE_RECORDING_AS'),
            initialfile=time.strftime(f'TI-Nspire-%Y-%m-%d_%H-%M-%S.{record_format}'),
            initialdir=initialdir if os.path.isdir(initialdir) else None,
            defaultextension='.' + record_format, filetypes=types)
        if not path:
            return
        # The extension typed in the dialog decides the format
        chosen = os.path.splitext(path)[1].lower()
        if chosen in ('.mp4', '.mkv'):
            record_format = chosen[1:]
        else:
            path += '.' + record_format

        def start():
            try:
                session.start_recording(path, record_format)
            except FfmpegMissing:
                session.post('error', _t('FFMPEG_MISSING'))
            except Exception as exc:
                session.post('error', _t('RECORDING_FAILED', msg=str(exc)))

        self._run_busy(start)


# ---------------------------------------------------------------------------
# MainWindow
# ---------------------------------------------------------------------------

class MainWindow:
    """Main application window"""

    _LANG_DISPLAY = {
        'en': 'LANG_ENGLISH',
        'it': 'LANG_ITALIAN',
    }

    def __init__(self):
        if HAS_DND:
            self.root = TkinterDnD.Tk()
        else:
            self.root = tk.Tk()
        self.root.title(_t('APP_TITLE'))
        self.root.geometry("1000x760")

        self.device_manager = DeviceManager()
        self.current_device: Optional[NspireDevice] = None
        self.settings = Settings()
        # Screenshots, live view and recording: kept across panel rebuilds
        self.screen_session = ScreenSession(self.settings)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.devices: Dict[Tuple[int, int], DeviceInfo] = {}
        self._lang_codes = list(self._LANG_DISPLAY.keys())

        self._create_ui()
        self._enumerate_devices()
        self.device_manager.start_monitoring(self._on_device_change)
        self.root.after(5000, self._periodic_refresh)

    def _create_ui(self):
        self.root.title(_t('APP_TITLE'))

        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Left panel
        # Leave room for the native 320px screenshot and the panel padding.
        left_panel = ttk.Frame(main_frame, width=350)
        left_panel.pack(side=tk.LEFT, fill=tk.Y, padx=5)
        left_panel.pack_propagate(False)

        lang_frame = ttk.LabelFrame(left_panel, text=_t('LANGUAGE'))
        lang_frame.pack(fill=tk.X, pady=5)
        self.lang_combo = ttk.Combobox(
            lang_frame, state="readonly", width=30,
            values=[_t(v) for v in self._LANG_DISPLAY.values()]
        )
        self.lang_combo.pack(padx=5, pady=5)
        current_idx = self._lang_codes.index(i18n.get_language())
        self.lang_combo.current(current_idx)
        self.lang_combo.bind('<<ComboboxSelected>>', self._on_language_change)

        device_frame = ttk.LabelFrame(left_panel, text=_t('DEVICES'))
        device_frame.pack(fill=tk.X, pady=5)

        self.device_combo = ttk.Combobox(device_frame, state="readonly",
                                         width=30)
        self.device_combo.pack(padx=5, pady=5)
        self.device_combo.bind('<<ComboboxSelected>>', self._on_device_select)
        # Explicit refresh: also reconnects to the device (USB reset)
        self.device_refresh_btn = ttk.Button(
            device_frame, text=_t('REFRESH'),
            command=lambda: self._enumerate_devices(force_reopen=True))
        self.device_refresh_btn.pack(pady=5)

        self.calc_info_frame = ttk.Frame(left_panel)
        self.calc_info_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        # Right panel
        self.file_browser_frame = ttk.Frame(main_frame)
        self.file_browser_frame.pack(side=tk.LEFT, fill=tk.BOTH,
                                     expand=True, padx=5)

        # Status bar
        self.status_bar = ttk.Label(self.root, text=_t('READY'),
                                    relief=tk.SUNKEN)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _on_language_change(self, event=None):
        idx = self.lang_combo.current()
        if idx < 0 or idx >= len(self._lang_codes):
            return
        new_lang = self._lang_codes[idx]
        if new_lang == i18n.get_language():
            return
        i18n.set_language(new_lang)
        self._reload_gui()

    def _reload_gui(self):
        current_path = '/'
        if hasattr(self, 'file_browser') and self.file_browser:
            current_path = self.file_browser.current_path

        for widget in self.root.winfo_children():
            widget.destroy()

        self._create_ui()
        # Keeps the device in use selected, without reopening it
        self._enumerate_devices()

        if (self._device_ui_alive()
                and self.current_device and self.current_device.is_open):
            self.file_browser.current_path = current_path
            self.file_browser._set_path_entry(current_path)
            self.file_browser._update_back_button()
            self.file_browser.refresh()

    def _enumerate_devices(self, select_index: Optional[int] = None,
                           force_reopen: bool = False):
        self.status_bar.config(text=_t('ENUMERATING_DEVICES'))
        devices = self.device_manager.enumerate_devices()
        self.devices = {}
        device_names = []
        for dev_info in devices:
            key = (dev_info.bus_number, dev_info.address)
            self.devices[key] = dev_info
            drivers = _t('DRIVERS_NEEDED') if dev_info.needs_drivers else ''
            name = _t('DEVICE_ENTRY',
                      name=dev_info.name,
                      bus=dev_info.bus_number,
                      addr=dev_info.address,
                      drivers=drivers)
            device_names.append(name)
        self.device_combo['values'] = device_names
        if device_names:
            if select_index is None:
                # Keep the device in use selected when other devices come and go
                keys = list(self.devices.keys())
                current = self.current_device
                current_key = (current.bus_number, current.address) if current else None
                select_index = keys.index(current_key) if current_key in keys else 0
            idx = select_index if select_index < len(device_names) else 0
            self.device_combo.current(idx)
            self.status_bar.config(text=_t('FOUND_DEVICES', count=len(devices)))
            self._on_device_select(force_reopen=force_reopen)
        else:
            if self.current_device:
                # The calculator was unplugged: clear its panels
                self.screen_session.set_device(None)
                self.current_device = None
                self._update_ui()
            self.status_bar.config(text=_t('NO_DEVICES_FOUND'))

    def _device_ui_alive(self) -> bool:
        browser = getattr(self, 'file_browser', None)
        return browser is not None and not browser._destroyed

    def _connected_status(self, dev_info: DeviceInfo) -> str:
        return _t('CONNECTED_TO', name=dev_info.name)

    def _on_device_select(self, event=None, force_reopen: bool = False):
        selection = self.device_combo.current()
        if selection < 0:
            return
        device_list = list(self.devices.values())
        if selection >= len(device_list):
            return
        dev_info = device_list[selection]
        device = self.device_manager.get_device(
            dev_info.bus_number, dev_info.address)
        if (device is not None and device is self.current_device
                and device.is_open and not force_reopen
                and self._device_ui_alive()):
            # Already connected to this device: reopening it would reset the
            # calculator's USB link and rebuild the UI for nothing
            self.status_bar.config(text=self._connected_status(dev_info))
            return
        if device is not self.current_device or force_reopen:
            # Stop the live view first: it would reopen the device
            self.screen_session.set_device(device)
        if self.current_device and (self.current_device is not device or force_reopen):
            self.current_device.close()
        self.current_device = device
        if not self.current_device:
            self.status_bar.config(text=_t('DEVICE_NOT_FOUND'))
            return
        if dev_info.needs_drivers:
            self.status_bar.config(text=_t('DEVICE_REQUIRES_DRIVERS'))
            return
        if self.current_device.open():
            self.status_bar.config(text=self._connected_status(dev_info))
            self._update_ui()
        else:
            self.status_bar.config(text=_t('FAILED_OPEN_DEVICE'))

    def _update_ui(self):
        for widget in self.calc_info_frame.winfo_children():
            widget.destroy()
        for widget in self.file_browser_frame.winfo_children():
            widget.destroy()
        if not self.current_device:
            return
        self.calc_info = CalculatorInfo(
            self.calc_info_frame, self.device_manager, self.current_device,
            on_backup=lambda: self.file_browser.backup_calculator(),
            on_restore=lambda: self.file_browser.restore_backup())
        self.calc_info.frame.pack(fill=tk.X)
        calc_info = self.calc_info
        self.screenshot_panel = ScreenshotPanel(self.calc_info_frame, self.screen_session,
                                                info_provider=lambda: calc_info.info)
        self.screenshot_panel.frame.pack(fill=tk.X, pady=(8, 0))
        self.file_browser = FileBrowser(
            self.file_browser_frame, self.device_manager, self.current_device,
            on_storage_change=self.calc_info.refresh)
        self.file_browser.frame.pack(fill=tk.BOTH, expand=True)
        self.file_browser.refresh()

    def _on_device_change(self, event_type: str, bus: int, addr: int):
        self.root.after(0, self._enumerate_devices)

    def _periodic_refresh(self):
        if not self.current_device or not self.current_device.is_open:
            self._enumerate_devices()
        self.root.after(10000, self._periodic_refresh)

    def _on_close(self):
        # Finish a recording properly instead of leaving a broken video
        try:
            self.screen_session.stop_all()
        finally:
            self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    app = MainWindow()
    app.run()


if __name__ == "__main__":
    main()
