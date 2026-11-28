# TI-Nspire Python Link

**TI-Nspire Python Link** is a free desktop application for managing files on **TI-Nspire** graphing calculators over USB. It provides a graphical file manager that lets you browse the calculator's storage, transfer files and folders to and from your computer, and inspect device information.

This project was created because I needed a TI-Nspire file manager that runs on **Linux**.

A further advantage of writing the application in **Python** is that it can run on virtually any operating system (Windows, macOS, Linux, and others) as long as Python 3 and the required dependencies are available.

---

## Features

### File management
- **Browse** the calculator filesystem with a path bar, back navigation, and refresh
- **Upload** individual files or entire folders from your computer
- **Download** selected items or folders to your computer
- **Copy**, **move**, **rename**, and **delete** files and directories (copy, move and rename never overwrite an existing item; uploads ask before replacing files)
- **Create new folders** on the calculator
- **Multi-select operations** for batch work
- **Automatic directory size calculation** in the file list

### Drag and drop
When [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) is installed (included in `requirements.txt`):
- Drop files or folders from your desktop onto the application gui to upload them
- Drag items to move them into another folder
- Drag items outside the application window to download them to your computer

### Device support
- Automatic USB device detection with hot-plug monitoring
- Works with classic TI-Nspire models (Clickpad, Touchpad, CX, CX CAS)
- **CX II / CX II CAS** supported through the additional NNSE USB transport layer (as in libnspire's `cx2.cpp`)
- **Screenshot** of the calculator screen, with preview and PNG export
- Displays calculator name, OS version, storage usage, and RAM usage

### Robust file operations
The TI-Nspire USB protocol has practical limits on real hardware (for example, native copy commands fail above 32 KiB, and empty directories must be deleted before removing a folder). TI-Nspire Python Link detects these cases and applies transparent fallbacks: read/write for large files, recursive delete and copy built from simpler commands.

The calculator only stores `.tns` files: other files are rejected by the calculator itself (when uploading a folder they are skipped and listed at the end). Its file system is case-insensitive: renaming a file by changing only the letter case is supported. Folders can be nested at most 10 levels deep.

### Languages
- The interface is available in **English** (default) and **Italian**
- Change the language from the **Language** selector in the left panel of the main window

---

## Supported calculators

| Model family | USB Product ID |
|---|---|
| TI-Nspire (Clickpad, Touchpad, CX, CX CAS) | `0xE012` |
| TI-Nspire CX II / CX II CAS | `0xE022` |

All models use Texas Instruments vendor ID `0x0451`.

---

## Requirements

- **Python** 3.7 or newer
- **libusb** (system library for USB access)
- Python packages listed in `requirements.txt`:
  - `pyusb` - USB communication
  - `tkinterdnd2` - drag-and-drop support in the GUI
- **tkinter** - install the `python3-tk` system package if it is not already available

### System packages

**Debian / Ubuntu / Mint**
```bash
sudo apt-get update
sudo apt-get install python3-venv python3-pip python3-tk libusb-1.0-0-dev
```

---

## Setup

1. **Clone the repository:**
```bash
git clone https://github.com/depaolaluigi123/TI-Nspire-Python-Link.git
```

2. **Create a virtual environment (recommended):**
```bash
python3 -m venv .venv
```

3. **Activate the virtual environment:**
```bash
source .venv/bin/activate
```

4. **Install Python dependencies:**
```bash
pip install -r requirements.txt
```

## Offline dependencies (optional)

You can download the Python packages once and keep them in `offline/libraries/` as local libraries. This lets you create a fresh virtual environment at any time and install **exactly those saved versions**, without contacting PyPI.

This is useful because `pip install -r requirements.txt` may pull **newer releases** over time. The application is tested against specific library versions; an unexpected upgrade can break compatibility. Keeping an offline copy of the versions that work guarantees you can still run the program later, even if upstream packages have changed.

**Download the libraries** (requires internet, once):

```bash
pip download -r requirements.txt -d offline/libraries
```

See [`offline/README-OFFLINE.md`](offline/README-OFFLINE.md) for full maintenance instructions.

**Run with offline install** (creates `.venv` if needed, installs from `offline/libraries/`, then starts the app):

```bash
./launch-offline-libraries.sh
```

The libraries in `offline/libraries/` are not stored in the Git repository (only the folder structure is). After cloning, download them locally or copy them from a backup.

## Linux USB Permissions

On Linux, you need udev rules to access the calculator without root privileges. The file **must** be numbered below `70` (e.g. `69-ti-nspire-python-link.rules`) so it runs before systemd's `70-uaccess.rules`, which grants USB access to the logged-in user for PDA-tagged devices.

1. **Create udev rule file:**
```bash
sudo nano /etc/udev/rules.d/69-ti-nspire-python-link.rules
```

2. **Add the following lines:**
```
# TI-Nspire
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e012", ENV{ID_PDA}="1"
# TI-Nspire CX II
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e022", ENV{ID_PDA}="1"
```

3. **Reload udev rules:**
```bash
sudo udevadm control --reload-rules
sudo udevadm trigger
```

4. **Unplug and replug your calculator**

## Running the Application

Run the application:
```bash
python main.py
```

---

## Project structure

```
ti-nspire-python-link/
├── main.py                       Entry point
├── launch-offline-libraries.sh   Offline venv setup and launch
├── launch.sh                     Online venv setup and launch
├── offline/
│   ├── README-OFFLINE.md         Maintenance guide (English)
│   ├── README-OFFLINE-it.md      Maintenance guide (Italian)
│   └── libraries/                Local library cache (not in Git)
├── link/
│   ├── gui.py                    Tkinter GUI
│   ├── usb_device.py             Device manager and high-level file API
│   ├── protocol.py               USB protocol implementation
│   ├── screenshot.py             Screen capture decoding to PNG
│   ├── languages/                UI strings (English, Italian)
│   └── debug_config.py           Debug logging setup (set DEBUG=1)
└── requirements.txt
```

---

## Development

The test suites in `test/` are plain `unittest` scripts. The device and GUI suites need the calculator connected via USB and only touch the `/_devtest`, `/_devtest2`, `/_guitest` and `/_guitest2` folders on it:
```bash
python test/test_protocol_offline.py   # no calculator needed
python test/test_device_ops.py
python test/test_gui_ops.py            # opens the GUI
```

---

## Debugging

### Enabling logging

To see what happens during USB communication, run the application with:

```bash
DEBUG=1 python main.py
```

This will show:
- Detected USB endpoints
- Sent and received packets
- Detailed errors

### What to look for

1. **USB endpoints**: Verify that the detected endpoints are correct
2. **Sent packets**: Check the format of the data being sent
3. **Responses**: See whether the calculator responds and in what format
4. **Errors**: Note specific errors (timeout, device disconnected, etc.)

---

## Troubleshooting

| Problem | Suggested fix |
|---|---|
| `No module named 'usb'` | Activate the virtual environment and run `pip install pyusb` |
| Permission denied | Check that `/etc/udev/rules.d/69-ti-nspire-python-link.rules` exists and is numbered below `70`; reload udev and replug the calculator |
| No devices found | Verify the USB cable and udev rules; try unplugging and replugging the calculator |
| Device detected but cannot open | Check udev permissions; log out and back in after creating the rule file |
| Drag-and-drop not working | Reinstall dependencies: `pip install -r requirements.txt` |


---

## License

Copyright (C) 2026 Luigi De Paola

TI-Nspire Python Link is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License v3.0 (GPL-3.0).

---

## Contributors

- [Old-iddi](https://github.com/Old-iddi): CX II / CX II CAS support and screenshot function
