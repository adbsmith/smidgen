import SwiftUI

/// Takes a meal from what someone told Siri to their diary.
///
/// Siri's side of this is in MealIntents.swift. This is apart from it because Siri can't be there in a test.
final class SpokenMeal {
    enum Answer {
        /// There's something to agree to
        case found(Proposal)
        /// There isn't, and this is why
        case kept(String)
    }

    private let words: String
    private let meals: Meals
    private let id: String
    private let at = Date.now
    private var foods: [Meals.Food] = []

    init(_ words: String, meals: Meals = .shared) {
        self.words = words
        self.meals = meals
        id = meals.hear(words)
    }

    /// Finds the foods, and what's in them
    func find() async -> Answer {
        if Self.isNothing(words) {
            meals.remove(id)
            return .kept("OK.")
        }
        foods = await MealReader().foods(in: words)
        guard let signIn = SignIn.current else {
            return .kept(keep("Sign in to Smidgen first."))
        }
        do {
            let match = try await DiaryServer(signIn: signIn).match(words, foods)
            if match.foods.allSatisfy({ $0.food == nil }) {
                return .kept(keep("I couldn’t find that food."))
            }
            let proposal = Proposal(match, at: at)
            if let missing = proposal.missing.first {
                return .kept(keep("I couldn’t find \(missing)."))
            }
            return .found(proposal)
        } catch {
            return .kept(keep(Self.explain(error)))
        }
    }

    /// Adds it to the diary, and says so
    func add(_ proposal: Proposal) async -> String {
        guard let signIn = SignIn.current else { return keep("Sign in to Smidgen first.") }
        do {
            try await DiaryServer(signIn: signIn).add(proposal.items, to: proposal.time, on: proposal.day)
            meals.remove(id)
            meals.onLogged?()
            // Not before Siri answers, because this can take a while
            Task { await AppleHealth.shared.sync() }
            return "Added to \(proposal.when)."
        } catch {
            return keep(Self.explain(error))
        }
    }

    /// For when someone says no, probably because something in it is wrong
    func leave(_ reason: String = "OK.") -> String {
        keep(reason)
    }

    /// For someone who changed their mind when Siri asked what they had
    static func isNothing(_ words: String) -> Bool {
        let said = words.lowercased().filter { $0.isLetter || $0 == " " }.trimmingCharacters(in: .whitespaces)
        return ["", "nothing", "never mind", "nevermind", "cancel", "stop", "no"].contains(said)
    }

    private func keep(_ reason: String) -> String {
        meals.leave(id, with: foods)
        return "\(reason) Your meal is in the Smidgen app, for you to check and add."
    }

    private static func explain(_ error: any Error) -> String {
        switch error {
        case is Server.Refused: "You’re signed out of Smidgen."
        case let problem as Problem: problem.errorDescription ?? ""
        case is URLError: "I can’t reach your Smidgen server."
        default: "Something went wrong."
        }
    }
}

/// The foods that the server found, for someone to agree to
struct Proposal {
    let items: [DiaryServer.Match.Item]
    let time: MealTime
    /// Such as 2026-12-18
    let day: String
    private let yesterday: Bool

    init(_ match: DiaryServer.Match, at date: Date) {
        items = match.foods
        yesterday = match.yesterday
        time = match.meal ?? MealTime(at: date)
        day = Day.name(yesterday ? Calendar.current.date(byAdding: .day, value: -1, to: date)! : date)
    }

    /// "Lunch", as part of a sentence
    var when: String { (yesterday ? "yesterday’s " : "") + time.rawValue }
    var missing: [String] { items.filter { $0.food == nil }.map(\.name) }
    var calories: Double { items.reduce(0) { $0 + $1.calories } }

    var sum: String { "That’s about \(calories.whole) calories." }

    /// For someone who looks at the list while Siri says this
    var question: String { "\(sum) Add it to \(when)?" }

    /// For someone who can't see the list
    var longQuestion: String {
        let foods = items.count > 4 ? items.map(\.name) : items.map { "\($0.name), \($0.amountText)" }
        let like = items.filter { $0.check.contains("food") }.compactMap { item in
            item.food.map { "I counted \(item.name) as \($0.name.lowercased())." }
        }
        return (["\(foods.joined(separator: "; "))."] + like + [question]).joined(separator: " ")
    }
}

extension DiaryServer.Match.Item {
    var calories: Double {
        guard let food, let each = food.units.first(where: { $0.label == unit })?.grams else { return 0 }
        return (food.calories ?? 0) * each * amount / 100
    }

    /// "2¼ cups". A unit such as "can or bottle (12 fl oz)" is cut short.
    var amountText: String {
        let label = unit ?? "g"
        let short = label.split(separator: /\s*[,(\/]/).first.map(String.init) ?? label
        let alone = ["g", "ml", "oz", "fl oz", "tbsp", "tsp", "small", "medium", "large", "regular", "thick", "thin", "miniature"]
        let several = amount > 1 && !alone.contains(short) && !short.hasSuffix("s")
        return "\(amount.withFractions) \(short)\(several ? "s" : "")"
    }
}

private extension Double {
    var whole: String { formatted(.number.precision(.fractionLength(0))) }

    /// "2¼", because Siri would say "two point two five"
    var withFractions: String {
        let fractions = [0.25: "¼", 0.5: "½", 0.75: "¾"]
        guard let fraction = fractions[truncatingRemainder(dividingBy: 1)] else {
            return formatted(.number.precision(.fractionLength(0...2)))
        }
        return (self < 1 ? "" : rounded(.down).whole) + fraction
    }
}

/// The foods in a meal, the way Siri shows them
struct MealCard: View {
    let words: String
    let proposal: Proposal?

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let proposal {
                ForEach(Array(proposal.items.enumerated()), id: \.offset) { _, item in
                    HStack(alignment: .firstTextBaseline) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(item.name.prefix(1).uppercased() + item.name.dropFirst()).bold()
                            Text(detail(item)).font(.footnote).foregroundStyle(.secondary)
                        }
                        Spacer(minLength: 12)
                        Text(item.calories.whole).monospacedDigit()
                    }
                }
                Divider()
                HStack(alignment: .firstTextBaseline) {
                    Text("Calories").font(.headline.weight(.heavy))
                    Spacer()
                    Text(proposal.calories.whole).font(.title2.weight(.black)).monospacedDigit()
                }
            } else {
                Text("“\(words)”").bold()
            }
        }
        .padding()
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func detail(_ item: DiaryServer.Match.Item) -> String {
        // Only if it's something else than what they said
        let like = item.check.contains("food") ? item.food.map { ", counted as \($0.name)" } : nil
        return item.amountText + (like ?? "")
    }
}
