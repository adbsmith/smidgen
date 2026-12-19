import XCTest

/// Finds out what a test can do with the real shortcut. Temporary.
@MainActor
final class SiriTests: XCTestCase {
    private let app = XCUIApplication()
    private let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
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
        print("SHOW \(what)\n\(of.debugDescription.prefix(9000))\nSHOWN")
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
        picture("0 signed in")
    }

    func test1Shortcuts() {
        let shortcuts = XCUIApplication(bundleIdentifier: "com.apple.shortcuts")
        shortcuts.launch()
        Thread.sleep(forTimeInterval: 12)
        picture("1 shortcuts")
        for name in ["Continue", "Get Started", "Not Now", "Done"] where shortcuts.buttons[name].exists { shortcuts.buttons[name].firstMatch.tap(); Thread.sleep(forTimeInterval: 3) }
        show("shortcuts", shortcuts)
        picture("2 shortcuts")
        let tell = shortcuts.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'Say What You Ate'")).firstMatch
        for _ in 1...6 where !tell.exists { shortcuts.swipeUp(); Thread.sleep(forTimeInterval: 2) }
        print("SHOW tell exists \(tell.exists)\nSHOWN")
        picture("3 found")
        guard tell.exists else { return show("shortcuts later", shortcuts) }
        tell.tap()
        Thread.sleep(forTimeInterval: 10)
        picture("4 asked")
        show("asked", shortcuts)
        show("asked springboard", springboard)
        // Whatever has the text field
        for place in [shortcuts, springboard] {
            let field = place.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {49, 52, 45}")).firstMatch
            guard field.exists else { continue }
            field.tap()
            field.typeText("an oat and almond bar")
            picture("5 typed")
            for name in ["Done", "Submit", "Send", "Continue", "OK"] where place.buttons[name].exists { place.buttons[name].firstMatch.tap(); break }
            Thread.sleep(forTimeInterval: 15)
            picture("6 confirm")
            show("confirm", place)
            show("confirm springboard", springboard)
            for name in ["Add", "Yes"] where place.buttons[name].exists { place.buttons[name].firstMatch.tap(); break }
            Thread.sleep(forTimeInterval: 8)
            picture("7 added")
            show("added", place)
            break
        }
    }

    func test2Siri() {
        XCUIDevice.shared.press(.home)
        XCUIDevice.shared.siriService.activate(voiceRecognitionText: "Tell Smidgen what I ate")
        Thread.sleep(forTimeInterval: 12)
        picture("8 siri")
        show("siri", springboard)
        XCUIDevice.shared.siriService.activate(voiceRecognitionText: "an oat and almond bar")
        Thread.sleep(forTimeInterval: 15)
        picture("9 siri answered")
        show("siri answered", springboard)
    }

    func test3Spotlight() {
        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 2)
        springboard.swipeDown()
        Thread.sleep(forTimeInterval: 3)
        let field = springboard.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {49, 45}")).firstMatch
        let spotlight = XCUIApplication(bundleIdentifier: "com.apple.Spotlight")
        for place in [spotlight, springboard] where place.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {49, 45}")).firstMatch.exists {
            place.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {49, 45}")).firstMatch.typeText("Smidgen")
            break
        }
        print("SHOW field \(field.exists)\nSHOWN")
        Thread.sleep(forTimeInterval: 6)
        picture("a spotlight")
        show("spotlight", spotlight)
    }
}
