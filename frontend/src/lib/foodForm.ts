import type { BaseUnit, Food, FoodInput, Nutrient, Nutrients } from '../types';
import { amountText, parseAmount } from './format';

/** What a food label has on it, the way it's typed */
export interface FoodDraft {
  name: string;
  brand: string;
  barcode: string;
  /** The serving size: "2 cookies (30 g)" is 2, "cookies", 30, "g" */
  servingAmount: string;
  servingUnit: string;
  weight: string;
  weightUnit: 'g' | 'ml';
  /** Amounts in one serving size, as a number or a percentage of the Daily Value */
  nutrients: Record<string, string>;
  /** Other ways to measure it, with the weight of one */
  measures: { label: string; weight: string }[];
  supplement: boolean;
}

export const emptyFood = (changes: Partial<FoodDraft> = {}): FoodDraft => ({
  name: '', brand: '', barcode: '', servingAmount: '1', servingUnit: 'serving', weight: '', weightUnit: 'g',
  nutrients: {}, measures: [], supplement: false, ...changes,
});

/** Enough digits to get the same number back, without the noise of dividing and multiplying */
export const tidy = (value: number) => String(Number(value.toPrecision(4)));

export function draftFrom(food: Omit<Food, 'id'>): FoodDraft {
  // The app adds these to every food, so they aren't the food's own
  const own = food.units.filter((unit) => !['g', 'oz', 'ml', 'fl oz'].includes(unit.label));
  const usual = own[0] ?? { label: food.base_unit, grams: 1, default_amount: 100 };
  const grams = usual.grams! * usual.default_amount;
  const weighed = food.base_unit !== 'serving';
  return emptyFood({
    name: food.name,
    brand: food.brand ?? '',
    barcode: food.barcode ?? '',
    servingAmount: amountText(usual.default_amount),
    servingUnit: usual.label,
    weight: weighed ? tidy(grams) : '',
    weightUnit: food.base_unit === 'ml' ? 'ml' : 'g',
    nutrients: Object.fromEntries(Object.entries(food.nutrients).map(([key, value]) => [key, tidy((value * grams) / 100)])),
    measures: own.slice(1).filter((unit) => unit.label !== 'serving' || weighed)
      .map((unit) => ({ label: unit.label, weight: tidy(unit.grams!) })),
    supplement: food.supplement,
  });
}

/** Micrograms in one IU. Bottles still have these, next to the amount in mcg or instead of it. */
const PER_IU: Record<string, number> = { vitamin_a: 0.3, vitamin_d: 0.025 };

/** An amount of a nutrient: "12", "15%" of the Daily Value, or "2000 IU". Null if it's none of them. */
export function parseNutrient(text: string, nutrient: Pick<Nutrient, 'key' | 'daily_value'>): number | null {
  const trimmed = text.trim();
  if (/\d\s*iu$/i.test(trimmed)) {
    const units = parseAmount(trimmed.slice(0, -2)), each = PER_IU[nutrient.key];
    return units === null || !each ? null : units * each;
  }
  if (!trimmed.endsWith('%')) return parseAmount(trimmed);
  const percent = parseAmount(trimmed.slice(0, -1));
  return percent === null || !nutrient.daily_value ? null : (percent / 100) * nutrient.daily_value;
}

export interface FoodErrors {
  name?: string;
  serving?: string;
  nutrients: Record<string, string>;
  measures?: string;
}

/** Turn what was typed into a food, or say what's wrong with it */
export function readFood(draft: FoodDraft, nutrients: Map<string, Nutrient>): { input: FoodInput | null; errors: FoodErrors } {
  const errors: FoodErrors = { nutrients: {} };
  if (!draft.name.trim()) errors.name = 'Enter a name.';

  const amount = parseAmount(draft.servingAmount);
  const weight = draft.weight.trim() ? parseAmount(draft.weight) : null;
  if (!amount) errors.serving = 'Enter how much a serving is, like 1 or 2.';
  else if (!draft.servingUnit.trim()) errors.serving = 'Enter what a serving is, like “cookies” or “cup”.';
  else if (draft.weight.trim() && !weight) errors.serving = 'Enter the weight as a number, or leave it empty.';

  const amounts: Nutrients = {};
  for (const [key, text] of Object.entries(draft.nutrients)) {
    const nutrient = nutrients.get(key);
    if (!text.trim() || !nutrient) continue;
    const value = parseNutrient(text, nutrient);
    if (value !== null) amounts[key] = value;
    else if (text.trim().endsWith('%') && !nutrient.daily_value) errors.nutrients[key] = `This has no Daily Value. Enter it in ${nutrient.unit}.`;
    else if (/iu$/i.test(text.trim())) errors.nutrients[key] = `Enter it in ${nutrient.unit}.`;
    else errors.nutrients[key] = 'Enter a number.';
  }
  if (amounts.energy === undefined && !errors.nutrients.energy) {
    if (draft.supplement) amounts.energy = 0;
    else errors.nutrients.energy = 'Enter the calories.';
  }

  const measures = draft.measures.filter((measure) => measure.label.trim() || measure.weight.trim());
  if (measures.some((measure) => !measure.label.trim() || !parseAmount(measure.weight))) {
    errors.measures = 'Give each measure a name and a weight.';
  }

  if (errors.name || errors.serving || errors.measures || Object.keys(errors.nutrients).length) return { input: null, errors };

  // Without a weight, 1 "gram" stands for one of whatever the serving is counted in
  const base_unit: BaseUnit = weight ? draft.weightUnit : 'serving';
  const total = weight ?? amount!;
  const unit = draft.servingUnit.trim();
  // "100 g" is in every food already
  const servings = unit === base_unit ? [] : [{ label: unit, grams: total / amount!, default_amount: amount! }];
  return {
    errors,
    input: {
      name: draft.name.trim(),
      brand: draft.brand.trim() || null,
      barcode: draft.barcode.trim() || null,
      base_unit,
      supplement: draft.supplement,
      nutrients: Object.fromEntries(Object.entries(amounts).map(([key, value]) => [key, (value / total) * 100])),
      servings: [
        ...servings,
        ...(weight ? measures.map((measure) => ({ label: measure.label.trim(), grams: parseAmount(measure.weight)! })) : []),
      ],
    },
  };
}

/**
 * The calories that protein, carbohydrate, and fat come to, if that's far from
 * what was entered. Usually one of the four has a typing mistake.
 */
export function caloriesDisagree({ energy, protein, carbs, fat, alcohol = 0 }: Nutrients): number | null {
  if (energy === undefined || protein === undefined || carbs === undefined || fat === undefined) return null;
  const expected = protein * 4 + carbs * 4 + fat * 9 + alcohol * 7;
  // Labels round, and fiber has fewer calories than other carbohydrate
  return Math.abs(expected - energy) > Math.max(30, energy * 0.3) ? expected : null;
}
