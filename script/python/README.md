# TI-Nspire Python Link (Python version)

**TI-Nspire Python Link** is a free desktop application for managing files on **TI-Nspire** graphing calculators over USB: browse the calculator's storage, transfer files and folders to and from your computer, take screenshots and inspect device information.

This folder contains the program to run from source with Python and a virtual environment. The ready-made apps (no Python needed) are on the [Releases page](https://github.com/depaolaluigi123/TI-Nspire-Python-Link/releases); the full documentation is at https://github.com/depaolaluigi123/TI-Nspire-Python-Link .

Italian version: [README-it.md](README-it.md)

## Contents of the folder

- `main.py`, `link/`: the program
- `requirements.txt`: Python libraries needed
- `launch.sh`: creates the virtual environment, installs the libraries from PyPI and starts the program
- `launch-offline-libraries.sh`: the same, but installing from `offline/libraries/` without PyPI
- `offline/libraries/`: empty folder for the offline libraries
- `offline/README-OFFLINE.md`, `offline/README-OFFLINE-it.md`: how to download and keep the offline libraries up to date
- `69-ti-nspire-python-link.rules`: udev rule for Linux
- `LICENSE`

## Requirements

- **Python** 3.7 or newer
- **tkinter** (graphical interface)
- **libusb** (system library for USB access)
- Optional: **ffmpeg** (only to record the live view); **wl-clipboard** or **xclip** (only for the clipboard on Linux, e.g. Wayland without X11 support)

**Linux (Debian / Ubuntu / Mint)**
```bash
sudo apt-get update
sudo apt-get install python3-venv python3-pip python3-tk libusb-1.0-0-dev
# optional: recording
sudo apt-get install ffmpeg
```

**macOS**
- A Python 3 with Tk: the installer from python.org includes it; with Homebrew Python also run `brew install python-tk`.
- libusb: `brew install libusb`
- Optional, recording: `brew install ffmpeg`

## Make the calculator recognised

**Linux.** You need a udev rule to access the calculator without root privileges. The file `69-ti-nspire-python-link.rules` is in this folder:

```bash
sudo cp 69-ti-nspire-python-link.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Then unplug and replug the calculator. The file contains these lines:

```
# TI-Nspire
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e012", ENV{ID_PDA}="1"
# TI-Nspire CX II
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e022", ENV{ID_PDA}="1"
```

The file name must stay numbered below `70`, so that it runs before systemd's `70-uaccess.rules`, which grants USB access to the logged-in user for PDA-tagged devices.

**macOS.** No permissions or udev rule are needed: only libusb must be installed (see above).

## Create the virtual environment (manual)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

The launch scripts below do all this automatically, in the `.venv` folder.

## Start the program

**`./launch.sh`** creates `.venv` if missing, installs or updates the libraries from PyPI (internet needed) and starts the program.

**`./launch-offline-libraries.sh`** installs only from `offline/libraries/`, without PyPI. That folder is empty in this archive: download the libraries once, from this folder, with

```bash
pip download -r requirements.txt -d offline/libraries
```

This needs internet once. Use the same operating system and Python version that will run the program, because some packages are platform-specific. If the folder is empty but the libraries are already in `.venv`, the program starts anyway; otherwise the script stops with an error.

If the scripts are not executable after extracting (`Permission denied`), run `chmod +x launch.sh launch-offline-libraries.sh`, or start them with `bash launch.sh`.

## Troubleshooting

| Problem | Suggested fix |
|---|---|
| `No module named 'usb'` | Activate the virtual environment and run `pip install -r requirements.txt` |
| Permission denied / no devices found (Linux) | Install the udev rule (see above), reload udev, replug the calculator; log out and back in if it still fails |
| `No module named '_tkinter'` / tkinter missing | Install `python3-tk` (Linux) or `python-tk` with Homebrew (macOS) |
| macOS Apple Silicon: `No backend available` | If libusb was installed by Homebrew in `/opt/homebrew/lib` and is not found, try `export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` before launching |
| Recording not available | Install `ffmpeg` |
| Clipboard copy not available on Wayland | Install `wl-clipboard` |

## License

GPL-3.0, see `LICENSE`.
