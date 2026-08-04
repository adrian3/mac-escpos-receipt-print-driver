# Bluetooth Notes

These notes capture the useful Bluetooth findings from the earlier macOS
experiments so the `Receipt Printer` app folder can stand on its own.

## Printer identity

- Device name: `BlueTooth Printer`
- Model shown on self-test: `M80-LL Thermal Printer`
- Command set: `EPSON(ESC/POS)`
- Self-test Bluetooth address: `66:22:D3:27:74:A6`

## Confirmed BLE path

The printer exposes multiple BLE write characteristics on macOS. The most
reliable raster print path found during testing is:

- Characteristic: `BEF8D6C9-9C21-4C9E-B632-BD58C1009F9F`
- Stable raster settings: 128 byte chunks, write with response, no artificial
  chunk delay

This characteristic printed the dog, butterfly, and moth first-frame raster
tests cleanly over Bluetooth. Dense full-width images can still show visible
banding, but this path avoided the raster corruption seen on other
characteristics.

## Discovered BLE services

- `49535343-FE7D-4AE5-8FA9-9FAFD205E455`
  - `49535343-1E4D-4BD9-BA61-23C647249616` (`notify`)
  - `49535343-8841-43F4-A8D4-ECBE34729BB3` (`write-without-response`, `write`)
- `E7810A71-73AE-499D-8C15-FAA9AEF0C3F2`
  - `BEF8D6C9-9C21-4C9E-B632-BD58C1009F9F` (`write-without-response`, `write`, `read`, `notify`, `indicate`)
- `000018F0-0000-1000-8000-00805F9B34FB`
  - `00002AF1-0000-1000-8000-00805F9B34FB` (`write-without-response`, `write`)

All three writable characteristics accepted text probes. For full raster
printing, `BEF8D6C9-9C21-4C9E-B632-BD58C1009F9F` was the reliable channel.
`00002AF1-0000-1000-8000-00805F9B34FB` produced raster gibberish during
testing.

## Failed or rejected experiments

These are recorded to avoid repeating them during future tuning:

- Larger BLE raster chunks were not reliable across images. Some values printed
  one source image, then produced gibberish on another. The app default is kept
  at the cross-image confirmed 128 byte size.
- `00002AF1-0000-1000-8000-00805F9B34FB` accepted simple text but produced
  raster gibberish.
- Printer tuning commands tried during testing, including `ESC 7 ...` and
  `GS ( K ...`, produced gibberish or disconnects on this printer.
- Splitting one image into separate raster bands made the visible banding worse
  because the boundaries became more distinct.
- Experimental dithering modes are not part of the browser path. The stable app
  path scales, thresholds, and sends the raster bytes directly.

## RFCOMM / classic Bluetooth

macOS also exposed a serial-style device during probing:

- `/dev/cu.BlueToothPrinter`

Writes over that path were inconsistent and did not yield a reliable print
workflow, so the current source of truth for Bluetooth printing is BLE.
