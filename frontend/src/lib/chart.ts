import type { TrendDay } from '../types';
import { addDays, shortDay, toDate } from './dates';

export interface Point {
  /** What it's called in full: "Dec 12" or "Dec 6 to 12" */
  label: string;
  /** Short, for under the axis */
  tick: string;
  value: number | null;
  /** How much of it came from food, if the rest is from supplements */
  food?: number;
  /** More for the tooltip: "5 days logged" */
  note?: string;
}

/** Round numbers for an axis, with about four steps */
export function niceTicks(low: number, high: number, count = 4): number[] {
  if (high <= low) high = low + 1;
  const rough = (high - low) / count;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= rough - 1e-9)!;
  const start = Math.floor(low / step + 1e-9);
  const end = Math.ceil(high / step - 1e-9);
  // Multiplying once keeps 0.1 + 0.2 from turning into 0.30000000000000004
  return Array.from({ length: end - start + 1 }, (_, index) => Number(((start + index) * step).toPrecision(12)));
}

/**
 * One point for each day, or each week when there are too many days to tell
 * apart. A week's value is the average of the days that have one.
 */
export function toPoints(
  days: TrendDay[], valueOf: (day: TrendDay) => number | null | undefined, noun?: string,
  supplementsOf: (day: TrendDay) => number | undefined = () => undefined,
): Point[] {
  const foodOf = (logged: TrendDay[]) => {
    const supplements = averageOf(logged.filter((day) => day.logged).map((day) => supplementsOf(day) ?? 0));
    return supplements ? averageOf(logged.map(valueOf))! - supplements : undefined;
  };
  if (days.length <= 31) {
    return days.map((day) => ({
      label: new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric' }).format(toDate(day.day)),
      tick: days.length <= 7
        ? new Intl.DateTimeFormat('en-US', { weekday: 'short' }).format(toDate(day.day))
        : shortDay(day.day),
      value: valueOf(day) ?? null,
      food: foodOf([day]),
    }));
  }
  const weeks: Point[] = [];
  // Counted back from the last day, so the latest week is always a whole one
  for (let end = days.length; end > 0; end -= 7) {
    const week = days.slice(Math.max(0, end - 7), end);
    const values = week.map(valueOf).filter((value) => value !== null && value !== undefined);
    weeks.unshift({
      label: `${shortDay(week[0]!.day)} to ${shortDay(week.at(-1)!.day)}`,
      tick: shortDay(week[0]!.day),
      value: averageOf(values),
      food: foodOf(week),
      note: noun && values.length ? `Average of ${values.length} ${values.length === 1 ? 'day' : 'days'} ${noun}` : undefined,
    });
  }
  return weeks;
}

export const averageOf = (points: (number | null | undefined)[]): number | null => {
  const values = points.filter((value) => value !== null && value !== undefined);
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
};

/** The range that ends today */
export const rangeEnding = (end: string, length: number) => ({ start: addDays(end, 1 - length), end });
