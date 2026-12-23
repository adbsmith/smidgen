import { describe, expect, it } from 'vitest';

import { food, nutrients } from '../test-data';
import type { FoodInput } from '../types';
import { caloriesDisagree, draftFrom, emptyFood, parseNutrient, readFood } from './foodForm';

describe('a food typed in from its label', () => {
  const cookies = emptyFood({
    name: ' Ginger cookies ', servingAmount: '2', servingUnit: 'cookies', weight: '30',
    nutrients: { energy: '140', fat: '6', iron: '10%', sodium: '' },
  });

  it('is kept per 100 grams, with a serving of one cookie', () => {
    const { input } = readFood(cookies, nutrients);
    expect(input).toMatchObject({
      name: 'Ginger cookies', brand: null, barcode: null, base_unit: 'g',
      servings: [{ label: 'cookies', grams: 15, default_amount: 2 }],
    });
    expect(input!.nutrients.energy).toBeCloseTo(466.67, 1);
    // 10% of the Daily Value, 18 mg, in 30 g
    expect(input!.nutrients.iron).toBeCloseTo(6);
    expect(input!.nutrients).not.toHaveProperty('sodium');
  });

  it('can do without a weight', () => {
    const { input } = readFood({ ...cookies, weight: '' }, nutrients);
    expect(input).toMatchObject({ base_unit: 'serving', servings: [{ label: 'cookies', grams: 1, default_amount: 2 }] });
    // Two cookies are 140 calories, so one is 70, and a hundred 7,000
    expect(input!.nutrients.energy).toBeCloseTo(7000);
    // But not with other serving sizes, which can only be worked out from it
    const { errors } = readFood({ ...cookies, weight: '', measures: [{ amount: '1', label: 'box', weight: '200' }] }, nutrients);
    expect(errors.weight).toBe('Enter what this serving weighs too, or remove the other serving sizes.');
  });

  it('says what’s missing', () => {
    const { input, errors } = readFood(
      emptyFood({ servingAmount: '', nutrients: { fat: 'some', omega_3: '20%' }, weight: '30', measures: [{ amount: '1', label: 'box', weight: '' }] }),
      nutrients,
    );
    expect(input).toBeNull();
    expect(errors.name).toBe('Enter a name.');
    expect(errors.serving).toMatch(/how much/);
    expect(errors.measures).toBe('Give each serving size a name and a weight, like 1 slice, 28 g.');
    expect(errors.nutrients).toEqual({
      energy: 'Enter the calories.', fat: 'Enter a number.', omega_3: 'This has no Daily Value. Enter it in g.',
    });
  });

  it('comes back the same when it’s changed later', () => {
    const { input } = readFood({ ...cookies, measures: [{ amount: '1', label: 'box', weight: '200' }] }, nutrients);
    const saved = food({
      ...input!, base_unit: 'g',
      units: [...input!.servings.map((serving) => ({ default_amount: 1, ...serving })), { label: 'g', grams: 1, default_amount: 100 }],
    });
    expect(draftFrom(saved)).toMatchObject({
      name: 'Ginger cookies', servingAmount: '2', servingUnit: 'cookies', weight: '30', weightUnit: 'g',
      nutrients: { energy: '140', fat: '6', iron: '1.8' }, measures: [{ amount: '1', label: 'box', weight: '200' }],
    });
  });
});

describe('more than one serving size', () => {
  const almonds = emptyFood({
    name: 'Almonds', servingAmount: '1', servingUnit: 'oz', weight: '28', nutrients: { energy: '164' },
    measures: [{ amount: '23', label: 'almonds', weight: '28' }, { amount: '', label: 'bag', weight: '454' }],
  });
  // What the server sends back: the food's own serving sizes, and then the units that are worked out or that every food has
  const saved = (input: FoodInput) => food({
    ...input, units: [
      ...input.servings.map((serving) => ({ default_amount: 1, ...serving, own: true })),
      { label: 'g', grams: 1, default_amount: 100, own: false }, { label: 'lb', grams: 453.6, default_amount: 1, own: false },
    ],
  });

  it('keeps each one, with how many of it there are', () => {
    const { input } = readFood(almonds, nutrients);
    expect(input!.servings).toEqual([
      { label: 'oz', grams: 28, default_amount: 1 }, { label: 'almonds', grams: 28 / 23, default_amount: 23 },
      { label: 'bag', grams: 454, default_amount: 1 },
    ]);
    expect(draftFrom(saved(input!))).toMatchObject({
      servingAmount: '1', servingUnit: 'oz', weight: '28', nutrients: { energy: '164' },
      measures: [{ amount: '23', label: 'almonds', weight: '28' }, { amount: '1', label: 'bag', weight: '454' }],
    });
  });

  it('keeps a serving that’s a weight, unless it’s the 100 g that every food has', () => {
    const read = (servingAmount: string, servingUnit: string) =>
      readFood(emptyFood({ name: 'Crisps', servingAmount, servingUnit, nutrients: { energy: '160' } }), nutrients).input!;
    expect(read('30', 'g')).toMatchObject({ base_unit: 'g', servings: [{ label: 'g', grams: 1, default_amount: 30 }] });
    expect(read('100', 'ml')).toMatchObject({ base_unit: 'ml', servings: [] });
    expect(draftFrom(saved(read('30', 'g')))).toMatchObject({ servingAmount: '30', servingUnit: 'g', weight: '30', nutrients: { energy: '160' } });
  });
});

it('reads percentages of the Daily Value', () => {
  expect(parseNutrient('25%', { key: 'calcium', daily_value: 1300 })).toBe(325);
  expect(parseNutrient('25 %', { key: 'calcium', daily_value: 1300 })).toBe(325);
  expect(parseNutrient('25%', { key: 'omega_3', daily_value: null })).toBeNull();
  expect(parseNutrient('12', { key: 'omega_3', daily_value: null })).toBe(12);
});

it('reads the units that vitamin bottles still have', () => {
  expect(parseNutrient('2,000 IU', { key: 'vitamin_d', daily_value: 20 })).toBe(50);
  expect(parseNutrient('5000iu', { key: 'vitamin_a', daily_value: 900 })).toBe(1500);
  // How much this comes to depends on what it's made of
  expect(parseNutrient('400 IU', { key: 'vitamin_e', daily_value: 15 })).toBeNull();
});

it('notices calories that don’t fit the rest', () => {
  expect(caloriesDisagree({ energy: 140, protein: 2, carbs: 19, fat: 6 })).toBeNull();
  expect(caloriesDisagree({ energy: 14, protein: 2, carbs: 19, fat: 6 })).toBe(138);
  // Wine: nearly all of it comes from alcohol
  expect(caloriesDisagree({ energy: 125, protein: 0, carbs: 4, fat: 0, alcohol: 15.6 })).toBeNull();
  expect(caloriesDisagree({ energy: 140 })).toBeNull();
});
