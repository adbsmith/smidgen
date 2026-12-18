import XCTest

/// Uses the app the way someone would, against a real server: see ios/scripts/test.sh.
///
/// This is one long test, because each step needs the one before it.
@MainActor
final class ConnectTests: XCTestCase {
    private let app = XCUIApplication()
    private var page: XCUIElement { app.webViews.firstMatch }
    private let server = ProcessInfo.processInfo.environment["SMIDGEN_SERVER"] ?? "http://127.0.0.1:8082"

    override func setUp() async throws {
        continueAfterFailure = false
    }

    override func tearDown() async throws {
        if testRun?.hasSucceeded == false {
            picture("failed")
            print("WHAT WAS ON SCREEN\n\(app.debugDescription)\nEND OF SCREEN")
        }
    }

    func testEverything() throws {
        fillAppleHealth()
        connectToTheServer()
        signIn()
        connectAppleHealth()
        try checkTheDiaryHasTheActivity()
        logFoodByBarcode()
        checkAppleHealthHasTheFood(["Oat and almond bar (Northfield): 412 kcal, 4.2 mg iron, 1.5 µg vitamin D, 9 nutrients"])
        deleteTheFood()
        checkAppleHealthHasTheFood([])
    }

    // MARK: - Steps

    private func fillAppleHealth() {
        app.launchArguments = ["--testing"]
        app.launch()
        allowAppleHealth(by: app.buttons["Fill Apple Health"])
        waitFor(app.staticTexts["Filled"])
        app.terminate()
    }

    private func connectToTheServer() {
        app.launchArguments = ["--start-over"]
        app.launch()
        waitFor(app.staticTexts["Smidgen"])
        picture("1 server")
        let address = app.textFields["Server address"]
        address.tap()
        address.typeText("10.255.255.1:1\n")
        XCTAssert(app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'can’t be reached'")).firstMatch.waitForExistence(timeout: 70))
        address.tap()
        address.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: 20) + server + "\n")
        waitFor(page.textFields["Username"], timeout: 60)
        app.launchArguments = []
    }

    private func signIn() {
        picture("2 sign in")
        page.textFields["Username"].tap()
        page.textFields["Username"].typeText("sam")
        page.secureTextFields["Password"].tap()
        page.secureTextFields["Password"].typeText("only-for-this-test")
        page.buttons["Sign in"].tap()
        waitFor(page.staticTexts["Breakfast"], timeout: 30)
        picture("3 diary")
    }

    private func connectAppleHealth() {
        page.links["Settings"].tap()
        page.links.containing(NSPredicate(format: "label BEGINSWITH 'Phone health data'")).firstMatch.tap()
        let connect = page.buttons["Connect Apple Health"]
        waitFor(connect)
        picture("4 connect")
        allowAppleHealth(by: connect, picture: "5 permission")
        waitFor(page.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'Last synced'")).firstMatch, timeout: 60)
        picture("6 connected")
    }

    private func checkTheDiaryHasTheActivity() throws {
        let yesterday = Calendar.current.date(byAdding: .day, value: -1, to: .now)!
        let day = yesterday.formatted(Date.ISO8601FormatStyle(timeZone: .current).year().month().day())
        let activity = try XCTUnwrap(ask("diary/\(day)")["activity"] as? [String: Any])
        XCTAssertEqual(activity["steps"] as? Double, 7500)
        XCTAssertEqual(activity["active_kcal"] as? Double, 410)
        XCTAssertEqual(activity["weight_kg"] as? Double, 82.4)
        let workout = try XCTUnwrap((activity["workouts"] as? [[String: Any]])?.first)
        XCTAssertEqual(workout["name"] as? String, "Running")
        XCTAssertEqual(workout["energy_kcal"] as? Double, 320)
        XCTAssertEqual(workout["distance_m"] as? Double, 5000)
        XCTAssertEqual(workout["minutes"] as? Double, 30)
    }

    private func logFoodByBarcode() {
        app.terminate()
        app.launchEnvironment = ["SMIDGEN_BARCODE": "0012345678905"]
        app.launch()
        waitFor(page.staticTexts["Breakfast"], timeout: 30)
        page.buttons["Add food"].firstMatch.tap()
        waitFor(page.buttons["Scan a barcode"])
        page.buttons["Scan a barcode"].tap()
        // The app's own camera opens by itself, and closes when it has read something
        waitFor(page.buttons["Add"], timeout: 30)
        picture("7 scanned")
        page.buttons["Add"].tap()
        waitFor(page.staticTexts["Oat and almond bar"])
        picture("8 logged")
    }

    private func deleteTheFood() {
        app.launch()
        let food = page.buttons.containing(NSPredicate(format: "label BEGINSWITH 'Oat and almond bar'")).firstMatch
        waitFor(food, timeout: 30)
        food.tap()
        waitFor(page.buttons["Delete"])
        page.buttons["Delete"].tap()
        waitFor(page.staticTexts["Deleted Oat and almond bar"])
    }

    /// Looks into Apple Health itself, after giving the app a moment to sync
    private func checkAppleHealthHasTheFood(_ expected: [String]) {
        Thread.sleep(forTimeInterval: 6)
        app.terminate()
        app.launchArguments = ["--testing"]
        app.launch()
        app.buttons["List food"].tap()
        waitFor(app.staticTexts["Listed"])
        let foods = app.staticTexts.matching(identifier: "food").allElementsBoundByIndex.map(\.label)
        XCTAssertEqual(foods, expected)
        app.terminate()
        app.launchArguments = []
    }

    // MARK: - Helpers

    private func waitFor(_ element: XCUIElement, timeout: TimeInterval = 15, line: UInt = #line) {
        XCTAssert(element.waitForExistence(timeout: timeout), "\(element) didn’t show up", line: line)
    }

    /// Presses a button that asks for Apple Health, and turns on everything in the sheet iOS shows then.
    ///
    /// On a simulator that has just started, iOS can give up before its sheet is there. Pressing again helps.
    private func allowAppleHealth(by button: XCUIElement, picture name: String? = nil) {
        let all = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Turn On All'")).firstMatch
        for attempt in 1...5 {
            print("Asking for Apple Health, try \(attempt)")
            button.tap()
            if all.waitForExistence(timeout: 75) { break }
        }
        XCTAssert(all.exists, "iOS never asked about Apple Health")
        all.tap()
        if let name { picture(name) }
        app.buttons["Allow"].firstMatch.tap()
    }

    private func picture(_ name: String) {
        let picture = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        picture.name = name
        picture.lifetime = .keepAlways
        add(picture)
    }

    /// Asks the server something, signed in as the person in the app
    private func ask(_ path: String) throws -> [String: Any] {
        func request(_ path: String, _ body: [String: String]? = nil) throws -> [String: Any] {
            var request = URLRequest(url: URL(string: "\(server)/api/\(path)")!)
            if let body {
                request.httpMethod = "POST"
                request.httpBody = try JSONEncoder().encode(body)
                request.setValue("application/json", forHTTPHeaderField: "Content-Type")
                request.setValue("smidgen", forHTTPHeaderField: "X-Requested-With")
            }
            let done = expectation(description: path)
            nonisolated(unsafe) var answer: Data?
            URLSession.shared.dataTask(with: request) { data, _, _ in
                answer = data
                done.fulfill()
            }.resume()
            wait(for: [done], timeout: 20)
            return try XCTUnwrap(JSONSerialization.jsonObject(with: XCTUnwrap(answer)) as? [String: Any])
        }
        _ = try request("sign-in", ["username": "sam", "password": "only-for-this-test"])
        return try request(path)
    }
}
