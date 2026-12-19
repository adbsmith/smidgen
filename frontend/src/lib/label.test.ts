import { describe, expect, it } from 'vitest';

import { food, nutrients } from '../test-data';
import type { LabelReading } from '../types';
import { draftFrom, emptyFood } from './foodForm';
import { fieldsFor, fillIn, missingOnline } from './label';

const reading = (amounts: Record<string, string>, changes: Partial<LabelReading> = {}): LabelReading => ({
  supplement: false, serving: null, measures: [],
  nutrients: Object.entries(amounts).map(([key, text]) => ({ key, text, sure: true, without_fiber: null, where: [0, 0, 9, 0, 2] })),
  ...changes,
});
const bars: LabelReading['serving'] = { amount: '2', unit: 'bars', weight: 42, weight_unit: 'g', sure: true, where: null };

describe('filling in a label', () => {
  it('starts with nothing', () => {
    const draft = fillIn(emptyFood({ barcode: '123' }), reading({ energy: '190', iron: '15%' }, { serving: bars }), nutrients);
    expect(draft).toMatchObject({
      barcode: '123', servingAmount: '2', servingUnit: 'bars', weight: '42', weightUnit: 'g', nutrients: { energy: '190', iron: '15%' },
    });
  });

  it('keeps what the label doesn’t say, for a serving of the label’s size', () => {
    const online = food({
      name: 'Oat bars', nutrients: { energy: 452, carbs: 69, omega_3: 2 },
      units: [{ label: 'serving', grams: 100, default_amount: 1 }, { label: 'g', grams: 1, default_amount: 100 }],
    });
    const draft = fillIn(draftFrom(online), reading({ energy: '190', sodium: '140' }, { serving: bars }), nutrients);
    expect(draft).toMatchObject({ name: 'Oat bars', weight: '42', nutrients: { energy: '190', sodium: '140', carbs: '28.98', omega_3: '0.84' } });
  });

  it('adds to what an earlier photo showed', () => {
    const first = fillIn(emptyFood(), reading({ energy: '190', iron: '1' }, { serving: bars }), nutrients);
    const second = fillIn(first, reading({ iron: '1.4', sodium: '140' }, { supplement: true }), nutrients);
    expect(second).toMatchObject({ servingUnit: 'bars', weight: '42', supplement: true, nutrients: { energy: '190', iron: '1.4', sodium: '140' } });
  });

  it('keeps the size of a serving when the amounts are for 100 grams', () => {
    const per100 = { amount: '100', unit: 'g', weight: 100, weight_unit: 'g', sure: true, where: null } as const;
    const measures = [{ label: 'serving (2 biscuits)', weight: 25 }];
    const label = reading({ energy: '435' }, { serving: per100, measures });
    const draft = fillIn(fillIn(emptyFood(), label, nutrients), label, nutrients);
    expect(draft).toMatchObject({ weight: '100', measures: [{ label: 'serving (2 biscuits)', weight: '25' }] });
  });
});

it('shows what else is on a label, and only that for a supplement', () => {
  const [top, bottom] = fieldsFor(false, new Set(['energy', 'polyunsaturated_fat', 'thiamin', 'iron']));
  expect(top.slice(0, 6)).toEqual(['energy', 'fat', 'saturated_fat', 'trans_fat', 'polyunsaturated_fat', 'cholesterol']);
  expect(bottom).toEqual(['vitamin_d', 'calcium', 'iron', 'potassium', 'thiamin']);
  expect(fieldsFor(true, new Set(['zinc', 'vitamin_c', 'energy']))).toEqual([['energy', 'vitamin_c'], ['zinc']]);
  expect(fieldsFor(true, null)[0]).toContain('vitamin_k');
});

it('knows what a scanned product should have, but doesn’t', () => {
  const known = { energy: 1, fat: 1, saturated_fat: 1, trans_fat: 0, cholesterol: 0, sodium: 1, carbs: 1, fiber: 1, sugars: 1, added_sugars: 0, protein: 1 };
  expect(missingOnline(food({ source: 'openfoodfacts', nutrients: known }))).toEqual(['vitamin_d', 'calcium', 'iron', 'potassium']);
  expect(missingOnline(food({ source: 'custom', nutrients: known }))).toEqual([]);
  expect(missingOnline(food({ source: 'openfoodfacts', nutrients: known, supplement: true }))).toEqual([]);
  expect(missingOnline(food({ source: 'openfoodfacts', nutrients: known, checked: true }))).toEqual([]);
});
