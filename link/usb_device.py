"""
USB Device Management for TI-Nspire calculators
"""
import os
import usb.core
import usb.util
import threading
import time
import zipfile
from typing import Callable, Optional, Dict, Tuple, List
from dataclasses import dataclass

# TI-Nspire USB Vendor ID and Product IDs
from .protocol import (VID, PID, PID_CX2, Handle, ProtocolError as NspireError, NoDeviceError,
                       NotFoundError, WriteRejectedError, ProtocolTimeoutError,
                       Info as NspireInfo, FileInfo as NspireFileInfo)
from .screenshot import Screen

# Comment stored in the backup archives created by this application
BACKUP_COMMENT = b"TI-Nspire Python Link backup"

# System files that must never be read: reading NspireLogs.zip (listed with
# size 0) times out and leaves the calculator unresponsive, until it drops
# off the USB bus.  Names are compared case-insensitively.
PROTECTED_FILES = frozenset({'nspirelogs.zip'})


def is_protected_file(path: str) -> bool:
    """True for calculator system files that must not be read or copied."""
    return path.rstrip('/').rsplit('/', 1)[-1].lower() in PROTECTED_FILES


class OperationCancelled(NspireError):
    """A backup or restore was stopped by the user.

    done: the files completed before stopping (calculator paths)."""

    def __init__(self, done: Optional[List[str]] = None):
        super().__init__("Operation cancelled")
        self.done = list(done or [])


def _check_cancel(cancel: Optional[threading.Event], done: Optional[List[str]] = None):
    if cancel is not None and cancel.is_set():
        raise OperationCancelled(done)


class ProtectedFileError(NspireError):
    """Reading this system file would make the calculator stop responding."""

    def __init__(self, path: str):
        super().__init__(f"{path} is a calculator system file and cannot be read "
                         f"(reading it makes the calculator stop responding)")
        self.path = path


def _normalize_path(path: str) -> str:
    """Return path as an absolute calculator path without duplicate or trailing slashes."""
    return '/' + '/'.join(part for part in path.split('/') if part)


def _join(folder: str, name: str) -> str:
    """Join a calculator folder path and an item name."""
    return f"/{name}" if folder == '/' else f"{folder}/{name}"


def _is_same_or_inside(path: str, folder: str) -> bool:
    """True if path is folder itself or lies inside it.

    The calculator's file system is case-insensitive, so is this check.
    """
    path, folder = path.lower(), folder.lower()
    return path == folder or path.startswith(folder.rstrip('/') + '/')


def numbered_name(name: str, taken, is_dir: bool = False) -> str:
    """Name for a duplicate of `name`: "<stem> (n)<ext>" with the smallest
    n >= 1 not in `taken` (compared case-insensitively, like the calculator
    file system does).  The extension starts at the last dot, unless the dot
    is the first character; folders have no extension."""
    dot = -1 if is_dir else name.rfind('.')
    stem, ext = (name[:dot], name[dot:]) if dot > 0 else (name, '')
    used = {t.lower() for t in taken}
    n = 1
    while f"{stem} ({n}){ext}".lower() in used:
        n += 1
    return f"{stem} ({n}){ext}"


def check_local_name(name: str) -> str:
    """Reject item names that would escape the local destination folder."""
    if (not name or name in ('.', '..') or '/' in name or '\\' in name
            or os.path.isabs(name) or os.path.splitdrive(name)[0]):
        raise NspireError(f"Invalid file name: {name!r}")
    return name


@dataclass
class DeviceInfo:
    """Information about a TI-Nspire calculator"""
    bus_number: int
    address: int
    name: str
    is_cx_ii: bool
    needs_drivers: bool
    info: Optional[Dict] = None


