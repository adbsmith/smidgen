// Temporary: reads every photo in a folder with Apple's text recognition, as JSON on standard output.
// Also puts some of them, smaller, on a picture as large as an iPhone's, to see how far away a label can be.
import CoreGraphics
import Foundation
import ImageIO
import Vision

struct Line: Encodable { let t: [String]; let q: [Double]; let c: Double }
struct Try: Encodable { let share: Double, way: String, lines: [Line], seconds: Double }
struct Reading: Encodable { let code: String, size: [Int]; var lines: [Line] = [], tries: [Try] = [] }

func recognize(_ image: CGImage, _ way: CGImagePropertyOrientation = .up, correcting: Bool = false, scale: (Double, Double) ) throws -> ([Line], Double) {
    let start = Date()
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = correcting
    request.recognitionLanguages = ["en-US"]
    try VNImageRequestHandler(cgImage: image, orientation: way).perform([request])
    func round(_ value: Double) -> Double { (value * 10).rounded() / 10 }
    var lines: [Line] = []
    for found in request.results ?? [] {
        let best = found.topCandidates(3)
        var q: [Double] = []
        let corners: [CGPoint] = [found.topLeft, found.topRight, found.bottomRight, found.bottomLeft]
        for corner in corners {
            q.append(round(Double(corner.x) * scale.0))
            q.append(round((1 - Double(corner.y)) * scale.1))
        }
        lines.append(Line(t: best.map(\.string), q: q, c: Double(best.first?.confidence ?? 0)))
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
    if isLabel, reading.lines.count > 25, image.width >= 900, image.width < image.height, tried < 40 {
        tried += 1
        for share in [0.4, 0.65, 0.95] {
            let width = 3024 * share, height = width * full.1 / full.0
            if height > 4000 { continue }
            let picture = canvas(3024, 4032) { $0.draw(image, in: CGRect(x: (3024 - width) / 2, y: (4032 - height) / 2, width: width, height: height)) }
            guard let (first, seconds) = try? recognize(picture, scale: (3024, 4032)), !first.isEmpty else { continue }
            reading.tries.append(Try(share: share, way: "full", lines: first, seconds: seconds))
            var part = CGRect.null
            for line in first {
                for n in 0..<4 { part = part.union(CGRect(x: line.q[2 * n], y: line.q[2 * n + 1], width: 1, height: 1)) }
            }
            part = part.insetBy(dx: -40, dy: -40).integral.intersection(CGRect(x: 0, y: 0, width: 3024, height: 4032))
            guard let cut = picture.cropping(to: part) else { continue }
            for size in [0.6, 1, 1.6] {
                let wide = Int(part.width * size), high = Int(part.height * size)
                let scaled = size == 1 ? cut : canvas(wide, high) { $0.draw(cut, in: CGRect(x: 0, y: 0, width: wide, height: high)) }
                for correcting in [false, true] {
                    if let (lines, seconds) = try? recognize(scaled, correcting: correcting, scale: (part.width, part.height)) {
                        let placed = lines.map { line in
                            Line(t: line.t, q: line.q.enumerated().map { $0.offset % 2 == 0 ? $0.element + part.minX : $0.element + part.minY }, c: line.c)
                        }
                        reading.tries.append(Try(share: share, way: "\(size)\(correcting ? " corrected" : "")", lines: placed, seconds: seconds))
                    }
                }
            }
        }
    }
    print(String(decoding: try JSONEncoder().encode(reading), as: UTF8.self))
}
