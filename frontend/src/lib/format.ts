import type { BaseUnit, Meal, Nutrient, Nutrients, UnitOption, UnitSystem } from '../types';

const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const upToTwo = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });

/** A number with about three digits that matter: 1,430, 48, 9.5, 0.82 */
export function short(value: number): string {
  const size = Math.abs(value);
  const decimals = size >= 10 ? 0 : size >= 1 ? 1 : 2;
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: decimals }).format(value);
}

export const round = (value: number) => whole.format(value);

/** An amount someone typed or picked: 1.5, 0.33, or 2/3, which a decimal can't say exactly */
export function amountText(value: number): string {
  const thirds = Math.round(value * 3), part = thirds % 3;
  if (value > 10 || !part || Math.abs(value * 3 - thirds) > 0.001) return upToTwo.format(value);
  return `${thirds > 3 ? `${Math.floor(thirds / 3)} ` : ''}${part}/3`;
}

export function nutrientText(value: number, unit: Nutrient['unit']): string {
  return unit === 'kcal' ? round(value) : `${short(value)} ${unit}`;
}

/** Where an amount came from: "5 µg from food, 50 µg from supplements" */
export function originText(total: number, fromSupplements: number, unit: Nutrient['unit']): string {
  const food = total - fromSupplements;
  if (food < total / 200) return 'All from supplements';
  return `${nutrientText(food, unit)} from food, ${nutrientText(fromSupplements, unit)} from supplements`;
}

const FRACTIONS: Record<string, number> = {
  '½': 1 / 2, '⅓': 1 / 3, '⅔': 2 / 3, '¼': 1 / 4, '¾': 3 / 4, '⅛': 1 / 8, '⅜': 3 / 8, '⅝': 5 / 8, '⅞': 7 / 8,
};

/** The unit a food's amounts are kept in, from the units it can be logged in: the one that is one of itself */
function baseOf(units: UnitOption[]): string | undefined {
  const base = (unit: UnitOption) => unit.grams === 1 && ['g', 'ml', 'serving'].includes(unit.label);
  return (units.find((unit) => !unit.own && base(unit)) ?? units.find(base))?.label;
}

/** Each unit with what one weighs, as labels write it: "slice (28 g)". Not grams themselves, or for a food without a weight. */
export function unitNames(units: UnitOption[]): string[] {
  const base = baseOf(units);
  return units.map(({ label, grams }) =>
    (base === 'g' || base === 'ml') && label !== base && grams ? `${label} (${short(grams)} ${base})` : label);
}

/** Read an amount the way people write them: "1.5", "1/2", "1 1/2", "1½", "1,5". Null if it isn't one. */
export function parseAmount(text: string): number | null {
  let rest = text.trim();
  let total = 0;
  const symbol = rest.at(-1);
  if (symbol && symbol in FRACTIONS) {
    total = FRACTIONS[symbol]!;
    rest = rest.slice(0, -1).trim();
    if (!rest) return total;
  }
  const fraction = /^(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)$/.exec(rest);
  if (fraction && Number(fraction[3])) {
    return total + Number(fraction[1] ?? 0) + Number(fraction[2]) / Number(fraction[3]);
  }
  // A comma followed by three digits separates thousands; otherwise it's a decimal comma
  const plain = /^\d{1,3}(,\d{3})+(\.\d+)?$/.test(rest) ? rest.replaceAll(',', '') : rest.replace(',', '.');
  if (!/^(\d+\.?\d*|\.\d+)$/.test(plain)) return null;
  return total + Number(plain);
}

/** The nutrients in an amount of food, from its nutrients per 100 */
export function scale(nutrients: Nutrients, grams: number): Nutrients {
  return Object.fromEntries(Object.entries(nutrients).map(([key, value]) => [key, (value * grams) / 100]));
}

