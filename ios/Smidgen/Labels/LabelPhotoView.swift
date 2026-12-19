import SwiftUI

/// Photographs the label on a package, and reads it
struct LabelPhotoView: View {
    let source: PhotoSource
    /// Gets what's on the label, or nothing if someone closes this first
    let done: (LabelReader.Label?) -> Void

    private enum Step {
        case taking, reading(UIImage?), failed(Problem, UIImage?)
    }

    private static let title = "Photograph a label"
    @State private var step = Step.taking
    @State private var reading: Task<Void, Never>?

    var body: some View {
        switch step {
        case .taking:
            Group {
                if source == .library { PhotoLibrary(done: take).ignoresSafeArea() } else { LabelCameraView(done: take) }
            }
            .task { await takeForTest() }
        case .reading(let photo):
            PhotoFrame(title: Self.title, photo: photo, close: close) {
                HStack(spacing: 12) {
                    ProgressView()
                    Text("Reading the label…").font(.title3.weight(.heavy))
                }
            }
        case .failed(let problem, let photo):
            PhotoFrame(title: Self.title, photo: photo, close: close) {
                Text(problem.errorDescription ?? "").font(.title3.weight(.heavy))
                if let reason = problem.failureReason { Text(reason) }
                Button { step = .taking } label: { Text("Try again").bold().frame(minHeight: 44) }.buttonStyle(.berry)
            }
        }
    }

    private func close() {
        reading?.cancel()
        done(nil)
    }

    private func take(_ photo: Result<Data, Problem>?) {
        switch photo {
        case nil: close()
        case .failure(let problem): step = .failed(problem, nil)
        case .success(let file): read(file)
        }
    }

    private func read(_ file: Data) {
        let photo = CGImage.open(file, fitting: 1600).map { UIImage(cgImage: $0) }
        step = .reading(photo)
        reading = Task {
            do {
                guard let label = try await LabelReader.read(file) else {
                    throw Problem(
                        "There’s no text on this photo that can be read.",
                        reason: "Get close enough for the label to fill the picture, and hold the iPhone still."
                    )
                }
                if !Task.isCancelled { done(label) }
            } catch {
                if !Task.isCancelled { step = .failed(error as? Problem ?? Problem(error.localizedDescription), photo) }
            }
        }
    }

    private func takeForTest() async {
        #if DEBUG
        guard let file = MadeUpLabel.photo else { return }
        try? await Task.sleep(for: .seconds(1))
        read(file)
        #endif
    }
}
