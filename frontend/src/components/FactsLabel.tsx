import { Check } from 'lucide-react';
import type { ReactNode } from 'react';

import { caloriesLeft, nutrientText, originText, round, short } from '../lib/format';
import { INDENT, LABEL_SECTIONS, standing, useNutrientIndex, type Goal, type Standing } from '../lib/nutrients';
import type { Nutrient, Nutrients } from '../types';
import { cx } from './ui';

const FILL = { none: 'bg-ink', below: 'bg-ink', reached: 'bg-reached', over: 'bg-over' };

/**
 * The rule under a row. It fills up toward the target, and turns green at it
 * or red past the limit. What's beyond `food`, the share without supplements,
 * is lighter.
 */
export function FillRule({ percent, food = percent, state, thick }: {
  percent: number | null;
  food?: number | null;
  state: Standing['state'];
  thick?: boolean;
}) {
  const fill = (width: number, lighter: boolean) => (
    <span
      className={cx('fill-rule absolute bottom-0 left-0', thick ? 'h-1.5' : 'h-[3px]', FILL[state], lighter && 'opacity-35')}
      style={{ width: `${Math.min(width, 100)}%` }}
    />
  );
  return (
    <span aria-hidden className={cx('absolute inset-x-0 bottom-0 bg-hairline', thick ? 'h-1.5' : 'h-px')}>
      {percent !== null && percent > 0 && fill(percent, food !== percent)}
      {food !== null && food !== percent && food > 0 && fill(food, false)}
    </span>
  );
}

interface LabelProps {
  amounts: Nutrients;
  /** How much of the amounts came from supplements */
  supplements?: Nutrients;
  targets?: Record<string, Goal>;
  /** Nutrients some of the foods have no data for */
  incomplete?: (key: string) => boolean;
  /** The line under the title, like the label's serving size */
  serving: ReactNode;
  /** What the amounts are for: "Amount per day" */
  per: string;
  /** Makes each row open more about that nutrient */
  onPick?: (key: string) => void;
  /** Leave out nutrients with no data at all */
  onlyKnown?: boolean;
  /** For a day that has passed, or an average, where nothing is "left" */
  over?: boolean;
  className?: string;
}

function Row({ nutrient, amount, fromSupplements, target, incomplete, onPick }: {
  nutrient: Nutrient & { depth: number };
  /** Not there when no food has data for it */
  amount: number | undefined;
  fromSupplements: number;
  target?: Goal;
  incomplete: boolean;
  onPick?: (key: string) => void;
}) {
  const { percent, of, state } = standing(amount ?? 0, target, fromSupplements);
  const Tag = onPick ? 'button' : 'div';
  // The ones a printed label has in bold
  const main = nutrient.depth === 0 && (['fats', 'carbohydrates', 'protein'].includes(nutrient.group) || nutrient.key === 'sodium');
  return (
    <li>
      <Tag
        {...(onPick ? { type: 'button' as const, onClick: () => onPick(nutrient.key) } : {})}
        className={cx('relative flex w-full items-baseline gap-2 py-1.5 text-left', onPick && 'hover:bg-wash')}
      >
        <span className={cx('min-w-0 flex-1', INDENT[nutrient.depth])}>
          <span className={main ? 'font-extrabold' : undefined}>{nutrient.name}</span>{' '}
          {amount === undefined ? (
            <span className="text-quiet">no data</span>
          ) : (
            <span className="whitespace-nowrap">
              {nutrientText(amount, nutrient.unit)}
              {incomplete && <span title="Some foods have no data for this">+</span>}
            </span>
          )}
          {/* The little fat in a capsule isn't worth a line */}
          {amount !== undefined && fromSupplements > amount * 0.05 && (
            <span className="block text-sm text-quiet">{originText(amount, fromSupplements, nutrient.unit)}</span>
          )}
        </span>
        {percent !== null && amount !== undefined && (
          <span className={cx('font-extrabold whitespace-nowrap', state === 'over' && 'text-over', state === 'reached' && 'text-reached')}>
            {state === 'reached' && <Check className="mr-0.5 inline size-4 align-[-0.15em]" strokeWidth={3} aria-label="Target reached" />}
            {state === 'over' && <span className="text-sm">Over limit </span>}
            {round(percent)}%
            {of === 'limit' && state !== 'over' && <span className="text-sm font-normal"> of limit</span>}
          </span>
        )}
        <FillRule
          percent={amount === undefined ? null : percent} state={state}
          food={amount ? (percent ?? 0) * (1 - fromSupplements / amount) : undefined}
        />
      </Tag>
    </li>
  );
}

