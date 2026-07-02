# Bluetooth Notes

These notes capture the useful Bluetooth findings from the earlier macOS
experiments so the `Receipt Printer` app folder can stand on its own.

## Printer identity

- Device name: `BlueTooth Printer`
- Model shown on self-test: `M80-LL Thermal Printer`
- Command set: `EPSON(ESC/POS)`
- Self-test Bluetooth address: `66:22:D3:27:74:A6`

## Confirmed BLE path

The printer exposes a working BLE write characteristic on macOS:

- Characteristic: `49535343-8841-43F4-A8D4-ECBE34729BB3`

The first confirmed BLE print from the Mac was a three-line text test written
to that characteristic.

## Discovered BLE services

- `49535343-FE7D-4AE5-8FA9-9FAFD205E455`
  - `49535343-1E4D-4BD9-BA61-23C647249616` (`notify`)
  - `49535343-8841-43F4-A8D4-ECBE34729BB3` (`write-without-response`, `write`)
- `E7810A71-73AE-499D-8C15-FAA9AEF0C3F2`
  - `BEF8D6C9-9C21-4C9E-B632-BD58C1009F9F` (`write-without-response`, `write`, `read`, `notify`, `indicate`)
- `000018F0-0000-1000-8000-00805F9B34FB`
  - `00002AF1-0000-1000-8000-00805F9B34FB` (`write-without-response`, `write`)

Only the first write characteristic above has been confirmed to print.

## RFCOMM / classic Bluetooth

macOS also exposed a serial-style device during probing:

- `/dev/cu.BlueToothPrinter`

Writes over that path were inconsistent and did not yield a reliable print
workflow, so the current source of truth for Bluetooth printing is BLE.
