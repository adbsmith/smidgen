import { describe, expect, it } from 'vitest';

import { food, nutrients } from '../test-data';
import type { LabelReading } from '../types';
import { draftFrom, emptyFood } from './foodForm';
import { atTheThickLine, fillIn, missingOnline, toCheck } from './label';

const reading = (amounts: Record<string, string>, changes: Partial<LabelReading> = {}): LabelReading => ({
  supplement: false, serving: null, measures: [], order: Object.keys(amounts),
  nutrients: Object.entries(amounts).map(([key, text]) => ({ key, text, sure: true, why: null, where: [[[0, 0, 9, 0, 2]]] })),
  ...changes,
});
const bars: LabelReading['serving'] = { amount: '2', unit: 'bars', weight: 42, weight_unit: 'g', sure: true, where: [] };

describe('filling in a label', () => {
  it('starts with nothing', () => {
    const draft = fillIn(emptyFood({ barcode: '123' }), reading({ energy: '190', iron: '15%' }, { serving: bars }), nutrients);
    expect(draft).toMatchObject({
      barcode: '123', serving: '2 bars (42 g)', nutrients: { energy: '190', iron: '15%' },
    });
  });

  it('keeps what the label doesn’t say, for a serving of the label’s size', () => {
    const online = food({
      name: 'Oat bars', nutrients: { energy: 452, carbs: 69, omega_3: 2 },
      units: [{ label: 'serving', grams: 100, default_amount: 1 }, { label: 'g', grams: 1, default_amount: 100 }],
    });
    const draft = fillIn(draftFrom(online), reading({ energy: '190', sodium: '140' }, { serving: bars }), nutrients);
    expect(draft).toMatchObject({ name: 'Oat bars', serving: '2 bars (42 g)', nutrients: { energy: '190', sodium: '140', carbs: '28.98', omega_3: '0.84' } });
  });

  it('adds to what an earlier photo showed', () => {
    const first = fillIn(emptyFood(), reading({ energy: '190', iron: '1' }, { serving: bars }), nutrients);
    const second = fillIn(first, reading({ iron: '1.4', sodium: '140' }, { supplement: true }), nutrients);
    expect(second).toMatchObject({ serving: '2 bars (42 g)', supplement: true, nutrients: { energy: '190', iron: '1.4', sodium: '140' } });
  });

  it('keeps the weight from before when a photo doesn’t show it', () => {
    const first = fillIn(emptyFood(), reading({ energy: '190' }, { serving: bars }), nutrients);
    const second = fillIn(first, reading({}, { serving: { ...bars, amount: '1', unit: 'bar', weight: null, weight_unit: null } }), nutrients);
    expect(second.serving).toBe('1 bar (42 g)');
  });

  it('keeps the size of a serving when the amounts are for 100 grams', () => {
    const per100: LabelReading['serving'] = { amount: '100', unit: 'g', weight: 100, weight_unit: 'g', sure: true, where: [] };
    const measures = [{ label: 'serving (2 biscuits)', weight: 25 }];
    const label = reading({ energy: '435' }, { serving: per100, measures });
    const draft = fillIn(fillIn(emptyFood(), label, nutrients), label, nutrients);
    expect(draft).toMatchObject({ serving: '100 g', measures: [{ label: 'serving (2 biscuits)', weight: '25' }] });
  });
});

describe('what to check after a photo', () => {
  const order = ['energy', 'fat', 'carbs', 'sodium', 'iron', 'potassium'];
  const label = (keys: string[]) => reading({}, { order: keys });

  it('is in the order of the label', () => {
    expect(toCheck([], label(order), emptyFood())).toEqual(order);
    expect(atTheThickLine(order)).toEqual([['energy', 'fat', 'carbs', 'sodium'], ['iron', 'potassium']]);
    expect(atTheThickLine(['energy', 'fat'])).toEqual([['energy', 'fat'], []]);
  });

  it('includes what was filled in before', () => {
    const draft = emptyFood({ nutrients: { vitamin_c: '9', saturated_fat: '1', fiber: ' ', iron: '2' } });
    expect(toCheck([], label(order), draft)).toEqual(['energy', 'fat', 'saturated_fat', 'carbs', 'sodium', 'iron', 'potassium', 'vitamin_c']);
  });

  it('goes on with another photo of the same label', () => {
    expect(toCheck(['vitamin_a', 'vitamin_c'], label(['calcium', 'zinc']), emptyFood())).toEqual(['vitamin_a', 'vitamin_c', 'calcium', 'zinc']);
    expect(toCheck(['vitamin_a', 'iron', 'calcium'], label(['vitamin_a', 'vitamin_c', 'calcium', 'zinc']), emptyFood()))
      .toEqual(['vitamin_a', 'iron', 'vitamin_c', 'calcium', 'zinc']);
  });
});

it('knows what a scanned product should have, but doesn’t', () => {
  const known = { energy: 1, fat: 1, saturated_fat: 1, trans_fat: 0, cholesterol: 0, sodium: 1, carbs: 1, fiber: 1, sugars: 1, added_sugars: 0, protein: 1 };
  expect(missingOnline(food({ source: 'openfoodfacts', nutrients: known }))).toEqual(['vitamin_d', 'calcium', 'iron', 'potassium']);
  expect(missingOnline(food({ source: 'custom', nutrients: known }))).toEqual([]);
  expect(missingOnline(food({ source: 'openfoodfacts', nutrients: known, supplement: true }))).toEqual([]);
  expect(missingOnline(food({ source: 'openfoodfacts', nutrients: known, checked: true }))).toEqual([]);
});
