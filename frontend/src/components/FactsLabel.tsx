import { Check } from 'lucide-react';
import type { ReactNode } from 'react';

import { caloriesLeft, nutrientText, originText, round, short } from '../lib/format';
import { goalText, INDENT, LABEL_SECTIONS, standing, useNutrientIndex, type Goal, type GoalLine, type Standing } from '../lib/nutrients';
import type { Nutrient, Nutrients } from '../types';
import { cx } from './ui';

/**
 * The rule under a row. It fills up toward the goal and turns green at it.
 * What's past a limit is red, and what came from supplements is lighter. A
 * mark says where a range begins.
 */
export function FillRule({ percent, food = percent, from, beyond, state = 'below', thick }: Partial<GoalLine> & {
  state?: Standing['state'];
  thick?: boolean;
}) {
  const height = thick ? 'h-1.5' : 'h-[3px]';
  const fill = (width: number, lighter: boolean) => (
    <span
      className={cx('fill-rule absolute bottom-0 left-0', height, state === 'reached' ? 'bg-reached' : 'bg-ink', lighter && 'opacity-35')}
      style={{ width: `${Math.min(width, 100)}%` }}
    />
  );
  return (
    <span aria-hidden className={cx('absolute inset-x-0 bottom-0 bg-hairline', thick ? 'h-1.5' : 'h-px')}>
      {!!percent && fill(percent, food !== percent)}
      {!!food && food !== percent && fill(food, false)}
      {!!from && <span className={cx('absolute bottom-0 w-0.5 bg-ink', thick ? 'h-3' : 'h-[7px]')} style={{ left: `${from}%` }} />}
      {!!beyond && <span className={cx('absolute right-0 bottom-0 min-w-1 bg-over', height)} style={{ width: `${beyond}%` }} />}
    </span>
  );
}

/** How an amount compares with its goal, in as few words as fit at the end of a line */
export function Verdict({ nutrient, goal, standing: { aim, state, percent, passed } }: {
  nutrient: Nutrient;
  goal: Goal;
  standing: Standing;
}) {
  if (passed) {
    return (
      <span className="font-extrabold text-over">
        Over {nutrientText(passed.limit, nutrient.unit)}
        {passed.supplements && <span className="block text-sm leading-tight">from supplements</span>}
      </span>
    );
  }
  const text = aim === 'least' ? `${round(percent!)}%` : goalText(nutrient.key, goal, nutrient.unit);
  return (
    <span className={cx(state === 'reached' ? 'font-extrabold text-reached' : aim === 'least' ? 'font-extrabold' : 'text-quiet')}>
      {state === 'reached' && (
        <Check
          className="mr-0.5 inline size-4 align-[-0.15em]" strokeWidth={3}
          aria-label={aim === 'between' ? 'In your range' : 'Target reached'}
        />
      )}
      {text[0]!.toUpperCase() + text.slice(1)}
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
  const compared = standing(nutrient.key, amount ?? 0, target, fromSupplements);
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
        {target && compared.aim && amount !== undefined && (
          <span className="text-right whitespace-nowrap"><Verdict nutrient={nutrient} goal={target} standing={compared} /></span>
        )}
        <FillRule {...(amount === undefined ? {} : compared.line)} state={compared.state} />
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
          <span className="text-5xl max-[359px]:text-4xl">{round(calories)}{isIncomplete('energy') && '+'}</span>
        </div>
        {goal && (
          <p className="relative mt-1 pb-3">
            {caloriesLeft(calories, goal, over)}
            <FillRule thick percent={(calories / goal) * 100} />
          </p>
        )}
      </div>
      <div className="rule-medium mt-2 pt-1">
        {targets && <p className="pb-0.5 text-right text-sm font-extrabold">Target</p>}
        {sections.map(({ title, keys, closed }) =>
          title === null ? (
            <div key="main" className={targets && 'border-t border-hairline'}>{rows(keys)}</div>
          ) : (
            <details key={title} open={!closed} className="group">
              <summary className="rule-thick mt-1 flex items-baseline justify-between py-1.5 font-extrabold">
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
        <p className="rule-medium mt-1 pt-1.5 text-sm">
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
