TI-Nspire Python Link - standalone Linux build
==============================================

Start the application:

    ./TI-Nspire-Python-Link

Python, the Python libraries and ffmpeg (for screen recording) are included:
nothing else needs to be installed. The ffmpeg licence is in
ffmpeg-LICENSE.txt; script/linux/ffmpeg.sh in the project builds it.

AppImage
--------

The same application is also available as a single .AppImage file: make it
executable (chmod +x) and start it. It needs FUSE, which desktop distributions
normally have (package fuse3, or libfuse2 on older ones). Without FUSE, start it
with:

    APPIMAGE_EXTRACT_AND_RUN=1 ./TI-Nspire-Python-Link-linux-x86_64.AppImage

The udev rule below is inside the AppImage too: extract it with
./TI-Nspire-Python-Link-linux-x86_64.AppImage --appimage-extract 'usr/lib/*/69-*'

USB access without root (once per computer)
-------------------------------------------

Install the udev rule included in this folder, then unplug and replug the
calculator:

    sudo cp 69-ti-nspire-python-link.rules /etc/udev/rules.d/
    sudo udevadm control --reload-rules
    sudo udevadm trigger

The file must keep a number below 70, so that it runs before systemd's
70-uaccess.rules.
