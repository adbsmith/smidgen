import AVFoundation
import SwiftUI

/// Takes a photo of a meal, and shows it while the iPhone looks at it
struct MealPhotoView: View {
    let meals: Meals

    var body: some View {
        switch meals.step {
        case .taking(let source):
            TakingView(meals: meals, source: source).id(source)
        case .looking(let shot):
            PhotoFrame(title: "Log a meal", photo: shot.image, close: { meals.finish() }) {
                HStack(spacing: 12) {
                    ProgressView()
                    Text("Looking at your meal…").font(.title3.weight(.heavy))
                }
                Text("This happens on your iPhone, and can take a moment.")
            }
        case .failed(let problem, let shot):
            PhotoFrame(title: "Log a meal", photo: shot?.image, close: { meals.finish() }) {
                Text(problem.errorDescription ?? "").font(.title3.weight(.heavy))
                if let reason = problem.failureReason { Text(reason) }
                if let shot {
                    HStack(spacing: 8) {
                        Button { meals.look(at: shot) } label: { Text("Try again").bold().frame(minHeight: 44) }
                            .buttonStyle(.berry)
                        Button { meals.takeAnother() } label: {
                            Text("Use another photo").bold().frame(minHeight: 44).padding(.horizontal, 8)
                        }
                        .tint(.white)
                    }
                }
            }
        }
    }
}

private struct TakingView: View {
    let meals: Meals
    let source: PhotoSource
    @State private var camera: CameraAccess = .asking

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            if source == .library {
                PhotoLibrary(done: meals.pick).ignoresSafeArea()
            } else {
                switch camera {
                case .asking:
                    EmptyView()
                case .ready:
                    Camera(meals: meals).ignoresSafeArea()
                case .refused, .missing:
                    PhotoFrame(title: "Log a meal", photo: nil, close: { meals.finish() }) {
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
            return meals.look(at: Shot(MadeUpMeal.photo))
        }
        #endif
        guard source == .camera else { return }
        camera = await .ask(isThere: UIImagePickerController.isSourceTypeAvailable(.camera))
    }
}

/// The same camera as in the Camera app, with a moment to look at the photo before it's used
private struct Camera: UIViewControllerRepresentable {
    let meals: Meals

    func makeCoordinator() -> Coordinator { Coordinator(meals: meals) }

    func makeUIViewController(context: Context) -> UIImagePickerController {
        let camera = UIImagePickerController()
        camera.sourceType = .camera
        camera.delegate = context.coordinator
        return camera
    }

    func updateUIViewController(_ camera: UIImagePickerController, context: Context) {}

    final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        private let meals: Meals

        init(meals: Meals) {
            self.meals = meals
        }

        func imagePickerController(
            _ camera: UIImagePickerController, didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]
        ) {
            guard let photo = info[.originalImage] as? UIImage else { return meals.finish() }
            meals.look(at: Shot(photo))
        }

        func imagePickerControllerDidCancel(_ camera: UIImagePickerController) {
            meals.finish()
        }
    }
}
