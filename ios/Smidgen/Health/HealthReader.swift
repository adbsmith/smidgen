import HealthKit

/// Days the way the diary writes them, such as 2026-12-18, in the phone's time zone
enum Day {
    static func name(_ date: Date, in zone: TimeZone = .current) -> String {
        date.formatted(Date.ISO8601FormatStyle(timeZone: zone).year().month().day())
    }

    /// Midnight, some days ago
    static func start(daysAgo days: Int) -> Date {
        let calendar = Calendar.current
        return calendar.startOfDay(for: calendar.date(byAdding: .day, value: -days, to: .now)!)
    }
}

/// Reads what the diary uses out of Apple Health
struct HealthReader {
    let store: HKHealthStore

    private static let steps = HKQuantityType(.stepCount)
    private static let activeCalories = HKQuantityType(.activeEnergyBurned)
    private static let weight = HKQuantityType(.bodyMass)
    private static let distances = [
        HKQuantityType(.distanceWalkingRunning), HKQuantityType(.distanceCycling), HKQuantityType(.distanceSwimming),
    ]

    /// What the iPhone asks permission to read. Distances are only for workouts.
    static let types = Set<HKObjectType>(watched).union(distances)
    /// What's worth waking up for
    static let watched: [HKSampleType] = [steps, activeCalories, weight, .workoutType()]

    /// How far back the first sync goes, which is as far as the website's trends
    private static let history = 365

    /// Sends what's new since the last time
    func send(to server: HealthServer, for connection: inout AppleHealth.Connection) async throws -> String {
        let limit = try await findLimit()
        var last = connection.last?.at
        if let before = connection.limit, (limit ?? .distantPast) < before {
            // There's more to read than the last time, which continuing from there would miss
            last = nil
            connection.weightsRead = nil
            connection.workoutsRead = nil
        }

        let first = Self.firstDay(since: last, limit: limit)
        let steps = try await totals(of: Self.steps, in: .count(), since: first)
        let calories = try await totals(of: Self.activeCalories, in: .kilocalorie(), since: first)
        var delivery = HealthDelivery()
        delivery.days = Set(steps.keys).union(calories.keys).sorted().map { day in
            .init(date: day, steps: steps[day].map { Int($0.rounded()) }, activeCalories: calories[day].map { ($0 * 10).rounded() / 10 })
        }

        let recent = HKQuery.predicateForSamples(withStart: Day.start(daysAgo: Self.history), end: nil)
        let weights = try await HKAnchoredObjectQueryDescriptor(
            predicates: [.quantitySample(type: Self.weight, predicate: recent)], anchor: Self.anchor(connection.weightsRead)
        ).result(for: store)
        delivery.weights = weights.addedSamples.map {
            .init(id: $0.uuid.uuidString, time: Self.moment($0.startDate, of: $0), kg: $0.quantity.doubleValue(for: .gramUnit(with: .kilo)))
        }
        let workouts = try await HKAnchoredObjectQueryDescriptor(
            predicates: [.workout(recent)], anchor: Self.anchor(connection.workoutsRead)
        ).result(for: store)
        delivery.workouts = workouts.addedSamples.map(Self.describe)
        delivery.deleted = (weights.deletedObjects + workouts.deletedObjects).map(\.uuid.uuidString)

        let received = delivery.isEmpty ? "nothing" : try await server.send(delivery)
        // Only now, so anything that didn't arrive is sent again
        connection.weightsRead = try Self.data(weights.newAnchor)
        connection.workoutsRead = try Self.data(workouts.newAnchor)
        connection.limit = limit
        return received
    }

    /// Since iOS 27, someone can share only the last 30 days and what comes after. Everything from before that
    /// looks as if it isn't there. This is when it begins, or nil if there's no limit.
    private func findLimit() async throws -> Date? {
        #if compiler(>=6.4)
        if #available(iOS 27, *) {
            return try await store.earliestAuthorizedSampleDate(for: Self.types).values.max()
        }
        #endif
        return nil
    }

    /// The first day to send totals for. The day that a limit falls on is left out, because part of it is missing.
    static func firstDay(since last: Date?, limit: Date?) -> Date {
        let first = Day.start(daysAgo: daysToSend(since: last))
        guard let limit, limit > first else { return first }
        return Calendar.current.startOfDay(for: Calendar.current.date(byAdding: .day, value: 1, to: limit)!)
    }

    /// How many days back to send totals for. Two weeks at least, because a watch can be late with its part,
    /// and everything since the last time if that's longer.
    static func daysToSend(since last: Date?) -> Int {
        guard let last else { return history }
        let missed = Calendar.current.dateComponents([.day], from: last, to: .now).day ?? 0
        return min(max(14, missed + 1), history)
    }

    /// A total for each day. Apple Health counts steps once when both the iPhone and a watch took them.
    private func totals(of type: HKQuantityType, in unit: HKUnit, since start: Date) async throws -> [String: Double] {
        let query = HKStatisticsCollectionQueryDescriptor(
            predicate: .quantitySample(type: type, predicate: HKQuery.predicateForSamples(withStart: start, end: nil)),
            options: .cumulativeSum, anchorDate: start, intervalComponents: DateComponents(day: 1)
        )
        let days = try await query.result(for: store).statistics().compactMap { day in
            day.sumQuantity().map { (Day.name(day.startDate), $0.doubleValue(for: unit)) }
        }
        return Dictionary(days) { $1 }
    }

    private static func describe(_ workout: HKWorkout) -> HealthDelivery.Workout {
        let energy = workout.statistics(for: activeCalories)?.sumQuantity()?.doubleValue(for: .kilocalorie())
        let distance = distances.lazy.compactMap { workout.statistics(for: $0)?.sumQuantity()?.doubleValue(for: .meter()) }.first
        return .init(
            id: workout.uuid.uuidString, name: workout.workoutActivityType.name,
            start: moment(workout.startDate, of: workout), end: moment(workout.endDate, of: workout),
            activeCalories: energy?.rounded(), meters: distance?.rounded()
        )
    }

    /// A time with its distance from UTC, which is what tells the server which day it was on
    static func moment(_ date: Date, in zone: TimeZone) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.timeZone = zone
        return formatter.string(from: date)
    }

    private static func moment(_ date: Date, of sample: HKSample) -> String {
        let zone = (sample.metadata?[HKMetadataKeyTimeZone] as? String).flatMap(TimeZone.init(identifier:))
        return moment(date, in: zone ?? .current)
    }

    private static func anchor(_ data: Data?) -> HKQueryAnchor? {
        data.flatMap { try? NSKeyedUnarchiver.unarchivedObject(ofClass: HKQueryAnchor.self, from: $0) }
    }

    private static func data(_ anchor: HKQueryAnchor) throws -> Data {
        try NSKeyedArchiver.archivedData(withRootObject: anchor, requiringSecureCoding: true)
    }
}
