# Receipt Printer Mac Drivers

Printing to a receipt printer shouldn't be so hard. My setup is a Mac and a "Aibecy POS-8001DD 80mm Mini Portable Wireless Thermal Printer." It's a generic Bluetooth printer with limited support or documentation. There are no print drivers that work with it for a Mac. This project contains a local web utility, USB and Bluetooth backends, and the notes from my experiments. This probably works on other wireless Bluetooth receipt printers but I can't guarantee it. 

## What it does

- opens a local page
- lets you choose an image
- previews the image in the browser
- sends the image over the confirmed Bluetooth BLE printer path by default
- supports the local ESC/POS printer backends in `mac_ble_backend.py` and `mac_usb_backend.py`
- scales images to the printer's full width (`576px`) without cropping
- can add top/bottom raster padding, rotate 180 degrees, and pause between GIF frames
- can print all GIF frames, the first frame, or a custom frame range

## Project layout

- `server.py`: local web app served at `127.0.0.1:4317`
- `mac_usb_backend.py`: working USB ESC/POS backend
- `mac_ble_backend.py`: working BLE ESC/POS backend for the `BlueTooth Printer`
- `print_pipeline.py`: shared frame preparation, scaling, and ESC/POS raster generation
- `test_print_pipeline.py`: non-printing regression checks for GIF frame padding
- `ble_escpos_printer.py`: standalone BLE command-line printer utility
- `docs/bluetooth-notes.md`: preserved hardware and protocol notes from discovery/probing

## Local URL

- `http://127.0.0.1:4317/`

## Launcher

- `Launch-Receipt-Printer.command`

The launcher prefers:

1. `Receipt Printer/.venv/bin/python`
2. `/tmp/money-printer-venv/bin/python`
3. `python3`

## Dependencies

The backend needs:

- `pyusb`
- `pillow`
- `bleak`