class NspireDevice:
    """Represents a TI-Nspire calculator device"""

    def __init__(self, device: usb.core.Device, bus_number: int, address: int):
        self.device = device
        self.bus_number = bus_number
        self.address = address
        self.handle: Optional[Handle] = None
        self.is_open = False
        # Re-entrant: open() is called while the lock is already held
        self._lock = threading.RLock()

    def open(self) -> bool:
        """Open the device for communication"""
        with self._lock:
            if self.is_open and self.handle:
                return True
            try:
                # Close any existing handle
                if self.handle:
                    try:
                        self.handle.close()
                    except:
                        pass
                    self.handle = None

                # Create communication handle
                self.handle = Handle(self.device)
                self.handle._ensure_open()
                # Complete the handshake now: opening resets the device, which
                # then waits for the reply to its address request. Closing it
                # without that reply made the first operation after the next
                # open hang until the USB timeout.
                self.handle._initialize()
                self.is_open = True
                return True
            except Exception as e:
                print(f"Error opening device: {e}")
                self.handle = None
                self.is_open = False
                return False

    def close(self):
        """Close the device"""
        with self._lock:
            if self.handle:
                try:
                    self.handle.close()
                except:
                    pass
                self.handle = None
            self.is_open = False

    def _get_handle(self) -> Handle:
        """Return the protocol handle, reopening the device if needed.

        Must be called with self._lock held.
        """
        if self.handle and self.handle.broken:
            # The last transfer failed half-way: start a new session (open()
            # resets the USB device) instead of continuing out of step.
            self.close()
        if not self.is_open or not self.handle:
            if not self.open():
                raise NspireError("Device not open")
        return self.handle

    def get_info(self) -> Optional[Dict]:
        """Get calculator information"""
        try:
            with self._lock:
                info = self._get_handle().info()
            return {
                "name": info.name,
                "id": info.id,
                "version": {
                    "major": info.version.major,
                    "minor": info.version.minor,
                    "patch": info.version.patch,
                    "build": info.version.build
                },
                "boot1_version": {
                    "major": info.boot1_version.major,
                    "minor": info.boot1_version.minor,
                    "patch": info.boot1_version.patch,
                    "build": info.boot1_version.build
                },
                "boot2_version": {
                    "major": info.boot2_version.major,
                    "minor": info.boot2_version.minor,
                    "patch": info.boot2_version.patch,
                    "build": info.boot2_version.build
                },
                "hw_type": info.hw_type,
                "clock_speed": info.clock_speed,
                "lcd": {
                    "width": info.lcd.width,
                    "height": info.lcd.height,
                    "bpp": info.lcd.bpp,
                    "sample_mode": info.lcd.sample_mode
                },
                "os_extension": info.os_extension,
                "file_extension": info.file_extension,
                "total_storage": info.total_storage,
                "free_storage": info.free_storage,
                "total_ram": info.total_ram,
                "free_ram": info.free_ram,
                "run_level": info.run_level,
                "battery": info.battery,
                "is_charging": info.is_charging
            }
        except (NspireError, NoDeviceError) as e:
            print(f"Error getting info: {e}")
            # Mark device as disconnected: the next operation reopens it
            self.close()
            return None
        except Exception as e:
            print(f"Error getting info: {e}")
            return None

    def get_device_name(self) -> str:
        """Get the device name"""
        try:
            if self.device:
                # Try to read product string
                return usb.util.get_string(self.device, self.device.iProduct) or "TI-Nspire"
        except:
            pass
        return "TI-Nspire"

    def capture_screenshot(self) -> bytes:
        """Return the connected calculator's screen as a PNG."""
        return self.capture_screen().to_png()

    def capture_screen(self) -> Screen:
        """Return the connected calculator's screen pixels."""
        try:
            with self._lock:
                return self._get_handle().capture_screen()
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Screenshot failed: {e}")

    def send_key(self, code: int):
        """Press a key on the calculator (codes in link/keys.py)."""
        try:
            with self._lock:
                self._get_handle().send_key(code)
        except (NoDeviceError, NspireError, ValueError):
            raise
        except Exception as e:
            raise NspireError(f"Key press failed: {e}")

    def move_pointer(self, x: int, y: int):
        """Move the touchpad pointer to a point of the screen (x 0-319, y 0-239)."""
        try:
            with self._lock:
                self._get_handle().move_pointer(x, y)
        except (NoDeviceError, NspireError, ValueError):
            raise
        except Exception as e:
            raise NspireError(f"Pointer move failed: {e}")

    def click(self, x: int, y: int):
        """Click (press and release OK) at a point of the screen, without
        moving the pointer first (x 0-319, y 0-239)."""
        try:
            with self._lock:
                self._get_handle().click(x, y)
        except (NoDeviceError, NspireError, ValueError):
            raise
        except Exception as e:
            raise NspireError(f"Click failed: {e}")

    def list_dir(self, path: str) -> List[Dict]:
        """List directory contents"""
        path = _normalize_path(path)

        try:
            with self._lock:
                files = self._get_handle().list_dir(path)
            return [{
                "path": _join(path, f.name),
                "name": f.name,
                "is_dir": f.is_dir,
                "date": f.date,
                "size": f.size
            } for f in files]
        except (NspireError, NoDeviceError):
            raise
        except Exception as e:
            raise NspireError(f"List directory failed: {e}")

    def exists(self, path: str) -> bool:
        """Return True if path exists on the calculator (case-insensitive)."""
        try:
            with self._lock:
                self._get_handle().attr(_normalize_path(path))
            return True
        except NotFoundError:
            return False
        except (NspireError, NoDeviceError):
            raise
        except Exception as e:
            raise NspireError(f"Get attributes failed: {e}")

    def get_file_size(self, path: str) -> int:
        """Get file size from the calculator's file attributes."""
        try:
            with self._lock:
                return self._get_handle().attr(path).size
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Get file size failed: {e}")

    def read_file(self, path: str, progress_callback=None) -> bytes:
        """Read a file from the calculator"""
        if is_protected_file(path):
            raise ProtectedFileError(_normalize_path(path))
        try:
            with self._lock:
                return self._get_handle().read_file(path, progress_callback)
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Read file failed: {e}")

    def write_file(self, path: str, data: bytes, progress_callback=None):
        """Write a file to the calculator (an existing file is overwritten)"""
        try:
            with self._lock:
                self._get_handle().write_file(path, data, progress_callback)
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Write file failed: {e}")

    def delete_file(self, path: str):
        """Delete a file from the calculator"""
        try:
            with self._lock:
                self._get_handle().delete_file(path)
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Delete file failed: {e}")

    def delete_dir(self, path: str, recursive: bool = True):
        """Delete a directory from the calculator"""
        path = _normalize_path(path)
        if path == '/':
            raise NspireError("The root directory cannot be deleted")

        if recursive:
            try:
                contents = self.list_dir(path)
            except NotFoundError:
                return

            for item in contents:
                if not item['is_dir']:
                    self.delete_file(item['path'])

            for item in contents:
                if item['is_dir']:
                    self.delete_dir(item['path'], recursive=True)

        with self._lock:
            self._get_handle().delete_dir(path)

    def _ensure_dir(self, path: str):
        """Create a directory unless it already exists."""
        try:
            with self._lock:
                info = self._get_handle().attr(path)
        except NotFoundError:
            self.create_dir(path)
            return
        if not info.is_dir:
            raise NspireError(f"Cannot create folder {path}: a file with the same name exists")

    def upload_directory(self, local_dir: str, remote_base_path: str, progress_callback=None) -> List[str]:
        """Upload a directory recursively to the calculator

        The contents of local_dir are written into remote_base_path, which is
        created if needed. Existing files with the same name are overwritten.
        Files that the calculator refuses to store (it only accepts .tns
        files) are skipped.

        Args:
            local_dir: Local directory path to upload
            remote_base_path: Path on calculator where the contents are uploaded
            progress_callback: Optional callback(current_file, file_num, total_files, bytes_uploaded, total_bytes)

        Returns:
            Local paths of the files skipped because the calculator rejected them
        """
        if not os.path.isdir(local_dir):
            raise NspireError(f"Not a directory: {local_dir}")
        remote_base_path = _normalize_path(remote_base_path)

        # Collect all files and directories. os.walk visits parents before
        # children, so creating the directories in this order is safe.
        dirs_to_create = [remote_base_path] if remote_base_path != '/' else []
        files_to_upload = []
        total_size = 0

        for root, dirs, files in os.walk(local_dir):
            rel_path = os.path.relpath(root, local_dir)
            parts = [] if rel_path == '.' else rel_path.split(os.sep)
            remote_dir = _normalize_path('/'.join([remote_base_path] + parts))

            for dir_name in dirs:
                dirs_to_create.append(_join(remote_dir, dir_name))

            for file_name in files:
                local_file_path = os.path.join(root, file_name)
                try:
                    # Skip broken symlinks, sockets, files deleted meanwhile...
                    if not os.path.isfile(local_file_path):
                        continue
                    file_size = os.path.getsize(local_file_path)
                except OSError:
                    continue
                total_size += file_size
                files_to_upload.append((local_file_path, _join(remote_dir, file_name), file_size))

        for dir_path in dirs_to_create:
            # Uploading into an existing tree is fine
            self._ensure_dir(dir_path)

        # Upload all files
        skipped = []
        total_uploaded = 0
        total_files = len(files_to_upload)

        for idx, (local_file_path, remote_file_path, file_size) in enumerate(files_to_upload):
            if progress_callback:
                progress_callback(remote_file_path, idx + 1, total_files, total_uploaded, total_size)

            with open(local_file_path, 'rb') as f:
                data = f.read()

            # Bytes uploaded with the previous files
            bytes_from_previous = total_uploaded

            def file_progress(bytes_written):
                # bytes_written is for current file only, add bytes from previous files
                if progress_callback:
                    progress_callback(remote_file_path, idx + 1, total_files,
                                      bytes_from_previous + bytes_written, total_size)

            try:
                self.write_file(remote_file_path, data, progress_callback=file_progress)
            except WriteRejectedError:
                skipped.append(local_file_path)
            total_uploaded += file_size

        return skipped

    def download_directory(self, remote_dir: str, local_base_dir: str,
                           progress_callback=None) -> List[str]:
        """Download a directory recursively from the calculator

        Args:
            remote_dir: Directory path on calculator to download
            local_base_dir: Local directory where to save the downloaded files
            progress_callback: Optional callback(current_file, file_num, total_files, bytes_downloaded, total_bytes)

        Returns:
            The protected system files that were not downloaded
        """
        # Collect all files and directories first: a listing error aborts
        # the download instead of silently skipping part of the tree.
        files_to_download = []
        skipped: List[str] = []
        dirs_to_create = [local_base_dir]
        total_size = 0

        def collect_files(path: str, local_path: str):
            """Recursively collect files and directories"""
            nonlocal total_size
            for item in self.list_dir(path):
                local_item_path = os.path.join(local_path, check_local_name(item['name']))
                if item['is_dir']:
                    dirs_to_create.append(local_item_path)
                    collect_files(item['path'], local_item_path)
                elif is_protected_file(item['path']):
                    skipped.append(item['path'])
                else:
                    total_size += item['size']
                    files_to_download.append((item['path'], local_item_path, item['size']))

        collect_files(_normalize_path(remote_dir), local_base_dir)

        # Create all directories
        for dir_path in dirs_to_create:
            os.makedirs(dir_path, exist_ok=True)

        # Download all files
        total_downloaded = 0
        total_files = len(files_to_download)

        for idx, (remote_file_path, local_file_path, file_size) in enumerate(files_to_download):
            if progress_callback:
                progress_callback(remote_file_path, idx + 1, total_files, total_downloaded, total_size)

            # Bytes downloaded with the previous files
            bytes_from_previous = total_downloaded

            def file_progress(bytes_read):
                # bytes_read is for current file only, add bytes from previous files
                if progress_callback:
                    progress_callback(remote_file_path, idx + 1, total_files,
                                      bytes_from_previous + bytes_read, total_size)

            data = self.read_file(remote_file_path, progress_callback=file_progress)

            with open(local_file_path, 'wb') as f:
                f.write(data)

            total_downloaded += len(data)

        return skipped

    # -----------------------------------------------------------------------
    # Backup and restore
    # -----------------------------------------------------------------------

    def _collect_tree(self, root: str, cancel: Optional[threading.Event] = None
                      ) -> Tuple[List[str], List[Tuple[str, int]]]:
        """Return (folders, [(file, size)]) below root, as paths relative to it.

        Parents always come before their children.
        """
        folders: List[str] = []
        files: List[Tuple[str, int]] = []

        def walk(path: str, rel: str):
            _check_cancel(cancel)
            for item in self.list_dir(path):
                name = check_local_name(item['name'])
                item_rel = f"{rel}/{name}" if rel else name
                if item['is_dir']:
                    folders.append(item_rel)
                    walk(item['path'], item_rel)
                else:
                    files.append((item_rel, item['size']))

        walk(_normalize_path(root), "")
        return folders, files

    def backup_to_zip(self, zip_path: str, remote_root: str = "/",
                      progress_callback: Optional[Callable[[str, int, int, int, int], None]] = None,
                      cancel: Optional[threading.Event] = None) -> Dict[str, int]:
        """Save every file and folder below remote_root into a ZIP archive.

        The archive is written to a temporary file that replaces zip_path
        only when the backup is complete, so a failed backup never leaves a
        truncated archive behind.

        Args:
            progress_callback: callback(current_path, file_num, total_files,
                bytes_done, total_bytes)
            cancel: when set, the backup stops before the next file and
                raises OperationCancelled; nothing is left on the computer
                (the file being read is finished first: stopping in the
                middle of a transfer would leave the USB link out of step).

        Only .tns files are saved: they are the only files the calculator
        accepts back, and reading some of the others (the system file
        NspireLogs.zip) makes the calculator stop answering.

        Returns:
            {"files": n, "folders": n, "bytes": n, "skipped": [paths]}
        """
        remote_root = _normalize_path(remote_root)
        folders, all_files = self._collect_tree(remote_root, cancel)
        files = [(rel, size) for rel, size in all_files if rel.lower().endswith('.tns')]
        skipped = [_join(remote_root, rel) for rel, _ in all_files
                   if not rel.lower().endswith('.tns')]
        total_bytes = sum(size for _, size in files)

        tmp_path = zip_path + ".part"
        done_bytes = 0
        try:
            with zipfile.ZipFile(tmp_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                archive.comment = BACKUP_COMMENT
                for folder in folders:
                    archive.writestr(folder + '/', b'')
                for num, (rel, size) in enumerate(files, 1):
                    _check_cancel(cancel)
                    remote = _join(remote_root, rel)
                    base = done_bytes
                    if progress_callback:
                        progress_callback(remote, num, len(files), base, total_bytes)

                    def file_progress(read, remote=remote, num=num, base=base):
                        if progress_callback:
                            progress_callback(remote, num, len(files), base + read, total_bytes)

                    data = self.read_file(remote, progress_callback=file_progress)
                    archive.writestr(rel, data)
                    done_bytes += len(data)
            _check_cancel(cancel)
            os.replace(tmp_path, zip_path)
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise
        return {"files": len(files), "folders": len(folders), "bytes": done_bytes,
                "skipped": skipped}

    @staticmethod
    def inspect_backup(zip_path: str) -> Dict:
        """Check a backup archive and describe its contents.

        Raises NspireError when the file is not a valid archive or contains
        names that would be unsafe on the calculator (e.g. "..").

        Returns:
            {"folders": [rel...], "files": [(rel, size)...], "bytes": n}
            with parents listed before their children.
        """
        try:
            archive = zipfile.ZipFile(zip_path)
        except (OSError, zipfile.BadZipFile) as e:
            raise NspireError(f"Not a valid backup archive: {e}")
        folders: List[str] = []
        files: List[Tuple[str, int]] = []
        with archive:
            for entry in archive.infolist():
                parts = [p for p in entry.filename.replace('\\', '/').split('/') if p]
                if not parts:
                    continue
                for part in parts:
                    check_local_name(part)
                rel = '/'.join(parts)
                # Folders implied by the file paths, also when not stored
                for depth in range(1, len(parts) if not entry.is_dir() else len(parts) + 1):
                    folder = '/'.join(parts[:depth])
                    if folder not in folders:
                        folders.append(folder)
                if not entry.is_dir():
                    files.append((rel, entry.file_size))
        folders.sort(key=lambda f: f.count('/'))
        return {"folders": folders, "files": files,
                "bytes": sum(size for _, size in files)}

    def restore_from_zip(self, zip_path: str, remote_root: str = "/",
                         progress_callback: Optional[Callable[[str, int, int, int, int], None]] = None,
                         cancel: Optional[threading.Event] = None) -> List[str]:
        """Copy the contents of a backup archive to the calculator.

        Folders are created when missing and files with the same name are
        replaced; other items on the calculator are left untouched.  Files
        that the calculator refuses to store (it only accepts .tns files)
        are skipped.

        Raises NspireError before writing anything when the calculator does
        not have enough free space.

        When cancel is set the restore stops before the next file and raises
        OperationCancelled; the files already restored stay on the
        calculator (OperationCancelled.done lists them).  The file being
        written is finished first, so no half-written file is left.

        Returns:
            Relative paths of the skipped files.
        """
        remote_root = _normalize_path(remote_root)
        contents = self.inspect_backup(zip_path)

        # Space needed: replaced files give their space back
        needed = 0
        for rel, size in contents["files"]:
            _check_cancel(cancel)
            try:
                with self._lock:
                    existing = self._get_handle().attr(_join(remote_root, rel))
                old = 0 if existing.is_dir else existing.size
            except NotFoundError:
                old = 0
            needed += max(0, size - old)
        info = self.get_info()
        if info is not None and needed > info["free_storage"]:
            raise NspireError(
                f"Not enough free space on the calculator: {needed} bytes needed, "
                f"{info['free_storage']} available")

        if remote_root != '/':
            self._ensure_dir(remote_root)
        for folder in contents["folders"]:
            _check_cancel(cancel)
            self._ensure_dir(_join(remote_root, folder))

        skipped = []
        restored: List[str] = []
        total = len(contents["files"])
        done_bytes = 0
        with zipfile.ZipFile(zip_path) as archive:
            names = {'/'.join(p for p in e.filename.replace('\\', '/').split('/') if p): e
                     for e in archive.infolist() if not e.is_dir()}
            for num, (rel, size) in enumerate(contents["files"], 1):
                _check_cancel(cancel, restored)
                remote = _join(remote_root, rel)
                base = done_bytes
                if progress_callback:
                    progress_callback(remote, num, total, base, contents["bytes"])

                def file_progress(written, remote=remote, num=num, base=base):
                    if progress_callback:
                        progress_callback(remote, num, total, base + written, contents["bytes"])

                data = archive.read(names[rel])
                try:
                    self.write_file(remote, data, progress_callback=file_progress)
                    restored.append(remote)
                except WriteRejectedError:
                    skipped.append(rel)
                done_bytes += size
        return skipped

    def create_dir(self, path: str):
        """Create a directory on the calculator"""
        path = _normalize_path(path)
        if path == '/':
            raise NspireError("Invalid directory path")

        try:
            with self._lock:
                self._get_handle().create_dir(path)
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Create directory failed: {e}")

    def _check_destination_free(self, dest: str):
        """Raise if dest cannot be created: copy/move never overwrite, and
        the folder that will contain it must exist."""
        if self.exists(dest):
            raise NspireError(f"Destination already exists: {dest}")
        parent = dest.rsplit('/', 1)[0] or '/'
        if parent != '/':
            try:
                with self._lock:
                    is_dir = self._get_handle().attr(parent).is_dir
            except NotFoundError:
                is_dir = False
            if not is_dir:
                raise NotFoundError(f"Destination folder does not exist: {parent}")

    def move_file(self, src: str, dest: str):
        """Move/rename a file or directory on the calculator.

        Never overwrites an existing destination.  Uses the native move
        command when possible.  Cross top-level moves (e.g. ``/dirA/file`` →
        ``/dirB/file``) are not supported natively; in that case the move is
        performed via copy + delete.
        """
        src, dest = _normalize_path(src), _normalize_path(dest)
        if src == dest:
            return
        if src.lower() == dest.lower():
            # Only the letter case changes: the file system is case-insensitive
            self._rename_case(src, dest)
            return
        if _is_same_or_inside(dest, src):
            raise NspireError(f"Cannot move '{src}' into itself")
        self._check_destination_free(dest)

        try:
            with self._lock:
                self._get_handle().move_file(src, dest)
            return
        except (NoDeviceError, ProtocolTimeoutError):
            raise
        except NspireError:
            pass

        with self._lock:
            info = self._get_handle().attr(src)
        if info.is_dir:
            self._copy_tree(src, dest)
            self.delete_dir(src, recursive=True)
        else:
            self._copy_file_data(src, dest)
            self.delete_file(src)

    def _rename_case(self, src: str, dest: str):
        """Rename src to dest when the two names differ only in letter case.

        The calculator refuses such a rename (0xFF12), so the item goes
        through a temporary name in the same folder.  The temporary name keeps
        the extension, which the calculator requires for files.
        """
        parent, name = src.rsplit('/', 1)
        for n in range(100):
            tmp = f"{parent}/__ren{n}_{name}"
            if not self.exists(tmp):
                break
        else:
            raise NspireError(f"Cannot rename '{src}': no free temporary name")

        with self._lock:
            handle = self._get_handle()
            handle.move_file(src, tmp)
            try:
                handle.move_file(tmp, dest)
            except Exception:
                handle.move_file(tmp, src)
                raise

    def copy_file(self, src: str, dest: str):
        """Copy a file on the calculator.

        Never overwrites an existing destination (the native copy command
        would).  Files larger than 32 KiB cannot be copied natively
        (calculator returns an error); in that case the copy is performed
        via read + write.
        """
        src, dest = _normalize_path(src), _normalize_path(dest)
        if src.lower() == dest.lower():
            raise NspireError(f"Cannot copy '{src}' onto itself")
        self._check_destination_free(dest)
        self._copy_file_data(src, dest)

    def _copy_file_data(self, src: str, dest: str):
        """Copy a file without checking the destination."""
        if is_protected_file(src):
            raise ProtectedFileError(src)
        try:
            with self._lock:
                self._get_handle().copy_file(src, dest)
            return
        except (NoDeviceError, ProtocolTimeoutError):
            raise
        except NspireError:
            pass
        data = self.read_file(src)
        self.write_file(dest, data)

    def copy_directory(self, src: str, dest: str, progress_callback=None):
        """Copy a directory recursively on the calculator

        Never overwrites or merges into an existing destination.

        Args:
            src: Source directory path on calculator
            dest: Destination directory path on calculator (must not exist)
            progress_callback: Optional callback(current_item, total_items, src_path)
        """
        src, dest = _normalize_path(src), _normalize_path(dest)
        if _is_same_or_inside(dest, src):
            raise NspireError(f"Cannot copy '{src}' into itself")
        self._check_destination_free(dest)
        self._copy_tree(src, dest, progress_callback)

    def _copy_tree(self, src: str, dest: str, progress_callback=None):
        """Copy a directory recursively without checking the destination."""
        # List source directory
        try:
            items = self.list_dir(src)
        except Exception as e:
            raise NspireError(f"Cannot list source directory {src}: {e}")

        self.create_dir(dest)

        total_items = len(items)

        # Copy all items
        for current_item, item in enumerate(items, 1):
            src_path = item['path']
            dest_path = _join(dest, item['name'])

            if progress_callback:
                progress_callback(current_item, total_items, src_path)

            if item['is_dir']:
                # Recursively copy directory
                self._copy_tree(src_path, dest_path, progress_callback)
            else:
                # Copy file
                try:
                    self._copy_file_data(src_path, dest_path)
                except Exception as e:
                    raise NspireError(f"Failed to copy file {src_path} to {dest_path}: {e}")

    def duplicate_in_place(self, path: str, is_dir: bool = False,
                           progress_callback=None):
        """Copy a file, or merge a folder into itself, in the same folder.

        A file is copied next to itself as "<stem> (n)<ext>"; for a folder
        every file is duplicated inside the folder it is in (subfolders keep
        their name).  See copy_merge.
        """
        path = _normalize_path(path)
        self.copy_merge(path, is_dir, path.rsplit('/', 1)[0] or '/',
                        progress_callback)

    def _snapshot(self, path: str, name: str, is_dir: bool):
        """(path, name, is_dir, children) of a file or of a whole folder tree
        (read completely before anything is written)."""
        if not is_dir:
            return (path, name, False, [])
        children = [self._snapshot(i['path'], i['name'], i['is_dir'])
                    for i in self.list_dir(path)]
        return (path, name, True, children)

    @staticmethod
    def _count_files(node) -> int:
        _, _, is_dir, children = node
        return sum(NspireDevice._count_files(c) for c in children) if is_dir else 1

    @staticmethod
    def _find_protected(node) -> Optional[str]:
        path, name, is_dir, children = node
        if not is_dir:
            return path if is_protected_file(name) else None
        for child in children:
            found = NspireDevice._find_protected(child)
            if found:
                return found
        return None

    def copy_merge(self, src: str, is_dir: bool, dest_dir: str,
                   progress_callback=None, on_conflict: str = 'rename'):
        """Copy a file or folder into dest_dir, merging with what is there.

        The source tree is read first, so copies made meanwhile (e.g. when
        dest_dir lies in the source) are never copied again.  A file whose
        name is taken goes to the first free "<stem> (n)<ext>"; a folder
        whose name is a folder is merged (recursively, subfolders keep their
        names); a folder whose name is a file goes to a numbered folder name.

        With on_conflict='replace' a file whose name is taken by a FILE
        replaces it (safely: the copy is made under a temporary name, then
        the old file is deleted and the copy renamed).  A file/folder name
        clash is never resolved by deleting: it is numbered as above.

        Args:
            progress_callback: Optional callback(current_file, total_files, src_path)
            on_conflict: 'rename' (number the copy) or 'replace'
        """
        if on_conflict not in ('rename', 'replace'):
            raise ValueError(f"Invalid on_conflict: {on_conflict!r}")
        src, dest_dir = _normalize_path(src), _normalize_path(dest_dir)
        name = src.rsplit('/', 1)[1]
        if is_protected_file(name) and not is_dir:
            raise ProtectedFileError(src)
        if is_dir and _is_same_or_inside(dest_dir, src):
            raise NspireError(f"Cannot copy '{src}' into itself")
        node = self._snapshot(src, name, is_dir)
        protected = self._find_protected(node)
        if protected:
            raise ProtectedFileError(protected)
        state = [0, self._count_files(node)]      # done, total
        self._merge_children([node], dest_dir, state, progress_callback,
                             on_conflict == 'replace')

    def _merge_children(self, children, dest_folder: str, state, progress_callback,
                        replace: bool = False):
        taken = {i['name'].lower(): i for i in self.list_dir(dest_folder)}
        for src_path, name, is_dir, sub in children:
            existing = taken.get(name.lower())
            if is_dir:
                if existing is not None and existing['is_dir']:
                    target = existing['path']
                else:
                    tname = name if existing is None else numbered_name(
                        name, [i['name'] for i in taken.values()], is_dir=True)
                    target = _join(dest_folder, tname)
                    self.create_dir(target)
                    taken[tname.lower()] = {'name': tname, 'path': target,
                                            'is_dir': True}
                self._merge_children(sub, target, state, progress_callback, replace)
            else:
                overwrite = (replace and existing is not None
                             and not existing['is_dir']
                             and existing['path'].lower() != src_path.lower())
                tname = (existing['name'] if overwrite else name if existing is None
                         else numbered_name(name, [i['name'] for i in taken.values()]))
                target = _join(dest_folder, tname)
                state[0] += 1
                if progress_callback:
                    progress_callback(state[0], state[1], src_path)
                try:
                    if overwrite:
                        self._replace_file(src_path, target, taken)
                    else:
                        self._copy_file_data(src_path, target)
                except Exception as e:
                    raise NspireError(
                        f"Failed to copy file {src_path} to {target}: {e}")
                taken[tname.lower()] = {'name': tname, 'path': target,
                                        'is_dir': False}

    def _replace_file(self, src: str, target: str, taken) -> None:
        """Overwrite file target with a copy of src without ever losing it:
        copy to a free temporary name (keeping the extension, which the
        calculator requires), delete the old file, rename the copy."""
        folder, name = target.rsplit('/', 1)
        folder = folder or '/'
        used = {k for k in taken}
        n = 0
        while f"__cp{n}_{name}".lower() in used:
            n += 1
        tmp = _join(folder, f"__cp{n}_{name}")
        self._copy_file_data(src, tmp)
        self.delete_file(target)
        self.move_file(tmp, target)

    def count_copy_conflicts(self, items, dest_dir: str) -> Tuple[int, int]:
        """What copy_merge would meet in dest_dir for these items (dicts with
        path, name, is_dir): (files, folders).  files: files whose name is
        taken (also inside merged folders; a file/folder name clash counts
        here too); folders: existing folders that would be merged."""
        dest_dir = _normalize_path(dest_dir)
        try:
            dest = self.list_dir(dest_dir)
        except NotFoundError:
            return 0, 0
        return self._count_conflicts(
            [(i['path'], i['name'], i['is_dir']) for i in items], dest)

    def _count_conflicts(self, entries, dest_items) -> Tuple[int, int]:
        taken = {i['name'].lower(): i for i in dest_items}
        files = folders = 0
        for path, name, is_dir in entries:
            existing = taken.get(name.lower())
            if existing is None:
                continue
            if is_dir and existing['is_dir']:
                folders += 1
                sub_files, sub_folders = self._count_conflicts(
                    [(i['path'], i['name'], i['is_dir']) for i in self.list_dir(path)],
                    self.list_dir(existing['path']))
                files += sub_files
                folders += sub_folders
            else:
                files += 1
        return files, folders

    def move_directory(self, src: str, dest: str, progress_callback=None):
        """Move a directory on the calculator.

        The native move command moves the whole tree in a single operation.
        """
        if progress_callback:
            progress_callback(1, 1, src)
        self.move_file(src, dest)

    def send_os(self, os_data: bytes, progress_callback=None):
        """Send OS update to calculator"""
        if not self.is_open or not self.handle:
            raise NspireError("Device not open")
        try:
            def progress_wrapper(bytes_sent: int):
                if progress_callback:
                    progress_callback(len(os_data) - bytes_sent)  # remaining

            self.handle.send_os(os_data, progress_wrapper)
        except NoDeviceError:
            raise
        except Exception as e:
            raise NspireError(f"Send OS failed: {e}")


class DeviceManager:
    """Manages TI-Nspire devices"""

    def __init__(self):
        self.devices: Dict[Tuple[int, int], NspireDevice] = {}
        self._lock = threading.Lock()
        self._monitoring = False
        self._monitor_thread: Optional[threading.Thread] = None

    def enumerate_devices(self) -> List[DeviceInfo]:
        """Enumerate all connected TI-Nspire devices"""
        devices = []
        try:
            # Find all USB devices
            all_devices = usb.core.find(find_all=True)

            for dev in all_devices:
                try:
                    if dev.idVendor == VID and dev.idProduct in (PID, PID_CX2):
                        bus_number = dev.bus
                        address = dev.address
                        key = (bus_number, address)

                        # Check if we already know about this device
                        with self._lock:
                            if key not in self.devices:
                                self.devices[key] = NspireDevice(dev, bus_number, address)

                        # Try to get device name
                        try:
                            name = usb.util.get_string(dev, dev.iProduct) or "TI-Nspire"
                            needs_drivers = False
                        except:
                            name = "TI-Nspire CX II" if dev.idProduct == PID_CX2 else "TI-Nspire"
                            needs_drivers = True

                        devices.append(DeviceInfo(
                            bus_number=bus_number,
                            address=address,
                            name=name,
                            is_cx_ii=(dev.idProduct == PID_CX2),
                            needs_drivers=needs_drivers
                        ))
                except Exception as e:
                    print(f"Error processing device: {e}")
                    continue
        except Exception as e:
            print(f"Error enumerating devices: {e}")

        return devices

    def get_device(self, bus_number: int, address: int) -> Optional[NspireDevice]:
        """Get a device by bus number and address"""
        with self._lock:
            return self.devices.get((bus_number, address))

    def remove_device(self, bus_number: int, address: int):
        """Remove a device from the manager"""
        with self._lock:
            device = self.devices.pop((bus_number, address), None)
        if device:
            device.close()

    def start_monitoring(self, callback=None):
        """Start monitoring for device connect/disconnect"""
        if self._monitoring:
            return

        self._monitoring = True

        def monitor():
            last_devices = set()
            while self._monitoring:
                try:
                    current_devices = set()
                    all_devices = usb.core.find(find_all=True)

                    for dev in all_devices:
                        if dev.idVendor == VID and dev.idProduct in (PID, PID_CX2):
                            current_devices.add((dev.bus, dev.address))

                    # Check for new devices
                    new_devices = current_devices - last_devices
                    for bus, addr in new_devices:
                        if callback:
                            callback("connected", bus, addr)

                    # Check for removed devices
                    removed_devices = last_devices - current_devices
                    for bus, addr in removed_devices:
                        self.remove_device(bus, addr)
                        if callback:
                            callback("disconnected", bus, addr)

                    last_devices = current_devices
                    time.sleep(1)  # Check every second
                except Exception as e:
                    print(f"Error in device monitoring: {e}")
                    time.sleep(1)

        self._monitor_thread = threading.Thread(target=monitor, daemon=True)
        self._monitor_thread.start()

    def stop_monitoring(self):
        """Stop monitoring for device connect/disconnect"""
        self._monitoring = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=2)
