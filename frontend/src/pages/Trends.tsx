import { useMemo } from 'react';
import { useSearchParams } from 'react-router';

import { useSession, useTrends } from '../api';
import { Chart } from '../components/Chart';
import { FactsLabel } from '../components/FactsLabel';
import { ShortLately } from '../components/Helpful';
import { ButtonLink, Choices, Empty, ErrorNote, Loading, PageHeader, cx } from '../components/ui';
import { averageOf, rangeEnding, toPoints } from '../lib/chart';
import { today } from '../lib/dates';
import { bodyWeightText, count, nutrientText, originText, round, toPounds } from '../lib/format';
import { aimOf, goalText, LABEL_SECTIONS, useNutrientIndex } from '../lib/nutrients';

const RANGES = [
  { value: '7', label: '7 days' }, { value: '30', label: '30 days' }, { value: '90', label: '90 days' },
  { value: '365', label: '1 year' },
] as const;
type Range = (typeof RANGES)[number]['value'];

export function Trends() {
  const [params, setParams] = useSearchParams();
  const range = RANGES.find(({ value }) => value === params.get('days'))?.value ?? '30';
  const nutrients = useNutrientIndex();
  const asked = params.get('nutrient') ?? '';
  const key = nutrients.has(asked) && asked !== 'energy' ? asked : 'protein';
  const { start, end } = rangeEnding(today(), Number(range));
  const keys = useMemo(() => ['energy', key], [key]);
  const { data, error, refetch, isPlaceholderData } = useTrends(start, end, keys);
  const units = useSession().data?.units ?? 'us';

  const change = (changes: Record<string, string>) =>
    setParams({ days: range, nutrient: key, ...changes }, { replace: true, preventScrollReset: true });

  const picked = nutrients.get(key);
  const days = data?.days ?? [];
  const hasSteps = days.some((day) => day.steps !== null);
  const hasWeight = days.some((day) => day.weight_kg !== null);
  const average = (value: number | null, text: (value: number) => string) =>
    value !== null && <p>Average <b>{text(value)}</b></p>;
  const goalOf = (nutrient: string) => {
    const goal = data?.targets[nutrient], aim = aimOf(nutrient, goal);
    if (!goal || !aim) return null;
    if (nutrient === 'energy') return { text: round(goal.target!), lines: [goal.target!] };
    return {
      text: goalText(nutrient, goal, nutrients.get(nutrient)!.unit),
      // A vitamin's limit can be a hundred times what anyone has
      lines: aim === 'between' ? [goal.target!, goal.limit!] : [aim === 'least' ? goal.target! : goal.limit!],
    };
  };
  const weight = (kg: number) => bodyWeightText(kg, units);

  return (
    <>
      <PageHeader title="Trends" />
      <ShortLately />
      <Choices
        label="Time range" value={range} onChange={(value: Range) => change({ days: value })} options={RANGES}
        className="mb-6 max-w-md max-sm:text-sm"
      />
      <ErrorNote error={error} retry={() => void refetch()} />
      {!data && !error && <Loading />}
      {data && data.days_logged === 0 && !hasSteps && !hasWeight && (
        <Empty title="Nothing logged in this time">
          <p>Once there are a few days in your diary, this shows how they compare.</p>
          <ButtonLink to="/">Go to the diary</ButtonLink>
        </Empty>
      )}
      {data && (data.days_logged > 0 || hasSteps || hasWeight) && (
        <div className={cx('lg:grid lg:grid-cols-[minmax(0,1fr)_22rem] lg:gap-10', isPlaceholderData && 'opacity-60')}>
          <div className="min-w-0 space-y-8">
            {data.days_logged > 0 && (
              <>
                <Chart
                  title="Calories" kind="bars" points={toPoints(days, (day) => day.nutrients.energy, 'logged')} format={round}
                  goal={goalOf('energy')}
                >
                  {average(data.averages.energy ?? null, round)}
                </Chart>
                {picked && (
                  <div>
                    <label className="mb-3 flex items-center gap-3">
                      <span className="font-bold">Nutrient</span>
                      <select value={key} onChange={(event) => change({ nutrient: event.target.value })} className="field max-w-72">
                        {LABEL_SECTIONS.map(({ title, keys: group }) => (
                          <optgroup key={title ?? 'main'} label={title ?? 'Macronutrients'}>
                            {group.filter((item) => nutrients.has(item)).map((item) => (
                              <option key={item} value={item}>{nutrients.get(item)!.name}</option>
                            ))}
                          </optgroup>
                        ))}
                      </select>
                    </label>
                    <Chart
                      title={picked.name} kind="bars" points={toPoints(days, (day) => day.nutrients[key], 'logged', (day) => day.supplements[key])}
                      format={(value) => nutrientText(value, picked.unit)} goal={goalOf(key)}
                    >
                      {average(data.averages[key] ?? null, (value) => nutrientText(value, picked.unit))}
                      {!!data.supplements[key] && (
                        <p className="text-quiet">{originText(data.averages[key]!, data.supplements[key], picked.unit)}</p>
                      )}
                    </Chart>
                  </div>
                )}
              </>
            )}
            {hasWeight && (
              <Chart
                title="Weight" kind="line" format={(value) => (units === 'us' ? `${value.toFixed(1)} lb` : `${value.toFixed(1)} kg`)}
                points={toPoints(days, (day) => day.weight_kg !== null ? (units === 'us' ? toPounds(day.weight_kg) : day.weight_kg) : null, 'weighed')}
              >
                <WeightChange weights={days.map((day) => day.weight_kg).filter((kg) => kg !== null)} text={weight} />
              </Chart>
            )}
            {hasSteps && (
              <Chart title="Steps" kind="bars" points={toPoints(days, (day) => day.steps, 'counted')} format={round}>
                {average(averageOf(days.map((day) => day.steps)), round)}
              </Chart>
            )}
          </div>
          {data.days_logged > 0 && (
            <div className="max-lg:mt-10 lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:self-start lg:overflow-y-auto">
              <FactsLabel
                amounts={data.averages} supplements={data.supplements} targets={data.targets}
                incomplete={(item) => data.incomplete.includes(item)} per="Amount per average day" over
                serving={`Average of ${count(data.days_logged, 'day')} with food logged`}
              />
            </div>
          )}
        </div>
      )}
    </>
  );
}

/** How the last weight compares with the first */
function WeightChange({ weights, text }: { weights: number[]; text: (kg: number) => string }) {
  const change = weights.at(-1)! - weights[0]!;
  return (
    <p>
      Now <b>{text(weights.at(-1)!)}</b>
      {weights.length > 1 && Math.abs(change) >= 0.05 && `, ${text(Math.abs(change))} ${change > 0 ? 'more' : 'less'} than at the start`}
    </p>
  );
}
