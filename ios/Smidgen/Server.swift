import Foundation
import WebKit

/// A Smidgen server: its scheme, name, and port
struct Server: Codable, Hashable {
    let url: URL

    /// From a full address, such as "http://192.168.1.20:8082". Anything after the port is left out.
    init?(_ address: String) {
        guard let parts = URLComponents(string: address), let scheme = parts.scheme?.lowercased(),
              ["http", "https"].contains(scheme), let host = parts.host?.lowercased(), !host.isEmpty else { return nil }
        var server = URLComponents()
        server.scheme = scheme
        server.host = host
        // Written like a website's origin, which leaves out the usual port, so the two can be compared
        server.port = parts.port == (scheme == "https" ? 443 : 80) ? nil : parts.port
        guard let url = server.url else { return nil }
        self.url = url
    }

    /// The servers that something typed could mean, likeliest first
    static func candidates(for typed: String) -> [Server] {
        let text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        if text.contains("://") { return [Server(text)].compactMap(\.self) }
        // Without http or https in front, try both. At home it's mostly http.
        let http = Server("http://" + text), https = Server("https://" + text)
        return (http?.isAtHome == true ? [http, https] : [https, http]).compactMap(\.self)
    }

    /// Whether the name or number is one for a local network. iPhones allow plain http only for these.
    var isAtHome: Bool {
        guard let host = url.host() else { return false }
        return host.hasSuffix(".local") || !host.contains(".") || host.allSatisfy { $0.isNumber || $0 == "." }
    }

    func contains(_ other: URL) -> Bool {
        other.scheme == url.scheme && other.host() == url.host() && other.port == url.port
    }

    func matches(_ origin: WKSecurityOrigin) -> Bool {
        // WebKit says 0 for a scheme's usual port
        origin.`protocol` == url.scheme && origin.host == url.host() && origin.port == (url.port ?? 0)
    }

    /// Makes sure there's a Smidgen server here, and returns it at the address it wants to be reached at.
    ///
    /// The first time, this also makes the iPhone ask whether the app may use the local network. Until
    /// that's answered, it says there's no connection, so this keeps trying for a while.
    func check() async throws -> Server {
        let end = Date.now.addingTimeInterval(20)
        while true {
            do {
                return try await ask()
            } catch let error as URLError where error.code == .notConnectedToInternet && .now < end {
                try await Task.sleep(for: .seconds(1))
            }
        }
    }

    private func ask() async throws -> Server {
        struct Session: Decodable { let version: String, setup_needed: Bool }
        let (data, response) = try await Server.session.data(from: url.appending(path: "api/session"))
        guard (response as? HTTPURLResponse)?.statusCode == 200,
              (try? JSONDecoder().decode(Session.self, from: data)) != nil else {
            throw Problem("Something answers at that address, but it isn’t Smidgen. Check the port, too.")
        }
        return response.url.flatMap { Server($0.absoluteString) } ?? self
    }

    private static let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        // A server at home can be slow to answer at first, such as when its disk was asleep
        configuration.timeoutIntervalForRequest = 15
        return URLSession(configuration: configuration)
    }()
}

/// Something that went wrong, in words for people
struct Problem: LocalizedError {
    let errorDescription: String?
    /// What iOS says about it, where that could help someone find the cause
    let failureReason: String?

    init(_ text: String, reason: String? = nil) {
        errorDescription = text
        failureReason = reason
    }

    /// What an error means for whoever is holding the phone
    static func explain(_ error: any Error) -> String {
        switch (error as? URLError)?.code {
        case .appTransportSecurityRequiresSecureConnection:
            "iPhones allow http only for addresses on your own network, such as 192.168.1.20 or nas.local. Use one of those, or https."
        case .serverCertificateUntrusted, .serverCertificateHasUnknownRoot, .serverCertificateHasBadDate,
             .serverCertificateNotYetValid, .secureConnectionFailed:
            "This iPhone doesn’t trust the server’s certificate, or the server doesn’t use https."
        case .cannotFindHost, .dnsLookupFailed:
            "There’s no server by that name. Check the spelling, or use its IP address."
        case .notConnectedToInternet, .cannotConnectToHost, .networkConnectionLost, .timedOut:
            "The server can’t be reached. Check that it’s running and that this iPhone is on the same network. In Settings > Apps > Smidgen, Local Network has to be on."
        default:
            error.localizedDescription
        }
    }
}

/// What the app remembers, besides Apple Health's part
@Observable
final class Settings {
    static let shared = Settings()

    var server: Server? {
        didSet { UserDefaults.standard.set(server?.url.absoluteString, forKey: "server") }
    }

    private init() {
        server = UserDefaults.standard.string(forKey: "server").flatMap { Server($0) }
    }
}
