import type { Food, Ingredient, IngredientInput, MealieIngredient, Nutrients, UnitOption } from '../types';
import { amountText, parseAmount, scale, usualServing } from './format';
import { addUp } from './nutrients';

/** An ingredient while it's being edited, with its amount the way it's typed */
export interface Row {
  id: number;
  food: Food | null;
  amount: string;
  unit: string;
  /** The weight of one unit, for units the food itself has no weight for */
  weight: string;
  /** The line in the original recipe */
  text: string | null;
  /** What Mealie calls it, so the food picked for it can be suggested next time */
  name: string | null;
  /** What someone should look at before saving */
  check: ('food' | 'weight' | 'amount')[];
}

let lastId = 0;
const newId = () => ++lastId;

const weightField = (grams: number | null) => (grams ? String(Number(grams.toPrecision(4))) : '');

export function rowFor(food: Food): Row {
  const { amount, unit } = usualServing(food);
  return {
    id: newId(), food, amount: amountText(amount), unit: unit.label, weight: '', text: null, name: null, check: [],
  };
}

export const rowFrom = ({ food, amount, unit, unit_grams, original_text }: Ingredient): Row => ({
  id: newId(), food, amount: amountText(amount), unit, text: original_text, name: null, check: [],
  weight: food.units.find((option) => option.label === unit)?.custom ? weightField(unit_grams) : '',
});

export const rowFromMealie = ({ food, amount, unit, unit_grams, text, name, check }: MealieIngredient): Row => {
  const option = food?.units.find((candidate) => candidate.label === unit);
  return {
    id: newId(), food, text, name, check, amount: amount ? amountText(amount) : '', unit: unit ?? '',
    weight: option?.custom || check.includes('weight') ? weightField(unit_grams) : '',
  };
};

/** These weigh the same whatever the food is */
const WEIGHTS = ['lb', 'kg', 'mg'];

/** "cup" for "cup, chopped". Null for "3 oz", which isn't a unit on its own. */
const measureIn = (label: string) => /^[a-z]+/i.exec(label)?.[0] ?? null;

/** The same line with another food. Keeps the amount where that still makes sense. */
export function withFood(row: Row, food: Food): Row {
  const check = row.check.filter((item) => item === 'amount');
  const measure = measureIn(row.unit);
  const same = food.units.find((option) => option.label === row.unit)
    ?? food.units.find((option) => measure && measureIn(option.label) === measure);
  if (same) return { ...row, food, check, unit: same.label, weight: '' };

  // A pound is a pound, and "pack" isn't any food's own unit, so both carry over
  const old = unitOf(row);
  if (old && (old.custom || WEIGHTS.includes(old.label)) && food.base_unit !== 'serving') {
    return { ...row, food: { ...food, units: [old, ...food.units] }, check };
  }
  const { amount, unit } = usualServing(food);
  return { ...row, food, check, weight: '', amount: row.text ? row.amount : amountText(amount), unit: unit.label };
}

export function withUnit(row: Row, label: string): Row {
  const unit = row.food?.units.find((option) => option.label === label);
  return {
    ...row, unit: label, weight: unit?.custom ? weightField(unit.grams) : '',
    check: row.check.filter((item) => item !== 'weight'),
  };
}

export const unitOf = (row: Row): UnitOption | undefined => row.food?.units.find((option) => option.label === row.unit);

/** Whether to ask what one unit weighs */
export const asksWeight = (row: Row) => {
  const unit = unitOf(row);
  return !!unit && (!!unit.custom || unit.grams === null || row.check.includes('weight') || row.weight !== '');
};

const unitGrams = (row: Row): number | null => (asksWeight(row) ? parseAmount(row.weight) : unitOf(row)?.grams) || null;

/** An ingredient's weight, or null if there's something missing */
export function gramsOf(row: Row): number | null {
  const amount = parseAmount(row.amount);
  const grams = unitGrams(row);
  return amount && grams ? amount * grams : null;
}

export type RowState = 'counted' | 'left out' | 'needs weight';

export function stateOf(row: Row): RowState {
  if (!row.food || !parseAmount(row.amount)) return 'left out';
  return unitGrams(row) ? 'counted' : 'needs weight';
}

const counted = (rows: Row[]) => rows.filter((row) => stateOf(row) === 'counted') as (Row & { food: Food })[];

/** What all the ingredients come to */
export const totalOf = (rows: Row[]): Nutrients =>
  addUp(counted(rows).map((row) => scale(row.food.nutrients, gramsOf(row)!)));

/** The nutrients that some ingredient has no data for. Very small ones don't count, as on the server. */
export function missingIn(rows: Row[]): Set<string> {
  const used = counted(rows);
  const total = used.reduce((sum, row) => sum + gramsOf(row)!, 0);
  const keys = new Set(used.flatMap((row) => Object.keys(row.food.nutrients)));
  const missing = new Set<string>();
  for (const row of used) {
    if (gramsOf(row)! / total < 0.02 && row.food.base_unit !== 'serving') continue;
    for (const key of keys) if (!(key in row.food.nutrients)) missing.add(key);
    row.food.incomplete.forEach((key) => missing.add(key));
  }
  return missing;
}

export const toInputs = (rows: Row[]): IngredientInput[] =>
  counted(rows).map((row) => ({
    food_id: row.food.id,
    amount: parseAmount(row.amount)!,
    unit: row.unit,
    // Only used if the unit isn't one of the food's own
    unit_grams: unitGrams(row)!,
    original_text: row.text,
  }));
