import AVFoundation
import SwiftUI
import Vision
import VisionKit

/// The camera, reading the barcode on a product
struct ScannerView: View {
    /// Gets the number, or nothing if someone closes this first
    let done: (String?) -> Void
    @State private var camera: Camera = .asking

    private enum Camera { case asking, ready, refused, missing }

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            switch camera {
            case .asking:
                EmptyView()
            case .ready:
                LiveCamera(found: done).ignoresSafeArea()
            case .refused:
                Message(
                    title: "Smidgen isn’t allowed to use the camera",
                    text: "You can change that in Settings. Or close this, and type the number under the bars."
                ) {
                    Button { UIApplication.shared.open(URL(string: UIApplication.openSettingsURLString)!) } label: {
                        Text("Open Settings").bold().frame(minHeight: 44)
                    }
                    .buttonStyle(.berry)
                }
            case .missing:
                Message(
                    title: "The camera can’t read barcodes right now",
                    text: "Close this, and type the number under the bars."
                ) {}
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            HStack {
                Text("Scan a barcode").font(.title2.weight(.heavy)).accessibilityAddTraits(.isHeader)
                Spacer()
                Button { done(nil) } label: {
                    Image(systemName: "xmark").font(.title3.bold()).frame(width: 44, height: 44)
                }
                .accessibilityLabel("Close")
            }
            .padding(.leading, 16)
            .padding(.trailing, 4)
            .padding(.vertical, 4)
            .background(Color.black)
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if camera == .ready {
                Text("Hold the camera over the bars")
                    .frame(maxWidth: .infinity)
                    .padding()
                    .background(Color.black)
            }
        }
        .foregroundStyle(.white)
        .environment(\.colorScheme, .dark)
        .task { await prepare() }
    }

    private func prepare() async {
        #if DEBUG
        // The simulator has no camera, so the tests say what it would have read
        if let code = ProcessInfo.processInfo.environment["SMIDGEN_BARCODE"] {
            try? await Task.sleep(for: .seconds(1))
            return done(code)
        }
        #endif
        guard DataScannerViewController.isSupported else { return camera = .missing }
        guard await AVCaptureDevice.requestAccess(for: .video) else { return camera = .refused }
        camera = DataScannerViewController.isAvailable ? .ready : .missing
    }
}

private struct Message<Action: View>: View {
    let title: String
    let text: String
    @ViewBuilder let action: Action

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(title).font(.title3.weight(.heavy))
            Text(text)
            action
        }
        .padding(24)
        .frame(maxWidth: 420)
    }
}

/// Apple's own scanner, which takes care of focus, zoom, and the light
private struct LiveCamera: UIViewControllerRepresentable {
    let found: (String) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(found: found) }

    func makeUIViewController(context: Context) -> DataScannerViewController {
        let scanner = DataScannerViewController(
            // The kinds that are on products. A UPC-A is read as an EAN-13 that starts with 0.
            recognizedDataTypes: [.barcode(symbologies: [.ean13, .ean8, .upce])],
            qualityLevel: .balanced,
            recognizesMultipleItems: false,
            isHighFrameRateTrackingEnabled: false,
            isGuidanceEnabled: false,
            isHighlightingEnabled: true
        )
        scanner.delegate = context.coordinator
        return scanner
    }

    func updateUIViewController(_ scanner: DataScannerViewController, context: Context) {
        if !scanner.isScanning { try? scanner.startScanning() }
    }

    static func dismantleUIViewController(_ scanner: DataScannerViewController, coordinator: Coordinator) {
        scanner.stopScanning()
    }

    final class Coordinator: NSObject, DataScannerViewControllerDelegate {
        private let found: (String) -> Void
        private var isDone = false

        init(found: @escaping (String) -> Void) {
            self.found = found
        }

        func dataScanner(_ scanner: DataScannerViewController, didAdd items: [RecognizedItem], allItems: [RecognizedItem]) {
            for case .barcode(let barcode) in items {
                guard let code = barcode.payloadStringValue, !isDone else { continue }
                isDone = true
                UINotificationFeedbackGenerator().notificationOccurred(.success)
                found(code)
            }
        }
    }
}
