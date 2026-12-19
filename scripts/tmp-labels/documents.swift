// Temporary: the same with the request for whole documents, which is new in macOS 26 and iOS 26
import CoreGraphics
import Foundation
import ImageIO
import Vision

struct Line: Encodable { let t: String; let b: [Double] }
struct Reading: Encodable { let code: String; let lines: [Line]; let tables: [[[String]]]; let seconds: Double }

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
    .filter { $0.pathExtension == "jpg" }.sorted { $0.path < $1.path }
for file in files {
    let code = file.deletingPathExtension().lastPathComponent
    guard let source = CGImageSourceCreateWithURL(file as CFURL, nil), let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { continue }
    let details = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
    let way = (details?[kCGImagePropertyOrientation] as? UInt32).flatMap(CGImagePropertyOrientation.init) ?? .up
    do {
        let start = Date()
        var request = RecognizeDocumentsRequest()
        request.textRecognitionOptions.useLanguageCorrection = false
        guard let document = try await request.perform(on: image, orientation: way).first?.document else { continue }
        let lines = document.text.lines.map { line in
            let box = line.boundingBox.cgRect
            return Line(t: line.topCandidates(1).first?.string ?? "", b: [box.minX, 1 - box.maxY, box.width, box.height].map { (Double($0) * 10000).rounded() / 10000 })
        }
        let tables = document.tables.map { table in table.rows.map { row in row.map { $0.content.text.transcript } } }
        let reading = Reading(code: code, lines: lines, tables: tables, seconds: Date().timeIntervalSince(start))
        print(String(decoding: try JSONEncoder().encode(reading), as: UTF8.self))
    } catch {
        FileHandle.standardError.write(Data("\(code): \(error)\n".utf8))
    }
}
