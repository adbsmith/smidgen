import AVFoundation
import SwiftUI

/// The camera, with a button to take the photo of a label
struct LabelCameraView: View {
    let done: (Result<Data, Problem>?) -> Void
    @State private var access: CameraAccess = .asking
    @State private var camera: LabelCamera?
    @State private var isTaking = false

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            switch access {
            case .asking:
                EmptyView()
            case .ready:
                if let camera { LivePicture(camera: camera) }
            case .refused:
                CameraRefused("You can change that in Settings. Or close this, and type the numbers from the label.").padding(24)
            case .missing:
                Text("The camera isn’t there right now.").font(.title3.weight(.heavy)).padding(24)
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) { TitleBar(title: "Photograph a label") { done(nil) } }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if access == .ready {
                VStack(spacing: 12) {
                    Text("Fill the picture with the label")
                    Button(action: take) {
                        Circle().fill(.white).padding(6).overlay(Circle().stroke(.white, lineWidth: 3)).frame(width: 72, height: 72)
                    }
                    .accessibilityLabel("Take the photo")
                    .disabled(isTaking)
                    .opacity(isTaking ? 0.4 : 1)
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 12)
                .background(Color.black)
            }
        }
        .foregroundStyle(.white)
        .environment(\.colorScheme, .dark)
        .task { await prepare() }
        .onDisappear { camera?.stop() }
    }

    private func prepare() async {
        guard access == .asking else { return }
        let device = LabelCamera.device
        access = await .ask(isThere: device != nil)
        guard access == .ready, let device else { return }
        camera = LabelCamera(device)
        if camera == nil { access = .missing }
    }

    private func take() {
        isTaking = true
        Task {
            do {
                if let photo = try await camera?.take() { done(.success(photo)) }
            } catch {
                done(.failure(Problem("The photo didn’t work out.", reason: error.localizedDescription)))
            }
        }
    }
}

/// A camera for small print.
///
/// The main lens of newer iPhones can't focus on anything closer than about 20 cm, which is where the Camera app
/// changes to another one. The ready-made cameras for apps don't always do that, so the labels on their photos are
/// blurry. This one uses all the lenses together, and then iOS picks the one that's sharp.
final class LabelCamera: NSObject {
    static var device: AVCaptureDevice? {
        AVCaptureDevice.DiscoverySession(
            deviceTypes: [.builtInTripleCamera, .builtInDualWideCamera, .builtInWideAngleCamera], mediaType: .video,
            position: .back
        ).devices.first
    }

    // Starting and stopping it takes a moment, so that happens on a queue of its own
    nonisolated(unsafe) private let session = AVCaptureSession()
    private let queue = DispatchQueue(label: "label camera")
    private let output = AVCapturePhotoOutput()
    private let device: AVCaptureDevice
    private weak var picture: AVCaptureVideoPreviewLayer?
    private var rotation: AVCaptureDevice.RotationCoordinator?
    private var turning: NSKeyValueObservation?
    private var waiting: CheckedContinuation<Data, any Error>?

    init?(_ device: AVCaptureDevice) {
        self.device = device
        super.init()
        guard let input = try? AVCaptureDeviceInput(device: device), session.canAddInput(input),
              session.canAddOutput(output) else { return nil }
        session.sessionPreset = .photo
        session.addInput(input)
        session.addOutput(output)
        if (try? device.lockForConfiguration()) != nil {
            // 1 is the widest lens. This is what the Camera app calls 1x.
            device.videoZoomFactor = device.virtualDeviceSwitchOverVideoZoomFactors.first.map { CGFloat(truncating: $0) } ?? 1
            if device.isAutoFocusRangeRestrictionSupported { device.autoFocusRangeRestriction = .near }
            device.unlockForConfiguration()
        }
        queue.async { self.session.startRunning() }
    }

    func stop() {
        queue.async { self.session.stopRunning() }
    }

    /// Shows the live picture in a layer, the right way up however the iPhone is held
    func show(in layer: AVCaptureVideoPreviewLayer) {
        layer.session = session
        picture = layer
        let rotation = AVCaptureDevice.RotationCoordinator(device: device, previewLayer: layer)
        self.rotation = rotation
        turning = rotation.observe(\.videoRotationAngleForHorizonLevelPreview, options: [.initial, .new]) { @Sendable _, change in
            guard let angle = change.newValue else { return }
            Task { @MainActor in self.turn(to: angle) }
        }
    }

    private func turn(to angle: CGFloat) {
        picture?.connection?.videoRotationAngle = angle
    }

    /// Takes a photo of what's in the live picture, and gives its file
    func take() async throws -> Data {
        if let rotation {
            output.connection(with: .video)?.videoRotationAngle = rotation.videoRotationAngleForHorizonLevelPreview
        }
        return try await withCheckedThrowingContinuation {
            waiting = $0
            output.capturePhoto(with: AVCapturePhotoSettings(), delegate: self)
        }
    }
}

extension LabelCamera: AVCapturePhotoCaptureDelegate {
    nonisolated func photoOutput(
        _ output: AVCapturePhotoOutput, didFinishProcessingPhoto photo: AVCapturePhoto, error: (any Error)?
    ) {
        let file = photo.fileDataRepresentation()
        Task { @MainActor in
            if let file { waiting?.resume(returning: file) } else { waiting?.resume(throwing: error ?? Problem.unreadable) }
            waiting = nil
        }
    }
}

/// What the camera sees. All of it ends up on the photo.
private struct LivePicture: UIViewRepresentable {
    let camera: LabelCamera

    func makeUIView(context: Context) -> Screen {
        let screen = Screen()
        camera.show(in: screen.layer as! AVCaptureVideoPreviewLayer)
        return screen
    }

    func updateUIView(_ screen: Screen, context: Context) {}

    final class Screen: UIView {
        override static var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }
    }
}
