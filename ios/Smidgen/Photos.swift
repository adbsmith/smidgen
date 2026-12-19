import ImageIO
import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

/// Where a photo comes from. The website uses the same words.
enum PhotoSource: String, Identifiable {
    case camera, library

    var id: Self { self }
}

/// The photo library. The app only gets the photo that's picked, so iOS doesn't ask for permission.
struct PhotoLibrary: UIViewControllerRepresentable {
    /// Gets the photo's file, or nothing if someone closes this without picking one
    let done: (Result<Data, Problem>?) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(done: done) }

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
        private let done: (Result<Data, Problem>?) -> Void

        init(done: @escaping (Result<Data, Problem>?) -> Void) {
            self.done = done
        }

        func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
            guard let photo = results.first?.itemProvider else { return done(nil) }
            photo.loadDataRepresentation(forTypeIdentifier: UTType.image.identifier) { @Sendable [self] data, _ in
                Task { @MainActor in
                    if let data { done(.success(data)) } else { done(.failure(.unreadable)) }
                }
            }
        }
    }
}

extension Problem {
    static let unreadable = Problem("This photo couldn’t be opened. If it’s in iCloud, the iPhone has to be online.")
}

extension CGImage {
    /// The photo in a file, the right way up. It's made smaller while it's read, because the largest ones take
    /// 200 MB when they're open.
    nonisolated static func open(_ file: Data, fitting longest: CGFloat) -> CGImage? {
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: longest,
        ]
        guard let source = CGImageSourceCreateWithData(file as CFData, nil) else { return nil }
        return CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
    }

    nonisolated func enlarged(by factor: CGFloat) -> CGImage? {
        let size = CGRect(x: 0, y: 0, width: (CGFloat(width) * factor).rounded(), height: (CGFloat(height) * factor).rounded())
        guard let space = CGColorSpace(name: CGColorSpace.sRGB), let context = CGContext(
            data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8, bytesPerRow: 0, space: space,
            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
        ) else { return nil }
        context.interpolationQuality = .high
        context.draw(self, in: size)
        return context.makeImage()
    }
}

/// A photo with something under it, on black like the camera
struct PhotoFrame<Content: View>: View {
    let title: String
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
        .safeAreaInset(edge: .top, spacing: 0) { TitleBar(title: title, close: close) }
        .foregroundStyle(.white)
        .environment(\.colorScheme, .dark)
    }
}
