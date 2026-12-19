import Foundation

/// The website's sign-in, which Siri needs to add a meal without the website
struct SignIn: Codable, Equatable {
    let server: Server
    /// What's in the cookie that keeps someone signed in
    let session: String

    /// The cookie's name in backend/app/security.py
    static let cookie = "smidgen_session"

    /// Nobody's, if another server took its place in the meantime
    static var current: SignIn? {
        get {
            let saved = Keychain.signIn.flatMap { try? JSONDecoder().decode(SignIn.self, from: Data($0.utf8)) }
            return saved?.server == Settings.shared.server ? saved : nil
        }
        set {
            guard newValue != current || newValue == nil else { return }
            Keychain.signIn = newValue.flatMap { try? String(decoding: JSONEncoder().encode($0), as: UTF8.self) }
        }
    }
}

/// The parts of the diary
enum MealTime: String, Codable {
    case breakfast, lunch, dinner, snacks

    /// The one that someone is most likely having. The website has the same in frontend/src/lib/dates.ts.
    init(at date: Date, in calendar: Calendar = .current) {
        switch calendar.component(.hour, from: date) {
        case 4..<11: self = .breakfast
        case 11..<15: self = .lunch
        case 17..<22: self = .dinner
        default: self = .snacks
        }
    }
}

/// Finds foods and adds them to the diary, the way the website does
struct DiaryServer {
    /// The answer to what's in a meal. See backend/app/meals.py.
    struct Match: Decodable {
        struct Item: Decodable {
            struct Food: Decodable {
                struct Unit: Decodable { let label: String, grams: Double? }
                let id: Int, name: String, units: [Unit]
                /// In 100 g, or in 100 servings of something that's only known by the serving
                let calories: Double?
            }

            let name: String, amount: Double, unit: String?
            /// Nothing if the server doesn't know it
            let food: Food?
            /// What someone should look at, such as "food" if it's only something like it
            let check: [String]
        }

        /// When it was, if they said so
        let meal: MealTime?, yesterday: Bool
        let foods: [Item]
    }

    let signIn: SignIn

    func match(_ words: String, _ foods: [Meals.Food]) async throws -> Match {
        struct Question: Encodable { let words: String, foods: [Meals.Food] }
        return try await post("api/foods/match", Question(words: words, foods: foods))
    }

    func add(_ items: [Match.Item], to meal: MealTime, on day: String) async throws {
        struct Addition: Encodable {
            struct Food: Encodable { let food_id: Int, amount: Double, unit: String }
            let meal: MealTime, foods: [Food]
        }
        struct Entry: Decodable { let id: Int }
        let foods = items.compactMap { item in
            item.food.map { Addition.Food(food_id: $0.id, amount: item.amount, unit: item.unit ?? "g") }
        }
        let _: [Entry] = try await post("api/diary/\(day)/meal", Addition(meal: meal, foods: foods))
    }

    private func post<Answer: Decodable>(_ path: String, _ body: some Encodable) async throws -> Answer {
        try await signIn.server.post(
            path, JSONEncoder().encode(body),
            headers: ["Cookie": "\(SignIn.cookie)=\(signIn.session)", "X-Requested-With": "smidgen"],
            // Siri doesn't wait longer than half a minute for everything together
            timeout: 8
        )
    }
}
