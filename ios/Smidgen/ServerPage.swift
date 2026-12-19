import SwiftUI
import WebKit

/// The server's website, filling the screen
struct ServerPage: View {
    @Bindable var page: PageController

    var body: some View {
        // The website leaves room for the home indicator by itself. The status
        // bar stays clear, or pages would scroll through under the clock.
        WebView(page: page)
            .ignoresSafeArea(.container, edges: .bottom)
            .ignoresSafeArea(.keyboard)
            .overlay {
                if let problem = page.problem {
                    ProblemView(
                        server: page.server, problem: problem, meals: Meals.shared.waiting.count, retry: page.load
                    )
                } else if page.isLoading {
                    ProgressView().controlSize(.large)
                }
            }
            .fullScreenCover(isPresented: $page.isScanning) {
                ScannerView { page.finishScan($0) }
            }
            .fullScreenCover(item: $page.labelSource) { source in
                LabelPhotoView(source: source) { page.finishLabel($0) }
            }
            .sheet(item: $page.download) { download in
                ShareSheet(file: download.file).presentationDetents([.medium, .large])
            }
    }
}

private struct WebView: UIViewRepresentable {
    let page: PageController

    func makeUIView(context: Context) -> WKWebView { page.webView }
    func updateUIView(_ view: WKWebView, context: Context) {}
}

/// Shown in place of the website when the server doesn't answer
private struct ProblemView: View {
    let server: Server
    let problem: String
    /// How many can't be added until the server is back
    let meals: Int
    let retry: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Rule(height: 9)
            Text("Can’t open your server").font(.title2.weight(.heavy)).accessibilityAddTraits(.isHeader)
            if meals > 0 {
                Text(meals == 1 ? "Your meal is saved on this iPhone. You can add it to your diary when the server is back."
                    : "\(meals) meals are saved on this iPhone. You can add them to your diary when the server is back.").bold()
            }
            Text(problem)
            Text(server.url.absoluteString).font(.footnote).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Button(action: retry) { Text("Try again").bold().frame(minHeight: 44) }.buttonStyle(.berry)
                Button { Settings.shared.server = nil } label: {
                    Text("Use another server").bold().frame(minHeight: 44).padding(.horizontal, 8)
                }
            }
        }
        .padding(20)
        .frame(maxWidth: 420)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.paper)
    }
}

private struct ShareSheet: UIViewControllerRepresentable {
    let file: URL

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: [file], applicationActivities: nil)
    }

    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

/// Loads the website, keeps it on its own server, and does what it asks for (see Bridge.swift)
@Observable
final class PageController: NSObject {
    struct Download: Identifiable {
        let id = UUID()
        let file: URL
    }

    let server: Server
    let webView: WKWebView
    private(set) var isLoading = true
    private(set) var problem: String?
    /// A file that was downloaded, to save or send on
    var download: Download?
    var isScanning = false
    /// Where a label is being photographed from
    var labelSource: PhotoSource?
    @ObservationIgnored private var scan: CheckedContinuation<String?, Never>?
    @ObservationIgnored private var label: CheckedContinuation<LabelReader.Label?, Never>?
    @ObservationIgnored private var nextTry: Task<Void, Never>?
    @ObservationIgnored private var downloading: [ObjectIdentifier: URL] = [:]

