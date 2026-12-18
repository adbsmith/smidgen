#if DEBUG
import HealthKit
import SwiftUI

/// For the tests in SmidgenUITests: fills Apple Health in the simulator, which starts out empty, and lists the
/// food that's in it. Shown instead of the app when it's started with --testing. Not part of a release.
struct TestingView: View {
    @State private var status = "Ready"
    @State private var foods: [String] = []
    private let store = HKHealthStore()

    /// Forgets everything, as if the app had just been installed
    static func startOver() {
        UserDefaults.standard.removePersistentDomain(forName: Bundle.main.bundleIdentifier!)
        try? FileManager.default.removeItem(at: AppleHealth.file)
        Keychain.key = nil
    }

    var body: some View {
        List {
            Text(status).accessibilityIdentifier("status")
            // One at a time, because filling it twice doubles everything
            Button("Fill Apple Health") { run("Filled", fill) }.disabled(status == "Working")
            Button("List food") { run("Listed", list) }
            ForEach(foods, id: \.self) { Text($0).accessibilityIdentifier("food") }
        }
    }

    private func run(_ done: String, _ action: @escaping () async throws -> Void) {
        status = "Working"
        Task {
            do {
                try await action()
                status = done
            } catch {
                status = "Failed: \(error.localizedDescription)"
            }
        }
    }

    /// Yesterday: 7,500 steps, 410 active calories, 82.4 kg, and a run of 5 km. 60 days ago: 2,000 steps.
    private func fill() async throws {
        let steps = HKQuantityType(.stepCount), energy = HKQuantityType(.activeEnergyBurned)
        let weight = HKQuantityType(.bodyMass), distance = HKQuantityType(.distanceWalkingRunning)
        try await store.requestAuthorization(toShare: [steps, energy, weight, distance, .workoutType()], read: [])

        let midnight = Day.start(daysAgo: 1)
        func at(_ hour: Double) -> Date { midnight.addingTimeInterval(hour * 3600) }
        func sample(_ type: HKQuantityType, _ value: Double, _ unit: HKUnit, _ from: Double, _ to: Double) -> HKQuantitySample {
            HKQuantitySample(type: type, quantity: HKQuantity(unit: unit, doubleValue: value), start: at(from), end: at(to))
        }
        try await store.save([
            sample(weight, 82.4, .gramUnit(with: .kilo), 7, 7),
            sample(steps, 3000, .count(), 9, 10), sample(steps, 4500, .count(), 18, 18.5),
            sample(energy, 90, .kilocalorie(), 9, 10),
            sample(steps, 2000, .count(), 12 - 59 * 24, 13 - 59 * 24),
        ])

        let configuration = HKWorkoutConfiguration()
        configuration.activityType = .running
        let workout = HKWorkoutBuilder(healthStore: store, configuration: configuration, device: nil)
        try await workout.beginCollection(at: at(18))
        try await workout.addSamples([
            sample(energy, 320, .kilocalorie(), 18, 18.5), sample(distance, 5000, .meter(), 18, 18.5),
        ])
        try await workout.endCollection(at: at(18.5))
        _ = try await workout.finishWorkout()
    }

    private func list() async throws {
        let found = try await HKSampleQueryDescriptor(
            predicates: [.correlation(type: HKCorrelationType(.food))], sortDescriptors: [SortDescriptor(\.startDate)]
        ).result(for: store)
        foods = found.map { food in
            func amount(_ type: HKQuantityTypeIdentifier, _ unit: HKUnit) -> String {
                let sample = food.objects(for: HKQuantityType(type)).first as? HKQuantitySample
                return sample.map { $0.quantity.doubleValue(for: unit).formatted(.number.precision(.fractionLength(0...2))) } ?? "no"
            }
            let name = food.metadata?[HKMetadataKeyFoodType] as? String ?? "?"
            return "\(name): \(amount(.dietaryEnergyConsumed, .kilocalorie())) kcal, "
                + "\(amount(.dietaryIron, .gramUnit(with: .milli))) mg iron, "
                + "\(amount(.dietaryVitaminD, .gramUnit(with: .micro))) µg vitamin D, \(food.objects.count) nutrients"
        }
    }
}
#endif
