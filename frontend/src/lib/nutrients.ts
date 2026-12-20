import { useMemo } from 'react';

import { useNutrients } from '../api';
import type { Nutrient, Nutrients, Target } from '../types';
import { nutrientText, short } from './format';

/** The order nutrients are shown in, which follows the Nutrition Facts label and then goes further. */
export const LABEL_SECTIONS: { title: string | null; keys: string[]; closed?: boolean }[] = [
  {
    title: null,
    keys: [
      'fat', 'saturated_fat', 'trans_fat', 'polyunsaturated_fat', 'omega_3', 'ala', 'epa_dha', 'omega_6',
      'monounsaturated_fat', 'cholesterol', 'sodium', 'carbs', 'fiber', 'starch', 'sugars', 'added_sugars', 'protein',
    ],
  },
  {
    title: 'Vitamins',
    keys: [
      'vitamin_a', 'thiamin', 'riboflavin', 'niacin', 'pantothenic_acid', 'vitamin_b6', 'biotin', 'folate',
      'vitamin_b12', 'choline', 'vitamin_c', 'vitamin_d', 'vitamin_e', 'vitamin_k',
    ],
  },
  {
    title: 'Minerals',
    keys: [
      'calcium', 'chromium', 'copper', 'iodine', 'iron', 'magnesium', 'manganese', 'molybdenum', 'phosphorus',
      'potassium', 'selenium', 'zinc',
    ],
  },
  {
    title: 'Amino acids',
    closed: true,
    keys: [
      'cystine', 'histidine', 'isoleucine', 'leucine', 'lysine', 'methionine', 'phenylalanine', 'threonine',
      'tryptophan', 'tyrosine', 'valine',
    ],
  },
  { title: 'Other', closed: true, keys: ['water', 'caffeine', 'alcohol'] },
];

/** For each level: omega-3 is part of polyunsaturated fat, which is part of fat */
export const INDENT = ['', 'pl-4', 'pl-8', 'pl-12'];

/** Nutrients by key, and how deep each one is indented */
export function useNutrientIndex(): Map<string, Nutrient & { depth: number }> {
  const { data } = useNutrients();
  return useMemo(() => {
    const index = new Map<string, Nutrient & { depth: number }>();
    for (const nutrient of data?.nutrients ?? []) {
      index.set(nutrient.key, { ...nutrient, depth: nutrient.parent ? (index.get(nutrient.parent)?.depth ?? 0) + 1 : 0 });
    }
    return index;
  }, [data]);
}

/** How far to indent a nutrient in a list, which is once for each one in there that it's part of */
export function depthIn(list: readonly string[], key: string, nutrients: Map<string, Nutrient>): number {
  const whole = nutrients.get(key)?.parent;
  return whole ? Number(list.includes(whole)) + depthIn(list, whole, nutrients) : 0;
}

/** What an amount is compared with: the least to have, the most, or both */
export type Goal = Pick<Target, 'target' | 'limit'> & Partial<Pick<Target, 'supplement_limit'>>;

/**
 * What a goal asks for. Vitamins have a limit too, but far above what anyone
 * needs, so they ask for "least" like the rest. Only what makes up the
 * calories asks for something "between": too much of one is too little of
 * another.
 */
export type Aim = 'least' | 'most' | 'between' | null;
const RANGES = ['protein', 'carbs', 'fat'];

export function aimOf(key: string, goal: Goal | undefined): Aim {
  if (goal?.target) return goal.limit && RANGES.includes(key) ? 'between' : 'least';
  return goal?.limit ? 'most' : null;
}

/** "at least 38 g", "under 28 g", or "55–96 g" */
export function goalText(key: string, goal: Goal, unit: Nutrient['unit']): string {
  const aim = aimOf(key, goal);
  if (aim === 'between') return `${short(goal.target!)}–${nutrientText(goal.limit!, unit)}`;
  return aim === 'most' ? `under ${nutrientText(goal.limit!, unit)}` : `at least ${nutrientText(goal.target!, unit)}`;
}

/** The line under an amount, with everything on it in percent of its length */
export interface GoalLine {
  percent: number;
  /** The part that didn't come from supplements */
  food: number;
  /** Where a range begins */
  from?: number;
  /** The part at the end that's too much */
  beyond?: number;
}

export interface Standing {
  aim: Aim;
  /** "reached" is at least the least and at most the most. Being under a limit isn't an achievement, so that's "below". */
  state: 'none' | 'below' | 'reached' | 'over';
  /** How much of the least that's asked for */
  percent: number | null;
  /** The limit that was passed. Some only count what came from supplements. */
  passed: { limit: number; supplements: boolean } | null;
  line: GoalLine | null;
}

/** Past a limit only when that shows: 96.3 g isn't over 96 g */
const isOver = (amount: number, limit: number | null | undefined) => !!limit && amount > limit && short(amount) !== short(limit);

/** How an amount compares with its goal */
export function standing(key: string, amount: number, goal: Goal | undefined, fromSupplements = 0): Standing {
  const aim = aimOf(key, goal);
  if (!goal || !aim) return { aim, state: 'none', percent: null, passed: null, line: null };
  const { target, limit, supplement_limit: pills } = goal;
  const passed = isOver(amount, limit) ? { limit: limit!, supplements: false }
    : isOver(fromSupplements, pills) ? { limit: pills!, supplements: true } : null;
  const reached = !!target && (amount >= target || short(amount) === short(target));
  // What a full line stands for. Once something is over, that's all of it, so the end of the line can say by how much.
  const full = passed ? amount : aim === 'least' ? target! : limit!;
  const share = (part: number) => (part / full) * 100;
  return {
    aim, passed,
    state: passed ? 'over' : reached ? 'reached' : 'below',
    percent: target ? (amount / target) * 100 : null,
    line: {
      percent: share(amount), food: share(amount - fromSupplements),
      ...(passed ? { beyond: share((passed.supplements ? fromSupplements : amount) - passed.limit) } : aim === 'between' && { from: share(target!) }),
    },
  };
}

/** Add up nutrients from several foods */
export function addUp(parts: Nutrients[]): Nutrients {
  const total: Nutrients = {};
  for (const part of parts) {
    for (const [key, amount] of Object.entries(part)) total[key] = (total[key] ?? 0) + amount;
  }
  return total;
}
