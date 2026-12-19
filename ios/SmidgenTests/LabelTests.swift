import Testing
import UIKit
@testable import Smidgen

@MainActor
struct LabelTests {
    @Test func readsWhatIsOnALabel() async throws {
        let label = try #require(try await LabelReader.read(MadeUpLabel.draw("""
            Nutrition Facts
            Serving size\t2/3 cup (55g)
            Total Fat 8g\t10%
            Sodium 160mg\t7%
            Includes 10g Added Sugars\t20%
            """)))
        #expect(label.looks.count == 2)
        for look in label.looks {
            let texts = look.map(\.text)
            #expect(texts.contains("Sodium 160mg") && texts.contains("Includes 10g Added Sugars") && texts.contains("10%"))
            let fat = try #require(look.first { $0.text.hasPrefix("Total Fat") }).corners
            let percent = try #require(look.first { $0.text == "10%" }).corners
            // To the right of it, a little lower because the photo is tilted, and on the picture that comes along
            #expect(percent[0] > fat[2] && percent[1] > fat[1] && percent[1] < fat[7] + 30)
            #expect(fat[1] < fat[7] && look.flatMap(\.corners).allSatisfy { $0 > 0 && $0 < CGFloat(max(label.width, label.height)) })
        }
        let picture = try #require(Data(base64Encoded: String(label.photo.dropFirst("data:image/jpeg;base64,".count))))
        #expect(UIImage(data: picture) != nil)

        // The website knows these names
        let json = try #require(JSONSerialization.jsonObject(with: JSONEncoder().encode(label)) as? [String: Any])
        #expect(Set(json.keys) == ["photo", "width", "height", "looks"])
        let line = try #require((json["looks"] as? [[[String: Any]]])?.first?.first)
        #expect(Set(line.keys) == ["text", "corners"] && (line["corners"] as? [Double])?.count == 8)
    }

    @Test func looksCloserAtOneThatIsFurtherAway() async throws {
        let label = try #require(try await LabelReader.read(MadeUpLabel.draw("Total Fat 8g\t10%\nSodium 160mg\t7%", margin: 1400)))
        #expect(label.looks.count == 3)
        // In the same place each time
        let lefts = label.looks.compactMap { look in look.first { $0.text == "Sodium 160mg" }?.corners[0] }
        #expect(lefts.count == 3 && lefts.max()! - lefts.min()! < 20)
    }

    @Test func findsNothingWhereThereIsNothing() async throws {
        let empty = UIGraphicsImageRenderer(size: CGSize(width: 300, height: 200)).jpegData(withCompressionQuality: 0.8) { _ in }
        #expect(try await LabelReader.read(empty) == nil)
        #expect(try await LabelReader.read(Data("not a photo".utf8)) == nil)
    }
}
