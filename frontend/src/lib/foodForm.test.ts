import { describe, expect, it } from 'vitest';

import { food, nutrients } from '../test-data';
import { caloriesDisagree, draftFrom, emptyFood, parseNutrient, readFood } from './foodForm';

describe('a food typed in from its label', () => {
  const cookies = emptyFood({
    name: ' Ginger cookies ', serving: '2 cookies (30 g)', nutrients: { energy: '140', fat: '6', iron: '10%', sodium: '' },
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
    const { input } = readFood({ ...cookies, serving: '2 cookies', measures: [{ label: 'box', weight: '200' }] }, nutrients);
    expect(input).toMatchObject({ base_unit: 'serving', servings: [{ label: 'cookies', grams: 1, default_amount: 2 }] });
    // Two cookies are 140 calories, so one is 70, and a hundred 7,000
    expect(input!.nutrients.energy).toBeCloseTo(7000);
  });

  it('says what’s missing', () => {
    const { input, errors } = readFood(
      emptyFood({ serving: '0 cookies (30 g)', nutrients: { fat: 'some', omega_3: '20%' }, measures: [{ label: 'box', weight: '' }] }),
      nutrients,
    );
    expect(input).toBeNull();
    expect(errors.name).toBe('Enter a name.');
    expect(errors.serving).toMatch(/how much/);
    expect(errors.measures).toMatch(/name and a weight/);
    expect(errors.nutrients).toEqual({
      energy: 'Enter the calories.', fat: 'Enter a number.', omega_3: 'This has no Daily Value. Enter it in g.',
    });
  });

  it('comes back the same when it’s changed later', () => {
    const { input } = readFood({ ...cookies, measures: [{ label: 'box', weight: '200' }] }, nutrients);
    const saved = food({
      ...input!, base_unit: 'g',
      units: [...input!.servings.map((serving) => ({ default_amount: 1, ...serving })), { label: 'g', grams: 1, default_amount: 100 }],
    });
    expect(draftFrom(saved)).toMatchObject({
      name: 'Ginger cookies', serving: '2 cookies (30 g)', nutrients: { energy: '140', fat: '6', iron: '1.8' }, measures: [{ label: 'box', weight: '200' }],
    });
  });
});

describe('a serving size with more than one unit', () => {
  const read = (serving: string) => readFood(emptyFood({ name: 'Milk', serving, nutrients: { energy: '150' } }), nutrients).input!;
  const saved = (serving: string) => {
    const input = read(serving);
    return food({ ...input, units: input.servings.map((unit) => ({ default_amount: 1, ...unit, own: true })) });
  };

  it('keeps each unit as a way to measure it', () => {
    expect(read('1 cup (240 mL / 228 g)')).toMatchObject({
      base_unit: 'g', servings: [{ label: 'cup', grams: 228, default_amount: 1 }, { label: 'ml', grams: 0.95 }],
    });
    expect(read('1 oz (28g/about 23 almonds)').servings).toEqual([
      { label: 'oz', grams: 28, default_amount: 1 }, { label: 'almonds', grams: 28 / 23 },
    ]);
    expect(read('12 fl oz (355 mL)')).toMatchObject({ base_unit: 'ml', servings: [{ label: 'fl oz', default_amount: 12 }] });
  });

  it('keeps a serving that’s a weight, unless it’s the 100 g that every food has', () => {
    expect(read('30 g').servings).toEqual([{ label: 'g', grams: 1, default_amount: 30 }]);
    expect(read('100 g').servings).toEqual([]);
    expect(read('').servings).toEqual([]);
  });

  it('comes back with all of its units, with the weight first as on labels', () => {
    expect(draftFrom(saved('1 cup (240 mL / 228 g)')).serving).toBe('1 cup (228 g / 240 ml)');
    expect(draftFrom(saved('1 oz (28 g / about 23 almonds)')).serving).toBe('1 oz (28 g / 23 almonds)');
    expect(draftFrom(saved('3 oz (85 g/about 1/2 cup)')).serving).toBe('3 oz (85 g / 1/2 cup)');
    expect(draftFrom(saved('30 g'))).toMatchObject({ serving: '30 g', nutrients: { energy: '150' } });
    expect(draftFrom(saved('1 packet (2 gummies)')).serving).toBe('1 packet (2 gummies)');
  });

  it('leaves a box it’s a fraction of for the other measures', () => {
    const input = readFood(emptyFood({ name: 'Oat bar', serving: '1 bar (40 g)', nutrients: { energy: '190' }, measures: [{ label: 'box', weight: '240' }] }), nutrients).input!;
    const bar = food({ ...input, units: input.servings.map((unit) => ({ default_amount: 1, ...unit, own: true })) });
    expect(draftFrom(bar)).toMatchObject({ serving: '1 bar (40 g)', measures: [{ label: 'box', weight: '240' }] });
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