    init(server: Server) {
        self.server = server
        let configuration = WKWebViewConfiguration()
        configuration.applicationNameForUserAgent = "Smidgen-iPhone"
        configuration.allowsInlineMediaPlayback = true
        webView = WKWebView(frame: .zero, configuration: configuration)
        super.init()

        configuration.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "smidgen")
        webView.navigationDelegate = self
        webView.uiDelegate = self
        // There's no Back button, so swiping from the edge does that
        webView.allowsBackForwardNavigationGestures = true
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        // Or the screen flashes white in dark mode before a page appears
        webView.isOpaque = false
        webView.backgroundColor = .paper
        webView.underPageBackgroundColor = .paper
        #if DEBUG
        webView.isInspectable = true
        #endif
        AppleHealth.shared.onNews = { [weak self] in self?.tell("health") }
        Meals.shared.onNews = { [weak self] in self?.tell("photos") }
        Meals.shared.onLogged = { [weak self] in self?.tell("diary") }
        load()
    }

    func load() {
        problem = nil
        isLoading = true
        askForPage()
    }

    /// Tries again when someone comes back to the app, which may be at home by now
    func wake() {
        // The problem stays on screen until it's gone
        if problem != nil { askForPage() }
    }

    /// Says what's wrong, and goes on trying for as long as someone is looking: a VPN or a server that's still
    /// starting only needs a moment.
    private func fail(_ reason: String) {
        isLoading = false
        problem = reason
        nextTry?.cancel()
        nextTry = Task {
            try? await Task.sleep(for: .seconds(5))
            if !Task.isCancelled, UIApplication.shared.applicationState == .active { askForPage() }
        }
    }

    private func askForPage() {
        nextTry?.cancel()
        // Away from home, nothing answers at all, and the usual 60 seconds are a long time to look at nothing
        webView.load(URLRequest(url: server.url, timeoutInterval: 15))
    }

    /// For when another server takes its place. Without this, the page would go on running where nobody sees it.
    func close() {
        nextTry?.cancel()
        webView.stopLoading()
        webView.configuration.userContentController.removeAllScriptMessageHandlers()
    }

    /// Opens the camera, and waits for the number in a barcode. Nothing if it's closed without one.
    func readBarcode() async -> String? {
        guard scan == nil else { return nil }
        isScanning = true
        return await withCheckedContinuation { scan = $0 }
    }

    func finishScan(_ code: String?) {
        isScanning = false
        scan?.resume(returning: code)
        scan = nil
    }

    /// Opens the camera or the photo library, and waits for what's on a label. Nothing if it's closed without one.
    func photographLabel(from source: PhotoSource) async -> LabelReader.Label? {
        guard label == nil else { return nil }
        labelSource = source
        return await withCheckedContinuation { label = $0 }
    }

    func finishLabel(_ found: LabelReader.Label?) {
        labelSource = nil
        label?.resume(returning: found)
        label = nil
    }

    /// Remembers who is signed in to the website, for Siri, or that nobody is
    func keepSignIn() async {
        let cookies = await webView.configuration.websiteDataStore.httpCookieStore.allCookies()
        let session = cookies.first { $0.name == SignIn.cookie && $0.domain == server.url.host() }?.value
        SignIn.current = session.map { SignIn(server: server, session: $0) }
    }

    /// Lets the website know that there's something new to show. It listens for this in frontend/src/api.ts.
    private func tell(_ news: String) {
        webView.evaluateJavaScript("window.dispatchEvent(new Event('smidgen:\(news)'))")
    }
}

extension PageController: WKNavigationDelegate, WKUIDelegate {
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let url = action.request.url else { return .cancel }
        if action.shouldPerformDownload { return .download }
        if server.contains(url) || url.scheme == "about" { return .allow }
        // Links to anywhere else open in the browser
        await UIApplication.shared.open(url)
        return .cancel
    }

    func webView(
        _ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        // There are no tabs here, so a link that wants a new one opens in the same place
        webView.load(action.request)
        return nil
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse) async -> WKNavigationResponsePolicy {
        // A reverse proxy answers with an error page of its own when the server behind it is off
        if response.isForMainFrame, let status = (response.response as? HTTPURLResponse)?.statusCode, status >= 500 {
            fail("The server answered with an error (\(status)). It may still be starting.")
            return .cancel
        }
        return response.canShowMIMEType ? .allow : .download
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        isLoading = false
        problem = nil
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        Task { await keepSignIn() }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: any Error) {
        let error = error as NSError
        // Neither is a problem: another page took over, or this one turned out to be a download (102)
        if error.code == NSURLErrorCancelled || (error.domain == "WebKitErrorDomain" && error.code == 102) { return }
        fail(Problem.explain(error))
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        // iOS cleared it away to save memory while the app was in the background
        webView.reload()
    }
}

extension PageController: WKDownloadDelegate {
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(
        _ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String
    ) async -> URL? {
        // A new folder each time, because a file that's already there makes it fail
        let folder = URL.temporaryDirectory.appending(path: UUID().uuidString)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let file = folder.appending(path: suggestedFilename)
        downloading[ObjectIdentifier(download)] = file
        return file
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let file = downloading.removeValue(forKey: ObjectIdentifier(download)) else { return }
        self.download = Download(file: file)
    }

    func download(_ download: WKDownload, didFailWithError error: any Error, resumeData: Data?) {
        downloading[ObjectIdentifier(download)] = nil
    }
}
