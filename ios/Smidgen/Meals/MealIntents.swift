import AppIntents
import SwiftUI

// What Siri, the Action button, and the Shortcuts app can do here

struct LogMeal: AppIntent {
    static let title: LocalizedStringResource = "Photograph a Meal"
    static let description = IntentDescription("Takes a photo of your meal, and lists the foods on it for you to check.")
    static let openAppWhenRun = true

    @Parameter(
        title: "Photo", description: "Leave this empty to take one.", supportedTypeIdentifiers: ["public.image"],
        inputConnectionBehavior: .connectToPreviousIntentResult
    )
    var photo: IntentFile?

    @MainActor
    func perform() async throws -> some IntentResult {
        Meals.shared.log(photo?.data)
        return .result()
    }
}

/// This one doesn't open the app: Siri asks what someone had, says what that comes to, and asks before adding it.
struct TellMeal: AppIntent {
    static let title: LocalizedStringResource = "Say What You Ate"
    static let description = IntentDescription(
        "Finds the foods in what you say or type, tells you the calories, and adds them to your diary if you agree."
    )

    @Parameter(
        title: "Meal", description: "Such as: a chicken burrito and a Diet Coke", requestValueDialog: "What did you have?"
    )
    var words: String

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog & ShowsSnippetView {
        let meal = SpokenMeal(words)
        switch await meal.find() {
        case .kept(let reason):
            return .result(dialog: "\(reason)", view: MealCard(words: words, proposal: nil))
        case .found(let proposal):
            let card = MealCard(words: words, proposal: proposal)
            let show: @Sendable () -> MealCard = { card }
            guard #available(iOS 18, *) else {
                // Siri can't ask this way yet, and nothing goes in the diary that nobody agreed to
                return .result(dialog: "\(meal.leave(proposal.sum))", view: card)
            }
            do {
                let question = IntentDialog(full: "\(proposal.longQuestion)", supporting: "\(proposal.question)")
                try await requestConfirmation(actionName: .add, dialog: question, content: show)
            } catch {
                return .result(dialog: "\(meal.leave())", view: MealCard(words: words, proposal: nil))
            }
            return .result(dialog: "\(await meal.add(proposal))", view: card)
        }
    }
}

/// Makes these work right after the app is installed. Each phrase has to have the app's name in it.
nonisolated struct SmidgenShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: LogMeal(),
            phrases: [
                "Log my meal in \(.applicationName)",
                "Log a meal in \(.applicationName)",
                "Log my meal with \(.applicationName)",
                "Take a photo of my meal with \(.applicationName)",
            ],
            shortTitle: "Photograph a Meal",
            systemImageName: "camera"
        )
        // Siri has to ask what it was, because a phrase can't have just anything in it
        AppShortcut(
            intent: TellMeal(),
            phrases: [
                "Tell \(.applicationName) what I ate",
                "Tell \(.applicationName) what I had",
                "Log what I ate in \(.applicationName)",
                "Add what I ate to \(.applicationName)",
                "Describe my meal to \(.applicationName)",
            ],
            shortTitle: "Say What You Ate",
            systemImageName: "text.bubble"
        )
    }
}
