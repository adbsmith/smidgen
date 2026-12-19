import Foundation
import Testing
@testable import Smidgen

@MainActor
struct SpokenMealTests {
    /// What the server answers, with only what the app reads
    private func match(_ foods: String, when: String = #""meal": null, "yesterday": false"#) throws -> DiaryServer.Match {
        try JSONDecoder().decode(DiaryServer.Match.self, from: Data("{\(when), \"foods\": [\(foods)]}".utf8))
    }

    private let padThai = """
        {"name": "chicken pad thai", "amount": 2.25, "unit": "cup", "check": [], "food": {
            "id": 1, "name": "Pad Thai with chicken", "calories": 154, "units": [
                {"label": "cup", "grams": 200, "default_amount": 1}, {"label": "g", "grams": 1, "default_amount": 100}]}}
        """
    private let curry = """
        {"name": "butter chicken", "amount": 1, "unit": "cup", "check": ["food"], "food": {
            "id": 2, "name": "Chicken curry", "calories": 107, "units": [{"label": "cup", "grams": 240}]}}
        """
    /// Something that's only known by the serving has its calories in 100 of them
    private let soup = """
        {"name": "lentil soup", "amount": 2, "unit": "serving", "check": [], "food": {
            "id": 3, "name": "Lentil soup", "calories": 31800, "units": [{"label": "serving", "grams": 1}]}}
        """
    private let unknown = #"{"name": "zxcvbn", "amount": 1, "unit": "serving", "check": ["food"], "food": null}"#

    private func noon(_ text: String = "2026-12-18") throws -> Date {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd HH:mm"
        return try #require(formatter.date(from: text + " 12:00"))
    }

    @Test func saysWhatItFoundAndAsksBeforeAddingIt() throws {
        let meal = Proposal(try match("\(padThai), \(curry)"), at: try noon())
        #expect(meal.time == .lunch && meal.day == "2026-12-18" && meal.missing.isEmpty)
        #expect(meal.calories.rounded() == 950)
        #expect(meal.question == "That’s about 950 calories. Add it to lunch?")
        #expect(meal.longQuestion == "chicken pad thai, 2¼ cups; butter chicken, 1 cup. "
            + "I counted butter chicken as chicken curry. That’s about 950 calories. Add it to lunch?")
        #expect(Proposal(try match(soup), at: try noon()).calories == 636)
    }

    @Test func keepsToTheMealAndDaySomeoneSaid() throws {
        let when = #""meal": "dinner", "yesterday": true"#
        let meal = Proposal(try match(padThai, when: when), at: try noon("2026-03-01"))
        #expect(meal.day == "2026-02-28" && meal.question.hasSuffix("Add it to yesterday’s dinner?"))
    }

    @Test func knowsWhatTheServerDidNotFind() throws {
        #expect(Proposal(try match("\(padThai), \(unknown)"), at: .now).missing == ["zxcvbn"])
    }

    @Test(arguments: [
        (1, "medium (7\" to 7-7/8\" long)", "1 medium"), (2, "slice, large", "2 slices"), (3, "small/regular", "3 small"),
        (0.5, "cup", "½ cup"), (1.5, "fl oz", "1½ fl oz"), (170, "g", "170 g"), (12, "wing, any size", "12 wings"),
        (2, "can or bottle (12 fl oz)", "2 can or bottles"), (2, "glass", "2 glass"), (1.33, "cup", "1.33 cups"),
    ])
    func saysAmountsShortly(amount: Double, unit: String, text: String) throws {
        let item = try match(#"{"name": "x", "amount": \#(amount), "unit": \#(String(reflecting: unit)), "check": [], "food": null}"#)
        #expect(item.foods.first?.amountText == text)
    }

    @Test(arguments: [(3, "snacks"), (4, "breakfast"), (10, "breakfast"), (11, "lunch"), (15, "snacks"), (17, "dinner"), (22, "snacks")])
    func picksTheMealByTheTime(hour: Int, meal: String) throws {
        let date = try #require(Calendar.current.date(bySettingHour: hour, minute: 30, second: 0, of: noon()))
        #expect(MealTime(at: date).rawValue == meal)
    }

    @Test func noticesWhenSomeoneChangedTheirMind() async {
        #expect(SpokenMeal.isNothing("Never mind.") && SpokenMeal.isNothing(" ") && !SpokenMeal.isNothing("no-bake cookies"))
        let meals = Meals(folder: .temporaryDirectory.appending(path: UUID().uuidString))
        let meal = SpokenMeal("Nothing", meals: meals)
        guard case .kept("OK.") = await meal.find() else { Issue.record("It looked for food"); return }
        #expect(meals.waiting.isEmpty)
    }

    @Test func aSignInIsOnlyForItsOwnServer() throws {
        let home = try #require(Server("http://192.168.1.20:8082")), other = try #require(Server("http://192.168.1.21:8082"))
        let (server, signIn) = (Settings.shared.server, SignIn.current)
        defer { (Settings.shared.server, SignIn.current) = (server, signIn) }
        Settings.shared.server = home
        SignIn.current = SignIn(server: home, session: "abc")
        #expect(SignIn.current?.session == "abc")
        Settings.shared.server = other
        #expect(SignIn.current == nil)
        SignIn.current = nil
        Settings.shared.server = home
        #expect(SignIn.current == nil)
    }
}
