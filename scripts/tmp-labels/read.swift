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
                        var part = CGRect.null
                        for line in lines {
                            for n in 0..<4 { part = part.union(CGRect(x: line.q[2 * n], y: line.q[2 * n + 1], width: 1, height: 1)) }
                        }
                        part = part.insetBy(dx: -40, dy: -40).integral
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
