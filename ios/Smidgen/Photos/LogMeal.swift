import AppIntents

/// What Siri, the Action button, and the Shortcuts app can do here
nonisolated struct LogMeal: AppIntent {
    static let title: LocalizedStringResource = "Log a Meal"
    static let description = IntentDescription("Takes a photo of your meal, and lists the foods on it for you to check.")
    static let openAppWhenRun = true

    @Parameter(
        title: "Photo", description: "Leave this empty to take one.", supportedTypeIdentifiers: ["public.image"],
        inputConnectionBehavior: .connectToPreviousIntentResult
    )
    var photo: IntentFile?

    @MainActor
    func perform() async throws -> some IntentResult {
        MealPhotos.shared.log(photo?.data)
        return .result()
    }
}

/// Makes it work right after the app is installed. Each phrase has to have the app's name in it.
nonisolated struct SmidgenShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: LogMeal(),
            phrases: [
                "Log my meal in \(.applicationName)",
                "Log a meal in \(.applicationName)",
                "Log my meal with \(.applicationName)",
                "Log my food in \(.applicationName)",
                "Take a photo of my meal with \(.applicationName)",
            ],
            shortTitle: "Log a Meal",
            systemImageName: "camera"
        )
    }
}
