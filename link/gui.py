"""
GUI for TI-Nspire Python Link using tkinter
"""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import os
import threading
from typing import Callable, Optional, List, Dict, Tuple

from .usb_device import (DeviceManager, DeviceInfo, NspireDevice, NoDeviceError,
                         ProtocolTimeoutError, WriteRejectedError, check_local_name)
from .languages import i18n


def _t(key: str, **kwargs) -> str:
    return i18n.tr(key, **kwargs)


# Threads and Tk objects: this module never uses tk.StringVar/DoubleVar and
# releases screenshot images explicitly from the Tk thread. Tk variables and
# images unset themselves in Tcl when destroyed; when they end up in a
# reference cycle (e.g. captured by a progress callback) Python's garbage
# collector may destroy them in a worker thread that is just starting, while
# the Tk thread waits for it in Thread.start(): the two threads then wait for
# each other forever and the whole GUI freezes.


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
            columns=('size',),
            show='tree headings',
            selectmode='extended'
        )
        self.file_list.heading('#0', text=_t('NAME'))
        self.file_list.heading('size', text=_t('SIZE'))
        self.file_list.column('#0', width=350, anchor=tk.W)
        self.file_list.column('size', width=120, anchor=tk.E)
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
        if not path:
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
                        values=(size_str,),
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

    def _make_transfer_window(self, title: str, status_text: str):
        """Modal progress window used by uploads and downloads."""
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

        dest_dir = filedialog.askdirectory(title=_t('SELECT_DOWNLOAD_FOLDER'))
        if not dest_dir:
            return

        items = []
        for fi in saved_selection:
            p = self._get_item_path(fi)
            if p:
                items.append((p, fi))

        self._run_download_items(items, dest_dir)

    def download_folder(self):
        """Backward-compatible shim → delegates to download_selected."""
        self.download_selected()

    def _run_download_items(self, items: List[Tuple[str, Dict]],
                            dest_dir: str):
        """Download a list of (path, file_info) to dest_dir."""
        if not items:
            messagebox.showwarning(_t('WARNING'), _t('NOTHING_TO_DOWNLOAD'))
            return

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
                        _t('SUCCESS'), _t('ITEMS_DOWNLOADED', count=done)),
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
                 device: NspireDevice):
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

        self.refresh_btn = ttk.Button(self.frame, text=_t('REFRESH'),
                                      command=self.refresh)
        self.refresh_btn.pack(pady=5)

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
            except tk.TclError:
                self._destroyed = True
        except Exception as e:
            print(f"Error updating info: {e}")

    def _format_size(self, size: int) -> str:
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"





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

