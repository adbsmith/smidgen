import { afterEach, describe, expect, it, vi } from 'vitest';

import { addDays, currentMeal, dayName, isDay, longDay, today } from './dates';

afterEach(() => vi.useRealTimers());

describe('days', () => {
  it('moves across months, years, and clock changes', () => {
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01');
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28');
    // The clocks change on these days in the US
    expect(addDays('2026-03-07', 1)).toBe('2026-03-08');
    expect(addDays('2026-03-08', 1)).toBe('2026-03-09');
    expect(addDays('2026-11-02', -1)).toBe('2026-11-01');
  });

  it('only takes real days', () => {
    expect(isDay('2026-12-18')).toBe(true);
    expect(isDay('2026-02-30')).toBe(false);
    expect(isDay('2026-2-3')).toBe(false);
    expect(isDay('today')).toBe(false);
    expect(isDay(undefined)).toBe(false);
  });

  it('uses the day where the person is, also late in the evening', () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 11, 18, 23, 30));
    expect(today()).toBe('2026-12-18');
    expect(dayName('2026-12-18')).toBe('Today');
    expect(dayName('2026-12-17')).toBe('Yesterday');
    expect(dayName('2026-12-19')).toBe('Tomorrow');
    expect(dayName('2026-12-14')).toBe('Monday');
    expect(longDay('2026-12-14')).toBe('Monday, December 14');
  });
});

it('guesses the meal from the time', () => {
  const at = (hour: number) => currentMeal(new Date(2026, 11, 18, hour));
  expect([7, 12, 16, 19, 23].map(at)).toEqual(['breakfast', 'lunch', 'snacks', 'dinner', 'snacks']);
});