/**
 * A Nutrition Facts label that goes further than the printed one: every
 * vitamin and mineral, against someone's own targets.
 */
export function FactsLabel({
  amounts, supplements = {}, targets, incomplete, serving, per, onPick, onlyKnown, over, className,
}: LabelProps) {
  const nutrients = useNutrientIndex();
  if (!nutrients.size) return null;
  const calories = amounts.energy ?? 0;
  const goal = targets?.energy?.target;
  const isIncomplete = (key: string) => amounts[key] !== undefined && !!incomplete?.(key);
  const sections = LABEL_SECTIONS.map((section) => ({
    ...section,
    keys: section.keys.filter((key) => nutrients.has(key) && (!onlyKnown || amounts[key] !== undefined)),
  })).filter((section) => section.keys.length);
  const rows = (keys: string[]) => (
    <ul>
      {keys.map((key) => (
        <Row
          key={key} nutrient={nutrients.get(key)!} amount={amounts[key] ?? (onlyKnown || incomplete?.(key) ? undefined : 0)}
          fromSupplements={supplements[key] ?? 0} target={targets?.[key]} incomplete={isIncomplete(key)} onPick={onPick}
        />
      ))}
    </ul>
  );

  return (
    <section aria-label="Nutrition facts" className={cx('border border-ink p-2', className)}>
      {/* Sized to the label's own width, so it always runs from edge to edge */}
      <div className="@container">
        <h2 className="text-[13.9cqw] leading-none font-black tracking-[-0.02em] whitespace-nowrap">Nutrition Facts</h2>
      </div>
      <div className="rule-thin mt-1 pt-1 pb-2">{serving}</div>
      <div className="rule-thick pt-1">
        <p className="text-sm font-extrabold">{per}</p>
        <div className="flex items-end justify-between leading-none font-black">
          <span className="text-3xl">Calories</span>
          <span className="text-5xl">{round(calories)}{isIncomplete('energy') && '+'}</span>
        </div>
        {goal && (
          <p className="relative mt-1 pb-3">
            {caloriesLeft(calories, goal, over)}
            <FillRule thick percent={(calories / goal) * 100} state="below" />
          </p>
        )}
      </div>
      <div className="rule-medium mt-2 pt-1">
        {targets && <p className="pb-0.5 text-right text-sm font-extrabold">% of target</p>}
        {sections.map(({ title, keys, closed }) =>
          title === null ? (
            <div key="main" className={targets && 'border-t border-hairline'}>{rows(keys)}</div>
          ) : (
            <details key={title} open={!closed} className="group">
              <summary className="rule-thick mt-[-1px] flex items-baseline justify-between py-1.5 font-extrabold">
                {title}
                <span className="text-sm font-normal text-berry group-open:hidden">Show</span>
                <span className="hidden text-sm font-normal text-berry group-open:inline">Hide</span>
              </summary>
              <div className="border-t border-hairline">{rows(keys)}</div>
            </details>
          ),
        )}
      </div>
      {Object.keys(amounts).some(isIncomplete) && (
        <p className="rule-medium mt-[-1px] pt-1.5 text-sm">
          + Some foods have no data for this nutrient, so the real amount is probably higher.
        </p>
      )}
      {Object.keys(supplements).length > 0 && (
        <p className="pt-1.5 text-sm">The lighter part of a line is what came from supplements.</p>
      )}
    </section>
  );
}

/** Calories and the three macronutrients in one line, for previews */
export function MacroLine({ amounts, className }: { amounts: Nutrients; className?: string }) {
  const parts: [string, string][] = [['protein', 'Protein'], ['carbs', 'Carbs'], ['fat', 'Fat']];
  return (
    <dl className={cx('grid grid-cols-4 gap-3', className)}>
      <div>
        <dt className="text-sm text-quiet">Calories</dt>
        <dd className="text-xl font-extrabold">{round(amounts.energy ?? 0)}</dd>
      </div>
      {parts.map(([key, name]) => (
        <div key={key}>
          <dt className="text-sm text-quiet">{name}</dt>
          <dd className="text-xl font-extrabold">{amounts[key] === undefined ? '–' : `${short(amounts[key])} g`}</dd>
        </div>
      ))}
    </dl>
  );
}
