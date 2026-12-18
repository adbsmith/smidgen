import HealthKit
import UIKit

/// Keeps Apple Health on this iPhone and someone's diary in step.
///
/// Days, weights, and workouts go to the server. The food they log comes back,
/// and goes into Apple Health.
final class AppleHealth {
    static let shared = AppleHealth()

    /// Everything the app has to remember about this. Only the key is kept elsewhere, in the keychain.
    struct Connection: Codable {
        struct Entry: Codable { let version: Int, day: String }
        struct Sync: Codable { let at: Date, sent: String, added: Int }

        let server: Server
        let person: String
        let keyID: Int
        /// What the server calls the diary that the entries below are in
        var diary: String?
        /// The diary entries that are in Apple Health
        var entries: [Int: Entry] = [:]
        /// Where reading weights and workouts left off
        var weightsRead: Data?
        var workoutsRead: Data?
        /// Apple Health from before this wasn't shared the last time
        var limit: Date?
        var last: Sync?
    }

    /// Called when a sync is done, so the website can show what's new
    var onNews: (() -> Void)?

    private let store = HKHealthStore()
    private var observers: [HKObserverQuery] = []
    private var problem: String?
    private var running: Task<Void, Never>?
    private var isAgain = false
    private var waiting: Task<Void, Never>?
    private var backgroundTime = UIBackgroundTaskIdentifier.invalid

    private var connection: Connection? {
        didSet {
            if let connection, let data = try? JSONEncoder().encode(connection) {
                try? data.write(to: Self.file, options: .completeFileProtectionUntilFirstUserAuthentication)
            } else {
                try? FileManager.default.removeItem(at: Self.file)
            }
        }
    }
    static let file = URL.applicationSupportDirectory.appending(path: "apple-health.json")

    var isConnected: Bool { connection != nil }

    private init() {
        try? FileManager.default.createDirectory(at: .applicationSupportDirectory, withIntermediateDirectories: true)
        connection = (try? Data(contentsOf: Self.file)).flatMap { try? JSONDecoder().decode(Connection.self, from: $0) }
    }

    // MARK: - For the website

    /// What the website shows, in the shape of AppleHealth in frontend/src/lib/iphone.ts
    func status() async -> [String: Any] {
        var connected: [String: Any]?, last: [String: Any]?
        if let connection {
            connected = [
                "person": connection.person, "server": connection.server.url.absoluteString, "token_id": connection.keyID,
            ]
        }
        if let sync = connection?.last {
            last = ["at": sync.at.formatted(.iso8601), "sent": sync.sent, "added": sync.added]
        }
        return [
            "available": await isAvailable(), "syncing": running != nil || waiting != nil,
            "connected": connected ?? NSNull(), "last": last ?? NSNull(), "problem": problem ?? NSNull(),
        ]
    }

    /// False without Apple Health, and for a copy of the app that was signed without HealthKit
    private func isAvailable() async -> Bool {
        guard HKHealthStore.isHealthDataAvailable() else { return false }
        do {
            _ = try await store.statusForAuthorizationRequest(toShare: FoodWriter.types, read: HealthReader.types)
            return true
        } catch {
            return !error.localizedDescription.contains("entitlement")
        }
    }

    func connect(to server: Server, key: String, id: Int, person: String) async throws {
        do {
            try await store.requestAuthorization(toShare: FoodWriter.types, read: HealthReader.types)
        } catch let error as HKError where error.code == .errorAuthorizationDenied || error.code == .errorUserCanceled {
            throw Problem("Apple Health wasn’t connected, because you didn’t allow it.")
        }
        Keychain.key = key
        problem = nil
        connection = Connection(server: server, person: person, keyID: id)
        watch()
        // The first time takes longer, so the website doesn't wait for it
        syncSoon()
    }

    /// Stops syncing. What's in Apple Health and on the server stays there.
    func disconnect() {
        connection = nil
        Keychain.key = nil
        problem = nil
        observers.forEach(store.stop)
        observers = []
        store.disableAllBackgroundDelivery { @Sendable _, _ in }
    }

    // MARK: - When to sync

    /// Asks iOS to wake the app when Apple Health has something new.
    ///
    /// Needs the background delivery entitlement. Without it, the app still syncs when it's open, and now
    /// and then through BackgroundRefresh.
    func watch() {
        guard isConnected, observers.isEmpty else { return }
        for type in HealthReader.watched {
            let query = HKObserverQuery(sampleType: type, predicate: nil) { @Sendable _, done, _ in
                nonisolated(unsafe) let done = done
                Task { @MainActor in
                    await AppleHealth.shared.syncSoon().value
                    // iOS stops calling an app that doesn't say when it's done
                    done()
                }
            }
            store.execute(query)
            observers.append(query)
            store.enableBackgroundDelivery(for: type, frequency: .hourly) { @Sendable _, _ in }
        }
    }

    /// Syncs in a moment, so several changes right after each other only take one
    @discardableResult
    func syncSoon() -> Task<Void, Never> {
        if let waiting { return waiting }
        let task = Task {
            try? await Task.sleep(for: .seconds(1))
            waiting = nil
            await sync()
        }
        waiting = task
        return task
    }

    /// Syncs now. One at a time: if one is running, another follows it, for what has changed since it began.
    func sync() async {
        guard isConnected else { return }
        if let running {
            isAgain = true
            return await running.value
        }
        let task = Task {
            repeat {
                isAgain = false
                await syncOnce()
            } while isAgain && !Task.isCancelled
        }
        running = task
        // Lets it finish when someone leaves the app. iOS closes an app that goes on for longer than it may.
        backgroundTime = UIApplication.shared.beginBackgroundTask(withName: "Sync") {
            task.cancel()
            self.endBackgroundTime()
        }
        await task.value
        running = nil
        endBackgroundTime()
        onNews?()
    }

    private func endBackgroundTime() {
        guard backgroundTime != .invalid else { return }
        UIApplication.shared.endBackgroundTask(backgroundTime)
        backgroundTime = .invalid
    }

    private func syncOnce() async {
        guard var connection, let key = Keychain.key else { return }
        let server = HealthServer(server: connection.server, key: key)
        do {
            let sent = try await HealthReader(store: store).send(to: server, for: &connection)
            let added = try await FoodWriter(store: store).update(from: server, for: &connection)
            connection.last = .init(at: .now, sent: sent, added: added)
            problem = nil
        } catch HealthServer.Refused.key {
            disconnect()
            problem = "This iPhone was disconnected on the server. Connect it again to go on syncing."
            return
        } catch let error as HKError where error.code == .errorDatabaseInaccessible {
            // Apple Health is locked while the phone is. The next sync gets it.
        } catch where Task.isCancelled {
            // Out of time. The next sync goes on from here.
        } catch {
            problem = Problem.explain(error)
        }
        // Keep what did work, unless someone disconnected in the meantime
        if self.connection?.keyID == connection.keyID { self.connection = connection }
    }
}
