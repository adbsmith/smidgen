import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router';

import { useDiet, useShortages } from '../api';
import { shortDay } from '../lib/dates';
import { avoidsAnything } from '../lib/diets';
import { listText, nutrientInText, round, servingText } from '../lib/format';
import { useNutrientIndex } from '../lib/nutrients';
import type { HelpfulFood } from '../types';
import { cx } from './ui';

const WHY = {
  eaten: ({ last }: HelpfulFood) => `you had this ${shortDay(last!)}`,
  recipe: () => 'recipe',
  idea: () => null,
};

/** Foods that bring someone closer to their targets, with how much of them a portion has */
export function HelpfulFoods({ foods, targets, onPick }: {
  foods: HelpfulFood[];
  targets: Record<string, number>;
  onPick: (food: HelpfulFood) => void;
}) {
  const nutrients = useNutrientIndex();
  return (
    <ul>
      {foods.map((item) => {
        const shares = Object.entries(item.adds).map(([key, amount]) => ({ key, percent: (amount / targets[key]!) * 100 }))
          .sort((a, b) => b.percent - a.percent).slice(0, 4);
        return (
          <li key={item.food.id} className="rule-thin">
            <button type="button" onClick={() => onPick(item)} className="flex w-full items-start gap-3 py-2 text-left hover:bg-wash">
              <span className="min-w-0 flex-1">
                <span className="block leading-snug font-bold">{item.name}</span>
                <span className="block text-sm text-quiet">
                  {[servingText(item.amount, item.unit), WHY[item.why](item)].filter(Boolean).join(', ')}
                </span>
                <span className="block text-sm">
                  {listText(shares.map(({ key, percent }) => `${round(percent)}% of your ${nutrientInText(nutrients.get(key)?.name ?? key)}`))}
                </span>
              </span>
              <span className="text-right whitespace-nowrap"><b>{round(item.calories)}</b> <span className="text-sm text-quiet">kcal</span></span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** That suggestions leave out what someone doesn't eat, with the way to change it */
export function DietNote({ className }: { className?: string }) {
  const { data } = useDiet();
  if (!data || !avoidsAnything(data)) return null;
  return (
    <p className={cx('text-sm text-quiet', className)}>
      Foods that don’t fit your{' '}
      <Link to="/settings/diet" className="font-bold text-berry hover:underline">diet and allergies</Link> are left out.
    </p>
  );
}

/** The address that asks how much of one of these someone had, on a page that shows AddFood */
export const toLog = (item: HelpfulFood, meal: string) =>
  ({ add: meal, food: String(item.food.id), amount: String(item.amount), unit: item.unit, nutrient: null });

/** What someone is short on, in a line that leads to more about it */
export function ShortLately() {
  const { data } = useShortages();
  const nutrients = useNutrientIndex();
  if (!data || data.days < data.days_needed || !nutrients.size) return null;
  const names = data.short.map(({ nutrient }) => nutrientInText(nutrients.get(nutrient)?.name ?? nutrient));
  const shown = names.length > 4 ? [...names.slice(0, 3), `${names.length - 3} more`] : names;
  return (
    <Link to="/trends/short" className="mb-5 flex items-center gap-3 bg-wash px-3 py-2 leading-snug hover:underline">
      <span className="flex-1">
        {names.length ? <><b>Short lately:</b> {listText(shown)}</> : <b>Nothing you’re clearly short on lately</b>}
      </span>
      <ChevronRight className="size-5 shrink-0 text-berry" aria-hidden />
    </Link>
  );
}
