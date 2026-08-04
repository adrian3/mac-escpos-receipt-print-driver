# ReceiptPrinter iOS

Native SwiftUI prototype for printing GIFs directly from an iPhone to the BLE receipt printer.

The existing Mac web server remains at the project root. This folder is a separate iOS app:

- `ReceiptPrinter.xcodeproj`: Xcode project
- `ReceiptPrinter/`: Swift app source and bundled resources
- `ReceiptPrinter/Resources/DemoGIFs/`: demo GIFs copied into the app bundle

## Printer assumptions

- BLE device name hint: `BlueTooth Printer`
- Writable characteristic: `49535343-8841-43F4-A8D4-ECBE34729BB3`
- ESC/POS raster width: `576px`
- BLE writes start conservatively at `20` byte chunks with response

## First run

1. Open `ReceiptPrinter.xcodeproj` in Xcode.
2. Select your iPhone as the run destination.
3. In Signing & Capabilities, choose your personal team if Xcode asks.
4. Build and run.
5. Tap `Scan`, connect to `BlueTooth Printer`, choose a demo GIF, then print.

If the printer connects but drops bytes, tune `chunkSize` and delays in `BluetoothPrinter.swift`.
