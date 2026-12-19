// Temporary: reads every photo in a folder with Apple's text recognition, as JSON on standard output.
// Also puts some of them, smaller, on a picture as large as an iPhone's, to see how far away a label can be.
import CoreGraphics
import Foundation
import ImageIO
import Vision

struct Line: Encodable { let t: [String]; let q: [Double]; let c: Double }
struct Try: Encodable { let share: Double, way: String, lines: [Line], seconds: Double }
struct Reading: Encodable { let code: String, size: [Int]; var lines: [Line] = [], tries: [Try] = [] }

func recognize(_ image: CGImage, _ way: CGImagePropertyOrientation = .up, smallest: Float? = nil, scale: (Double, Double) ) throws -> ([Line], Double) {
    let start = Date()
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["en-US"]
    if let smallest { request.minimumTextHeight = smallest }
    try VNImageRequestHandler(cgImage: image, orientation: way).perform([request])
    let lines = (request.results ?? []).map { found -> Line in
        let best = found.topCandidates(3)
        let corners = [found.topLeft, found.topRight, found.bottomRight, found.bottomLeft]
        return Line(
            t: best.map(\.string),
            q: corners.flatMap { [Double($0.x) * scale.0, (1 - Double($0.y)) * scale.1] }.map { ($0 * 10).rounded() / 10 },
            c: Double(best.first?.confidence ?? 0))
    }
    return (lines, Date().timeIntervalSince(start))
}

func canvas(_ width: Int, _ height: Int, _ draw: (CGContext) -> Void) -> CGImage {
    let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
        space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    context.interpolationQuality = .high
    context.setFillColor(CGColor(red: 0.45, green: 0.42, blue: 0.38, alpha: 1))
    context.fill(CGRect(x: 0, y: 0, width: width, height: height))
    draw(context)
    return context.makeImage()!
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
    .filter { $0.pathExtension == "jpg" }.sorted { $0.path < $1.path }
var tried = 0
for file in files {
    guard let source = CGImageSourceCreateWithURL(file as CFURL, nil) else { continue }
    let options: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: 8000]
    guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else { continue }
    var reading = Reading(code: file.deletingPathExtension().lastPathComponent, size: [image.width, image.height])
    let full = (Double(image.width), Double(image.height))
    reading.lines = (try? recognize(image, scale: full).0) ?? []
    let isLabel = reading.lines.contains { $0.t[0].lowercased().contains("facts") }
    if isLabel, reading.lines.count > 25, image.width >= 900, image.width < image.height, tried < 24 {
        tried += 1
        for share in [0.2, 0.3, 0.45, 0.7, 0.95] {
            let width = 3024 * share, height = width * full.1 / full.0
            if height > 4000 { continue }
            let picture = canvas(3024, 4032) { $0.draw(image, in: CGRect(x: (3024 - width) / 2, y: (4032 - height) / 2, width: width, height: height)) }
            for (way, smallest) in [("usual", nil), ("small", Float(0.002))] {
                if let (lines, seconds) = try? recognize(picture, smallest: smallest, scale: (3024, 4032)) {
                    reading.tries.append(Try(share: share, way: way, lines: lines, seconds: seconds))
                    // Again, on only the part that has text
                    if way == "usual", share < 0.9, !lines.isEmpty {
                        let xs = lines.flatMap { [$0.q[0], $0.q[2], $0.q[4], $0.q[6]] }, ys = lines.flatMap { [$0.q[1], $0.q[3], $0.q[5], $0.q[7]] }
                        let part = CGRect(x: xs.min()! - 40, y: ys.min()! - 40, width: xs.max()! - xs.min()! + 80, height: ys.max()! - ys.min()! + 80).integral
                        if let cut = picture.cropping(to: part), let (lines, seconds) = try? recognize(cut, scale: (Double(cut.width), Double(cut.height))) {
                            reading.tries.append(Try(share: share, way: "cut", lines: lines, seconds: seconds))
                        }
                    }
                }
            }
        }
    }
    print(String(decoding: try JSONEncoder().encode(reading), as: UTF8.self))
}
