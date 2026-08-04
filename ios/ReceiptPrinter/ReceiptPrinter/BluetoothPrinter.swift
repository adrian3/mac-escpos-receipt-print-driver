import CoreBluetooth
import Foundation

enum PrinterConnectionState {
    case idle
    case bluetoothUnavailable
    case scanning
    case connecting
    case discovering
    case ready
    case printing
    case failed

    var title: String {
        switch self {
        case .idle:
            return "Idle"
        case .bluetoothUnavailable:
            return "Bluetooth unavailable"
        case .scanning:
            return "Scanning"
        case .connecting:
            return "Connecting"
        case .discovering:
            return "Discovering services"
        case .ready:
            return "Ready"
        case .printing:
            return "Printing"
        case .failed:
            return "Needs attention"
        }
    }

    var symbol: String {
        switch self {
        case .ready:
            return "checkmark.circle.fill"
        case .printing:
            return "printer.fill"
        case .failed, .bluetoothUnavailable:
            return "exclamationmark.triangle.fill"
        case .scanning, .connecting, .discovering:
            return "dot.radiowaves.left.and.right"
        case .idle:
            return "circle"
        }
    }
}

enum BluetoothPrinterError: LocalizedError {
    case bluetoothUnavailable
    case printerNotReady
    case missingCharacteristic
    case writeFailed(String)

    var errorDescription: String? {
        switch self {
        case .bluetoothUnavailable:
            return "Bluetooth is not powered on."
        case .printerNotReady:
            return "Connect to the printer before printing."
        case .missingCharacteristic:
            return "The printer did not expose the expected write characteristic."
        case .writeFailed(let message):
            return message
        }
    }
}

private struct PendingWrite {
    let data: Data
    let delayAfter: TimeInterval
}

final class BluetoothPrinter: NSObject, ObservableObject {
    @Published private(set) var connectionState: PrinterConnectionState = .idle
    @Published private(set) var statusMessage = "Bluetooth is starting..."
    @Published private(set) var isScanning = false

    var isConnected: Bool {
        peripheral?.state == .connected
    }

    var isReadyToPrint: Bool {
        writeCharacteristic != nil && peripheral?.state == .connected && connectionState != .printing
    }

    private let printerNameHint = "BlueTooth Printer"
    private let writeCharacteristicUUID = CBUUID(string: "49535343-8841-43F4-A8D4-ECBE34729BB3")
    private let writeChunkSize = 20
    private let chunkDelay: TimeInterval = 0.01
    private let rasterDelay: TimeInterval = 0.15

    private var central: CBCentralManager!
    private var peripheral: CBPeripheral?
    private var writeCharacteristic: CBCharacteristic?
    private var pendingWrites: [PendingWrite] = []
    private var currentWriteDelay = 0.01
    private var printCompletion: ((Result<Void, Error>) -> Void)?

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: .main)
    }

    func scanForPrinter() {
        guard central.state == .poweredOn else {
            connectionState = .bluetoothUnavailable
            statusMessage = "Turn on Bluetooth, then scan again."
            return
        }

        writeCharacteristic = nil
        isScanning = true
        connectionState = .scanning
        statusMessage = "Looking for \(printerNameHint)..."
        central.scanForPeripherals(withServices: nil, options: [CBCentralManagerScanOptionAllowDuplicatesKey: false])

        DispatchQueue.main.asyncAfter(deadline: .now() + 8) { [weak self] in
            guard let self else { return }
            if self.isScanning {
                self.central.stopScan()
                self.isScanning = false
                self.connectionState = .failed
                self.statusMessage = "Printer not found. Make sure it is powered on and nearby."
            }
        }
    }

    func disconnect() {
        pendingWrites.removeAll()
        printCompletion = nil
        writeCharacteristic = nil

        if let peripheral {
            central.cancelPeripheralConnection(peripheral)
        } else {
            connectionState = .idle
            statusMessage = "Disconnected."
        }
    }

    func print(job: PrintJob, frameFeed: Int, completion: @escaping (Result<Void, Error>) -> Void) {
        guard let peripheral, peripheral.state == .connected else {
            completion(.failure(BluetoothPrinterError.printerNotReady))
            return
        }

        guard writeCharacteristic != nil else {
            completion(.failure(BluetoothPrinterError.missingCharacteristic))
            return
        }

        connectionState = .printing
        statusMessage = "Writing ESC/POS data over BLE..."
        printCompletion = completion
        pendingWrites = buildWrites(for: job, frameFeed: frameFeed)
        writeNextChunk()
    }

    private func buildWrites(for job: PrintJob, frameFeed: Int) -> [PendingWrite] {
        var writes: [PendingWrite] = []
        appendPayload(Data([0x1b, 0x40]), to: &writes, delayAfterLastChunk: chunkDelay)

        for (index, raster) in job.rasterFrames.enumerated() {
            appendPayload(raster, to: &writes, delayAfterLastChunk: rasterDelay)
            if index < job.rasterFrames.count - 1 && frameFeed > 0 {
                appendPayload(Data(repeating: 0x0a, count: frameFeed), to: &writes, delayAfterLastChunk: chunkDelay)
            }
        }

        appendPayload(Data(repeating: 0x0a, count: 4), to: &writes, delayAfterLastChunk: chunkDelay)
        return writes
    }

    private func appendPayload(_ payload: Data, to writes: inout [PendingWrite], delayAfterLastChunk: TimeInterval) {
        let maxLength = min(writeChunkSize, max(1, peripheral?.maximumWriteValueLength(for: .withResponse) ?? writeChunkSize))
        var offset = 0

        while offset < payload.count {
            let end = min(offset + maxLength, payload.count)
            let chunk = payload.subdata(in: offset..<end)
            let isLastChunk = end == payload.count
            writes.append(PendingWrite(data: chunk, delayAfter: isLastChunk ? delayAfterLastChunk : chunkDelay))
            offset = end
        }
    }

    private func writeNextChunk() {
        guard let peripheral, let characteristic = writeCharacteristic else {
            finishPrint(.failure(BluetoothPrinterError.missingCharacteristic))
            return
        }

        guard !pendingWrites.isEmpty else {
            finishPrint(.success(()))
            return
        }

        let next = pendingWrites.removeFirst()
        currentWriteDelay = next.delayAfter
        peripheral.writeValue(next.data, for: characteristic, type: .withResponse)
    }

    private func finishPrint(_ result: Result<Void, Error>) {
        let completion = printCompletion
        printCompletion = nil
        pendingWrites.removeAll()

        switch result {
        case .success:
            connectionState = .ready
            statusMessage = "Printer is ready."
        case .failure(let error):
            connectionState = .failed
            statusMessage = error.localizedDescription
        }

        completion?(result)
    }
}

