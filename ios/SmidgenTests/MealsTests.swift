import FoundationModels
import ImageIO
import Testing
import UIKit
import UniformTypeIdentifiers
@testable import Smidgen

@MainActor
struct MealsTests {
    private let folder = URL.temporaryDirectory.appending(path: UUID().uuidString)
    private let lunch = MealReader.Seen(
        title: "Rice with curry", foods: [.init(name: "cooked white rice", amount: 1, unit: "cup", grams: 160)]
    )

    private func photo(_ width: CGFloat, _ height: CGFloat) -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(size: CGSize(width: width, height: height), format: format).image { _ in }
    }

    private func time(_ text: String) throws -> Date { try Date(text, strategy: .iso8601) }

    @Test func keepsAPhotoUntilItIsInTheDiary() throws {
        let noon = try time("2026-12-18T17:00:00Z")
        let id = Meals(folder: folder).add(lunch, from: Shot(photo(40, 30), at: noon))

        // The app was closed, and opened again
        let photos = Meals(folder: folder)
        let meal = try #require(photos.waiting.first)
        #expect(meal.id == id && meal.at == noon && meal.title == "Rice with curry" && meal.foods == lunch.foods)
        var news = 0
        photos.onNews = { news += 1 }
        photos.remove(id)
        #expect(photos.waiting.isEmpty && news == 1)
        #expect(Meals(folder: folder).waiting.isEmpty)
    }

    @Test func whatSiriIsAskingAboutIsNotOnTheWebsiteYet() throws {
        let meals = Meals(folder: folder)
        func shown() throws -> [[String: Any]] { try #require(meals.status()["waiting"] as? [[String: Any]]) }
        let id = meals.hear("two eggs")
        #expect(try shown().isEmpty)
        // If the app is stopped now, the words are still there
        #expect(Meals(folder: folder).waiting.map(\.words) == ["two eggs"])

        let eggs = Meals.Food(name: "eggs", amount: 2, unit: "piece", grams: 100)
        meals.leave(id, with: [eggs])
        let meal = try #require(shown().first)
        #expect(meal["words"] as? String == "two eggs" && meal["fresh"] as? Bool == true && meal["picture"] == nil)
        #expect((meal["foods"] as? [[String: Any]])?.first?["name"] as? String == "eggs")
        meals.remove(id)
        #expect(try shown().isEmpty)
    }

    @Test func opensMealsThatAnOlderVersionKept() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let file = #"[{"id": "A", "at": "2026-12-18T17:00:00Z", "title": "Rice", "foods": [], "picture": "data:", "fresh": true}]"#
        try Data(file.utf8).write(to: Meals.files(in: folder)[0])
        #expect(Meals(folder: folder).waiting.map(\.title) == ["Rice"])
    }

    @Test func goesOnWithAPhotoThatTheAppWasClosedOn() {
        Meals(folder: folder).look(at: Shot(photo(40, 30)))
        let photos = Meals(folder: folder)
        photos.resume()
        #expect(photos.isOpen)
        photos.finish()
        // Nothing is left to go on with
        let later = Meals(folder: folder)
        later.resume()
        #expect(!later.isOpen)
    }

    @Test func theWebsiteGetsTheNamesItKnows() throws {
        let photos = Meals(folder: folder)
        photos.add(lunch, from: Shot(photo(40, 30), at: try time("2026-12-18T17:00:00Z")))
        func waiting() throws -> [String: Any] {
            try #require((photos.status()["waiting"] as? [[String: Any]])?.first)
        }
        let first = try waiting()
        #expect(Set(first.keys) == ["id", "at", "title", "foods", "picture", "fresh"])
        #expect(first["at"] as? String == "2026-12-18T17:00:00Z")
        let food = try #require((first["foods"] as? [[String: Any]])?.first) as NSDictionary
        #expect(food == ["name": "cooked white rice", "amount": 1, "unit": "cup", "grams": 160])
        #expect((first["picture"] as? String)?.hasPrefix("data:image/jpeg;base64,/9j/") == true)
        // It opens by itself the first time, and not again after that
        #expect(first["fresh"] as? Bool == true)
        let second = try waiting()
        #expect(second["fresh"] as? Bool == false)
    }

    @Test func theModelFillsInWhatSomeoneSaid() throws {
        guard #available(iOS 26, *) else { return }
        let form = String(decoding: try JSONEncoder().encode(Told.generationSchema), as: UTF8.self)
        #expect(["foods", "grams", "milliliter"].allSatisfy { form.contains($0) })
        let told = try Told(GeneratedContent(json: """
            {"foods": [{"name": "chicken pad thai", "unit": "serving", "amount": 1, "grams": 450}]}
            """))
        #expect(told.foods.map(Meals.Food.init) == [.init(name: "chicken pad thai", amount: 1, unit: "serving", grams: 450)])
    }

    @Test(arguments: [
        ("chicken pad thai", "I had pad Thai with chicken", true), ("Big Mac", "a big mac and fries", true),
        ("grapes", "some grapes", true), ("7up", "a 7UP", true),
        ("beef burrito", "two eggs and toast", false), ("rice with beans", "toast with butter", false),
    ])
    func onlyBelievesWhatSomeoneSaid(food: String, words: String, said: Bool) {
        #expect(MealReader.wasSaid(food, in: words) == said)
    }

    #if compiler(>=6.4)
    @Test func theModelFillsInWhatTheServerTakes() throws {
        guard #available(iOS 27, *) else { return }
        // This alone fails if one of the limits in it doesn't go with what it limits
        let form = String(decoding: try JSONEncoder().encode(Plate.generationSchema), as: UTF8.self)
        #expect(["title", "foods", "grams", "tablespoon"].allSatisfy { form.contains($0) })
        let plate = try Plate(GeneratedContent(json: """
            {"title": "Rice", "foods": [{"name": "cooked white rice", "unit": "cup", "amount": 1.5, "grams": 240}]}
            """))
        #expect(MealReader.Seen(plate).foods == [.init(name: "cooked white rice", amount: 1.5, unit: "cup", grams: 240)])
    }
    #endif

    @Test func photosAreMadeSmallerButNeverLarger() {
        #expect(Shot(photo(2000, 1000)).image.size == CGSize(width: 1536, height: 768))
        #expect(Shot(photo(40, 30)).image.size == CGSize(width: 40, height: 30))
    }

    @Test func aFileSaysWhenItWasTakenAndWhichWayIsUp() throws {
        let file = NSMutableData()
        let writer = try #require(CGImageDestinationCreateWithData(file, UTType.jpeg.identifier as CFString, 1, nil))
        let details: [CFString: Any] = [
            // A phone held upright: the picture lies on its side
            kCGImagePropertyOrientation: 6,
            kCGImagePropertyExifDictionary: [
                kCGImagePropertyExifDateTimeOriginal: "2026:06:17 12:30:00", kCGImagePropertyExifOffsetTimeOriginal: "-04:00",
            ],
        ]
        CGImageDestinationAddImage(writer, try #require(photo(400, 300).cgImage), details as CFDictionary)
        #expect(CGImageDestinationFinalize(writer))

        let shot = try #require(Shot(file as Data)), taken = try time("2026-06-17T16:30:00Z")
        #expect(shot.at == taken)
        #expect(shot.image.size.height > shot.image.size.width)
        #expect(Shot(Data("not a photo".utf8)) == nil)
    }
}
