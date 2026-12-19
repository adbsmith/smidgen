import XCTest

/// Takes the pictures for the guide. Temporary.
@MainActor
final class GuideTests: XCTestCase {
    private let app = XCUIApplication()
    private let siri = XCUIApplication(bundleIdentifier: "com.apple.springboard")
    private let server = ProcessInfo.processInfo.environment["SMIDGEN_SERVER"] ?? "http://127.0.0.1:8082"

    private func picture(_ name: String) {
        Thread.sleep(forTimeInterval: 1)
        let picture = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        picture.name = name
        picture.lifetime = .keepAlways
        add(picture)
    }

    func testGuide() {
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

        let shortcuts = XCUIApplication(bundleIdentifier: "com.apple.shortcuts")
        shortcuts.launch()
        let say = shortcuts.buttons["text.bubble"].firstMatch, field = siri.textFields.firstMatch
        for step in ["Continue", "BackButton", "Smidgen"] where !say.waitForExistence(timeout: 5) { shortcuts.buttons[step].firstMatch.tap() }
        for _ in 1...12 {
            say.tap()
            if field.waitForExistence(timeout: 20) { break }
            if shortcuts.alerts.buttons.firstMatch.exists { shortcuts.alerts.buttons.firstMatch.tap() }
        }
        field.typeText("a chicken burrito bowl with guacamole and a large Diet Coke")
        picture("g1 asks")
        siri.buttons["Done"].firstMatch.tap()
        _ = siri.buttons["Add"].firstMatch.waitForExistence(timeout: 60)
        picture("g2 found")
        siri.buttons["Add"].firstMatch.tap()
        Thread.sleep(forTimeInterval: 6)
        picture("g3 added")
        siri.buttons["Done"].firstMatch.tap()
        app.launchArguments = []
        app.launch()
        _ = page.staticTexts["Guacamole"].waitForExistence(timeout: 90)
        picture("g4 diary")
        page.buttons["Add food"].firstMatch.tap()
        let search = page.searchFields["Search foods"]
        _ = search.waitForExistence(timeout: 30)
        search.tap()
        search.typeText("a chicken burrito bowl with guacamole and a large Diet Coke")
        Thread.sleep(forTimeInterval: 3)
        picture("g5 typed")
        page.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Find each food in this'")).firstMatch.tap()
        _ = page.staticTexts["Check your meal"].waitForExistence(timeout: 90)
        Thread.sleep(forTimeInterval: 2)
        picture("g6 check")
    }
}