extension BluetoothPrinter: CBCentralManagerDelegate {
    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        switch central.state {
        case .poweredOn:
            connectionState = .idle
            statusMessage = "Choose a GIF, then scan for the printer."
        case .poweredOff:
            connectionState = .bluetoothUnavailable
            statusMessage = "Bluetooth is turned off."
        case .unauthorized:
            connectionState = .bluetoothUnavailable
            statusMessage = "Bluetooth permission is not allowed for this app."
        case .unsupported:
            connectionState = .bluetoothUnavailable
            statusMessage = "This device does not support Bluetooth LE."
        default:
            connectionState = .bluetoothUnavailable
            statusMessage = "Bluetooth is not ready yet."
        }
    }

    func centralManager(
        _ central: CBCentralManager,
        didDiscover peripheral: CBPeripheral,
        advertisementData: [String: Any],
        rssi RSSI: NSNumber
    ) {
        let advertisedName = advertisementData[CBAdvertisementDataLocalNameKey] as? String
        let names = [peripheral.name, advertisedName].compactMap { $0?.lowercased() }

        guard names.contains(where: { $0.contains(printerNameHint.lowercased()) }) else {
            return
        }

        self.peripheral = peripheral
        self.peripheral?.delegate = self
        isScanning = false
        central.stopScan()
        connectionState = .connecting
        statusMessage = "Found \(advertisedName ?? peripheral.name ?? printerNameHint). Connecting..."
        central.connect(peripheral)
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        connectionState = .discovering
        statusMessage = "Connected. Discovering BLE services..."
        peripheral.discoverServices(nil)
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        connectionState = .failed
        statusMessage = error?.localizedDescription ?? "Could not connect to the printer."
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        writeCharacteristic = nil
        if let error {
            connectionState = .failed
            statusMessage = "Disconnected: \(error.localizedDescription)"
        } else {
            connectionState = .idle
            statusMessage = "Disconnected."
        }
    }
}

extension BluetoothPrinter: CBPeripheralDelegate {
    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        if let error {
            connectionState = .failed
            statusMessage = error.localizedDescription
            return
        }

        guard let services = peripheral.services, !services.isEmpty else {
            connectionState = .failed
            statusMessage = "No BLE services found on the printer."
            return
        }

        for service in services {
            peripheral.discoverCharacteristics(nil, for: service)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        if let error {
            connectionState = .failed
            statusMessage = error.localizedDescription
            return
        }

        guard let characteristics = service.characteristics else {
            return
        }

        if let characteristic = characteristics.first(where: { $0.uuid == writeCharacteristicUUID }) {
            writeCharacteristic = characteristic
            connectionState = .ready
            statusMessage = "Connected to printer."
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didWriteValueFor characteristic: CBCharacteristic, error: Error?) {
        if let error {
            finishPrint(.failure(BluetoothPrinterError.writeFailed(error.localizedDescription)))
            return
        }

        let delay = currentWriteDelay
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            self?.writeNextChunk()
        }
    }
}
