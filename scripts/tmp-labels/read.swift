// Temporary: reads every photo in a folder with Apple's text recognition, as JSON on standard output
import CoreGraphics
import Foundation
import ImageIO
import Vision

struct Line: Encodable { let t: [String]; let b: [Double]; let c: Double }
struct Reading: Encodable {
    let code: String, size: [Int]
    var plain: [Line] = [], corrected: [Line] = [], seconds: [Double] = []
}

func tidy(_ box: CGRect) -> [Double] {
    [box.minX, 1 - box.maxY, box.width, box.height].map { (Double($0) * 10000).rounded() / 10000 }
}

func recognize(_ image: CGImage, _ way: CGImagePropertyOrientation, correcting: Bool) throws -> [Line] {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = correcting
    request.recognitionLanguages = ["en-US"]
    try VNImageRequestHandler(cgImage: image, orientation: way).perform([request])
    return (request.results ?? []).map { found in
        let best = found.topCandidates(3)
        return Line(t: best.map(\.string), b: tidy(found.boundingBox), c: Double(best.first?.confidence ?? 0))
    }
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
    .filter { $0.pathExtension == "jpg" }.sorted { $0.path < $1.path }
for file in files {
    guard let source = CGImageSourceCreateWithURL(file as CFURL, nil), let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { continue }
    let details = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
    let way = (details?[kCGImagePropertyOrientation] as? UInt32).flatMap(CGImagePropertyOrientation.init) ?? .up
    var reading = Reading(code: file.deletingPathExtension().lastPathComponent, size: [image.width, image.height])
    do {
        var start = Date()
        reading.plain = try recognize(image, way, correcting: false)
        reading.seconds.append(Date().timeIntervalSince(start)); start = Date()
        reading.corrected = try recognize(image, way, correcting: true)
        reading.seconds.append(Date().timeIntervalSince(start))
    } catch {
        FileHandle.standardError.write(Data("\(reading.code): \(error)\n".utf8))
    }
    print(String(decoding: try JSONEncoder().encode(reading), as: UTF8.self))
}
