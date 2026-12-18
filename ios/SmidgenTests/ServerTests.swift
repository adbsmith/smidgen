import Foundation
import Testing
@testable import Smidgen

@MainActor
struct ServerTests {
    @Test(arguments: [
        ("192.168.1.20:8082", ["http://192.168.1.20:8082", "https://192.168.1.20:8082"]),
        ("nas.local:8082", ["http://nas.local:8082", "https://nas.local:8082"]),
        ("nas", ["http://nas", "https://nas"]),
        // Elsewhere, https is the one that should work
        (" food.example.com ", ["https://food.example.com", "http://food.example.com"]),
        ("https://food.example.com/settings/phone?x=1", ["https://food.example.com"]),
        ("HTTP://192.168.1.20:8082/", ["http://192.168.1.20:8082"]),
        ("https://Food.Example.com:443", ["https://food.example.com"]),
        ("ftp://nas", []),
        ("http://", []),
    ])
    func whatSomethingTypedCouldMean(typed: String, servers: [String]) {
        #expect(Server.candidates(for: typed).map(\.url.absoluteString) == servers)
    }

    @Test func onlyItsOwnPagesStayInTheApp() throws {
        let server = try #require(Server("http://192.168.1.20:8082"))
        func contains(_ address: String) -> Bool { server.contains(URL(string: address)!) }
        #expect(contains("http://192.168.1.20:8082/settings/phone"))
        #expect(!contains("http://192.168.1.20:9925/"))
        #expect(!contains("https://192.168.1.20:8082/"))
        #expect(!contains("https://world.openfoodfacts.org/"))
    }

    @Test func survivesBeingSaved() throws {
        let server = try #require(Server("https://food.example.com:8443"))
        let copy = try JSONDecoder().decode(Server.self, from: JSONEncoder().encode(server))
        #expect(copy == server)
    }
}
