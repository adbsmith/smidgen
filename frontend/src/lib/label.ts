import type { Food, LabelReading, Nutrient } from '../types';
import { parseNutrient, type FoodDraft } from './foodForm';
import { tidy } from './format';
import { LABEL_SECTIONS } from './nutrients';
import { readServing, type ServingSize } from './serving';

/** What's on every US label, above and below its thick line */
export const ON_THE_LABEL = [
  ['energy', 'fat', 'saturated_fat', 'trans_fat', 'cholesterol', 'sodium', 'carbs', 'fiber', 'sugars', 'added_sugars', 'protein'],
  ['vitamin_d', 'calcium', 'iron', 'potassium'],
] as const;

export const ON_A_SUPPLEMENT = [
  [
    'vitamin_a', 'vitamin_c', 'vitamin_d', 'vitamin_e', 'vitamin_k', 'thiamin', 'riboflavin', 'niacin', 'vitamin_b6',
    'folate', 'vitamin_b12', 'biotin', 'pantothenic_acid', 'choline',
  ],
  [
    'calcium', 'iron', 'phosphorus', 'iodine', 'magnesium', 'zinc', 'selenium', 'copper', 'manganese', 'chromium',
    'molybdenum', 'sodium', 'potassium', 'epa_dha',
  ],
] as const;

const [MAIN, ...MORE] = LABEL_SECTIONS.map(({ keys }) => keys) as [string[], ...string[][]];
const VITAMINS_AND_MINERALS = new Set(MORE.slice(0, 2).flat());
/** Everything, with the few vitamins and minerals that every US label has before the others */
const EVERYTHING = [...new Set(['energy', ...MAIN, ...ON_THE_LABEL[1], ...MORE.flat()])];

/**
 * What to go through after a photo of a label, in its order. What else is
 * filled in stays, and so does what was on earlier photos.
 */
export function toCheck(earlier: readonly string[], { order }: LabelReading, draft: FoodDraft): string[] {
  const both = order.some((key) => earlier.includes(key)) ? weave(order, earlier) : [...earlier, ...order];
  return weave(both, EVERYTHING.filter((key) => both.includes(key) || draft.nutrients[key]?.trim()));
}

/** Puts what's only in a second list into the first one, after what it comes after there */
function weave(first: readonly string[], second: readonly string[]): string[] {
  const result = [...first];
  let at = result.findIndex((key) => second.includes(key));
  if (at < 0) at = result.length;
  for (const key of second) {
    const known = result.indexOf(key);
    if (known < 0) result.splice(at, 0, key);
    at = (known < 0 ? at : known) + 1;
  }
  return result;
}

/** What's above and below the thick line on the label of a food, which is where the vitamins and minerals start */
export function atTheThickLine(keys: readonly string[]): [string[], string[]] {
  const start = keys.findIndex((key) => VITAMINS_AND_MINERALS.has(key));
  return start < 0 ? [[...keys], []] : [keys.slice(0, start), keys.slice(start)];
}

/** What a scanned product has no data for, although its label says it. Once someone has checked that, it's fine. */
export function missingOnline(food: Food): string[] {
  if (food.supplement || food.checked || (food.source !== 'openfoodfacts' && food.source !== 'usda_branded')) return [];
  return ON_THE_LABEL.flat().filter((key) => food.nutrients[key] === undefined);
}

/** The serving size on a label, written the same way. Without a weight on the photo, the one from before stays. */
function servingOf({ amount, unit, weight, weight_unit }: NonNullable<LabelReading['serving']>, before: ServingSize): string {
  const [size, sizeUnit] = weight && weight_unit ? [weight, weight_unit] : [before.weight, before.weightUnit];
  return `${amount} ${unit}${size && unit !== sizeUnit ? ` (${tidy(size)} ${sizeUnit})` : ''}`;
}

/** Puts what a label says in the form. What it doesn't say stays the way it was. */
export function fillIn(draft: FoodDraft, label: LabelReading, nutrients: Map<string, Nutrient>): FoodDraft {
  const { serving, measures, supplement } = label;
  // Amounts are in one serving, so the ones that stay have to follow if a serving on the label is larger or smaller
  const before = readServing(draft.serving), now = serving?.weight, unit = serving?.weight_unit;
  const factor = before.weight && now && before.weightUnit === unit ? now / before.weight : 1;
  const kept = Object.entries(draft.nutrients).map(([key, text]) => {
    const amount = factor === 1 ? null : parseNutrient(text, nutrients.get(key)!);
    return [key, amount === null ? text : tidy(amount * factor)] as const;
  });
  return {
    ...draft,
    supplement: draft.supplement || supplement,
    ...(serving && { serving: servingOf(serving, before) }),
    measures: [
      ...draft.measures,
      ...measures.filter(({ label: name }) => !draft.measures.some((measure) => measure.label === name))
        .map(({ label: name, weight }) => ({ label: name, weight: tidy(weight) })),
    ],
    nutrients: { ...Object.fromEntries(kept), ...Object.fromEntries(label.nutrients.map(({ key, text }) => [key, text])) },
  };
}
