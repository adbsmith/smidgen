import UIKit
import Vision

/// Reads the text on a photo of a label, on the iPhone itself.
///
/// What the text means is up to the server, so that can get better without a new app. See backend/app/labels.
enum LabelReader {
    /// What the website gets, in the shape of LabelPhoto in frontend/src/lib/iphone.ts
    struct Label: Encodable {
        /// The part of the photo that has text, as a data: address, to check the amounts against
        let photo: String
        let width: Int, height: Int
        /// Everything that was read, each time the iPhone looked. Another look often sees what the one before missed.
        let looks: [[Line]]
    }

    nonisolated struct Line: Encodable, Sendable {
        let text: String
        /// x and y of the top left, top right, bottom right, and bottom left corner
        let corners: [CGFloat]

        func moved(_ x: CGFloat, _ y: CGFloat) -> Line {
            Line(text: text, corners: corners.enumerated().map { $0.element + ($0.offset.isMultiple(of: 2) ? x : y) })
        }

        func scaled(by factor: CGFloat) -> Line {
            Line(text: text, corners: corners.map { $0 * factor })
        }
    }

    /// Nothing if there's no text that can be read
    static func read(_ file: Data) async throws -> Label? {
        // This takes a second or two, which would hold up everything on screen
        let found = try await Task.detached(priority: .userInitiated) { try look(at: file) }.value
        return found.map { part, looks in
            let picture = UIImage(cgImage: part).jpeg(fitting: 1600, quality: 0.6).base64EncodedString()
            return Label(photo: "data:image/jpeg;base64," + picture, width: part.width, height: part.height, looks: looks)
        }
    }

    private nonisolated static func look(at file: Data) throws -> (CGImage, [[Line]])? {
        guard let photo = CGImage.open(file, fitting: 4032) else { return nil }
        let first = try lines(on: photo)
        let corners = first.flatMap { line in
            stride(from: 0, to: 8, by: 2).map { CGRect(x: line.corners[$0], y: line.corners[$0 + 1], width: 0, height: 0) }
        }
        guard let start = corners.first else { return nil }
        // A little around the text, and then only that
        let part = corners.reduce(start) { $0.union($1) }.insetBy(dx: -40, dy: -40).integral
            .intersection(CGRect(x: 0, y: 0, width: photo.width, height: photo.height))
        guard let label = photo.cropping(to: part) else { return nil }
        var looks = [try lines(on: label), first.map { $0.moved(-part.minX, -part.minY) }]
        if label.width * 2 < photo.width, let larger = label.enlarged(by: 1.6) {
            // Small print on a photo from further away
            looks.append(try lines(on: larger).map { $0.scaled(by: 1 / 1.6) })
        }
        return (label, looks)
    }

    private nonisolated static func lines(on photo: CGImage) throws -> [Line] {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["en-US"]
        // It would make words out of amounts
        request.usesLanguageCorrection = false
        try VNImageRequestHandler(cgImage: photo).perform([request])
        let width = CGFloat(photo.width), height = CGFloat(photo.height)
        return (request.results ?? []).prefix(1000).compactMap { line in
            guard let text = line.topCandidates(1).first?.string else { return nil }
            // Vision counts from the bottom, and from 0 to 1
            let corners = [line.topLeft, line.topRight, line.bottomRight, line.bottomLeft]
            return Line(text: text, corners: corners.flatMap { [$0.x * width, (1 - $0.y) * height] })
        }
    }
}
