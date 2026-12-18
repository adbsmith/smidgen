import HealthKit

/// What Apple Health calls the server's nutrients.
///
/// It has no place for the others: trans fat, omega-3 and omega-6, starch, added sugars, choline, alcohol, and
/// amino acids. Water is left out too, because the server's number includes the water inside foods.
enum NutrientTypes {
    static let all: [String: HKQuantityTypeIdentifier] = [
        "energy": .dietaryEnergyConsumed,
        "caffeine": .dietaryCaffeine,
        "carbs": .dietaryCarbohydrates,
        "fiber": .dietaryFiber,
        "sugars": .dietarySugar,
        "fat": .dietaryFatTotal,
        "saturated_fat": .dietaryFatSaturated,
        "monounsaturated_fat": .dietaryFatMonounsaturated,
        "polyunsaturated_fat": .dietaryFatPolyunsaturated,
        "cholesterol": .dietaryCholesterol,
        "protein": .dietaryProtein,
        "vitamin_a": .dietaryVitaminA,
        "thiamin": .dietaryThiamin,
        "riboflavin": .dietaryRiboflavin,
        "niacin": .dietaryNiacin,
        "pantothenic_acid": .dietaryPantothenicAcid,
        "vitamin_b6": .dietaryVitaminB6,
        "biotin": .dietaryBiotin,
        "folate": .dietaryFolate,
        "vitamin_b12": .dietaryVitaminB12,
        "vitamin_c": .dietaryVitaminC,
        "vitamin_d": .dietaryVitaminD,
        "vitamin_e": .dietaryVitaminE,
        "vitamin_k": .dietaryVitaminK,
        "calcium": .dietaryCalcium,
        "chromium": .dietaryChromium,
        "copper": .dietaryCopper,
        "iodine": .dietaryIodine,
        "iron": .dietaryIron,
        "magnesium": .dietaryMagnesium,
        "manganese": .dietaryManganese,
        "molybdenum": .dietaryMolybdenum,
        "phosphorus": .dietaryPhosphorus,
        "potassium": .dietaryPotassium,
        "selenium": .dietarySelenium,
        "sodium": .dietarySodium,
        "zinc": .dietaryZinc,
    ]

    /// The server says what each nutrient is measured in, so the two can't disagree about milligrams and micrograms
    static func unit(_ name: String) -> HKUnit? {
        switch name {
        case "kcal": .kilocalorie()
        case "g": .gram()
        case "mg": .gramUnit(with: .milli)
        case "µg": .gramUnit(with: .micro)
        default: nil
        }
    }
}
