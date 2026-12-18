import HealthKit

/// Puts logged food into Apple Health, where it shows up under Nutrition.
///
/// Each diary entry becomes a food with an amount for each nutrient. The server works out what's new, changed,
/// or gone, in backend/app/apple_health.py.
struct FoodWriter {
    static let types = Set<HKSampleType>(NutrientTypes.all.values.map { HKQuantityType($0) })

    /// Days before this many ago are left as they are
    private static let days = 30

    let store: HKHealthStore

    /// What each food in Apple Health carries, to find it again
    private enum Label {
        static let diary = "SmidgenDiary"
        static let entry = "SmidgenEntry"
        static let version = "SmidgenVersion"
    }

    /// Makes Apple Health match the diary. Returns how many foods were added.
    func update(from server: HealthServer, for connection: inout AppleHealth.Connection) async throws -> Int {
        let since = Day.name(Day.start(daysAgo: Self.days))
        connection.entries = connection.entries.filter { $0.value.day >= since }

        var answer = try await ask(server, connection, since)
        if answer.diary != connection.diary {
            connection.diary = answer.diary
            connection.entries = try await entries(of: answer.diary, since: since)
            // Some are there from before the app was installed again
            if !connection.entries.isEmpty { answer = try await ask(server, connection, since) }
        }

        try await remove(answer.remove, of: answer.diary)
        answer.remove.forEach { connection.entries[$0] = nil }

        let allowed = Self.types.filter { store.authorizationStatus(for: $0) == .sharingAuthorized }
        guard !allowed.isEmpty else { return 0 }
        let units = answer.units.compactMapValues(NutrientTypes.unit)
        var added = 0
        for first in stride(from: 0, to: answer.add.count, by: 50) {
            let batch = answer.add[first..<min(first + 50, answer.add.count)]
            let foods = batch.compactMap { describe($0, of: answer.diary, units: units, allowed: allowed) }
            if !foods.isEmpty { try await store.save(foods) }
            added += foods.count
            // Including any without a nutrient Apple Health knows, or the server would offer them every time
            for food in batch { connection.entries[food.id] = .init(version: food.version, day: food.day) }
        }
        return added
    }

    private func ask(_ server: HealthServer, _ connection: AppleHealth.Connection, _ since: String) async throws -> FoodAnswer {
        try await server.food(FoodQuestion(
            diary: connection.diary, known: connection.entries.mapValues(\.version), since: since,
            timezone: TimeZone.current.identifier
        ))
    }

    private func describe(
        _ food: FoodAnswer.Food, of diary: String, units: [String: HKUnit], allowed: Set<HKSampleType>
    ) -> HKCorrelation? {
        // Apple Health replaces something with the same identifier instead of adding it twice
        func metadata(_ part: String) -> [String: Any] {
            [
                HKMetadataKeyFoodType: food.name,
                HKMetadataKeySyncIdentifier: "\(diary)/\(food.id)/\(part)", HKMetadataKeySyncVersion: food.version,
                Label.diary: diary, Label.entry: food.id, Label.version: food.version,
            ]
        }
        // In case the server's clock is a little ahead
        let at = min(food.at, .now)
        let nutrients = food.nutrients.compactMap { name, amount -> HKSample? in
            guard amount > 0, let identifier = NutrientTypes.all[name], let unit = units[name] else { return nil }
            let type = HKQuantityType(identifier)
            // A unit of another kind would crash the app
            guard allowed.contains(type), type.is(compatibleWith: unit) else { return nil }
            return HKQuantitySample(
                type: type, quantity: HKQuantity(unit: unit, doubleValue: amount), start: at, end: at,
                metadata: metadata(name)
            )
        }
        guard !nutrients.isEmpty else { return nil }
        return HKCorrelation(
            type: HKCorrelationType(.food), start: at, end: at, objects: Set(nutrients), metadata: metadata("food")
        )
    }

    private func remove(_ ids: [Int], of diary: String) async throws {
        guard !ids.isEmpty else { return }
        let these = HKQuery.predicateForObjects(withMetadataKey: Label.entry, allowedValues: ids)
        // A food and its nutrients have to be deleted separately
        let objects = try await foods(of: diary, matching: these).flatMap { food in
            [food as HKObject] + food.objects.map { $0 as HKObject }
        }
        if !objects.isEmpty { try await store.delete(objects) }
    }

    /// The entries that are in Apple Health already
    private func entries(of diary: String, since: String) async throws -> [Int: AppleHealth.Connection.Entry] {
        var entries: [Int: AppleHealth.Connection.Entry] = [:]
        for food in try await foods(of: diary, matching: HKQuery.predicateForSamples(withStart: Day.start(daysAgo: Self.days), end: nil)) {
            guard let id = food.metadata?[Label.entry] as? Int, let version = food.metadata?[Label.version] as? Int else { continue }
            entries[id] = .init(version: version, day: Day.name(food.startDate))
        }
        return entries
    }

    /// Foods this app added for one diary
    private func foods(of diary: String, matching predicate: NSPredicate) async throws -> [HKCorrelation] {
        let mine = NSCompoundPredicate(andPredicateWithSubpredicates: [
            HKQuery.predicateForObjects(from: .default()),
            HKQuery.predicateForObjects(withMetadataKey: Label.diary, allowedValues: [diary]),
            predicate,
        ])
        return try await HKSampleQueryDescriptor(
            predicates: [.correlation(type: HKCorrelationType(.food), predicate: mine)], sortDescriptors: []
        ).result(for: store)
    }
}
