"""
USB Device Management for TI-Nspire calculators
"""
import usb.core
import usb.util
import threading
import time
import struct
from typing import Optional, Dict, Tuple, List
from dataclasses import dataclass

# TI-Nspire USB Vendor ID and Product IDs
from .protocol import VID, PID, PID_CX2, Handle, ProtocolError as NspireError, NoDeviceError, Info as NspireInfo, FileInfo as NspireFileInfo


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
        self._lock = threading.Lock()
        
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
    
    def get_info(self) -> Optional[Dict]:
        """Get calculator information"""
        if not self.is_open or not self.handle:
            # Try to reopen if closed
            if not self.open():
                return None
        try:
            with self._lock:
                if not self.handle:
                    return None
                info = self.handle.info()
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
            # Mark device as disconnected
            self.is_open = False
            self.handle = None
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
        if not self.is_open or not self.handle:
            if not self.open():
                raise NspireError("Device not open")
        with self._lock:
            if not self.handle:
                raise NspireError("Device not open")
            return self.handle.capture_screenshot()

    def list_dir(self, path: str) -> List[Dict]:
        """List directory contents"""
        if not self.is_open or not self.handle:
            # Try to reopen if closed
            if not self.open():
                return []
        
        # Normalize path (remove double slashes)
        path = path.replace('//', '/').rstrip('/') or '/'
        
        try:
            with self._lock:
                if not self.handle and not self.open():
                    return []
                files = self.handle.list_dir(path)
                base_path = path.rstrip('/') or '/'
                result = []
                for f in files:
                    file_path = f"{base_path}/{f.name}" if base_path != '/' else f"/{f.name}"
                    result.append({
                        "path": file_path,
                        "name": f.name,
                        "is_dir": f.is_dir,
                        "date": f.date,
                        "size": f.size
                    })
                return result
        except (NspireError, NoDeviceError):
            raise
        except Exception as e:
            raise NspireError(f"List directory failed: {e}")
    
    def get_file_size(self, path: str) -> int:
        """Get file size from the calculator's file attributes."""
        if not self.is_open or not self.handle:
            if not self.open():
                raise NspireError("Device not open")
        
        try:
            with self._lock:
                if not self.handle:
                    raise NspireError("Device not open")
                return self.handle.attr(path).size
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Get file size failed: {e}")
    
    def read_file(self, path: str, progress_callback=None) -> bytes:
        """Read a file from the calculator"""
        if not self.is_open or not self.handle:
            # Try to reopen if closed
            if not self.open():
                raise NspireError("Device not open")
        
        try:
            with self._lock:
                if not self.handle and not self.open():
                    raise NspireError("Device not open")
                buffer_size = 10 * 1024 * 1024
                buffer = bytearray(buffer_size)

                def progress_wrapper(bytes_read: int):
                    if progress_callback:
                        progress_callback(bytes_read)

                bytes_read = self.handle.read_file(path, buffer, progress_wrapper)
                result = bytes(buffer[:bytes_read])
            return result
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Read file failed: {e}")
    
    def write_file(self, path: str, data: bytes, progress_callback=None):
        """Write a file to the calculator"""
        if not self.is_open or not self.handle:
            # Try to reopen if closed
            if not self.open():
                raise NspireError("Device not open")
        try:
            with self._lock:
                if not self.handle:
                    raise NspireError("Device not open")
                def progress_wrapper(bytes_written: int):
                    if progress_callback:
                        progress_callback(bytes_written)  # bytes written so far
                
                self.handle.write_file(path, data, progress_wrapper)
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Write file failed: {e}")
    
    def delete_file(self, path: str):
        """Delete a file from the calculator"""
        if not self.is_open or not self.handle:
            # Try to reopen if closed
            if not self.open():
                raise NspireError("Device not open")
        
        try:
            with self._lock:
                if not self.handle and not self.open():
                    raise NspireError("Device not open")
                self.handle.delete_file(path)
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Delete file failed: {e}")
    
    def delete_dir(self, path: str, recursive: bool = True):
        """Delete a directory from the calculator"""
        if not self.is_open or not self.handle:
            if not self.open():
                raise NspireError("Device not open")

        path = path.replace('//', '/').rstrip('/') or '/'

        if recursive:
            try:
                contents = self.list_dir(path)
            except NspireError as e:
                if "does not exist" in str(e).lower() or "not found" in str(e).lower():
                    return
                raise

            files = [item for item in contents if not item.get('is_dir', False)]
            dirs = [item for item in contents if item.get('is_dir', False)]

            for item in files:
                file_path = item.get('path') or f"{path}/{item.get('name', '')}"
                self.delete_file(file_path)

            for item in dirs:
                dir_path = item.get('path') or f"{path}/{item.get('name', '')}"
                self.delete_dir(dir_path, recursive=True)

        with self._lock:
            if not self.handle:
                raise NspireError("Device not open")
            self.handle.delete_dir(path)
    
    def upload_directory(self, local_dir: str, remote_base_path: str, progress_callback=None):
        """Upload a directory recursively to the calculator
        
        Args:
            local_dir: Local directory path to upload
            remote_base_path: Base path on calculator where to upload
            progress_callback: Optional callback(current_file, total_files, bytes_uploaded, total_bytes)
        """
        import os
        
        if not os.path.isdir(local_dir):
            raise NspireError(f"Not a directory: {local_dir}")
        
        # Collect all files and directories
        files_to_upload = []
        dirs_to_create = []
        total_size = 0
        
        for root, dirs, files in os.walk(local_dir):
            # Calculate relative path from local_dir
            rel_path = os.path.relpath(root, local_dir)
            if rel_path == '.':
                rel_path = ''
            
            # Create directory path on calculator
            if rel_path:
                remote_dir = f"{remote_base_path.rstrip('/')}/{rel_path}".replace('\\', '/')
            else:
                remote_dir = remote_base_path.rstrip('/') or '/'
            
            # Add directories to create (with their parent path for ordering)
            for dir_name in dirs:
                dir_path = os.path.join(root, dir_name)
                remote_dir_path = f"{remote_dir}/{dir_name}".replace('\\', '/')
                # Store with depth for sorting (deeper paths first)
                depth = remote_dir_path.count('/')
                dirs_to_create.append((depth, remote_dir_path))
            
            # Add files to upload
            for file_name in files:
                local_file_path = os.path.join(root, file_name)
                try:
                    # Skip if file doesn't exist (might be a broken symlink or deleted file)
                    if not os.path.exists(local_file_path) or not os.path.isfile(local_file_path):
                        continue
                    file_size = os.path.getsize(local_file_path)
                except (OSError, FileNotFoundError):
                    # Skip files that can't be accessed
                    continue
                
                if rel_path:
                    remote_file_path = f"{remote_dir}/{file_name}".replace('\\', '/')
                else:
                    remote_file_path = f"{remote_base_path.rstrip('/')}/{file_name}".replace('\\', '/')
                
                total_size += file_size
                files_to_upload.append((local_file_path, remote_file_path, file_size))
        
        # Create all directories first, ensuring parent directories are created before children
        # Collect all unique directory paths (including parents)
        all_dirs = set()
        for depth, dir_path in dirs_to_create:
            # Normalize path (remove double slashes, ensure proper format)
            dir_path = dir_path.replace('//', '/').rstrip('/')
            if not dir_path:
                continue
            
            # Add the directory itself
            all_dirs.add(dir_path)
            # Add all parent directories
            parts = [p for p in dir_path.split('/') if p]  # Remove empty parts
            current_path = ''
            for part in parts:
                if current_path:
                    current_path = f"{current_path}/{part}"
                else:
                    # Handle absolute vs relative paths
                    if dir_path.startswith('/'):
                        current_path = f"/{part}"
                    else:
                        current_path = part
                if current_path:  # Only add non-empty paths
                    all_dirs.add(current_path)
        
        # Sort directories by depth (shallow first, so parents are created before children)
        dirs_sorted = sorted(all_dirs, key=lambda x: (x.count('/'), x))
        
        # Create directories in order
        created_dirs = set()
        for dir_path in dirs_sorted:
            if not dir_path or dir_path in created_dirs:
                continue
            
            # Normalize path again before creating
            dir_path = dir_path.replace('//', '/').rstrip('/')
            if not dir_path:
                continue
            
            try:
                self.create_dir(dir_path)
            except NspireError as e:
                # Uploading into an existing tree is fine
                if "already exists" not in str(e).lower():
                    raise
            created_dirs.add(dir_path)
        
        # Upload all files
        total_uploaded = [0]  # Use list to allow modification in nested function
        
        for idx, (local_file_path, remote_file_path, file_size) in enumerate(files_to_upload):
            if progress_callback:
                progress_callback(remote_file_path, idx + 1, len(files_to_upload), total_uploaded[0], total_size)
            
            with open(local_file_path, 'rb') as f:
                data = f.read()
            
            # Calculate bytes uploaded from previous files
            bytes_from_previous = total_uploaded[0]
            
            def file_progress(bytes_written):
                # bytes_written is for current file only, add bytes from previous files
                if progress_callback:
                    progress_callback(remote_file_path, idx + 1, len(files_to_upload), bytes_from_previous + bytes_written, total_size)
            
            self.write_file(remote_file_path, data, progress_callback=file_progress)
            total_uploaded[0] += file_size
    
    def download_directory(self, remote_dir: str, local_base_dir: str, progress_callback=None):
        """Download a directory recursively from the calculator
        
        Args:
            remote_dir: Directory path on calculator to download
            local_base_dir: Local directory where to save the downloaded files
            progress_callback: Optional callback(current_file, total_files, bytes_downloaded, total_bytes)
        """
        import os
        
        # Create local base directory if it doesn't exist
        os.makedirs(local_base_dir, exist_ok=True)
        
        # Collect all files and directories
        files_to_download = []
        dirs_to_create = []
        total_size = [0]  # Use list to allow modification in nested function
        
        def collect_files(path: str, local_path: str):
            """Recursively collect files and directories"""
            try:
                items = self.list_dir(path)
                for item in items:
                    item_path = item.get('path', '')
                    item_name = item.get('name', '')
                    is_dir = item.get('is_dir', False)
                    
                    if not item_path:
                        if path == "/" or path == "":
                            item_path = f"/{item_name}"
                        else:
                            item_path = f"{path.rstrip('/')}/{item_name}"
                    
                    local_item_path = os.path.join(local_path, item_name)
                    
                    if is_dir:
                        dirs_to_create.append(local_item_path)
                        # Recursively collect from subdirectory
                        collect_files(item_path, local_item_path)
                    else:
                        size = item.get('size', 0)
                        total_size[0] += size
                        files_to_download.append((item_path, local_item_path, size))
            except Exception as e:
                print(f"Error collecting files from {path}: {e}")
        
        # Collect all files and directories
        collect_files(remote_dir, local_base_dir)
        
        # Create all directories
        for dir_path in dirs_to_create:
            os.makedirs(dir_path, exist_ok=True)
        
        # Download all files
        total_downloaded = [0]  # Use list to allow modification in nested function
        
        for idx, (remote_file_path, local_file_path, file_size) in enumerate(files_to_download):
            if progress_callback:
                progress_callback(remote_file_path, idx + 1, len(files_to_download), total_downloaded[0], total_size[0])
            
            # Calculate bytes downloaded from previous files
            bytes_from_previous = total_downloaded[0]
            
            def file_progress(bytes_read):
                # bytes_read is for current file only, add bytes from previous files
                if progress_callback:
                    progress_callback(remote_file_path, idx + 1, len(files_to_download), bytes_from_previous + bytes_read, total_size[0])
            
            data = self.read_file(remote_file_path, progress_callback=file_progress)
            
            # Ensure local directory exists
            local_file_dir = os.path.dirname(local_file_path)
            os.makedirs(local_file_dir, exist_ok=True)
            
            with open(local_file_path, 'wb') as f:
                f.write(data)
            
            total_downloaded[0] += len(data)
    
    def create_dir(self, path: str):
        """Create a directory on the calculator"""
        if not self.is_open or not self.handle:
            # Try to reopen if closed
            if not self.open():
                raise NspireError("Device not open")
        
        path = path.replace('//', '/').rstrip('/')
        if not path:
            raise NspireError("Invalid directory path")
        
        try:
            with self._lock:
                if not self.handle and not self.open():
                    raise NspireError("Device not open")
                self.handle.create_dir(path)
        except (NoDeviceError, NspireError):
            raise
        except Exception as e:
            raise NspireError(f"Create directory failed: {e}")
    
    def move_file(self, src: str, dest: str):
        """Move/rename a file or directory on the calculator.

        Uses the native move command when possible.  Cross top-level moves
        (e.g. ``/dirA/file`` → ``/dirB/file``) are not supported natively;
        in that case the move is performed via copy + delete.
        """
        if not self.is_open or not self.handle:
            if not self.open():
                raise NspireError("Device not open")

        if src == dest:
            return

        try:
            with self._lock:
                if not self.handle:
                    raise NspireError("Device not open")
                self.handle.move_file(src, dest)
        except Exception:
            with self._lock:
                if not self.handle:
                    raise NspireError("Device not open")
                info = self.handle.attr(src.rstrip('/'))
            if info.is_dir:
                self.copy_directory(src.rstrip('/'), dest.rstrip('/'))
                self.delete_dir(src.rstrip('/'), recursive=True)
            else:
                self.copy_file(src, dest)
                self.delete_file(src)
    
    def copy_file(self, src: str, dest: str):
        """Copy a file on the calculator.

        Uses the native copy command when possible.  Files larger than 32 KiB
        cannot be copied natively (calculator returns an error); in that case
        the copy is performed via read + write.
        """
        if not self.is_open or not self.handle:
            if not self.open():
                raise NspireError("Device not open")

        try:
            with self._lock:
                if not self.handle:
                    raise NspireError("Device not open")
                self.handle.copy_file(src, dest)
        except Exception:
            data = self.read_file(src)
            self.write_file(dest, data)
    
    def copy_directory(self, src: str, dest: str, progress_callback=None):
        """Copy a directory recursively to the calculator
        
        Args:
            src: Source directory path on calculator
            dest: Destination directory path on calculator
            progress_callback: Optional callback(current_item, total_items)
        """
        if not self.is_open or not self.handle:
            if not self.open():
                raise NspireError("Device not open")
        
        # Normalize paths
        src = src.rstrip('/')
        dest = dest.rstrip('/')
        
        # List source directory
        try:
            items = self.list_dir(src)
        except Exception as e:
            raise NspireError(f"Cannot list source directory {src}: {e}")
        
        try:
            self.create_dir(dest)
        except NspireError as e:
            if "already exists" not in str(e).lower():
                raise
        
        total_items = len(items)
        current_item = 0
        
        # Copy all items
        for item in items:
            current_item += 1
            item_name = item.get('name', '')
            if not item_name:
                continue
            
            src_path = f"{src}/{item_name}" if src != '/' else f"/{item_name}"
            dest_path = f"{dest}/{item_name}" if dest != '/' else f"/{item_name}"
            
            is_dir = item.get('is_dir', False)
            
            if progress_callback:
                progress_callback(current_item, total_items, src_path)
            
            if is_dir:
                # Recursively copy directory
                self.copy_directory(src_path, dest_path, progress_callback)
            else:
                # Copy file
                try:
                    self.copy_file(src_path, dest_path)
                except Exception as e:
                    raise NspireError(f"Failed to copy file {src_path} to {dest_path}: {e}")
    
    def move_directory(self, src: str, dest: str, progress_callback=None):
        """Move a directory on the calculator.
        
        The native move command moves the whole tree in a single operation.
        """
        if progress_callback:
            progress_callback(1, 1, src)
        self.move_file(src.rstrip('/'), dest.rstrip('/'))
    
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
                        if key not in self.devices:
                            nspire_dev = NspireDevice(dev, bus_number, address)
                            self.devices[key] = nspire_dev
                        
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
        return self.devices.get((bus_number, address))
    
    def remove_device(self, bus_number: int, address: int):
        """Remove a device from the manager"""
        key = (bus_number, address)
        if key in self.devices:
            device = self.devices[key]
            device.close()
            del self.devices[key]
    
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

