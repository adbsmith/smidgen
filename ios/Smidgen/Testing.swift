#if DEBUG
import HealthKit
import SwiftUI

/// For the tests in SmidgenUITests: fills Apple Health in the simulator, which starts out empty, lists the food
/// that's in it, and takes Siri's place. Shown instead of the app when it's started with --testing. Not part of a
/// release.
struct TestingView: View {
    @State private var status = "Ready"
    @State private var foods: [String] = []
    @State private var meal: SpokenMeal?
    @State private var proposal: Proposal?
    private let store = HKHealthStore()

    /// Forgets everything, as if the app had just been installed
    static func startOver() {
        UserDefaults.standard.removePersistentDomain(forName: Bundle.main.bundleIdentifier!)
        try? FileManager.default.removeItem(at: AppleHealth.file)
        Meals.files(in: .applicationSupportDirectory).forEach { try? FileManager.default.removeItem(at: $0) }
        Keychain.key = nil
        Keychain.signIn = nil
    }

    var body: some View {
        List {
            Text(status).accessibilityIdentifier("status")
            // One at a time, because filling it twice doubles everything
            Button("Fill Apple Health") { run("Filled", fill) }.disabled(status == "Working")
            Button("List food") { run("Listed", list) }
            ForEach(foods, id: \.self) { Text($0).accessibilityIdentifier("food") }
            Button("Tell Siri") { Task { await tell() } }
            if let meal, let proposal {
                MealCard(words: "", proposal: proposal)
                Button("Add") { Task { (status, self.proposal) = (await meal.add(proposal), nil) } }
                Button("Cancel") { (status, self.proposal) = (meal.leave(), nil) }
            }
        }
    }

    /// What Siri would do with the words that a test gives
    private func tell() async {
        let meal = SpokenMeal(ProcessInfo.processInfo.environment["SMIDGEN_WORDS"] ?? "")
        status = "Working"
        switch await meal.find() {
        case .kept(let reason): status = reason
        case .found(let found): (self.meal, proposal, status) = (meal, found, found.longQuestion)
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

/// A label for the simulator, which has no camera. The tests say what's on it, with a tab before what's at the right end.
enum MadeUpLabel {
    static var photo: Data? { ProcessInfo.processInfo.environment["SMIDGEN_LABEL"].map { draw($0) } }

    /// A little tilted, like most photos, and with more around it for one from further away
    static func draw(_ text: String, margin: CGFloat = 180) -> Data {
        let lines = text.split(separator: "\n")
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let size = CGSize(width: 1140 + 2 * margin, height: CGFloat(400 + lines.count * 72))
        return UIGraphicsImageRenderer(size: size, format: format).jpegData(withCompressionQuality: 0.9) { context in
            UIColor.brown.setFill()
            context.fill(CGRect(origin: .zero, size: size))
            context.cgContext.translateBy(x: margin, y: 130)
            context.cgContext.rotate(by: 0.025)
            UIColor.white.setFill()
            context.fill(CGRect(x: 0, y: 0, width: 1100, height: lines.count * 72 + 60))
            for (index, line) in lines.enumerated() {
                let font = UIFont.systemFont(ofSize: 46, weight: index == 0 ? .black : .semibold)
                for (column, part) in line.split(separator: "\t").enumerated() {
                    let words = NSAttributedString(string: String(part), attributes: [.font: font, .foregroundColor: UIColor.black])
                    words.draw(at: CGPoint(x: column == 0 ? 40 : 1060 - words.size().width, y: CGFloat(30 + index * 72)))
                }
            }
        }
    }
}

/// A meal for the simulator, which has no camera and no Apple Intelligence. The tests say what's on the photo.
enum MadeUpMeal {
    static let seen = ProcessInfo.processInfo.environment["SMIDGEN_MEAL"].flatMap {
        try? JSONDecoder().decode(MealReader.Seen.self, from: Data($0.utf8))
    }

    /// A plate with a bar on it, next to a cup of coffee
    static var photo: UIImage {
        UIGraphicsImageRenderer(size: CGSize(width: 1200, height: 900)).image { context in
            func draw(_ color: UIColor, _ shape: UIBezierPath) {
                color.setFill()
                shape.fill()
            }
            func circle(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat) -> UIBezierPath {
                UIBezierPath(arcCenter: CGPoint(x: x, y: y), radius: radius, startAngle: 0, endAngle: 2 * .pi, clockwise: true)
            }
            draw(.systemTeal, UIBezierPath(rect: CGRect(x: 0, y: 0, width: 1200, height: 900)))
            draw(.white, circle(480, 480, 350))
            draw(UIColor(white: 0.93, alpha: 1), circle(480, 480, 255))
            context.cgContext.saveGState()
            context.cgContext.translateBy(x: 480, y: 480)
            context.cgContext.rotate(by: -0.4)
            draw(.brown, UIBezierPath(roundedRect: CGRect(x: -210, y: -70, width: 420, height: 140), cornerRadius: 24))
            for x in stride(from: CGFloat(-180), through: 180, by: 60) {
                draw(UIColor(red: 0.93, green: 0.82, blue: 0.6, alpha: 1), circle(x, x.truncatingRemainder(dividingBy: 120) / 2, 17))
            }
            context.cgContext.restoreGState()
            draw(.white, circle(985, 240, 165))
            draw(UIColor(red: 0.45, green: 0.3, blue: 0.2, alpha: 1), circle(985, 240, 130))
        }
    }
}
#endif
