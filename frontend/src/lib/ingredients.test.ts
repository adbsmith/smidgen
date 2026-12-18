import { describe, expect, it } from 'vitest';

import { food } from '../test-data';
import type { MealieIngredient } from '../types';
import {
  asksWeight, gramsOf, missingIn, rowFor, rowFrom, rowFromMealie, stateOf, toInputs, totalOf, withFood, withUnit,
} from './ingredients';

const mealie = (changes: Partial<MealieIngredient>): MealieIngredient => ({
  name: 'rice', text: '2 cups rice', amount: 2, unit: 'cup', unit_grams: 158, food: food(), check: [], ...changes,
});
const pack = { label: 'pack', grams: null, default_amount: 1, custom: true };
const packed = food({ name: 'Curry paste', nutrients: { energy: 100 }, units: [pack, ...food().units] });

describe('an ingredient from Mealie', () => {
  it('counts when everything is known', () => {
    const row = rowFromMealie(mealie({}));
    expect(stateOf(row)).toBe('counted');
    expect(gramsOf(row)).toBe(316);
    expect(asksWeight(row)).toBe(false);
  });

  it('asks what a pack weighs, and counts after that', () => {
    const row = rowFromMealie(mealie({ food: packed, amount: 2, unit: 'pack', unit_grams: null, check: ['weight'] }));
    expect(stateOf(row)).toBe('needs weight');
    expect(asksWeight(row)).toBe(true);
    expect(gramsOf({ ...row, weight: '50' })).toBe(100);
  });

  it('is left out without a food or an amount', () => {
    expect(stateOf(rowFromMealie(mealie({ food: null, check: ['food'] })))).toBe('left out');
    expect(stateOf(rowFromMealie(mealie({ amount: 0, check: ['amount'] })))).toBe('left out');
  });
});

describe('picking another food', () => {
  it('keeps the amount and a similar unit', () => {
    const row = rowFromMealie(mealie({ unit: 'cup', check: ['food'] }));
    const brown = food({ name: 'Brown rice', units: [{ label: 'cup, cooked', grams: 195, default_amount: 1 }] });
    expect(withFood(row, brown)).toMatchObject({ amount: '2', unit: 'cup, cooked', check: [] });
  });

  it('keeps pounds and packs, which the new food doesn’t have', () => {
    const pound = { label: 'lb', grams: 453.592, default_amount: 1, custom: false };
    const row = rowFromMealie(mealie({ food: food({ units: [pound, ...food().units] }), amount: 1, unit: 'lb' }));
    expect(gramsOf(withFood(row, food()))).toBeCloseTo(453.59, 1);

    const packs = { ...rowFromMealie(mealie({ food: packed, unit: 'pack', amount: 1 })), weight: '60' };
    expect(gramsOf(withFood(packs, food()))).toBe(60);
  });

  it('uses the serving of a food that has no weight', () => {
    const granola = food({ base_unit: 'serving', units: [{ label: 'serving', grams: 1, default_amount: 1 }] });
    const packs = { ...rowFromMealie(mealie({ food: packed, unit: 'pack', amount: 3 })), weight: '60' };
    expect(withFood(packs, granola)).toMatchObject({ unit: 'serving', amount: '3', weight: '' });
  });
});

describe('a recipe’s total', () => {
  const rice = { ...rowFor(food()), unit: 'g', amount: '200' };
  const oil = { ...rowFor(food({ name: 'Oil', nutrients: { energy: 884, fat: 100 } })), unit: 'g', amount: '10' };

  it('adds up what’s counted', () => {
    const total = totalOf([rice, oil, { ...oil, amount: '' }]);
    expect(total.energy).toBeCloseTo(348.4);
    expect(total.fat).toBeCloseTo(10);
  });

  it('knows what has no data, but ignores a pinch of something', () => {
    expect(missingIn([rice, oil])).toEqual(new Set(['fat', 'carbs']));
    expect(missingIn([rice, { ...oil, amount: '1' }])).toEqual(new Set(['fat']));
  });

  it('is sent with the weight of each unit', () => {
    expect(toInputs([rice, { ...oil, amount: '' }])).toEqual([
      { food_id: rice.food!.id, amount: 200, unit: 'g', unit_grams: 1, original_text: null },
    ]);
  });
});

it('shows a saved recipe’s own units with their weight', () => {
  const row = rowFrom({
    food: food({ units: [{ ...pack, grams: 60 }, ...food().units] }), amount: 2, unit: 'pack', unit_grams: 60, original_text: '2 packs rice',
  });
  expect(row).toMatchObject({ amount: '2', unit: 'pack', weight: '60' });
  expect(withUnit(row, 'g')).toMatchObject({ unit: 'g', weight: '' });
});
