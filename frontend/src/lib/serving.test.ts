import { describe, expect, it } from 'vitest';

import { labelAmount, readServing, servingName, writeServing } from './serving';

describe('reading a serving size', () => {
  it('reads it the way labels print it', () => {
    expect(readServing('2/3 cup (55g)')).toEqual({ amount: 2 / 3, unit: 'cup', weight: 55, weightUnit: 'g', others: [] });
    expect(readServing('Serving size 2 Tbsp. (32 g)')).toMatchObject({ amount: 2, unit: 'tbsp', weight: 32 });
    expect(readServing('1 1/2 cups, chopped (128 g)')).toMatchObject({ amount: 1.5, unit: 'cup, chopped', weight: 128 });
    expect(readServing('1½ slices')).toMatchObject({ amount: 1.5, unit: 'slices', weight: null });
    expect(readServing('1 bar (1.4 oz)')).toMatchObject({ unit: 'bar', weight: 1.4 * 28.349523, weightUnit: 'g' });
  });

  it('takes drinks in milliliters', () => {
    expect(readServing('12 fl. oz (355 mL)')).toEqual({ amount: 12, unit: 'fl oz', weight: 355, weightUnit: 'ml', others: [] });
    expect(readServing('1 cup = 8 fl oz')).toMatchObject({ unit: 'cup', weight: 8 * 29.57353, weightUnit: 'ml', others: [] });
  });

  it('keeps the other units, but not the same weight again', () => {
    expect(readServing('1 cup (240 mL / 228 g)')).toMatchObject({ weight: 228, weightUnit: 'g', others: [{ amount: 240, unit: 'ml' }] });
    expect(readServing('1 oz (28g/about 23 almonds)')).toMatchObject({ unit: 'oz', weight: 28, others: [{ amount: 23, unit: 'almonds' }] });
    expect(readServing('3 oz (85 g, about 1/2 cup)')).toMatchObject({ weight: 85, others: [{ amount: 0.5, unit: 'cup' }] });
    expect(readServing('1 cup (8 oz / 227 g)')).toMatchObject({ weight: 227, others: [] });
    expect(readServing('1 packet (2 gummies)')).toMatchObject({ unit: 'packet', weight: null, others: [{ amount: 2, unit: 'gummies' }] });
  });

  it('takes a weight on its own, or nothing as one serving', () => {
    expect(readServing('30 g')).toMatchObject({ amount: 30, unit: 'g', weight: 30 });
    expect(readServing('slice (28 g)')).toMatchObject({ amount: 1, unit: 'slice', weight: 28 });
    expect(readServing('  ')).toEqual({ amount: 1, unit: 'serving', weight: null, weightUnit: 'g', others: [] });
  });

  it('says what’s missing', () => {
    expect(readServing('2').error).toMatch(/counted in/);
    expect(readServing('0 cookies (30 g)').error).toMatch(/how much/);
    expect(readServing('2 cookies (30)').error).toBe('Write each amount with its unit, like 55\u00a0g. “30” doesn’t have one.');
    expect(readServing('2 cookies (30 g)').error).toBeUndefined();
  });
});

it('writes amounts the way labels do', () => {
  expect([0.5, 1.5, 2 / 3, 0.125, 0.75, 2, 12.5, 0.33].map(labelAmount)).toEqual(['1/2', '1 1/2', '2/3', '1/8', '3/4', '2', '12.5', '0.33']);
  expect(servingName('2/3 cup (55 g)')).toBe('2/3 cup');
  expect(servingName('')).toBe('1 serving');
});

describe('writing a food’s serving size', () => {
  const own = (label: string, grams: number, default_amount = 1) => ({ label, grams, default_amount, own: true });

  it('puts its weight in brackets', () => {
    expect(writeServing('g', [own('cup', 82.5, 2 / 3)])).toEqual({ text: '2/3 cup (55 g)', total: 55, rest: [] });
    expect(writeServing('ml', [own('can', 355)]).text).toBe('1 can (355 ml)');
    expect(writeServing('g', [])).toMatchObject({ text: '100 g', total: 100 });
    expect(writeServing('serving', [own('bar', 1)]).text).toBe('1 bar');
  });

  it('adds the units it holds a whole amount of, and leaves the rest', () => {
    const box = own('box', 240);
    expect(writeServing('g', [own('cup', 228), own('fl oz', 28.5), own('tbsp', 14.6), box])).toEqual({
      text: '1 cup (228 g / 8 fl oz)', total: 228, rest: [own('tbsp', 14.6), box],
    });
    // A unit with brackets in its name couldn't be read back from them
    expect(writeServing('g', [own('cup', 240), own('slice (thin)', 24)]).rest).toEqual([own('slice (thin)', 24)]);
  });
});
