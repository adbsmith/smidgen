import type { BaseUnit, UnitOption } from '../types';
import { amountText, parseAmount, tidy } from './format';

/** A serving size the way a label prints it: "2/3 cup (55 g)" is 2/3 "cup", which weighs 55 g */
export interface ServingSize {
  amount: number;
  unit: string;
  /** What a serving weighs, or holds for a drink. Null if it doesn't say. */
  weight: number | null;
  weightUnit: 'g' | 'ml';
  /** The same serving in other units, which become ways to measure it: the 240 ml in "1 cup (240 ml / 228 g)" */
  others: { amount: number; unit: string }[];
  /** What's wrong with it, if anything. The rest is the best reading there is. */
  error?: string;
}

const GRAMS: Record<string, number> = { g: 1, kg: 1000, mg: 0.001, oz: 28.349523, lb: 453.59237 };
const MILLILITERS: Record<string, number> = { ml: 1, l: 1000, 'fl oz': 29.57353 };
const METRIC = ['g', 'kg', 'mg', 'ml', 'l'];
const VOLUMES = ['ml', 'l', 'fl oz', 'tsp', 'tbsp', 'cup', 'pint', 'quart', 'gallon'];

/** How people write units of weight and volume, and the app's name for each, as on the server */
const NAMES: Record<string, string> = Object.fromEntries(Object.entries({
  g: 'g gram grams gr', kg: 'kg kilogram kilograms kilo kilos', mg: 'mg milligram milligrams', oz: 'oz ounce ounces',
  lb: 'lb lbs pound pounds', ml: 'ml milliliter milliliters millilitre millilitres', l: 'l liter liters litre litres',
  tsp: 'tsp tsps teaspoon teaspoons', tbsp: 'tbsp tbsps tbs tablespoon tablespoons', cup: 'c cup cups',
  pint: 'pint pints pt', quart: 'quart quarts qt', gallon: 'gallon gallons gal',
}).flatMap(([unit, names]) => names.split(' ').map((name) => [name, unit])));

const FRACTION = '[½⅓⅔¼¾⅛⅜⅝⅞]';
// An amount, which can be "1 1/2", "2/3", "1½", "1.5", "1,5", or "1,000", and what it's in
const PART = new RegExp(
  String.raw`^(?:(?:about|approx\.?|approximately|around|~)\s*)?((?:\d+\s+)?\d+/\d+|\d*\s*${FRACTION}|\d+(?:[.,]\d+)*|\.\d+)?\s*(.*)$`, 'i',
);
// Brackets, and what else goes between one way of saying it and the next: "1 cup (240 ml / 228 g)". A comma only
// before another amount, since "1 cup, chopped" is a single unit.
const BETWEEN = new RegExp(
  String.raw`[()[\]{}=/;|]|\s+or\s+|(?<=[a-z.])\s*,\s*(?=(?:about\s+|approx\S*\s+|~\s*)?[\d.]|${FRACTION})`, 'i',
);

/** "Tbsp." is "tbsp", and "cups, chopped" is "cup, chopped". What isn't a unit of weight or volume stays as it was. */
function unitIn(text: string): string {
  const words = text.trim().replace(/[\s.,:;-]+$/, '');
  const fluid = /^(?:fl\.?\s*oz|fluid\s+ounces?)\b\.?/i.exec(words);
  if (fluid) return `fl oz${words.slice(fluid[0].length)}`;
  const first = /^[a-z]+/i.exec(words)?.[0] ?? '';
  const unit = NAMES[first.toLowerCase()];
  return unit ? unit + words.slice(first.length).replace(/^\./, '') : words;
}

/** The unit itself: "cup" for "cup, chopped" */
const headOf = (unit: string) => (/^fl oz\b/.test(unit) ? 'fl oz' : unit.split(/[\s,]/)[0]!);

