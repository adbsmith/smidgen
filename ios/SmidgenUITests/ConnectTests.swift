import XCTest

/// Uses the app the way someone would, against a real server: see ios/scripts/test.sh.
@MainActor
final class ConnectTests: XCTestCase {
    private let app = XCUIApplication()
    private var page: XCUIElement { app.webViews.firstMatch }
    private let server = ProcessInfo.processInfo.environment["SMIDGEN_SERVER"] ?? "http://127.0.0.1:8082"
    private let bar = "Oat and almond bar"
    private let isIOS27 = ProcessInfo.processInfo.operatingSystemVersion.majorVersion >= 27
    /// The bar in the diary, which is named after everything on its line
    private var loggedBar: XCUIElement { page.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", bar)).firstMatch }

    override func setUp() async throws {
        continueAfterFailure = false
        // The simulator counts as signed out and unconnected for each test
        app.launchArguments = ["--start-over"]
    }

    override func tearDown() async throws {
        if let testRun, testRun.failureCount > 0 { picture("failed \(name)") }
        app.terminate()
    }

    // MARK: - Tests, in the order of their names

    func test1FindingTheServer() {
        app.launch()
        waitFor(app.staticTexts["Smidgen"])
        picture("1 server")
        let address = app.textFields["Server address"]
        // Nobody has this one
        enter("127.0.0.1:9\n", into: address)
        waitFor(app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'can’t be reached'")).firstMatch, timeout: 60)
        enter(String(repeating: XCUIKeyboardKey.delete.rawValue, count: 20) + server + "\n", into: address)
        signIn()
    }

    func test2Scanning() {
        openDiary()
        scanAndLog()
        picture("6 logged")
        // Stays signed in, and on the same server
        app.terminate()
        app.launchArguments = []
        app.launch()
        delete()
    }

    func test3AppleHealth() throws {
        fillAppleHealth()
        openDiary()
        connectAppleHealth()
        try checkTheDiaryHasTheActivity()

        page.links["Diary"].tap()
        scanAndLog()
        checkTheBarInAppleHealth([" (Northfield): 412 kcal, 4.2 mg iron, 1.5 µg vitamin D, 9 nutrients"])

        app.launchArguments = []
        app.launch()
        delete()
        checkTheBarInAppleHealth([])
    }

    func test4PhotoOfAMeal() {
        // The simulator has no camera and no Apple Intelligence, so this says what they would have seen
        app.launchEnvironment["SMIDGEN_MEAL"] = """
            {"title": "An oat bar and coffee", "foods": [
                {"name": "oat and almond bar", "amount": 1, "unit": "piece", "grams": 90},
                {"name": "coffee with milk", "amount": 1, "unit": "cup", "grams": 240}]}
            """
        openDiary()
        page.buttons["Add food"].firstMatch.tap()
        waitFor(page.buttons["Take a photo of a meal"])
        page.buttons["Take a photo of a meal"].tap()
        waitFor(app.staticTexts["Looking at your meal…"])
        picture("10 looking")
        waitFor(heading)
        picture("11 photo")
        let add = page.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Add to'")).firstMatch
        scroll(to: add)
        picture("12 amounts")
        add.tap()
        waitFor(text(startingWith: "Added 2 foods to"))
        waitFor(loggedBar)
        delete()

        // What Siri and the Action button do, away from home. Nothing answers at the second address.
        app.terminate()
        app.launchArguments = ["--log-meal", "-server", "http://127.0.0.1:8099"]
        app.launch()
        waitFor(text(startingWith: "Your meal is saved on this iPhone"), timeout: 90)
        picture("13 away")
        // And back home, where it opens by itself
        app.terminate()
        app.launchArguments = ["-server", server]
        app.launch()
        waitFor(heading, timeout: 90)
        let discard = page.buttons["Discard this photo"]
        scroll(to: discard)
        discard.tap()
        waitFor(page.buttons["Discard"])
        page.buttons["Discard"].tap()
        waitFor(page.staticTexts["Breakfast"])

        // A photo without any food on it
        app.terminate()
        app.launchArguments = ["-server", server, "--log-meal"]
        app.launchEnvironment["SMIDGEN_MEAL"] = #"{"title": "", "foods": []}"#
        app.launch()
        let nothing = app.staticTexts["No food was found on this photo."]
        waitFor(nothing, timeout: 90)
        picture("14 nothing")
        app.buttons["Use another photo"].tap()
        waitFor(app.staticTexts["Looking at your meal…"])
        waitFor(nothing)
        app.buttons["Close"].tap()
        waitFor(page.staticTexts["Breakfast"])
    }

    func test5MealInWords() throws {
        openDiary()
        page.buttons["Add food"].firstMatch.tap()
        let search = page.searchFields["Search foods"]
        waitFor(search)
        // The server takes this apart: there's no Apple Intelligence in the simulator
        enter("an oat and almond bar with a coffee with milk", into: search)
        waitFor(page.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Find each food in this'")).firstMatch)
        picture("15 words")
        enter("\n", into: search)
        waitFor(heading, timeout: 90)
        picture("16 found")
        let add = page.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Add to'")).firstMatch
        scroll(to: add)
        add.tap()
        waitFor(text(startingWith: "Added 2 foods to"))
        delete()

        // Siri adds it without the website, with the website's sign-in
        tellSiri("Yesterday for lunch I had two oat and almond bars")
        waitForSiri("That’s about 824 calories. Add it to yesterday’s lunch?")
        picture("17 siri")
        siri.buttons["Add"].firstMatch.tap()
        waitForSiri("Added to yesterday’s lunch.")
        picture("18 added")
        closeSiri()
        let lunch = try XCTUnwrap((diary(daysAgo: 1)["meals"] as? [String: [[String: Any]]])?["lunch"])
        XCTAssertEqual(lunch.map { $0["name"] as? String }, [bar])
        XCTAssertEqual(lunch.first?["amount"] as? Double, 2)

        // After a no, it waits in the app, where it opens by itself
        tellSiri("an oat and almond bar")
        waitForSiri("That’s about 412 calories.")
        siri.buttons["Cancel"].firstMatch.tap()
        waitForSiri("OK. Your meal is in the Smidgen app")
        closeSiri()
        app.terminate()
        app.launchArguments = []
        app.launch()
        waitFor(page.staticTexts["“an oat and almond bar”"], timeout: 90)
        picture("19 no")
        let discard = page.buttons["Discard this meal"]
        scroll(to: discard)
        discard.tap()
        waitFor(page.buttons["Discard"])
        page.buttons["Discard"].tap()
        waitFor(page.staticTexts["Breakfast"])
    }

    func test6PhotoOfALabel() {
        // There's nothing behind this barcode, and this is what's on the package. The iPhone really reads it.
        app.launchEnvironment["SMIDGEN_BARCODE"] = "036000291452"
        app.launchEnvironment["SMIDGEN_LABEL"] = """
            Nutrition Facts
            8 servings per container
            Serving size\t2/3 cup (55g)
            Amount per serving
            Calories\t230
            % Daily Value*
            Total Fat 8g\t10%
            Saturated Fat 1g\t5%
            Trans Fat 0g
            Cholesterol 0mg\t0%
            Sodium 160mg\t7%
            Total Carbohydrate 37g\t13%
            Dietary Fiber 4g\t14%
            Total Sugars 12g
            Includes 10g Added Sugars\t20%
            Protein 3g
            Vitamin D 2mcg\t10%
            Calcium 260mg\t20%
            Iron 8mg\t45%
            Potassium 235mg\t6%
            """
        openDiary()
        page.buttons["Add food"].firstMatch.tap()
        waitFor(page.buttons["Scan a barcode"])
        page.buttons["Scan a barcode"].tap()
        waitFor(page.staticTexts["This product isn’t in the database"])
        picture("20 no match")
        page.buttons["Photograph the label"].tap()
        waitFor(app.staticTexts["Reading the label…"])
        picture("21 reading")
        waitFor(text(startingWith: "Check each number"))
        picture("22 label")
        let expected = [
            "Barcode": "0036000291452", "Serving size": "2/3 cup (55 g)", "Calories": "230", "Total fat": "8",
            "Saturated fat": "1", "Sodium": "160", "Total carbohydrate": "37", "Fiber": "4", "Added sugars": "10",
            "Protein": "3", "Vitamin D": "2", "Calcium": "260", "Iron": "8", "Potassium": "235",
        ]
        for (name, value) in expected { XCTAssertEqual(page.textFields[name].value as? String, value, name) }
        // The Enter key only closes the keyboard, because the numbers come after the name
        enter("Crunchy oats\n", into: page.textFields["Name"])
        page.swipeUp()
        Thread.sleep(forTimeInterval: 1)
        picture("23 numbers")
        let add = page.buttons["Add food"].firstMatch
        scroll(to: add)
        add.tap()
        // Then it's about how much
        waitFor(page.buttons["Add"])
        picture("24 how much")
        page.buttons["Add"].tap()
        waitFor(page.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Crunchy oats'")).firstMatch)
        picture("25 logged")
    }

    // MARK: - Steps

    /// Where the shortcut's questions are. Only iOS 27 can run one in a simulator, so before that, a page of the app
    /// takes Siri's place.
    private var siri: XCUIApplication { isIOS27 ? XCUIApplication(bundleIdentifier: "com.apple.springboard") : app }

    private func waitForSiri(_ words: String) {
        waitFor(siri.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", words)).firstMatch, in: siri, timeout: 60)
    }

    /// Its last words stay on top of everything else until someone presses Done
    private func closeSiri() {
        if isIOS27 { siri.buttons["Done"].firstMatch.tap() }
    }

    /// Runs the shortcut that Siri and the Action button run, and answers what it asks first
    private func tellSiri(_ words: String) {
        app.terminate()
        guard isIOS27 else {
            app.launchArguments = ["--testing"]
            app.launchEnvironment["SMIDGEN_WORDS"] = words
            app.launch()
            return app.buttons["Tell Siri"].tap()
        }

        let shortcuts = XCUIApplication(bundleIdentifier: "com.apple.shortcuts")
        shortcuts.launch()
        let say = shortcuts.buttons["text.bubble"].firstMatch, field = siri.textFields.firstMatch
        // It can open on an introduction, or on an empty list. Smidgen is on the page before that.
        for _ in 1...12 where !say.waitForExistence(timeout: 5) {
            let way = ["Continue", "Smidgen", "BackButton"].map { shortcuts.buttons[$0].firstMatch }
            way.first(where: \.exists)?.tap()
        }
        waitFor(say, in: shortcuts)
        // A new simulator can take minutes to get its shortcuts ready, and refuses to run them until then
        for _ in 1...12 {
            say.tap()
            if field.waitForExistence(timeout: 20) { break }
            let refusal = shortcuts.alerts.buttons.firstMatch
            if refusal.exists { refusal.tap() }
        }
        waitFor(field, in: siri)
        enter(words, into: field)
        picture("17 question")
        siri.buttons["Done"].firstMatch.tap()
    }

    /// On the page for checking what was in a meal
    private var heading: XCUIElement { page.staticTexts["Check your meal"] }

    /// From the first screen to the diary, when that isn't what's being tested
    private func openDiary() {
        app.launchEnvironment["SMIDGEN_BARCODE"] = app.launchEnvironment["SMIDGEN_BARCODE"] ?? "0012345678905"
        app.launch()
        let address = app.textFields["Server address"]
        waitFor(address)
        enter(server + "\n", into: address)
        signIn()
    }

    private func signIn() {
        let username = page.textFields["Username"], diary = page.staticTexts["Breakfast"]
        let connect = app.buttons.matching(NSPredicate(format: "label == 'Connect' AND enabled == true")).firstMatch
        // The website remembers someone who signed in during an earlier test
        for _ in 1...90 where !username.exists && !diary.exists {
            Thread.sleep(forTimeInterval: 1)
            // On a slow machine, the first answer can take too long
            if connect.exists { connect.tap() }
        }
        if username.exists {
            picture("2 sign in")
            enter("sam", into: username)
            enter("only-for-this-test\n", into: page.secureTextFields["Password"])
        }
        waitFor(diary, timeout: 30)
        picture("3 diary")
    }

    private func scanAndLog() {
        page.buttons["Add food"].firstMatch.tap()
        waitFor(page.buttons["Scan a barcode"])
        picture("4 add")
        page.buttons["Scan a barcode"].tap()
        // The app's own camera opens by itself, and closes when it has read something
        waitFor(page.buttons["Add"], timeout: 30)
        picture("5 scanned")
        page.buttons["Add"].tap()
        waitFor(loggedBar)
    }

    private func delete() {
        let start = Date.now
        waitFor(loggedBar, timeout: 240)
        print("Asking for the diary again took \(Int(Date.now.timeIntervalSince(start))) seconds")
        scroll(to: loggedBar)
        loggedBar.tap()
        waitFor(page.buttons["Delete"])
        page.buttons["Delete"].tap()
        waitFor(page.staticTexts["Deleted \(bar)"])
    }

    /// Things at the bottom of a page are behind the links to the other pages
    private func scroll(to element: XCUIElement) {
        waitFor(element)
        for _ in 1...8 where element.frame.maxY > page.links["Foods"].firstMatch.frame.minY {
            page.swipeUp()
            Thread.sleep(forTimeInterval: 1)
        }
    }

    private func fillAppleHealth() {
        app.launchArguments = ["--testing"]
        app.launch()
        allowAppleHealth(by: app.buttons["Fill Apple Health"])
        waitFor(app.staticTexts["Filled"], timeout: 60)
        app.terminate()
        app.launchArguments = ["--start-over"]
    }

    private func connectAppleHealth() {
        page.links["Settings"].tap()
        page.links.containing(NSPredicate(format: "label BEGINSWITH 'Phone health data'")).firstMatch.tap()
        let connect = page.buttons["Connect Apple Health"]
        waitFor(connect)
        picture("7 connect")
        allowAppleHealth(by: connect, picture: "8 permission")
        waitFor(page.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'Last synced'")).firstMatch, timeout: 90)
        picture("9 connected")
    }

    private func checkTheDiaryHasTheActivity() throws {
        func getActivity(daysAgo: Int) throws -> [String: Any] {
            try XCTUnwrap(diary(daysAgo: daysAgo)["activity"] as? [String: Any])
        }
        // With iOS 27, only the last 30 days were shared
        let before = try getActivity(daysAgo: 60)["steps"] as? Double
        print("Steps 60 days ago: \(before ?? 0)")
        XCTAssertEqual(before, isIOS27 ? nil : 2000)

        let activity = try getActivity(daysAgo: 1)
        XCTAssertEqual(activity["steps"] as? Double, 7500)
        XCTAssertEqual(activity["active_kcal"] as? Double, 410)
        XCTAssertEqual(activity["weight_kg"] as? Double, 82.4)
        let workout = try XCTUnwrap((activity["workouts"] as? [[String: Any]])?.first)
        XCTAssertEqual(workout["name"] as? String, "Running")
        XCTAssertEqual(workout["energy_kcal"] as? Double, 320)
        XCTAssertEqual(workout["distance_m"] as? Double, 5000)
        XCTAssertEqual(workout["minutes"] as? Double, 30)
    }

    /// Looks into Apple Health itself, after giving the app a moment to sync
    private func checkTheBarInAppleHealth(_ expected: [String]) {
        Thread.sleep(forTimeInterval: 10)
        app.terminate()
        app.launchArguments = ["--testing"]
        app.launch()
        app.buttons["List food"].tap()
        waitFor(app.staticTexts["Listed"])
        let foods = app.staticTexts.matching(identifier: "food").allElementsBoundByIndex.map(\.label)
        print("In Apple Health: \(foods)")
        XCTAssertEqual(foods.filter { $0.hasPrefix(bar) }, expected.map { bar + $0 })
        app.terminate()
    }

    // MARK: - Helpers

    private func waitFor(
        _ element: XCUIElement, in other: XCUIApplication? = nil, timeout: TimeInterval = 45, line: UInt = #line
    ) {
        guard !element.waitForExistence(timeout: timeout) else { return }
        print("WHAT WAS ON SCREEN\n\((other ?? app).debugDescription)\nEND OF SCREEN")
        XCTFail("\(element) didn’t show up", line: line)
    }

    /// Types once the keyboard is there for this field, which can take a slow machine a while, or another tap
    private func enter(_ text: String, into field: XCUIElement) {
        func isReady() -> Bool { field.exists && field.value(forKey: "hasKeyboardFocus") as? Bool == true }
        for _ in 1...10 where !isReady() {
            field.tap()
            for _ in 1...10 where !isReady() { Thread.sleep(forTimeInterval: 0.5) }
        }
        field.typeText(text)
    }

    /// Presses a button that asks for Apple Health, and allows everything on the sheet iOS shows then
    private func allowAppleHealth(by button: XCUIElement, picture name: String? = nil) {
        let all = app.staticTexts.matching(NSPredicate(format: "label == 'Turn On All' OR label BEGINSWITH 'Select All'")).firstMatch
        // On a slow machine, iOS can give up before its sheet is there
        for attempt in 1...20 where !all.exists {
            print("Asking for Apple Health, try \(attempt)")
            if button.isHittable { button.tap() }
            for _ in 1...30 where !all.exists { Thread.sleep(forTimeInterval: 1) }
        }
        waitFor(all)
        all.tap()
        if let name { picture(name) }
        guard isIOS27 else { return app.buttons["Allow"].firstMatch.tap() }

        // iOS 27 has the button at the end of the list, and asks on a second page how far back the app may look
        let next = app.buttons.matching(NSPredicate(format: "label IN {'Continue', 'Allow'}")).firstMatch
        let last30Days = text(startingWith: "Past 30 Days")
        for _ in 1...8 {
            if last30Days.exists {
                last30Days.tap()
                picture("how far back")
            }
            for _ in 1...12 where !next.exists || next.frame.minX < 20 { app.swipeUp(velocity: .fast) }
            next.tap()
            Thread.sleep(forTimeInterval: 3)
            if !next.exists { return }
        }
    }

    private func text(startingWith start: String) -> XCUIElement {
        app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", start)).firstMatch
    }

    private func picture(_ name: String) {
        // After whatever is still moving
        Thread.sleep(forTimeInterval: 0.7)
        let picture = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        picture.name = name
        picture.lifetime = .keepAlways
        add(picture)
    }

    private func diary(daysAgo: Int) throws -> [String: Any] {
        let date = Calendar.current.date(byAdding: .day, value: -daysAgo, to: .now)!
        return try ask("diary/\(date.formatted(Date.ISO8601FormatStyle(timeZone: .current).year().month().day()))")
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
