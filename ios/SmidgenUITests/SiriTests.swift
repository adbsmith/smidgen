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

    /// Answers whatever asks, wherever it shows up
    private func answer(_ step: String) {
        for (n, wait) in [6.0, 12, 8].enumerated() {
            Thread.sleep(forTimeInterval: wait)
            picture("\(step) \(n)")
            for (name, place) in [("shortcuts", shortcuts), ("springboard", springboard), ("smidgen", app)] where place.state == .runningForeground || name == "springboard" {
                show("\(step) \(n) \(name)", place)
            }
            for place in [shortcuts, springboard] {
                let field = place.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {49, 52}")).allElementsBoundByIndex.last
                if n == 0, let field, field.exists, field.isHittable {
                    field.tap()
                    field.typeText("an oat and almond bar")
                    picture("\(step) typed")
                    for name in ["Done", "Submit", "Send", "Continue", "OK"] where place.buttons[name].exists && place.buttons[name].isHittable { place.buttons[name].firstMatch.tap(); break }
                    break
                }
                if n == 1 {
                    for name in ["Add", "Yes"] where place.buttons[name].exists && place.buttons[name].isHittable { place.buttons[name].firstMatch.tap(); break }
                }
            }
        }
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

    func test1Photo() {
        openOwn()
        press("Photograph a Meal", icon: "camera")
        Thread.sleep(forTimeInterval: 10)
        picture("2 photograph")
        show("photograph", shortcuts)
        print("SHOW app state \(app.state.rawValue)\nSHOWN")
    }

    func test2Tell() {
        openOwn()
        press("Say What You Ate", icon: "text.bubble")
        answer("3 tell")
    }

    func test3Spotlight() {
        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 2)
        springboard.swipeDown()
        Thread.sleep(forTimeInterval: 3)
        let place = [spotlight, springboard].first { $0.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {49, 45}")).firstMatch.exists } ?? spotlight
        place.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {49, 45}")).firstMatch.typeText("Smidgen")
        Thread.sleep(forTimeInterval: 3)
        if place.buttons["Continue"].exists { place.buttons["Continue"].tap() }
        Thread.sleep(forTimeInterval: 5)
        place.swipeUp()
        Thread.sleep(forTimeInterval: 3)
        picture("7 spotlight")
        show("spotlight", place)
        let found = place.cells["Say What You Ate"].firstMatch
        guard found.exists else { return }
        found.tap()
        answer("8 spotlight")
    }
}