/** Reads a serving size the way labels and people write it, with as many units as it has */
export function readServing(text: string): ServingSize {
  const reading: ServingSize = { amount: 1, unit: 'serving', weight: null, weightUnit: 'g', others: [] };
  const parts = text.trim().replace(/^(?:serv(?:ing)?\.?\s*size|per)\b\s*[:.-]?\s*/i, '')
    // The slash of a fraction doesn't go between two units
    .replace(/(\d)\s*\/\s*(?=\d)/g, '$1⁄').split(BETWEEN)
    .map((part) => part.replaceAll('⁄', '/').replace(/^[\s,:;-]+|[\s,:;-]+$/g, '')).filter(Boolean)
    .map((part) => {
      const [, number, unit] = PART.exec(part)!;
      return { text: part, amount: number ? parseAmount(number) : null, unit: unitIn(unit ?? '') };
    });
  // An empty box is one serving
  const [first, ...more] = parts;
  if (!first) return reading;
  if (!first.unit) return { ...reading, unit: '', error: 'Write what a serving is counted in, like 2\u00a0cookies or 1\u00a0cup.' };
  reading.unit = first.unit;
  // Without a number at all, it's one
  if (first.amount === 0 || (first.amount === null && /^[\d.]/.test(first.text))) reading.error = 'Enter how much a serving is, like 1 or 2.';
  else reading.amount = first.amount ?? 1;
  const wrong = more.find((part) => !part.amount || !part.unit);
  if (wrong) reading.error = `Write each amount with its unit, like 55\u00a0g. “${wrong.text}” doesn’t have one.`;

  const known = [{ amount: reading.amount, unit: first.unit }, ...more.filter((part) => part.amount && part.unit)] as ServingSize['others'];
  // What the label says a serving weighs, or a drink holds. Labels round other units to grams and milliliters.
  const pick = (units: Record<string, number>) => {
    const found = known.filter((part) => headOf(part.unit) in units);
    return found.find((part) => METRIC.includes(headOf(part.unit))) ?? found[0];
  };
  const weight = pick(GRAMS), volume = weight ? undefined : pick(MILLILITERS), size = weight ?? volume;
  if (size) {
    reading.weight = size.amount * (weight ? GRAMS : MILLILITERS)[headOf(size.unit)]!;
    reading.weightUnit = weight ? 'g' : 'ml';
  }
  // Another weight only says it again, and so does another amount of a drink
  const same = weight ? GRAMS : volume ? MILLILITERS : {};
  reading.others = known.slice(1).filter((part) => !(headOf(part.unit) in same));
  return reading;
}

/** An amount the way labels write it: 2/3, 1 1/2, 3/4, or 1.6 */
export function labelAmount(value: number): string {
  for (const parts of value < 10 ? [2, 3, 4, 8] : []) {
    const count = Math.round(value * parts);
    if (count % parts && Math.abs(value * parts - count) < 0.001) {
      return `${count > parts ? `${Math.floor(count / parts)} ` : ''}${count % parts}/${parts}`;
    }
  }
  return amountText(value);
}

/** What a serving is, without the brackets: "2/3 cup" */
export function servingName(text: string): string {
  const { amount, unit } = readServing(text);
  return unit ? `${labelAmount(amount)} ${unit}` : 'serving';
}

/** Whether a count can be written without losing any of it */
const exact = (count: number) => Math.abs(parseAmount(labelAmount(count))! - count) <= count * 1e-4;

/**
 * A food's serving size the way a label prints it, from its own measures:
 * the first is the serving, and what it weighs and how much it is in the
 * others go in brackets. Measures it's a fraction of, such as a box, are left
 * for the list of other measures. Also what a serving weighs, in the food's
 * base unit.
 */
export function writeServing(baseUnit: BaseUnit, own: UnitOption[]): { text: string; total: number; rest: UnitOption[] } {
  const [first, ...more] = own;
  const usual = first ?? { label: baseUnit, grams: 1, default_amount: baseUnit === 'serving' ? 1 : 100 };
  const total = usual.grams! * usual.default_amount;
  const brackets = baseUnit !== 'serving' && usual.label !== baseUnit ? [`${tidy(total)} ${baseUnit}`] : [];
  const rest: UnitOption[] = [];
  for (const unit of more) {
    const count = unit.grams ? total / unit.grams : 0;
    // Half a cup says something, and a tenth of a loaf doesn't. A unit with brackets of its own couldn't be read back.
    const fits = count > 0 && (count >= 1 || VOLUMES.includes(headOf(unit.label))) && exact(count) && !BETWEEN.test(unit.label);
    if (fits) brackets.push(`${labelAmount(count)} ${unit.label}`);
    else rest.push(unit);
  }
  const text = `${labelAmount(usual.default_amount)} ${usual.label}${brackets.length ? ` (${brackets.join(' / ')})` : ''}`;
  return { text, total, rest };
}
