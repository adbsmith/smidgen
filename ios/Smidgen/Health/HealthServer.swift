import Foundation

/// What goes to the server. It reads this in backend/app/sources/phone_health.py.
struct HealthDelivery: Encodable {
    struct DayTotals: Encodable { let date: String, steps: Int?, activeCalories: Double? }
    struct Weight: Encodable { let id: String, time: String, kg: Double }
    struct Workout: Encodable {
        let id: String, name: String, start: String, end: String, activeCalories: Double?, meters: Double?
    }

    var days: [DayTotals] = []
    var weights: [Weight] = []
    var workouts: [Workout] = []
    /// IDs of weights and workouts that aren't in Apple Health anymore
    var deleted: [String] = []

    var isEmpty: Bool { days.isEmpty && weights.isEmpty && workouts.isEmpty && deleted.isEmpty }
}

/// Which diary entries are in Apple Health. The server answers with what to do about it.
struct FoodQuestion: Encodable {
    let diary: String?
    /// Each entry's ID, with the version that's in there
    let known: [Int: Int]
    let since: String
    let timezone: String
}

struct FoodAnswer: Decodable {
    struct Food: Decodable { let id: Int, version: Int, day: String, name: String, at: Date, nutrients: [String: Double] }

    let diary: String
    /// What each nutrient is measured in, such as "mg"
    let units: [String: String]
    let remove: [Int]
    let add: [Food]
}

/// The two things this app asks a server by itself. Everything else goes through the website.
struct HealthServer {
    enum Refused: Error { case key }
    private struct Explanation: Decodable { let detail: String }

    let server: Server
    let key: String

    /// Returns what the server took in, in words, such as "14 step counts, 1 weight"
    func send(_ delivery: HealthDelivery) async throws -> String {
        struct Answer: Decodable { let received: String }
        let answer: Answer = try await post("api/health/import", delivery)
        return answer.received
    }

    func food(_ question: FoodQuestion) async throws -> FoodAnswer {
        try await post("api/health/food", question)
    }

    static func encode(_ body: some Encodable) throws -> Data {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try encoder.encode(body)
    }

    private func post<Answer: Decodable>(_ path: String, _ body: some Encodable) async throws -> Answer {
        var request = URLRequest(url: server.url.appending(path: path), timeoutInterval: 30)
        request.httpMethod = "POST"
        request.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try Self.encode(body)

        let (data, response) = try await URLSession.shared.data(for: request)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        if status == 401 { throw Refused.key }
        guard status == 200 else {
            let explanation = try? JSONDecoder().decode(Explanation.self, from: data)
            throw Problem(explanation?.detail ?? "The server answered with an error (\(status)).")
        }
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try decoder.decode(Answer.self, from: data)
    }
}
