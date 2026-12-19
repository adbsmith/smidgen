import CoreGraphics
import FoundationModels

/// Tells what's on a photo of a meal, with the language model that Apple Intelligence keeps on the iPhone.
///
/// It only names the foods and guesses how much there is of each. What's in them comes from the server's food
/// database, because a model this small would make the numbers up.
final class MealReader {
    struct Seen: Decodable {
        let title: String
        let foods: [MealPhotos.Food]
    }

    enum Ability: Equatable {
        case ready
        /// Someone can do something about this
        case blocked(String)
        /// Not with this iPhone
        case missing
    }

    static var ability: Ability {
        #if DEBUG
        if MadeUpMeal.seen != nil { return .ready }
        #endif
        guard #available(iOS 26, *) else { return .missing }
        switch SystemLanguageModel.default.availability {
        case .available:
            break
        case .unavailable(.appleIntelligenceNotEnabled):
            return .blocked("Recognizing food takes Apple Intelligence. Turn it on in Settings > Apple Intelligence & Siri.")
        case .unavailable(.modelNotReady):
            return .blocked("This iPhone is still getting Apple Intelligence ready. Leave it charging on Wi-Fi for a while, and try again.")
        case .unavailable:
            return .missing
        }
        #if compiler(>=6.4)
        guard #available(iOS 27, *) else {
            return .blocked("Recognizing food takes iOS 27. Get it in Settings > General > Software Update.")
        }
        return .ready
        #else
        return .blocked("Recognizing food takes a newer copy of this app. Install it again with Xcode 27.")
        #endif
    }

    /// A LanguageModelSession, which iOS 17 doesn't have
    private var session: Any?

    /// Gets the model ready while someone is still aiming the camera
    func prepare() {
        #if compiler(>=6.4)
        guard #available(iOS 27, *), SystemLanguageModel.default.isAvailable else { return }
        let session = LanguageModelSession(instructions: Question.role)
        session.prewarm()
        self.session = session
        #endif
    }

    func look(at photo: CGImage) async throws -> Seen {
        #if DEBUG
        if let seen = MadeUpMeal.seen {
            try await Task.sleep(for: .seconds(2))
            return seen
        }
        #endif
        #if compiler(>=6.4)
        if #available(iOS 27, *) {
            let session = self.session as? LanguageModelSession ?? LanguageModelSession(instructions: Question.role)
            // The next photo starts over, or the model would still have this one in mind
            self.session = nil
            do {
                // A low temperature keeps it to what's likely, and still gives trying again a point
                return Seen(try await session.respond(generating: Plate.self, options: GenerationOptions(temperature: 0.2)) {
                    Question.text
                    Attachment(photo, orientation: .up)
                }.content)
            } catch {
                throw Problem("Apple Intelligence couldn’t look at this photo.", reason: error.localizedDescription)
            }
        }
        #endif
        throw Problem("This iPhone can’t recognize food.")
    }
}

#if compiler(>=6.4)
private enum Question {
    static let role = "You look at photos of meals for a food diary. You write in plain English."

    /// The weights are there because the model is better at comparing than at guessing from nothing
    static let text = """
        List every food and drink on this photo, each of them once. Name it the way a cookbook would, with how it was \
        cooked. Split a dish into its main parts: a cheeseburger is a hamburger bun, a beef patty, cheddar cheese, and \
        lettuce. Judge the amounts by the size of the plate, the glass, and the cutlery.
        For comparison, in grams: a cup of cooked rice or pasta is 150, a cup of vegetables 120, a cup of leafy salad 40, \
        a slice of bread 30, an egg 50, a chicken breast 150, and a glass of milk 240.
        If there's no food or drink on the photo, the list stays empty.
        """
}

// What the model fills in, in this order. The descriptions are part of the question.

@available(iOS 27, *)
@Generable
struct Plate {
    @Guide(description: "The whole meal in a few words, such as: Grilled chicken with rice and broccoli")
    let title: String
    @Guide(description: "The foods and drinks on the photo", .maximumCount(12))
    let foods: [PlateFood]
}

@available(iOS 27, *)
@Generable
struct PlateFood {
    @Guide(description: "One food or drink, such as: grilled chicken breast, cooked white rice, sliced tomato, or black coffee")
    let name: String
    @Guide(description: "What it's counted in")
    let unit: PlateUnit
    @Guide(description: "How many of that unit there are, such as 0.5 or 2", .range(0.25...20))
    let amount: Double
    @Guide(description: "What all of it weighs together, in grams", .range(1...2000))
    let grams: Int
}

@available(iOS 27, *)
@Generable
enum PlateUnit: String {
    case cup, tablespoon, teaspoon, slice, piece
}

@available(iOS 27, *)
extension MealReader.Seen {
    init(_ plate: Plate) {
        title = String(plate.title.prefix(80))
        foods = plate.foods.filter { !$0.name.isEmpty }.map {
            .init(name: String($0.name.prefix(100)), amount: $0.amount, unit: $0.unit.rawValue, grams: Double($0.grams))
        }
    }
}
#endif
