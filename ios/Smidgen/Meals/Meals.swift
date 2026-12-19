import ImageIO
import UIKit

/// Takes in meals, from photos or from what someone says, and keeps them until they're in the diary.
///
/// All of that happens on the iPhone, so it also works where the server can't be reached. The website shows
/// what's waiting as soon as it can, and has someone check it. See Bridge.swift.
@Observable
final class Meals {
    static let shared = Meals(folder: .applicationSupportDirectory)

    /// What's known about a meal, in the shape of WaitingMeal in frontend/src/lib/iphone.ts
    struct Meal: Codable, Identifiable {
        let id: String
        let at: Date
        let title: String
        var foods: [Food]
        /// A small copy of the photo, as a data: address
        var picture: String?
        /// What someone said, if there's no photo
        var words: String?
        /// Whether the website should open it by itself, because nobody there asked for it
        var fresh: Bool
    }

    struct Food: Codable, Equatable {
        let name: String, amount: Double, unit: String, grams: Double
    }

    enum Source: String { case camera, library }

    enum Step {
        case taking(Source)
        case looking(Shot)
        /// What went wrong, with the photo if there is one already
        case failed(Problem, Shot?)
    }

    /// The meals that aren't in the diary yet, newest first
    private(set) var waiting: [Meal]
    /// Whether the camera, or what comes after it, is on screen
    var isOpen = false
    private(set) var step = Step.taking(.camera)

    /// Called when there's another meal that nobody on the website is waiting for, or one less
    @ObservationIgnored var onNews: (() -> Void)?
    /// Called when a meal went into the diary without the website
    @ObservationIgnored var onLogged: (() -> Void)?

    private let file: URL
    /// The photo that's being looked at, in case the app is closed in the middle of it
    private let unfinished: URL
    private let reader = MealReader()
    /// The meals that Siri is still asking someone about, which the website would otherwise open underneath
    @ObservationIgnored private var asking: Set<String> = []
    @ObservationIgnored private var source = Source.camera
    @ObservationIgnored private var looking: Task<Void, Never>?
    @ObservationIgnored private var answer: CheckedContinuation<String?, Never>?

    static func files(in folder: URL) -> [URL] {
        [folder.appending(path: "meals.json"), folder.appending(path: "unfinished-meal.json")]
    }

    init(folder: URL) {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let files = Self.files(in: folder)
        file = files[0]
        unfinished = files[1]
        waiting = Self.read([Meal].self, from: file) ?? []
    }

    // MARK: - For the website

    /// What the website shows, in the shape of WaitingMeals in frontend/src/lib/iphone.ts
    func status() throws -> [String: Any] {
        let shown = waiting.filter { !asking.contains($0.id) }
        let meals = try JSONSerialization.jsonObject(with: Self.encoder.encode(shown))
        // Each one opens by itself only once
        if shown.contains(where: \.fresh) {
            keep(waiting.map { meal in
                var meal = meal
                meal.fresh = meal.fresh && asking.contains(meal.id)
                return meal
            })
        }
        var problem: String?
        if case .blocked(let reason) = MealReader.ability { problem = reason }
        return ["ready": MealReader.ability == .ready, "problem": problem ?? NSNull(), "waiting": meals]
    }

    /// Takes or picks a photo for the website. Gives its ID, or nothing if someone closes this without one.
    func take(from source: Source) async -> String? {
        start(.taking(source))
        return await withCheckedContinuation { answer = $0 }
    }

    /// For when a meal is in the diary, or nobody wants it
    func remove(_ id: String?) {
        if let id { asking.remove(id) }
        keep(waiting.filter { $0.id != id })
        onNews?()
    }

    // MARK: - For Siri, the Action button, and shortcuts

    /// Keeps what someone said from the start, so it's still there if Siri is closed or the app is stopped
    func hear(_ words: String, at: Date = .now) -> String {
        let meal = Meal(id: UUID().uuidString, at: at, title: "Meal", foods: [], words: words, fresh: true)
        asking.insert(meal.id)
        keep([meal] + waiting)
        return meal.id
    }

    /// Leaves a meal for someone to check on the website, when Siri couldn't add it or wasn't allowed to
    func leave(_ id: String, with foods: [Food]) {
        asking.remove(id)
        keep(waiting.map { meal in
            var meal = meal
            if meal.id == id { meal.foods = foods }
            return meal
        })
        onNews?()
    }

    /// Opens the camera, or looks at a photo that's there already
    func log(_ photo: Data? = nil) {
        guard let photo else { return start(.taking(.camera)) }
        start(Shot(photo).map(Step.looking) ?? .failed(Problem("That isn’t a photo this app can open."), nil))
    }

    /// Goes on with a photo that the app was closed on
    func resume() {
        guard !isOpen, let shot = Self.read(Shot.self, from: unfinished) else { return }
        start(.looking(shot))
        // Only once, or a photo that makes the app stop would do that each time
        try? FileManager.default.removeItem(at: unfinished)
    }

