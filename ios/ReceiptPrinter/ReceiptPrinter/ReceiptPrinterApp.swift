import SwiftUI

@main
struct ReceiptPrinterApp: App {
    @StateObject private var printer = BluetoothPrinter()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(printer)
        }
    }
}
