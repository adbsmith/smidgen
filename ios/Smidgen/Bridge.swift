import WebKit

/// Answers what the website asks for. The other side of this is frontend/src/lib/iphone.ts.
extension PageController: WKScriptMessageHandlerWithReply {
    func userContentController(
        _ controller: WKUserContentController, didReceive message: WKScriptMessage,
        replyHandler: @escaping @MainActor @Sendable (Any?, String?) -> Void
    ) {
        // Only the server's own page may ask, and nothing that's embedded in it
        guard message.frameInfo.isMainFrame, server.matches(message.frameInfo.securityOrigin),
              let body = message.body as? [String: Any], let question = body["ask"] as? String else {
            return replyHandler(nil, "The app doesn’t answer that.")
        }
        Task {
            do {
                replyHandler(try await answer(question, body), nil)
            } catch {
                replyHandler(nil, Problem.explain(error))
            }
        }
    }

    private func answer(_ question: String, _ details: [String: Any]) async throws -> Any? {
        let health = AppleHealth.shared, meals = Meals.shared
        switch question {
        case "scan":
            return await readBarcode()
        case "label":
            return try await json(photographLabel(from: source(in: details)))
        case "photos":
            // Every page asks this first, also right after someone signed in
            await keepSignIn()
            // Apps from before they could read labels leave that out
            return try meals.status().merging(["labels": true]) { $1 }
        case "photograph":
            return try await meals.take(from: source(in: details))
        case "describe":
            return try await json(MealReader().foods(in: details["words"] as? String ?? ""))
        case "photo-done":
            meals.remove(details["id"] as? String)
            return nil
        case "health":
            return await health.status()
        case "connect":
            guard let key = details["token"] as? String, let id = details["token_id"] as? Int,
                  let person = details["person"] as? String else { throw Problem("The website left something out.") }
            try await health.connect(to: server, key: key, id: id, person: person)
            return await health.status()
        case "sync":
            await health.sync()
            return await health.status()
        case "disconnect":
            health.disconnect()
            return await health.status()
        case "food-changed":
            health.syncSoon()
            return nil
        case "change-server":
            Settings.shared.server = nil
            return nil
        default:
            throw Problem("The server is newer than this app. Install the app again to use this.")
        }
    }

    private func source(in details: [String: Any]) throws -> PhotoSource {
        guard let source = (details["from"] as? String).flatMap(PhotoSource.init) else {
            throw Problem("The website left something out.")
        }
        return source
    }

    private func json(_ answer: (some Encodable)?) throws -> Any? {
        try answer.map { try JSONSerialization.jsonObject(with: JSONEncoder().encode($0)) }
    }
}
