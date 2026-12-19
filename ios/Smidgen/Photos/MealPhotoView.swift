import AVFoundation
import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

/// Takes a photo of a meal, and shows it while the iPhone looks at it
struct MealPhotoView: View {
    let photos: MealPhotos

    var body: some View {
        switch photos.step {
        case .taking(let source):
            TakingView(photos: photos, source: source).id(source)
        case .looking(let shot):
            PhotoFrame(photo: shot.image, close: { photos.finish() }) {
                HStack(spacing: 12) {
                    ProgressView()
                    Text("Looking at your meal…").font(.title3.weight(.heavy))
                }
                Text("This happens on your iPhone, and can take a moment.")
            }
        case .failed(let problem, let shot):
            PhotoFrame(photo: shot?.image, close: { photos.finish() }) {
                Text(problem.errorDescription ?? "").font(.title3.weight(.heavy))
                if let reason = problem.failureReason { Text(reason) }
                if let shot {
                    HStack(spacing: 8) {
                        Button { photos.look(at: shot) } label: { Text("Try again").bold().frame(minHeight: 44) }
                            .buttonStyle(.berry)
                        Button { photos.takeAnother() } label: {
                            Text("Use another photo").bold().frame(minHeight: 44).padding(.horizontal, 8)
                        }
                        .tint(.white)
                    }
                }
            }
        }
    }
}

/// The photo with something under it, on black like the camera
private struct PhotoFrame<Content: View>: View {
    let photo: UIImage?
    let close: () -> Void
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let photo {
                Image(uiImage: photo).resizable().scaledToFit().accessibilityHidden(true)
            }
            Group { content }.padding(.horizontal, 16)
            Spacer(minLength: 0)
        }
        .padding(.top, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Color.black.ignoresSafeArea())
        .safeAreaInset(edge: .top, spacing: 0) { TitleBar(title: "Log a meal", close: close) }
        .foregroundStyle(.white)
        .environment(\.colorScheme, .dark)
    }
}

private struct TakingView: View {
    let photos: MealPhotos
    let source: MealPhotos.Source
    @State private var camera: CameraAccess = .asking

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            if source == .library {
                Library(photos: photos).ignoresSafeArea()
            } else {
                switch camera {
                case .asking:
                    EmptyView()
                case .ready:
                    Camera(photos: photos).ignoresSafeArea()
                case .refused, .missing:
                    PhotoFrame(photo: nil, close: { photos.finish() }) {
                        if camera == .refused { CameraRefused("You can change that in Settings.") }
                        else { Text("The camera isn’t there right now.").font(.title3.weight(.heavy)) }
                    }
                }
            }
        }
        .task { await prepare() }
    }

    private func prepare() async {
        #if DEBUG
        if MadeUpMeal.seen != nil {
            try? await Task.sleep(for: .seconds(1))
            return photos.look(at: Shot(MadeUpMeal.photo))
        }
        #endif
        guard source == .camera else { return }
        camera = await .ask(isThere: UIImagePickerController.isSourceTypeAvailable(.camera))
    }
}

/// The same camera as in the Camera app, with a moment to look at the photo before it's used
private struct Camera: UIViewControllerRepresentable {
    let photos: MealPhotos

    func makeCoordinator() -> Coordinator { Coordinator(photos: photos) }

    func makeUIViewController(context: Context) -> UIImagePickerController {
        let camera = UIImagePickerController()
        camera.sourceType = .camera
        camera.delegate = context.coordinator
        return camera
    }

    func updateUIViewController(_ camera: UIImagePickerController, context: Context) {}

    final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        private let photos: MealPhotos

        init(photos: MealPhotos) {
            self.photos = photos
        }

        func imagePickerController(
            _ camera: UIImagePickerController, didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]
        ) {
            guard let photo = info[.originalImage] as? UIImage else { return photos.finish() }
            photos.look(at: Shot(photo))
        }

        func imagePickerControllerDidCancel(_ camera: UIImagePickerController) {
            photos.finish()
        }
    }
}

/// The photo library. The app only gets the photo that's picked, so iOS doesn't ask for permission.
private struct Library: UIViewControllerRepresentable {
    let photos: MealPhotos

    func makeCoordinator() -> Coordinator { Coordinator(photos: photos) }

    func makeUIViewController(context: Context) -> PHPickerViewController {
        var configuration = PHPickerConfiguration()
        configuration.filter = .images
        // Converting it would take longer, and could lose when it was taken
        configuration.preferredAssetRepresentationMode = .current
        let library = PHPickerViewController(configuration: configuration)
        library.delegate = context.coordinator
        return library
    }

    func updateUIViewController(_ library: PHPickerViewController, context: Context) {}

    final class Coordinator: NSObject, PHPickerViewControllerDelegate {
        private let photos: MealPhotos

        init(photos: MealPhotos) {
            self.photos = photos
        }

        func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
            guard let photo = results.first?.itemProvider else { return photos.finish() }
            photo.loadDataRepresentation(forTypeIdentifier: UTType.image.identifier) { @Sendable [photos] data, _ in
                Task { @MainActor in
                    if let shot = data.flatMap({ Shot($0) }) {
                        photos.look(at: shot)
                    } else {
                        photos.fail(Problem("This photo couldn’t be opened. If it’s in iCloud, the iPhone has to be online."))
                    }
                }
            }
        }
    }
}
