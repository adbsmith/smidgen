import XCTest

/// Finds out what a test can do with the real shortcut. Temporary.
@MainActor
final class SiriTests: XCTestCase {
    private let app = XCUIApplication()
    private let shortcuts = XCUIApplication(bundleIdentifier: "com.apple.shortcuts")
    private let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
    private let spotlight = XCUIApplication(bundleIdentifier: "com.apple.Spotlight")
    private let server = ProcessInfo.processInfo.environment["SMIDGEN_SERVER"] ?? "http://127.0.0.1:8082"

    override func setUp() async throws { continueAfterFailure = true }

    private func picture(_ name: String) {
        Thread.sleep(forTimeInterval: 1)
        let picture = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        picture.name = name
        picture.lifetime = .keepAlways
        add(picture)
    }

    private func show(_ what: String, _ of: XCUIApplication) {
        let lines = of.debugDescription.split(separator: "\n").filter { $0.contains("label: '") || $0.contains("placeholderValue") || $0.contains("value: ") }
        print("SHOW \(what)\n\(lines.map { $0.trimmingCharacters(in: .whitespaces) }.prefix(90).joined(separator: "\n"))\nSHOWN")
    }

    private func find(_ label: String, in place: XCUIApplication) -> XCUIElement {
        place.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] %@ AND NOT elementType IN {2, 1}", label)).firstMatch
    }

    private func wait(_ seconds: Int, for found: () -> Bool) -> Bool {
        for _ in 0..<seconds { if found() { return true }; Thread.sleep(forTimeInterval: 1) }
        return found()
    }

    /// Answers the questions that iOS shows for the shortcut
    private func answer(_ step: String, _ words: String, agree: Bool) {
        let field = springboard.textFields.firstMatch, box = springboard.textViews.firstMatch
        print("SHOW \(step) asks \(wait(60) { field.exists || box.exists })\nSHOWN")
        picture("\(step) 1 asks")
        show("\(step) asks", springboard)
        (field.exists ? field : box).typeText(words)
        picture("\(step) 2 typed")
        springboard.buttons["Done"].firstMatch.tap()
        let add = springboard.buttons["Add"].firstMatch
        for n in 0..<8 where !add.exists {
            Thread.sleep(forTimeInterval: 4)
            if n == 1 { picture("\(step) 3 busy") }
        }
        print("SHOW \(step) wants to add \(add.exists)\nSHOWN")
        picture("\(step) 4 found")
        show("\(step) found", springboard)
        if agree { if add.exists { add.tap() } } else { for name in ["Cancel", "Don’t Add", "No"] where springboard.buttons[name].exists { springboard.buttons[name].firstMatch.tap(); break } }
        Thread.sleep(forTimeInterval: 4)
        picture("\(step) 5 after")
        show("\(step) after", springboard)
        Thread.sleep(forTimeInterval: 8)
        picture("\(step) 6 later")
        if springboard.buttons["Done"].exists { springboard.buttons["Done"].firstMatch.tap() }
    }

    func test0SignIn() {
        app.launchArguments = ["--start-over"]
        app.launch()
        let address = app.textFields["Server address"]
        _ = address.waitForExistence(timeout: 60)
        address.tap()
        address.typeText(server + "\n")
        let page = app.webViews.firstMatch, username = page.textFields["Username"]
        if username.waitForExistence(timeout: 90) {
            username.tap()
            username.typeText("sam")
            page.secureTextFields["Password"].tap()
            page.secureTextFields["Password"].typeText("only-for-this-test\n")
        }
        _ = page.staticTexts["Breakfast"].waitForExistence(timeout: 60)
        Thread.sleep(forTimeInterval: 5)
        app.terminate()
    }

    private func openShortcuts() {
        shortcuts.launch()
        Thread.sleep(forTimeInterval: 8)
        for name in ["Continue", "Get Started", "Not Now", "Done"] where shortcuts.buttons[name].exists { shortcuts.buttons[name].firstMatch.tap(); Thread.sleep(forTimeInterval: 3) }
    }

    /// Where an app's own shortcuts are
    private func openOwn() {
        openShortcuts()
        if !shortcuts.staticTexts["Say What You Ate"].exists {
            if shortcuts.buttons["BackButton"].exists { shortcuts.buttons["BackButton"].tap(); Thread.sleep(forTimeInterval: 3) }
            let smidgen = shortcuts.descendants(matching: .any).matching(NSPredicate(format: "label == 'Smidgen'")).firstMatch
            if smidgen.exists { smidgen.tap(); Thread.sleep(forTimeInterval: 4) }
        }
        picture("own")
        show("own", shortcuts)
    }

    private func press(_ name: String, icon: String) {
        let button = shortcuts.buttons[icon].firstMatch, text = shortcuts.staticTexts[name].firstMatch
        print("SHOW pressing \(name): icon \(button.exists) text \(text.exists)\nSHOWN")
        if button.exists { button.tap() } else if text.exists { text.tap() }
    }

    /// A simulator that was just started has to get its list of shortcuts together first
    private func pressUntilItRuns(_ name: String, icon: String) {
        for attempt in 1...12 {
            press(name, icon: icon)
            let refused = shortcuts.alerts.firstMatch
            if !wait(6, for: { refused.exists }) { return print("SHOW runs at try \(attempt)\nSHOWN") }
            refused.buttons.firstMatch.tap()
            Thread.sleep(forTimeInterval: 15)
        }
    }

    func test1Tell() {
        openOwn()
        pressUntilItRuns("Say What You Ate", icon: "text.bubble")
        answer("1 tell", "yesterday for lunch I had two oat and almond bars", agree: true)
    }

    func test2No() {
        openOwn()
        pressUntilItRuns("Say What You Ate", icon: "text.bubble")
        answer("2 no", "an oat and almond bar", agree: false)
        app.launchArguments = []
        app.launch()
        Thread.sleep(forTimeInterval: 12)
        picture("2 no 7 app")
    }

    func test3Photo() {
        openOwn()
        press("Photograph a Meal", icon: "camera")
        // Without asking for anything in the Shortcuts app, which could bring that back
        for n in 1...5 {
            Thread.sleep(forTimeInterval: 2)
            picture("3 photo \(n)")
            print("SHOW app state \(app.state.rawValue)\nSHOWN")
        }
    }
}
