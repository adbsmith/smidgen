import BackgroundTasks
import SwiftUI

/// Shows someone's own Smidgen server, and does what a website can't: read
/// barcodes with the phone's camera, tell what's in a meal from a photo or
/// through Siri, and exchange data with Apple Health.
@main
struct SmidgenApp: App {
    @UIApplicationDelegateAdaptor private var delegate: AppDelegate
    @Environment(\.scenePhase) private var phase

    #if DEBUG
    init() {
        if CommandLine.arguments.contains("--start-over") { TestingView.startOver() }
    }
    #endif

    var body: some Scene {
        WindowGroup {
            #if DEBUG
            if CommandLine.arguments.contains("--testing") {
                TestingView()
            } else {
                RootView()
            }
            #else
            RootView()
            #endif
        }
        .onChange(of: phase) {
            switch phase {
            case .active: AppleHealth.shared.syncSoon()
            case .background: BackgroundRefresh.schedule()
            default: break
            }
        }
        .backgroundTask(.appRefresh(BackgroundRefresh.id)) {
            await BackgroundRefresh.run()
        }
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(
        _ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        // Here rather than in a view, because Apple Health can start the app without showing anything
        AppleHealth.shared.watch()
        return true
    }
}

/// Lets the app sync now and then while it's closed. iOS decides when: more
/// often for apps that are used a lot, and hardly ever for others.
enum BackgroundRefresh {
    /// Also in Info.plist, under BGTaskSchedulerPermittedIdentifiers
    static let id = Bundle.main.bundleIdentifier! + ".refresh"

    static func schedule() {
        guard AppleHealth.shared.isConnected else { return }
        let request = BGAppRefreshTaskRequest(identifier: id)
        request.earliestBeginDate = .now.addingTimeInterval(60 * 60)
        // Fails in the simulator, and when someone has turned this off in Settings
        try? BGTaskScheduler.shared.submit(request)
    }

    static func run() async {
        schedule()
        await AppleHealth.shared.sync()
    }
}

/// Lets something finish when someone leaves the app while it's going on
final class BackgroundTime {
    private var id = UIBackgroundTaskIdentifier.invalid

    /// iOS closes an app that takes longer than it may, so this has to stop when the time is up
    init(_ name: String, stop: @escaping @MainActor () -> Void) {
        id = UIApplication.shared.beginBackgroundTask(withName: name) { [weak self] in
            stop()
            self?.end()
        }
    }

    func end() {
        guard id != .invalid else { return }
        UIApplication.shared.endBackgroundTask(id)
        id = .invalid
    }
}

struct RootView: View {
    @Environment(\.scenePhase) private var phase
    @State private var settings = Settings.shared
    @State private var meals = Meals.shared
    @State private var page: PageController?

    var body: some View {
        ZStack {
            // Something has to be there from the start, or onChange never runs and no page is made
            Color.paper.ignoresSafeArea()
            if let page {
                ServerPage(page: page).id(ObjectIdentifier(page))
            } else if settings.server == nil {
                ServerView()
            }
        }
        .tint(.berry)
        .onChange(of: settings.server, initial: true) {
            page?.close()
            page = settings.server.map(PageController.init)
        }
        .onChange(of: phase) {
            if phase == .active { page?.wake() }
        }
        // Here rather than on the page, because taking a photo of a meal works without the server
        .fullScreenCover(isPresented: $meals.isOpen) { MealPhotoView(meals: meals) }
        .onChange(of: meals.isOpen) {
            // Only one of the two can be open, and Siri doesn't know about the other
            if meals.isOpen { page?.finishScan(nil) }
        }
        .task {
            meals.resume()
            #if DEBUG
            if CommandLine.arguments.contains("--log-meal") { _ = try? await LogMeal().perform() }
            #endif
        }
    }
}
