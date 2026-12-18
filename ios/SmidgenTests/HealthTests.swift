import Foundation
import HealthKit
import Testing
@testable import Smidgen

@MainActor
struct HealthTests {
    @Test func everyNutrientCanBeMeasuredTheWayTheServerDoes() throws {
        let gram = HKUnit.gram(), calorie = HKUnit.kilocalorie()
        for (name, identifier) in NutrientTypes.all {
            #expect(HKQuantityType(identifier).is(compatibleWith: name == "energy" ? calorie : gram), "\(name)")
        }
        #expect(Set(NutrientTypes.all.values).count == NutrientTypes.all.count)
    }

    @Test func amountsKeepTheirSize() throws {
        let iron = HKQuantity(unit: try #require(NutrientTypes.unit("mg")), doubleValue: 18)
        #expect(abs(iron.doubleValue(for: .gram()) - 0.018) < 1e-9)
        let vitaminD = HKQuantity(unit: try #require(NutrientTypes.unit("µg")), doubleValue: 20)
        #expect(abs(vitaminD.doubleValue(for: .gram()) - 0.00002) < 1e-12)
        #expect(NutrientTypes.unit("handful") == nil)
    }

    @Test func daysAndTimesAreThePhones() throws {
        let detroit = try #require(TimeZone(identifier: "America/Detroit"))
        // Still the 17th in Detroit
        let late = try Date("2026-12-18T03:30:00Z", strategy: .iso8601)
        #expect(Day.name(late, in: detroit) == "2026-12-17")
        #expect(HealthReader.moment(late, in: detroit) == "2026-12-17T22:30:00-05:00")
    }

    @Test func daysMissedAreSentLater() {
        func days(ago: Double) -> Int { HealthReader.daysToSend(since: .now.addingTimeInterval(-ago * 86400)) }
        #expect(HealthReader.daysToSend(since: nil) == 365)
        #expect(days(ago: 0.1) == 14)
        #expect(days(ago: 30.5) == 31)
        #expect(days(ago: 900) == 365)
    }

    @Test func aDayThatIsOnlyPartlySharedIsLeftOut() {
        // Some time during that day
        let limit = Day.start(daysAgo: 30).addingTimeInterval(15 * 3600)
        #expect(HealthReader.firstDay(since: nil, limit: limit) == Day.start(daysAgo: 29))
        #expect(HealthReader.firstDay(since: .now, limit: limit) == Day.start(daysAgo: 14))
        #expect(HealthReader.firstDay(since: nil, limit: nil) == Day.start(daysAgo: 365))
    }

    @Test func theServerGetsTheNamesItKnows() throws {
        var delivery = HealthDelivery()
        delivery.days = [.init(date: "2026-12-17", steps: 7500, activeCalories: 410)]
        delivery.weights = [.init(id: "W", time: "2026-12-17T07:00:00-05:00", kg: 82.4)]
        delivery.workouts = [.init(id: "R", name: "Running", start: "a", end: "b", activeCalories: 320, meters: 5000)]
        let sent = try #require(JSONSerialization.jsonObject(with: HealthServer.encode(delivery)) as? NSDictionary)
        #expect(sent == [
            "days": [["date": "2026-12-17", "steps": 7500, "active_calories": 410]],
            "weights": [["id": "W", "time": "2026-12-17T07:00:00-05:00", "kg": 82.4]],
            "workouts": [["id": "R", "name": "Running", "start": "a", "end": "b", "active_calories": 320, "meters": 5000]],
            "deleted": [],
        ])

        let question = FoodQuestion(diary: nil, known: [12: 5], since: "2026-11-18", timezone: "America/Detroit")
        let asked = try #require(JSONSerialization.jsonObject(with: HealthServer.encode(question)) as? NSDictionary)
        #expect(asked == ["known": ["12": 5], "since": "2026-11-18", "timezone": "America/Detroit"])
    }
}
