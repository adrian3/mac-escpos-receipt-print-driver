import PhotosUI
import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var printer: BluetoothPrinter

    @State private var selectedData: Data?
    @State private var selectedName = "No GIF selected"
    @State private var selectedPreview: UIImage?
    @State private var selectedPickerItem: PhotosPickerItem?
    @State private var frameMode: FrameMode = .automatic
    @State private var frameFeed = 1
    @State private var isPreparing = false
    @State private var status = "Choose a GIF, then scan for the printer."

    private let demos = DemoGif.all

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    printerPanel
                    gifPanel
                    settingsPanel
                    previewPanel
                }
                .padding()
            }
            .navigationTitle("Receipt Printer")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        printer.scanForPrinter()
                    } label: {
                        Label("Scan", systemImage: "dot.radiowaves.left.and.right")
                    }
                    .disabled(printer.isScanning)
                }
            }
            .onChange(of: selectedPickerItem) { _, item in
                Task {
                    await loadPickedGIF(item)
                }
            }
        }
    }

    private var printerPanel: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Label(printer.connectionState.title, systemImage: printer.connectionState.symbol)
                    .font(.headline)
                Spacer()
                if printer.isScanning {
                    ProgressView()
                }
            }

            Text(printer.statusMessage)
                .font(.subheadline)
                .foregroundStyle(.secondary)

            HStack {
                Button {
                    printer.scanForPrinter()
                } label: {
                    Label("Scan", systemImage: "magnifyingglass")
                }
                .buttonStyle(.bordered)
                .disabled(printer.isScanning)

                Button {
                    printer.disconnect()
                } label: {
                    Label("Disconnect", systemImage: "xmark.circle")
                }
                .buttonStyle(.bordered)
                .disabled(!printer.isConnected)
            }
        }
        .padding()
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 8))
    }

    private var gifPanel: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("GIFs")
                .font(.headline)

            ForEach(demos) { demo in
                Button {
                    loadDemoGIF(demo)
                } label: {
                    HStack {
                        Image(systemName: "film.stack")
                        Text(demo.displayName)
                        Spacer()
                    }
                }
                .buttonStyle(.bordered)
            }

            PhotosPicker(selection: $selectedPickerItem, matching: .images) {
                Label("Choose from Photos", systemImage: "photo.on.rectangle")
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .buttonStyle(.bordered)

            Text(selectedName)
                .font(.subheadline)
                .foregroundStyle(.secondary)
        }
        .padding()
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 8))
    }

    private var settingsPanel: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Print")
                .font(.headline)

            Picker("Frames", selection: $frameMode) {
                ForEach(FrameMode.allCases) { mode in
                    Text(mode.title).tag(mode)
                }
            }
            .pickerStyle(.segmented)

            Stepper("Feed lines between frames: \(frameFeed)", value: $frameFeed, in: 0...12)

            Button {
                printSelectedGIF()
            } label: {
                Label("Print GIF", systemImage: "printer")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .disabled(selectedData == nil || !printer.isReadyToPrint || isPreparing)

            Text(status)
                .font(.subheadline)
                .foregroundStyle(status.hasPrefix("Error") ? .red : .secondary)
        }
        .padding()
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 8))
    }

    private var previewPanel: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Preview")
                .font(.headline)

            ZStack {
                RoundedRectangle(cornerRadius: 8)
                    .fill(Color(uiColor: .secondarySystemBackground))

                if let selectedPreview {
                    Image(uiImage: selectedPreview)
                        .resizable()
                        .scaledToFit()
                        .padding()
                } else {
                    Image(systemName: "photo")
                        .font(.system(size: 44))
                        .foregroundStyle(.secondary)
                }
            }
            .frame(minHeight: 260)
        }
        .padding()
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 8))
    }

    private func loadDemoGIF(_ demo: DemoGif) {
        guard let url = demo.url else {
            status = "Error: \(demo.fileName) was not found in the app bundle."
            return
        }

        do {
            let data = try Data(contentsOf: url)
            selectedData = data
            selectedName = demo.displayName
            selectedPreview = GIFRasterizer.previewImage(from: data)
            status = "Loaded \(demo.displayName)."
        } catch {
            status = "Error: \(error.localizedDescription)"
        }
    }

    @MainActor
    private func loadPickedGIF(_ item: PhotosPickerItem?) async {
        guard let item else { return }

        do {
            guard let data = try await item.loadTransferable(type: Data.self) else {
                status = "Error: Could not load that image."
                return
            }
            selectedData = data
            selectedName = item.itemIdentifier ?? "Photo Library GIF"
            selectedPreview = GIFRasterizer.previewImage(from: data)
            status = "Loaded image from Photos."
        } catch {
            status = "Error: \(error.localizedDescription)"
        }
    }

    private func printSelectedGIF() {
        guard let selectedData else { return }
        let data = selectedData
        let mode = frameMode
        let feed = frameFeed

        isPreparing = true
        status = "Preparing frames..."

        Task.detached(priority: .userInitiated) {
            do {
                let job = try GIFRasterizer.preparePrintJob(data: data, mode: mode)
                await MainActor.run {
                    status = "Printing \(job.framesToPrint) frame\(job.framesToPrint == 1 ? "" : "s")..."
                    printer.print(job: job, frameFeed: feed) { result in
                        isPreparing = false
                        switch result {
                        case .success:
                            status = "Printed \(job.framesToPrint) frame\(job.framesToPrint == 1 ? "" : "s")."
                        case .failure(let error):
                            status = "Error: \(error.localizedDescription)"
                        }
                    }
                }
            } catch {
                await MainActor.run {
                    isPreparing = false
                    status = "Error: \(error.localizedDescription)"
                }
            }
        }
    }
}

#Preview {
    ContentView()
        .environmentObject(BluetoothPrinter())
}
