TI-Nspire Python Link - standalone Windows build
================================================

Start the application:

    TI-Nspire-Python-Link.exe

Keep the whole folder together: the program needs the _internal folder next
to it. Python, the Python libraries, libusb and ffmpeg (for screen recording)
are included: nothing else needs to be installed. The ffmpeg and libusb
licences are in ffmpeg-LICENSE.txt and libusb-LICENSE.txt;
script/windows/native.sh in the project builds them.

The program is not signed, so Windows SmartScreen may warn the first time:
choose "More info", then "Run anyway".

USB driver (once per computer)
------------------------------

The program talks to the calculator through libusb, which needs the WinUSB
driver for the calculator:

1. Connect the calculator and switch it on.
2. Download Zadig from https://zadig.akeo.ie and start it.
3. Choose Options > List All Devices, then select the calculator
   ("TI-Nspire" or similar) in the list.
4. Choose WinUSB as the target driver and press "Install Driver" (or
   "Replace Driver").

The TI-Nspire software from Texas Instruments uses its own driver: after the
change it no longer sees the calculator. To go back, open Device Manager,
right-click the calculator, choose "Uninstall device", tick "Delete the driver
software for this device" and replug the calculator.
