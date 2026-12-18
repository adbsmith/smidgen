/**
 * Days are "2026-12-18" everywhere, the way the API has them, and never a
 * Date: turning a day into a moment and back can land on the day before.
 */
export type DayString = string;

const pad = (n: number) => String(n).padStart(2, '0');

export function toDay(date: Date): DayString {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** The day in the browser's own time zone */
export const today = (): DayString => toDay(new Date());

/** Noon, so daylight saving time can't push it into another day */
export function toDate(day: DayString): Date {
  const [year, month, date] = day.split('-').map(Number);
  return new Date(year!, month! - 1, date!, 12);
}

export function addDays(day: DayString, count: number): DayString {
  const date = toDate(day);
  date.setDate(date.getDate() + count);
  return toDay(date);
}

export function isDay(text: string | undefined): text is DayString {
  return !!text && /^\d{4}-\d{2}-\d{2}$/.test(text) && toDay(toDate(text)) === text;
}

const format = (options: Intl.DateTimeFormatOptions) => (day: DayString) =>
  new Intl.DateTimeFormat('en-US', options).format(toDate(day));

export const longDay = format({ weekday: 'long', month: 'long', day: 'numeric' });
export const shortDay = format({ month: 'short', day: 'numeric' });
export const fullDay = format({ weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });

/** "Today", "Yesterday", "Tomorrow", or the weekday */
export function dayName(day: DayString): string {
  const now = today();
  if (day === now) return 'Today';
  if (day === addDays(now, -1)) return 'Yesterday';
  if (day === addDays(now, 1)) return 'Tomorrow';
  return format({ weekday: 'long' })(day);
}

/** When something happened, from the API's UTC time: "Dec 18, 9:58 AM" */
export function momentText(utc: string): string {
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
    .format(new Date(utc.endsWith('Z') ? utc : `${utc}Z`));
}

/** The meal someone is most likely logging right now */
export function currentMeal(date = new Date()): 'breakfast' | 'lunch' | 'dinner' | 'snacks' {
  const hour = date.getHours();
  if (hour >= 4 && hour < 11) return 'breakfast';
  if (hour >= 11 && hour < 15) return 'lunch';
  if (hour >= 17 && hour < 22) return 'dinner';
  return 'snacks';
}