const PLURALS: Record<string, string> = {
  serving: 'servings', slice: 'slices', cup: 'cups', piece: 'pieces', can: 'cans', container: 'containers', bar: 'bars',
  capsule: 'capsules', softgel: 'softgels', tablet: 'tablets', caplet: 'caplets', pill: 'pills', gummy: 'gummies',
  scoop: 'scoops', packet: 'packets',
};

/** An amount with its unit: "2 slices", "1.5 cups, chopped" */
export function servingText(amount: number, unit: string): string {
  // Some units are an amount already, and "1 3 oz" would look like 13
  if (/^\d/.test(unit)) return amount === 1 ? unit : `${amountText(amount)} × ${unit}`;
  // "Cup, chopped" turns into "cups, chopped". Most others are fine as they are.
  return `${amountText(amount)} ${amount > 1 ? unit.replace(/^[a-z]+/, (word) => PLURALS[word] ?? word) : unit}`;
}

/** How the calories compare with the target. Only a day that isn't over has any left. */
export function caloriesLeft(calories: number, target: number, over = false): string {
  const left = Math.round(target) - Math.round(calories);
  if (left < 0) return `${round(-left)} more than ${round(target)}`;
  return over ? `${round(left)} less than ${round(target)}` : `${round(left)} left of ${round(target)}`;
}

/** "iron", "iron and zinc", or "iron, zinc, and fiber" */
export function listText(items: string[], between = ',', last = 'and'): string {
  if (items.length < 3 && between === ',') return items.join(` ${last} `);
  return items.map((item, index) => (index && index === items.length - 1 ? `${last} ${item}` : item)).join(`${between} `);
}

/** A nutrient's name inside a sentence: "vitamin A", "folate", or "omega-3 (ALA)" */
export function nutrientInText(name: string): string {
  const [, acid] = /^(.*) \(.*omega-3\)$/.exec(name) ?? [];
  if (acid) return `omega-3 (${acid})`;
  const short = name.replace(/ \(.*\)$/, '');
  return short[0]!.toLowerCase() + short.slice(1);
}

export const mealName = (meal: Meal) => meal[0]!.toUpperCase() + meal.slice(1);

/** "1 food", "3 foods" */
export const count = (n: number, one: string, many = `${one}s`) => `${round(n)} ${n === 1 ? one : many}`;

/** A food's usual serving: its first measure, or 100 g */
export function usualServing(food: { units: UnitOption[] }): { amount: number; unit: UnitOption } {
  const unit = food.units[0]!;
  return { amount: unit.default_amount, unit };
}

export function weightText(amount: number, baseUnit: BaseUnit): string {
  return baseUnit === 'serving' ? '' : `${short(amount)} ${baseUnit}`;
}

// --- Body measurements ---

const KG_PER_LB = 0.45359237;
const CM_PER_INCH = 2.54;

export const toPounds = (kg: number) => kg / KG_PER_LB;
export const fromPounds = (lb: number) => lb * KG_PER_LB;
export const toFeet = (cm: number) => {
  const inches = Math.round(cm / CM_PER_INCH);
  return { feet: Math.floor(inches / 12), inches: inches % 12 };
};
export const fromFeet = (feet: number, inches: number) => (feet * 12 + inches) * CM_PER_INCH;

export function bodyWeightText(kg: number, units: UnitSystem): string {
  return units === 'us' ? `${toPounds(kg).toFixed(1)} lb` : `${kg.toFixed(1)} kg`;
}

export function distanceText(meters: number, units: UnitSystem): string {
  return units === 'us' ? `${short(meters / 1609.344)} mi` : `${short(meters / 1000)} km`;
}

/** Whether something typed is more than the name of a food: several of them, or one with an amount */
export function soundsLikeMeal(text: string): boolean {
  const words = text.trim().split(/\s+/).length;
  const several = /[,;]\s*\S|\s(?:and|with|plus|&|\+)\s+\S/i.test(text);
  const amount = /^(?:\d|½|¼|¾|(?:an?|one|two|three|four|five|six|half|some|i|i’ve|i've|for)\s)/i.test(text);
  return words > 5 || (words > 1 && (several || amount));
}
