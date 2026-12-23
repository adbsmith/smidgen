import { describe, expect, it } from 'vitest';

import {
  amountText, caloriesLeft, distanceText, fromFeet, listText, nutrientInText, originText, parseAmount, servingText, short, toFeet,
  unitNames,
} from './format';

describe('reading amounts', () => {
  it.each([
    ['2', 2], ['1.5', 1.5], ['1,5', 1.5], ['.5', 0.5], ['1/2', 0.5], ['1 1/2', 1.5], ['1½', 1.5], ['½', 0.5],
    ['1 ¾', 1.75], [' 3 ', 3], ['1,200', 1200], ['1,200.5', 1200.5], ['0', 0],
  ])('%s is %f', (text, value) => expect(parseAmount(text)).toBeCloseTo(value));

  it.each(['', 'two', '1/0', '1.2.3', '-1', '5 g', '1/2/3'])('"%s" isn’t one', (text) => expect(parseAmount(text)).toBeNull());
});

describe('writing amounts', () => {
  it('keeps about three digits', () => {
    expect([1432.4, 48.4, 9.52, 0.824, 0].map(short)).toEqual(['1,432', '48', '9.5', '0.82', '0']);
  });

  it('puts what’s counted in the plural', () => {
    expect(servingText(1, 'slice')).toBe('1 slice');
    expect(servingText(2, 'slice')).toBe('2 slices');
    expect(servingText(1.5, 'cup, chopped')).toBe('1.5 cups, chopped');
  });

  it('writes thirds the way a label does', () => {
    expect([2 / 3, 1.3333, 1 / 3, 0.33, 0.7, 2, 33.3333].map(amountText)).toEqual(['2/3', '1 1/3', '1/3', '0.33', '0.7', '2', '33.33']);
    expect(servingText(2 / 3, 'cup')).toBe('2/3 cup');
  });

  it('keeps an amount apart from a unit that starts with a number', () => {
    expect(servingText(1, '3 oz')).toBe('3 oz');
    expect(servingText(2, '3 oz')).toBe('2 × 3 oz');
  });

  it('only calls calories left while the day is going on', () => {
    expect(caloriesLeft(1500, 2000)).toBe('500 left of 2,000');
    expect(caloriesLeft(1500, 2000, true)).toBe('500 less than 2,000');
    expect(caloriesLeft(2130.4, 2000)).toBe('130 more than 2,000');
  });

  it('converts height and distance', () => {
    expect(toFeet(180)).toEqual({ feet: 5, inches: 11 });
    expect(toFeet(182.5)).toEqual({ feet: 6, inches: 0 });
    expect(fromFeet(5, 11)).toBeCloseTo(180.34);
    expect(distanceText(5000, 'us')).toBe('3.1 mi');
    expect(distanceText(5000, 'metric')).toBe('5 km');
  });
});

describe('writing about nutrients', () => {
  it('says where an amount came from', () => {
    expect(originText(55, 50, 'µg')).toBe('5 µg from food, 50 µg from supplements');
    expect(originText(50, 50, 'µg')).toBe('All from supplements');
  });

  it('fits names into a sentence', () => {
    expect(['Vitamin A', 'Folate (B9)', 'ALA (plant omega-3)', 'EPA and DHA (fish omega-3)', 'Iron'].map(nutrientInText))
      .toEqual(['vitamin A', 'folate', 'omega-3 (ALA)', 'omega-3 (EPA and DHA)', 'iron']);
    expect(listText(['iron'])).toBe('iron');
    expect(listText(['iron', 'zinc'])).toBe('iron and zinc');
    expect(listText(['iron', 'zinc', 'fiber'], ',', 'or')).toBe('iron, zinc, or fiber');
    expect(listText(['iron, 5%', 'zinc, 6%'], ';')).toBe('iron, 5%; and zinc, 6%');
  });
});

it('names each unit with what one weighs', () => {
  const unit = (label: string, grams: number | null, own = false) => ({ label, grams, default_amount: 1, own });
  expect(unitNames([unit('slice', 28, true), unit('tbsp', 14.78), unit('g', 1), unit('oz', 28.35), unit('lb', 453.6)]))
    .toEqual(['slice (28 g)', 'tbsp (15 g)', 'g', 'oz (28 g)', 'lb (454 g)']);
  expect(unitNames([unit('bottle', 296, true), unit('ml', 1), unit('tsp', 4.93)])).toEqual(['bottle (296 ml)', 'ml', 'tsp (4.9 ml)']);
  // Without a weight, a serving is all there is to say
  expect(unitNames([unit('bar', 1, true), unit('serving', 1)])).toEqual(['bar', 'serving']);
  // A serving size of 30 g is one of the food's own, and still grams
  expect(unitNames([unit('g', 1, true), unit('oz', 28.35)])).toEqual(['g', 'oz (28 g)']);
  // A unit that a recipe brought in, which nobody has weighed
  expect(unitNames([unit('pack', null), unit('g', 1)])).toEqual(['pack', 'g']);
});

