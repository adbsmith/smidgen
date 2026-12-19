import { useHelpfulFoods } from '../api';
import { currentMeal, today } from '../lib/dates';
import { nutrientText, originText, round, servingText } from '../lib/format';
import { standing, useNutrientIndex } from '../lib/nutrients';
import { useOverlay } from '../lib/overlay';
import type { Day, Entry } from '../types';
import { Dialog } from './Dialog';
import { FillRule } from './FactsLabel';
import { HelpfulFoods, toLog } from './Helpful';
import { ButtonLink } from './ui';

const BASIS: Record<string, string> = {
  rda: 'The target is the recommended dietary allowance for your age and sex.',
  ai: 'The target is the adequate intake for your age and sex.',
  calories: 'The target follows from your calories and how you split them.',
  weight: 'The target follows from your weight.',
  daily_value: "This is the general amount food labels use. Fill in your profile to get your own.",
  custom: 'You set this yourself.',
};

/** Where one of the day's nutrients came from */
export function NutrientDetail({ day, nutrient: key, onClose }: { day: Day; nutrient: string; onClose: () => void }) {
  const nutrient = useNutrientIndex().get(key);
  if (!nutrient) return null;
  const entries = Object.values(day.meals).flat();
  const total = day.totals[key] ?? 0;
  const supplements = day.supplements[key] ?? 0;
  const target = day.targets[key];
  const { percent, of, state } = standing(total, target, supplements);
  const missing = new Set(day.missing[key]);
  // Nothing that was eaten has data for it, which isn't the same as none
  const noData = day.totals[key] === undefined && missing.size > 0;
  const sources = entries
    .filter((entry) => (entry.nutrients[key] ?? 0) > 0)
    .sort((a, b) => b.nutrients[key]! - a.nutrients[key]!);
  const unknown = entries.filter((entry) => missing.has(entry.id));
  const amount = (value: number) => (nutrient.unit === 'kcal' ? `${round(value)} kcal` : nutrientText(value, nutrient.unit));

  return (
    <Dialog title={nutrient.name} onClose={onClose}>
      <p className="relative flex items-end justify-between pb-3 leading-none font-black">
        <span className="text-4xl">{noData ? 'No data' : <>{amount(total)}{unknown.length > 0 && '+'}</>}</span>
        {percent !== null && !noData && <span className="text-2xl">{round(percent)}%</span>}
        <FillRule
          thick percent={percent} food={total ? (percent ?? 0) * (1 - supplements / total) : undefined}
          state={key === 'energy' ? 'below' : state}
        />
      </p>
      {supplements > 0 && (
        <p className="mt-2 font-bold">
          {originText(total, supplements, nutrient.unit)}
          {target?.target && total > supplements && `. Food alone is ${round(((total - supplements) / target.target) * 100)}%`}.
        </p>
      )}
      <p className="mt-2">
        {target?.target && `Target: ${amount(target.target)}. `}
        {target?.limit && `Limit: ${amount(target.limit)}. `}
        {target?.supplement_limit && `Limit for supplements: ${amount(target.supplement_limit)}. `}
        {of === null && 'There’s no recommended amount for this one.'}
      </p>
      {target && (BASIS[target.basis] || target.note) && (
        <p className="mt-1 text-sm text-quiet">{[BASIS[target.basis], target.note].filter(Boolean).join(' ')}</p>
      )}

      <h3 className="rule-medium mt-5 pt-2 text-lg">Where it came from</h3>
      {sources.length === 0 && <p className="py-2 text-quiet">Nothing logged on this day has any.</p>}
      <ul>
        {sources.map((entry) => <Source key={entry.id} entry={entry} nutrient={key} total={total} amount={amount} />)}
      </ul>

      {day.day === today() && of === 'target' && state === 'below' && key !== 'energy' && (
        <WouldHelp nutrient={key} target={target!.target!} />
      )}

      {unknown.length > 0 && (
        <>
          <h3 className="rule-medium mt-6 pt-2 text-lg">No data</h3>
          <p className="text-sm text-quiet">
            Nothing says how much of this these have, or only in part, so the real amount may be higher.
          </p>
          <ul className="mt-1">
            {unknown.map((entry) => <li key={entry.id} className="rule-thin py-1.5">{entry.name}</li>)}
          </ul>
        </>
      )}
      <ButtonLink to="/settings/targets" look="quiet" className="mt-4 -ml-4">Change targets</ButtonLink>
    </Dialog>
  );
}

/** Foods with a lot of it, for what's left of the day */
function WouldHelp({ nutrient, target }: { nutrient: string; target: number }) {
  const { data } = useHelpfulFoods(nutrient);
  const { open } = useOverlay();
  if (!data?.length) return null;
  return (
    <>
      <h3 className="rule-medium mt-6 pt-2 pb-1 text-lg">What would help</h3>
      <HelpfulFoods foods={data.slice(0, 5)} targets={{ [nutrient]: target }} onPick={(item) => open(toLog(item, currentMeal()))} />
    </>
  );
}

function Source({ entry, nutrient, total, amount }: {
  entry: Entry;
  nutrient: string;
  total: number;
  amount: (value: number) => string;
}) {
  const value = entry.nutrients[nutrient]!;
  return (
    <li className="relative flex items-baseline justify-between gap-3 py-1.5">
      <span className="min-w-0">
        {entry.name}{' '}
        <span className="text-sm whitespace-nowrap text-quiet">
          {servingText(entry.amount, entry.unit)}{entry.meal === 'supplements' && ', supplement'}
        </span>
      </span>
      <span className="font-extrabold whitespace-nowrap">{amount(value)}</span>
      <FillRule percent={(value / total) * 100} state="none" />
    </li>
  );
}