    // MARK: - From the camera to the list

    private func start(_ first: Step) {
        // Someone who asks for another one is done with the last
        finish()
        isOpen = true
        var shot: Shot?
        if case .looking(let photo) = first { shot = photo }
        switch MealReader.ability {
        case .ready:
            if let shot { look(at: shot) } else { show(first) }
        case .blocked(let reason):
            step = .failed(Problem(reason), shot)
        case .missing:
            step = .failed(Problem("This iPhone can’t recognize food. That takes an iPhone 15 Pro or later, with iOS 27."), nil)
        }
    }

    private func show(_ next: Step) {
        step = next
        guard case .taking(let source) = next else { return }
        self.source = source
        reader.prepare()
    }

    /// For when the last one didn't work out
    func takeAnother() {
        show(.taking(source))
    }

    func look(at shot: Shot) {
        step = .looking(shot)
        write(shot, to: unfinished)
        looking = Task {
            // Someone may put the iPhone away now
            let time = BackgroundTime("Meal") {}
            defer { time.end() }
            do {
                guard let photo = shot.image.cgImage else { throw Problem("The photo couldn’t be opened.") }
                let seen = try await reader.look(at: photo)
                if Task.isCancelled { return }
                if seen.foods.isEmpty { throw Problem("No food was found on this photo.") }
                finish(add(seen, from: shot))
            } catch {
                if !Task.isCancelled { step = .failed(error as? Problem ?? Problem(error.localizedDescription), shot) }
            }
        }
    }

    func fail(_ problem: Problem) {
        step = .failed(problem, nil)
    }

    @discardableResult
    func add(_ seen: MealReader.Seen, from shot: Shot) -> String {
        let picture = shot.image.jpeg(fitting: 800, quality: 0.7)
        let meal = Meal(
            id: UUID().uuidString, at: shot.at, title: seen.title, foods: seen.foods,
            picture: "data:image/jpeg;base64," + picture.base64EncodedString(), fresh: answer == nil
        )
        keep([meal] + waiting)
        return meal.id
    }

    /// Closes the camera, with the photo that came of it
    func finish(_ id: String? = nil) {
        looking?.cancel()
        looking = nil
        try? FileManager.default.removeItem(at: unfinished)
        isOpen = false
        if let answer {
            answer.resume(returning: id)
            self.answer = nil
        } else if id != nil {
            onNews?()
        }
    }

    // MARK: - Files

    private func keep(_ meals: [Meal]) {
        waiting = meals
        write(meals, to: file)
    }

    private static let encoder: JSONEncoder = {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        return encoder
    }()

    private static func read<Content: Decodable>(_ type: Content.Type, from file: URL) -> Content? {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return (try? Data(contentsOf: file)).flatMap { try? decoder.decode(type, from: $0) }
    }

    private func write(_ content: some Encodable, to file: URL) {
        try? Self.encoder.encode(content).write(to: file, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }
}

/// A photo the right way up, and no larger than it has to be
struct Shot: Codable {
    let at: Date
    private let jpeg: Data

    private static let size: CGFloat = 1536

    var image: UIImage { UIImage(data: jpeg) ?? UIImage() }

    init(_ image: UIImage, at: Date = .now) {
        self.at = at
        jpeg = image.jpeg(fitting: Self.size, quality: 0.85)
    }

    /// From a file, which says when the photo was taken
    init?(_ file: Data) {
        // Without opening it at its full size, which can take 200 MB
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: Self.size,
        ]
        guard let source = CGImageSourceCreateWithData(file as CFData, nil),
              let photo = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else { return nil }
        self.init(UIImage(cgImage: photo), at: Self.date(of: source) ?? .now)
    }

    private static func date(of source: CGImageSource) -> Date? {
        guard let details = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let camera = details[kCGImagePropertyExifDictionary] as? [CFString: Any],
              let taken = camera[kCGImagePropertyExifDateTimeOriginal] as? String else { return nil }
        let zone = camera[kCGImagePropertyExifOffsetTimeOriginal] as? String
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy:MM:dd HH:mm:ss" + (zone == nil ? "" : "xxx")
        // A clock that's ahead would put the meal on a day that hasn't come yet
        return formatter.date(from: taken + (zone ?? "")).map { min($0, .now) }
    }
}

extension UIImage {
    func jpeg(fitting longest: CGFloat, quality: CGFloat) -> Data {
        let ratio = min(1, longest / max(size.width, size.height, 1))
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        format.opaque = true
        let small = CGSize(width: size.width * ratio, height: size.height * ratio)
        return UIGraphicsImageRenderer(size: small, format: format).jpegData(withCompressionQuality: quality) { _ in
            draw(in: CGRect(origin: .zero, size: small))
        }
    }
}
