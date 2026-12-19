import CoreGraphics
import FoundationModels

/// Tells what's in a meal, from a photo or from words, with the language model that Apple Intelligence keeps on
/// the iPhone.
///
/// It only names the foods and guesses how much there is of each. What's in them comes from the server's food
/// database, because a model this small would make the numbers up.
final class MealReader {
    struct Seen: Decodable {
        let title: String
        let foods: [Meals.Food]
    }

    /// What can be done with photos. For words there's no such thing, because the server can take those apart as well.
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

    // MARK: - Photos

    /// A LanguageModelSession, which iOS 17 doesn't have
    private var session: Any?

    /// Gets the model ready while someone is still aiming the camera
    func prepare() {
        #if compiler(>=6.4)
        guard #available(iOS 27, *), SystemLanguageModel.default.isAvailable else { return }
        let session = LanguageModelSession(instructions: Question.aboutPhotos)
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
            let session = self.session as? LanguageModelSession ?? LanguageModelSession(instructions: Question.aboutPhotos)
            // The next photo starts over, or the model would still have this one in mind
            self.session = nil
            do {
                // A low temperature keeps it to what's likely, and still gives trying again a point
                return Seen(try await session.respond(generating: Plate.self, options: GenerationOptions(temperature: 0.2)) {
                    Question.photo
                    Attachment(photo, orientation: .up)
                }.content)
            } catch {
                throw Problem("Apple Intelligence couldn’t look at this photo.", reason: error.localizedDescription)
            }
        }
        #endif
        throw Problem("This iPhone can’t recognize food.")
    }

    // MARK: - Words

    /// The foods in what someone said. Empty if this iPhone can't tell, or isn't sure enough: then the server,
    /// which knows simple sentences, does it.
    func foods(in words: String) async -> [Meals.Food] {
        #if DEBUG
        if let seen = MadeUpMeal.seen { return seen.foods }
        #endif
        guard #available(iOS 26, *), SystemLanguageModel.default.isAvailable else { return [] }
        let answer = Task {
            try await LanguageModelSession(instructions: Question.aboutWords).respond(
                to: Question.words + words, generating: Told.self, options: GenerationOptions(sampling: .greedy)
            ).content
        }
        // Siri gives up after half a minute, and the server has to answer in that time, too
        let limit = Task {
            try await Task.sleep(for: .seconds(12))
            answer.cancel()
        }
        defer { limit.cancel() }
        guard let told = try? await answer.value else { return [] }
        let foods = told.foods.filter { !$0.name.isEmpty }.map(Meals.Food.init)
        return foods.allSatisfy { Self.wasSaid($0.name, in: words) } ? foods : []
    }

    /// Whether a food has anything to do with what someone said. A model this small also makes things up, or
    /// repeats an example.
    static func wasSaid(_ name: String, in words: String) -> Bool {
        func starts(_ text: String) -> Set<String> {
            let parts = text.lowercased().split { !$0.isLetter && !$0.isNumber }
            return Set(parts.filter { $0.count > 2 && $0 != "with" && $0 != "and" }.map { String($0.prefix(4)) })
        }
        return !starts(name).isDisjoint(with: starts(words))
    }
}

/// What the model is asked. The weights are there because it's better at comparing than at guessing from nothing.
private enum Question {
    static let aboutPhotos = "You look at photos of meals for a food diary. You write in plain English."

    static let photo = """
        List every food and drink on this photo, each of them once. Keep a dish whole, and name it the way a menu \
        would, with its main ingredient: chicken pad thai, a beef burrito, or a cheeseburger. Don't list what's inside \
        a dish. What's served next to it is a food of its own, such as fries, rice, a salad, a dip, or a drink. Judge \
        the amounts by the size of the plate, the glass, and the cutlery.
        For comparison, in grams: a dish that fills a restaurant's plate or bowl is 450, a burger or a sandwich 250, \
        a cup of cooked rice or pasta 150, a cup of vegetables 120, a cup of leafy salad 40, a slice of pizza 120, \
        a taco 100, a chicken breast 150, an egg 50, a slice of bread 30, and a glass of soda 350.
        If there's no food or drink on the photo, the list stays empty.
        """

    static let aboutWords = "You turn what people say they ate into a list for their food diary. You keep to their words."

    static let words = """
        List every food and drink that someone had, in the order they say it, each of them once. Keep a dish whole, \
        with its main ingredients, its size, and the restaurant it's from if they say so. What they had next to it is \
        a food of its own. Leave out what they didn't have.
        Take the amounts from what they say. If they don't say how much, it's 1 serving, as large as a restaurant \
        makes it for one person.
        For comparison, in grams: a main dish at a restaurant is 450, a burger or a sandwich 250, a side dish 150, \
        a slice of pizza 120, a taco 100, a bowl of soup 350, an egg 50, a slice of bread 30, and a glass of soda 350.

        What they say:

        """
}

// What the model fills in, in this order. The descriptions are part of the question.

@available(iOS 26, *)
@Generable
struct Told {
    @Guide(description: "The foods and drinks that someone had", .maximumCount(15))
    let foods: [ToldFood]
}

@available(iOS 26, *)
@Generable
struct ToldFood {
    @Guide(description: "One food or drink, in their own words, without the amount")
    let name: String
    @Guide(description: "What it's counted in. If they don't say, it's a serving.")
    let unit: ToldUnit
    @Guide(description: "How many of that unit they had, such as 0.5 or 2", .range(0.1...1000))
    let amount: Double
    @Guide(description: "What all of it weighs together, in grams", .range(1...3000))
    let grams: Int
}

/// The server knows these words. See backend/app/meals.py.
@available(iOS 26, *)
@Generable
enum ToldUnit: String {
    case serving, piece, slice, cup, bowl, plate, glass, can, bottle, tablespoon, teaspoon, ounce, pound, gram, milliliter
}

@available(iOS 26, *)
extension Meals.Food {
    init(_ told: ToldFood) {
        self.init(
            name: String(told.name.prefix(100)), amount: told.amount, unit: told.unit.rawValue, grams: Double(told.grams)
        )
    }
}

#if compiler(>=6.4)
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
    @Guide(description: "One food or drink, such as: chicken pad thai, cooked white rice, or black coffee")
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
    case cup, tablespoon, teaspoon, slice, piece, bowl, plate, glass, can, bottle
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
