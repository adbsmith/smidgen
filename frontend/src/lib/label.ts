import type { Food, LabelReading, Nutrient } from '../types';
import { parseNutrient, tidy, type FoodDraft } from './foodForm';
import { parseAmount } from './format';
import { LABEL_SECTIONS } from './nutrients';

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

/**
 * The fields to show right away, above and below the label's thick line. With
 * a photo, whatever else is on it comes along, and a supplement only has
 * what's on it.
 */
export function fieldsFor(supplement: boolean, onPhoto: Set<string> | null): [readonly string[], readonly string[]] {
  const [top, bottom] = supplement ? ON_A_SUPPLEMENT : ON_THE_LABEL;
  if (!onPhoto) return [top, bottom];
  const [main, vitamins, minerals, ...others] = LABEL_SECTIONS.map(({ keys }) => keys);
  const pick = (keys: string[], always: readonly string[] = []) => keys.filter((key) => onPhoto.has(key) || always.includes(key));
  if (supplement) return [pick(['energy', ...main!, ...vitamins!]), pick([...minerals!, ...others.flat()])];
  return [
    pick(['energy', ...main!], top),
    [...bottom, ...pick([...vitamins!, ...minerals!, ...others.flat()]).filter((key) => !bottom.includes(key as never))],
  ];
}

/** What a scanned product has no data for, although its label says it. Once someone has checked that, it's fine. */
export function missingOnline(food: Food): string[] {
  if (food.supplement || food.checked || (food.source !== 'openfoodfacts' && food.source !== 'usda_branded')) return [];
  return ON_THE_LABEL.flat().filter((key) => food.nutrients[key] === undefined);
}

/** Puts what a label says in the form. What it doesn't say stays the way it was. */
export function fillIn(draft: FoodDraft, label: LabelReading, nutrients: Map<string, Nutrient>): FoodDraft {
  const { serving, measures, supplement } = label;
  // Amounts are in one serving, so the ones that stay have to follow if a serving on the label is larger or smaller
  const before = parseAmount(draft.weight), now = serving?.weight, unit = serving?.weight_unit;
  const factor = before && now && draft.weightUnit === unit ? now / before : 1;
  const kept = Object.entries(draft.nutrients).map(([key, text]) => {
    const amount = factor === 1 ? null : parseNutrient(text, nutrients.get(key)!);
    return [key, amount === null ? text : tidy(amount * factor)] as const;
  });
  return {
    ...draft,
    supplement: draft.supplement || supplement,
    ...(serving && { servingAmount: serving.amount, servingUnit: serving.unit }),
    ...(now && unit && { weight: tidy(now), weightUnit: unit }),
    measures: [
      ...draft.measures,
      ...measures.filter(({ label: name }) => !draft.measures.some((measure) => measure.label === name))
        .map(({ label: name, weight }) => ({ label: name, weight: tidy(weight) })),
    ],
    nutrients: { ...Object.fromEntries(kept), ...Object.fromEntries(label.nutrients.map(({ key, text }) => [key, text])) },
  };
}