class ScreenshotPanel:
    """Show the current screenshot and save the original capture on demand."""

    def __init__(self, parent, device: NspireDevice, png: Optional[bytes] = None,
                 on_capture: Optional[Callable[[bytes], None]] = None):
        """png: capture to show at once (e.g. after a language change).
        on_capture: called with every new capture."""
        self.device = device
        self._on_capture = on_capture
        self._png: Optional[bytes] = None
        self._photo: Optional[tk.PhotoImage] = None
        self.frame = ttk.LabelFrame(parent, text=_t('SCREENSHOT'))
        self.frame.bind('<Destroy>', self._on_destroy, add='+')
        self._window = self.frame.winfo_toplevel()

        actions = ttk.Frame(self.frame)
        actions.pack(padx=5, pady=5)
        self.capture_btn = ttk.Button(actions, text=_t('TAKE_SCREENSHOT'), command=self.capture)
        self.capture_btn.pack(side=tk.LEFT, padx=2)
        self.save_btn = ttk.Button(actions, text=_t('SAVE'), command=self.save, state=tk.DISABLED)
        self.save_btn.pack(side=tk.LEFT, padx=2)

        self.preview = ttk.Label(self.frame, anchor=tk.CENTER)
        if png is not None:
            try:
                self._show_png(png)
            except tk.TclError:
                pass

    def _on_destroy(self, event):
        if event.widget is not self.frame:
            return
        # Release the image now, in the Tk thread: see the note at the top
        # of this module about Tk objects and threads.
        self._photo = None

    def _show_png(self, png: bytes):
        photo = tk.PhotoImage(master=self.frame, data=png, format='png')
        self.preview.configure(image=photo)
        self.preview.pack(padx=5, pady=(0, 5))
        self._photo = photo
        self._png = png
        self.save_btn.configure(state=tk.NORMAL)

    def capture(self):
        if not self.device.is_open:
            messagebox.showerror(_t('ERROR'), _t('DEVICE_NOT_CONNECTED_MSG'), parent=self.frame)
            return

        self.capture_btn.configure(text=_t('CAPTURING_SCREENSHOT'), state=tk.DISABLED)

        def capture_in_background():
            try:
                png, error = self.device.capture_screenshot(), None
            except Exception as exc:
                png, error = None, str(exc)
            try:
                self._window.after(0, self._show_capture, png, error)
            except (tk.TclError, RuntimeError):
                # The application may close while the USB read is in progress.
                pass

        threading.Thread(target=capture_in_background, daemon=True).start()

    def _show_capture(self, png: Optional[bytes], error: Optional[str]):
        if not self.frame.winfo_exists():
            return
        self.capture_btn.configure(text=_t('TAKE_SCREENSHOT'), state=tk.NORMAL)
        if error is None:
            try:
                self._show_png(png)
                if self._on_capture:
                    self._on_capture(png)
                return
            except tk.TclError as exc:
                error = str(exc)
        messagebox.showerror(_t('ERROR'), _t('SCREENSHOT_FAILED', msg=error), parent=self.frame)

    def save(self):
        png = self._png
        if png is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self.frame, title=_t('SAVE_SCREENSHOT'), initialfile='TI-Nspire.png',
            defaultextension='.png', filetypes=[('PNG', '*.png')],
        )
        if path:
            try:
                with open(path, 'wb') as output:
                    output.write(png)
            except OSError as exc:
                messagebox.showerror(_t('ERROR'), _t('SCREENSHOT_SAVE_FAILED', msg=str(exc)),
                                     parent=self.frame)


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
        self.root.geometry("1000x700")

        self.device_manager = DeviceManager()
        self.current_device: Optional[NspireDevice] = None
        # Last screenshot of the device in use, shown again when the panel is
        # rebuilt (language change)
        self._last_screenshot: Optional[bytes] = None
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
                self.current_device = None
                self._last_screenshot = None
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
        if self.current_device and (self.current_device is not device or force_reopen):
            self.current_device.close()
        if device is not self.current_device:
            self._last_screenshot = None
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
            self.calc_info_frame, self.device_manager, self.current_device)
        self.calc_info.frame.pack(fill=tk.X)
        self.screenshot_panel = ScreenshotPanel(
            self.calc_info_frame, self.current_device, png=self._last_screenshot,
            on_capture=self._remember_screenshot)
        self.screenshot_panel.frame.pack(fill=tk.X, pady=(10, 0))
        self.file_browser = FileBrowser(
            self.file_browser_frame, self.device_manager, self.current_device,
            on_storage_change=self.calc_info.refresh)
        self.file_browser.frame.pack(fill=tk.BOTH, expand=True)
        self.file_browser.refresh()

    def _remember_screenshot(self, png: bytes):
        self._last_screenshot = png

    def _on_device_change(self, event_type: str, bus: int, addr: int):
        self.root.after(0, self._enumerate_devices)

    def _periodic_refresh(self):
        if not self.current_device or not self.current_device.is_open:
            self._enumerate_devices()
        self.root.after(10000, self._periodic_refresh)

    def run(self):
        self.root.mainloop()


def main():
    app = MainWindow()
    app.run()


if __name__ == "__main__":
    main()
