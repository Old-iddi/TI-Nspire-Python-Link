# TI-Nspire Python Link

**TI-Nspire Python Link** is a free desktop application for managing files on **TI-Nspire** graphing calculators over USB. It provides a graphical file manager that lets you browse the calculator's storage, transfer files and folders to and from your computer, and inspect device information.

This project was created because I needed a TI-Nspire file manager that runs on **Linux**.

A further advantage of writing the application in **Python** is that it can run on virtually any operating system (Windows, macOS, Linux, and others) as long as Python 3 and the required dependencies are available.

---

## Ways to run the application

You can use TI-Nspire Python Link in four ways. The ready-made apps (1, 2 and 3) need no Python and nothing else to install: Python, the libraries and ffmpeg (for recording) are already inside. Download them from the [Releases page](https://github.com/depaolaluigi123/TI-Nspire-Python-Link/releases).

### 1. Linux: AppImage or archive

Three builds are published: the **standard** one (`TI-Nspire-Python-Link-linux-x86_64.tar.gz` / `.AppImage`) needs glibc 2.30 or newer; the **old_distros** one (`...-old_distros.tar.gz` / `.AppImage`) works on older distributions with glibc 2.28 or newer; the **manylinux2014** one (`...-manylinux2014.tar.gz` / `.AppImage`) goes back to glibc 2.17; the oldest supported releases are CentOS/RHEL 7, Debian 8 and Ubuntu 13.04, and any distribution with glibc 2.17 or newer works. Use the standard build unless the program does not start, then try old_distros and finally manylinux2014.

- **AppImage** (`TI-Nspire-Python-Link-linux-x86_64.AppImage`, or `...-old_distros.AppImage`, or `...-manylinux2014.AppImage`): a single file. Make it executable and start it:
  ```bash
  chmod +x TI-Nspire-Python-Link-linux-x86_64.AppImage
  ./TI-Nspire-Python-Link-linux-x86_64.AppImage
  ```
  It needs FUSE, which desktop distributions normally have (package `fuse3`, or `libfuse2` on older systems). Without FUSE start it with `APPIMAGE_EXTRACT_AND_RUN=1 ./TI-Nspire-Python-Link-linux-x86_64.AppImage`.
- **Archive** (`TI-Nspire-Python-Link-linux-x86_64.tar.gz`): a folder with the same application. Extract it and start the program inside it:
  ```bash
  tar xzf TI-Nspire-Python-Link-linux-x86_64.tar.gz
  ./TI-Nspire-Python-Link/TI-Nspire-Python-Link
  ```
  Keep the whole folder together: the program needs the `_internal` folder next to it. The folder also contains the udev rule file (see [Linux USB Permissions](#linux-usb-permissions)).

Requirements: a 64-bit (x86_64) desktop Linux, with glibc 2.30 or newer for the standard build (for example Ubuntu 20.04 or Debian 11 and later), glibc 2.28 or newer for the old_distros build (for example Debian 10 or RHEL/Rocky 8), or glibc 2.17 or newer for the manylinux2014 build (oldest: CentOS/RHEL 7, Debian 8, Ubuntu 13.04). The only thing to set up is the **udev rule** that lets the user reach the calculator without root: do it once, as described in [Linux USB Permissions](#linux-usb-permissions).

### 2. macOS: app

Download `TI-Nspire-Python-Link-macos.zip`, unzip it and move **TI-Nspire Python Link.app** to Applications. It runs on Intel Macs (macOS 10.14 or later) and on Apple Silicon (macOS 11 or later), and includes everything, ffmpeg too. No USB permissions need to be set up.

The app is not signed with an Apple Developer certificate (it only has a local signature and is not notarized), so macOS blocks it the first time. To open it anyway, do one of these:
- Control-click the app, choose **Open** and confirm;
- on macOS 15 or later: try to open it, then go to **System Settings → Privacy & Security** and choose **Open Anyway**;
- or run `xattr -dr com.apple.quarantine "/Applications/TI-Nspire Python Link.app"` in the Terminal.

If you record with the microphone, macOS asks for permission the first time.

### 3. Windows: app

Download `TI-Nspire-Python-Link-windows-x86_64.zip`, extract it and start `TI-Nspire-Python-Link.exe` inside the `TI-Nspire-Python-Link` folder. Keep the whole folder together: the program needs the `_internal` folder next to it. It runs on 64-bit Windows 10 and 11 and includes everything, ffmpeg too.

The app is not signed, so Windows SmartScreen may warn the first time: choose **More info**, then **Run anyway**.

The only thing to set up, once per computer, is the **WinUSB driver** for the calculator, which libusb needs:
1. connect the calculator and switch it on;
2. download [Zadig](https://zadig.akeo.ie) and start it;
3. choose **Options → List All Devices** and select the calculator ("TI-Nspire" or similar);
4. choose **WinUSB** as the target driver and press **Install Driver** (or **Replace Driver**).

The TI-Nspire software from Texas Instruments uses its own driver: after the change it no longer sees the calculator. To go back, open Device Manager, right-click the calculator, choose **Uninstall device**, tick **Delete the driver software for this device** and replug the calculator.

The Windows app is the newest of the three: if something does not work, please open an issue.

### 4. Any system with Python (Windows, macOS, Linux)

Run the program from the source code with Python, following the guide below (**Requirements**, **Setup**, **Running the Application**). The simplest way to get the program for this is `TI-Nspire-Python-Link-python.zip` on the Releases page: it contains only the sources, the launch scripts, the udev rule and a simplified README.

---

## Features

### File management
- **Browse** the calculator filesystem with a path bar, back navigation, and refresh
- **Upload** individual files or entire folders from your computer
- **Download** selected items or folders to your computer
- **Copy**, **move**, **rename**, and **delete** files and directories (copy, move and rename never overwrite an existing item; uploads ask before replacing files). **Copy** and **Move** (also in the right-click menu) put the selected items on a clipboard; open the destination folder and press **Paste** to copy or move them there. The keyboard shortcuts **Ctrl+C**, **Ctrl+X** (move) and **Ctrl+V** work on the file list that has the focus (**Cmd** on macOS); **Delete** or **Backspace** deletes the selected items (with the usual confirmation); in the path box all these keys keep their normal text meaning. Pasting a copy into a folder that already has files with the same names asks what to do: **Cancel**, **Keep both** (the new files get a number, folders are merged) or **Replace** (existing files are overwritten safely; a file and a folder with the same name are never overwritten, the copy is numbered). Items that were deleted or renamed after Copy/Move leave the clipboard by themselves. A copied selection can be pasted several times, in different folders; a moved one only once. Pasting a move into the folder the items come from does nothing but select them. Pasting a copy there asks first: files are copied as `name (1).ext` (then `(2)`, and so on) and folders are merged into themselves recursively. A folder cannot be pasted into itself or its subfolders
- **Create new folders** on the calculator
- **Multi-select operations** for batch work
- **Automatic directory size calculation** in the file list
- **Sorting**: click the **Name**, **Size** or **Modified** heading to sort by that column; click it again to reverse the order. An arrow (▲ ascending, ▼ descending) marks the sorted column. Folders always stay above the files, in both directions; names are compared ignoring upper and lower case, and the folders are reordered as their sizes are calculated
- **Dual mode** (split file system view): in the **File system view** box above the file list, tick **Dual mode** to show two file panes, each with its own folder, path bar and buttons, and choose **Left / Right** or **Top / Bottom**. Drag files or folders from one pane to the other (or onto a folder of the other pane), or copy or move in one pane and paste in the other (the clipboard is shared by the two panes). After every change both panes are updated. Folders, sorting, orientation and dual mode are remembered (the last two between sessions)
- **Modification date** column (see the note below)
- **Backup** of the whole calculator to a `.zip` archive and **restore** from it (buttons in the calculator panel). The restore asks for confirmation, checks the free space first and replaces only the files with the same name, leaving everything else untouched. Both can be interrupted with the Stop button of the progress window: a stopped backup leaves no file on the computer, a stopped restore keeps the files already copied to the calculator (the file in transfer is always finished first). Only `.tns` files are saved: they are the only files the calculator accepts back. System files such as `NspireLogs.zip` are left out and listed at the end

### Drag and drop
When [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) is installed (included in `requirements.txt`):
- Drop files or folders from your desktop onto the application gui to upload them
- Drag items to move them into another folder
- Drag items outside the application window to download them to your computer

### Device support
- Automatic USB device detection with hot-plug monitoring
- Works with classic TI-Nspire models (Clickpad, Touchpad, CX, CX CAS)
- **CX II / CX II CAS** supported through the additional NNSE USB transport layer (as in libnspire's `cx2.cpp`)
- Displays calculator name, OS version, storage usage, RAM usage and battery status. The calculator only reports a status (OK, low, external power), not a percentage; some models, such as the CX, report nothing

Calculators without a clock (CX, CX CAS) count dates from when they were switched on, so their dates are meaningless and shown as "—".

### Screenshots, live view and recording
- **Screenshot** of the calculator screen, with preview, saved as **JPG** (default, quality 80%) or **PNG**. Quality and compression can be set in **⚙ Options**
- **Copy to clipboard** after each capture (optional). See the note below
- **Quick save** (optional): each capture is saved without questions in a folder and with a name chosen in the options. The folder can be typed or picked with **Browse…**, and both are remembered for the next sessions. If the folder does not exist, the program offers to create it. If the file already exists, you can replace it, keep both (`name (2).jpg`) or cancel
- **Live view** of the calculator screen (about 2–3 frames per second over USB on the CX). File operations keep working during the live view
- **Recording** of the live view to **MP4** or **MKV**, video only by default. The microphone can be recorded too: choose it in the options and lower its volume if needed (from 0 dB down to −40 dB)
- **Remote control** (🎮 button): a window shows the screen in large size next to the keypad of the connected model (TI-Nspire CX / CX CAS, CX II / CX II CAS, Touchpad or Clickpad, chosen automatically and changeable). The keypad has the same keys, labels and colours as the calculator, drawn with simple shapes (not a picture of it); the small labels above the keys (on the keys, on the Clickpad) are their ctrl functions. The keys you click, or type on the computer keyboard, are pressed on the calculator; ctrl + shift turns capitals on (CAPS). Letters, digits, operators, arrows, Enter, Esc, Tab and Backspace work from the keyboard; Ctrl+Enter gives the approximate result. Left-clicking a point of the screen image moves the calculator's touchpad pointer there and clicks (the OK button), e.g. to select a file in the Documents browser. The screen is refreshed 2–3 times per second, so each key shows its effect after a moment. Under the screen there are the same Take Screenshot, Save, Record and Options buttons as in the main window

> **Note on the remote control.** The key presses use a USB service of the calculator that Texas Instruments does not document. Its format comes from [libticalcs](https://github.com/debrouxl/tilibs) (TiLP project). It was tested on a TI-Nspire CX CAS with OS 4.5.3, the only keypad that could be tested: there every key works, including trig and e^x, whose codes were found by trying the free key numbers. No code exists for the scratchpad key, help (ctrl + trig) and capture (ctrl + .): the keypad says so when they are clicked. Switching off (ctrl + on) is never sent. The CX II, Touchpad and Clickpad keypads use the same codes but have not been tested on those calculators.

> **Note on the clipboard.** Images are copied with the Python library [copykitten](https://pypi.org/project/copykitten/), installed with the other dependencies, so no program of the operating system is needed on Windows, macOS or Linux (X11). On Linux the clipboard content normally belongs to the program that copied it and disappears when that program is closed. To avoid this, the copy leaves a small background process that keeps the image available even after TI-Nspire Python Link is closed. The process ends by itself as soon as something else is copied. Only if the library cannot be used (for example in a Wayland session without X11 support), `wl-copy` or `xclip` are used when installed.

The options are saved in `~/.config/ti-nspire-python-link/settings.json` (`%APPDATA%\ti-nspire-python-link` on Windows).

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

> This section and the next ones up to **Running the Application** describe way 4 (running from source with Python). The ready-made Linux, macOS and Windows apps do not need any of it.

- **Python** 3.7 or newer
- **libusb** (system library for USB access)
- Python packages listed in `requirements.txt`:
  - `pyusb` - USB communication
  - `tkinterdnd2` - drag-and-drop support in the GUI
  - `Pillow` - JPG screenshots (PNG works without it)
  - `copykitten` - copying screenshots to the clipboard
- **tkinter** - install the `python3-tk` system package if it is not already available
- Optional:
  - **ffmpeg** - needed only to record the live view
  - **wl-clipboard** or **xclip** - only for the clipboard on Linux, when copykitten cannot be used (e.g. Wayland without X11 support)

### System packages

**Debian / Ubuntu / Mint**
```bash
sudo apt-get update
sudo apt-get install python3-venv python3-pip python3-tk libusb-1.0-0-dev
# optional: recording
sudo apt-get install ffmpeg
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

On Linux, you need udev rules to access the calculator without root privileges. This applies to every way of running the application (the Linux archive already contains the rule file, `69-ti-nspire-python-link.rules`: copy it to `/etc/udev/rules.d/` and follow steps 3 and 4 below). The file **must** be numbered below `70` (e.g. `69-ti-nspire-python-link.rules`) so it runs before systemd's `70-uaccess.rules`, which grants USB access to the logged-in user for PDA-tagged devices.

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

## Building the standalone apps

The ready-made apps are created by one script, which works out by itself whether it runs on macOS, Linux or Windows (each app can only be built on its own system). The script only builds the apps; it does not start them:

```bash
./script/build.sh
```

Everything the script downloads is checked against a SHA-256 hash written in the scripts, and the Python packages are installed with `--require-hashes`: a file that is not exactly the expected one is refused. The results are put in `dist/`; the intermediate files go in `build/` and are reused by the next builds. Neither folder is stored in Git. The needed internet access is only for the first build.

On every system the script also always creates `dist/TI-Nspire-Python-Link-python.zip`: the program only (sources, launch scripts, udev rule, a simplified README and the offline libraries guide, in English and Italian), to run with Python and a virtual environment. It is not tied to an operating system; the offline libraries are not included, because they depend on the operating system and the Python version.

### macOS

Build it on a Mac, from a clone of the repository (the version number is taken from the Git tags, see [Automatic builds and releases](#automatic-builds-and-releases-github-actions)). Install first:
1. the **Xcode Command Line Tools**: `xcode-select --install`
2. **Homebrew** ([brew.sh](https://brew.sh)) and then `brew install tcl-tk@8`. The Tcl/Tk 8.6 headers are needed to compile drag and drop for Apple Silicon; if they are installed elsewhere, set the `TK86_INCLUDE` variable to their folder.

Everything else is downloaded by the script: the Python 3.11 installer from python.org, the sources of FFmpeg, libusb and tkdnd, and the Python packages. It compiles them for Intel and Apple Silicon and merges them into one app. You get:
- `dist/TI-Nspire Python Link.app`: the application
- `dist/TI-Nspire Python Link.zip`: the same app compressed, the file to upload to the Releases page

### Linux

The build runs in **Docker** containers. Three variants are produced:
- `standard`: based on Debian 11, for glibc 2.30 or newer.
- `old_distros`: based on Debian 10, for glibc 2.28 or newer. It is meant for older distributions that the standard build cannot start on, such as Debian 10 and RHEL/Rocky/AlmaLinux 8; it does not go back as far as Debian 9, Ubuntu 18.04 or CentOS 7 (their glibc is older than 2.28).
- `manylinux2014`: based on CentOS 7, for glibc 2.17 or newer. It is the maximum-compatibility build: its oldest supported releases are CentOS/RHEL 7, Debian 8 and Ubuntu 13.04, and anything with glibc 2.17 or newer works. It is the most expensive build: the container has no shared Python, so the build compiles CPython 3.11 from source.

Docker is the only thing to install:
```bash
sudo apt-get install docker.io
sudo usermod -aG docker $USER      # then log out and in again
```
The first build downloads the container images (about 1 GB each) and compiles a small FFmpeg with only what the recorder uses; the next builds reuse it (`build/linux-standard/ffmpeg/`, `build/linux-old_distros/ffmpeg/` and `build/linux-manylinux2014/ffmpeg/`). The manylinux2014 build also compiles a shared CPython once, kept in `build/linux-manylinux2014/python/`. You get, in `dist/`, one folder per variant containing only the archive and the AppImage (the unpacked application stays in `build/`):
- `linux-standard/TI-Nspire-Python-Link-linux-x86_64.tar.gz`
- `linux-standard/TI-Nspire-Python-Link-linux-x86_64.AppImage`
- `linux-old_distros/TI-Nspire-Python-Link-linux-x86_64-old_distros.tar.gz`
- `linux-old_distros/TI-Nspire-Python-Link-linux-x86_64-old_distros.AppImage`
- `linux-manylinux2014/TI-Nspire-Python-Link-linux-x86_64-manylinux2014.tar.gz`
- `linux-manylinux2014/TI-Nspire-Python-Link-linux-x86_64-manylinux2014.AppImage`

**What makes `old_distros` different.** It is the same application, but PyInstaller runs inside Debian 10 instead of Debian 11. Since PyInstaller bundles the non-system libraries found on the build system, the resulting bundle requires glibc 2.28 instead of 2.30 and carries older libraries with it: PulseAudio 12.2, systemd 241, Tcl/Tk 8.6.9 and an FFmpeg compiled against Debian 10. This is exactly what lets it start on older distributions. It works on modern distributions too (glibc is backward compatible), but there the standard build is preferable because it ships newer libraries and fewer known vulnerabilities. The Debian 10 base is end-of-life and receives no security updates, so treat `old_distros` as a compatibility build, not the default one. The AppImage script adapts to the older `mksquashfs` (zstd when available, otherwise gzip, which the AppImage runtime also reads; no `-quiet` if unsupported). FUSE and the udev rule work the same way.

**What makes `manylinux2014` different.** It runs in the official PyPA `manylinux2014` image (CentOS 7), so everything it bundles is built against glibc 2.17: Tcl/Tk 8.6, OpenSSL 3.5, PulseAudio 10, systemd 219 and an FFmpeg compiled on CentOS 7. That is what allows it to start on the oldest releases with glibc 2.17 (CentOS/RHEL 7, Debian 8, Ubuntu 13.04) and on anything newer. The price is a heavier build: the image ships a static CPython, while PyInstaller requires a shared `libpython`, so the build compiles CPython 3.11.18 with `--enable-shared` inside the container (cached in `build/linux-manylinux2014/python/`). Being based on an end-of-life distribution, it carries older libraries and more known vulnerabilities than the other two builds; use it only when the standard and old_distros builds do not start.

The build is made for the architecture of the computer that runs it; only x86_64 has been tested. The packing is done by PyInstaller; the AppImage is the official AppImage runtime (a pinned download) followed by a SquashFS image of the application.

### Windows

The build runs in an **MSYS2** shell, which provides the compiler for libusb and FFmpeg; the application itself is packed by PyInstaller with the normal Windows Python. Install first:
1. **Python 3.11** for Windows from [python.org](https://www.python.org/downloads/windows/) (with the `py` launcher);
2. **MSYS2** ([msys2.org](https://www.msys2.org)); then, in the **MSYS2 UCRT64** shell:
   ```bash
   pacman -S --needed make diffutils tar xz bzip2 curl git mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-pkgconf
   ```

Then, from the root of the project in the same shell, run `./script/build.sh` (or only the Windows part with `bash script/windows/build.sh`). Set the `PYTHON` variable if Python 3.11 is not reachable as `py -3.11`, for example `PYTHON=/c/Python311/python.exe`. The first build downloads and compiles libusb and a small FFmpeg with only what the recorder uses (microphone through DirectShow); the next builds reuse them (`build/windows/libusb/` and `build/windows/ffmpeg/`). Both are linked so that they need only Windows' own libraries. You get `dist/windows/TI-Nspire-Python-Link-windows-x86_64.zip`, which contains the `TI-Nspire-Python-Link` folder with the application (the unpacked application stays in `build/windows/dist/`).

---

## Project structure

```
ti-nspire-python-link/
├── main.py                       Entry point
├── launch-offline-libraries.sh   Offline venv setup and launch
├── launch.sh                     Online venv setup and launch
├── assets/
│   ├── icon.png                  Application icon, for every system
│   └── make_icon.py              Script that draws the icon
├── script/
│   ├── build.sh                  Builds the standalone apps (macOS, Linux or Windows)
│   ├── macos/                    macOS build (universal app)
│   ├── macos.spec                Alternative PyInstaller file for macOS, not used by build.sh
│   ├── linux/                    Linux build (Docker, FFmpeg, AppImage, udev rule)
│   ├── linux.spec                PyInstaller file of the Linux build
│   ├── windows/                  Windows build (MSYS2: libusb, FFmpeg)
│   ├── windows.spec              PyInstaller file of the Windows build
│   └── python/                   Python package (zip) for running from source, with its READMEs
├── .github/workflows/build.yml   Builds every app in GitHub Actions, releases them on tags
├── offline/
│   ├── README-OFFLINE.md         Maintenance guide (English)
│   ├── README-OFFLINE-it.md      Maintenance guide (Italian)
│   └── libraries/                Local library cache (not in Git)
├── link/
│   ├── gui.py                    Tkinter GUI
│   ├── usb_device.py             Device manager and high-level file API
│   ├── protocol.py               USB protocol implementation
│   ├── screenshot.py             Screen capture decoding, PNG/JPG encoding
│   ├── live_view.py              Continuous screen capture
│   ├── recorder.py               Live view recording with ffmpeg
│   ├── keys.py                   Calculator key codes and computer keyboard mapping
│   ├── keypads.py                Keypads of each model (layout, labels, colours)
│   ├── remote.py                 Sending key presses in order
│   ├── clipboard.py              Copying images to the clipboard
│   ├── settings.py               Saved options
│   ├── languages/                UI strings (English, Italian)
│   └── debug_config.py           Debug logging setup (set DEBUG=1)
└── requirements.txt
```

---

## Development

The test suites in `test/` are plain `unittest` scripts (no extra test framework needed).

### Prerequisites
- The virtual environment with the dependencies installed (see [Setup](#setup)); run the commands below from the project root with that environment active (or use `.venv/bin/python` instead of `python`)
- **Device and GUI suites only:** a calculator connected via USB, **switched on, unlocked and on its home screen** (not in a document or a menu), with no other program using it (close the application, TI-Nspire software and other tools)
- **Linux:** the udev rule from [Linux USB Permissions](#linux-usb-permissions), so no root is needed (`script/linux/69-ti-nspire-python-link.rules`)
- **GUI suite only:** a graphical session (a display); it opens the real window. The offline suites also use a display for a few widget tests, which are skipped when there is none
- Optional: `ffmpeg` (and `ffprobe`) for the recording tests; they are skipped when it is missing. The tests that record the microphone are skipped when the computer has no microphone

### The suites

| Suite | Calculator | What it covers |
|---|---|---|
| `test/test_protocol_offline.py` | no | USB packet layer and parsers of the calculator replies (the device-info bytes are a real capture whose calculator ID was replaced by a dummy one) |
| `test/test_features_offline.py` | no | screenshots and image formats, settings, quick-save names, recording, backup archives, live view, clipboard, remote-control keys and keypads, file list sorting, copy/move clipboard and Paste button, numbered copy names, button hover and wrapping, and the saved file-view options |
| `test/test_device_ops.py` | yes | every device operation of `NspireDevice` / `DeviceManager` (files, folders, copy, move, duplicate in place, rename, backup and restore, screenshots, live view, recording) |
| `test/test_gui_ops.py` | yes | the real window driven like a user (dialogs replaced by fakes): file browser, sorting, dual mode, copy/move/paste clipboard, transfers, backup and restore, screenshot panel, options, remote control, language change. The Tk main loop runs in the main thread and the tests in a background thread |

```bash
python test/test_protocol_offline.py
python test/test_features_offline.py
python test/test_device_ops.py
python test/test_gui_ops.py            # opens the GUI
```

The offline and device suites are normal `unittest` scripts, so a single test class or method can be run with the standard syntax, for example `python test/test_device_ops.py TestListDir.test_list_root` (add `-v` for the name of every test).

The GUI suite accepts one or more name patterns and runs only the tests whose name (class or method) contains one of them:
```bash
python test/test_gui_ops.py Sorting DualMode      # only the sorting and dual-mode tests
python test/test_gui_ops.py TestMoveSelected
```

### Without a calculator: the simulator

The device and GUI suites can also run against a simulated calculator, `test/simulator.py`, so that they work without a calculator (this is how GitHub Actions runs them). Set `TI_NSPIRE_SIMULATOR` to the model to simulate, `cx` (TI-Nspire CX CAS) or `cx2` (CX II CAS):
```bash
TI_NSPIRE_SIMULATOR=cx python test/test_device_ops.py
TI_NSPIRE_SIMULATOR=cx2 python test/test_gui_ops.py
```
On a Linux computer without a graphical session, run the GUI suite with `xvfb-run -a -s "-screen 0 1920x1080x24"` in front.

The simulator takes the place of libusb, under pyusb: the application code runs unchanged, down to the USB packets. It simulates the USB link (NavNet packets with their acknowledgements on the CX, NNSE frames on the CX II), the device information, screenshots, key presses and pointer events, and a calculator file system that behaves as a real one does (names that ignore upper and lower case, only `.tns` files, at most 10 nested folders, native copy limited to 32 KiB, `NspireLogs.zip` that never answers). The screen is a simple menu whose selected row follows the arrow keys.

The simulator answers as the code expects, so it finds regressions but cannot prove that a real calculator agrees: run the suites on a real calculator too before a release. The three tests that click in the calculator's Documents browser are skipped with the simulator; a test that only runs with the simulator checks that key presses and pointer events reach the calculator as sent. The CX II link layer follows libnspire and has never been compared with a real CX II.

### What the tests touch
- On the calculator, the device and GUI suites only create and use the `/_devtest`, `/_devtest2`, `/_guitest` and `/_guitest2` folders, and delete them when they finish (also after a failure). Apart from that the tests only read from the calculator (the full-backup tests read all its files and write the archive on the computer, in a temporary folder) and press navigation keys on it (Home and the arrows): this is why it must be on the home screen. No document or file outside those folders is changed
- On the computer the tests only write in temporary folders, which they remove. The settings are isolated: the GUI and offline suites set `TI_NSPIRE_LINK_CONFIG_DIR` to a temporary folder, so your real settings are never read or changed, and the quick-save folder is a temporary one, never your Pictures folder
- The calculator OS upload test is always skipped: it would flash the OS of a real calculator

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
| "JPG needs the Pillow library" | `pip install -r requirements.txt`, or choose PNG in ⚙ Options |
| Recording not available | Install `ffmpeg` |
| Clipboard copy not available | `pip install -r requirements.txt`; on Wayland without X11 support install `wl-clipboard` |
| The Linux AppImage does not start ("Cannot mount AppImage") | Install FUSE (`fuse3`, or `libfuse2` on older systems), or start it with `APPIMAGE_EXTRACT_AND_RUN=1 ./TI-Nspire-Python-Link-linux-x86_64.AppImage` |
| macOS says the app cannot be opened or is damaged | The app is not signed with a developer certificate: see the first-start steps in [macOS: app](#2-macos-app) |
| No devices found on Windows | Install the WinUSB driver for the calculator with Zadig: see [Windows: app](#3-windows-app) |
| Windows protected your PC (SmartScreen) | The app is not signed: choose **More info**, then **Run anyway** |


---

## License

Copyright (C) 2026 Luigi De Paola

TI-Nspire Python Link is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License v3.0 (GPL-3.0).

---

## Contributors

- [Old-iddi](https://github.com/Old-iddi): CX II / CX II CAS support and screenshot function
- [lolgab](https://github.com/lolgab): Windows app and automatic builds and releases with GitHub Actions

Code and data from other free projects, used under their licences (compatible with GPL-3.0):

- [libticalcs](https://github.com/debrouxl/tilibs) (TiLP project, GPL v2 or later): the remote control key codes come from `keysnsp.h` (© 2016 Lionel Debroux) and the key-press packet format from `nsp_cmd.cc` (`nsp_cmd_s_key`, © 1999-2005 Romain Liévin).
- [libnspire](https://github.com/Vogtinator/libnspire) (GPL v3 or later): the NNSE transport of the CX II / CX II CAS (`cx2.cpp`) and the battery, hardware type and run level codes of the calculator information.
