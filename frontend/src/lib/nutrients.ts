import { useMemo } from 'react';

import { useNutrients } from '../api';
import type { Nutrient, Nutrients, Target } from '../types';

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

export interface Standing {
  /** Share of the target, or of the limit if there's only that. Null if there's neither. */
  percent: number | null;
  /** What the percentage is of */
  of: 'target' | 'limit' | null;
  state: 'none' | 'below' | 'reached' | 'over';
}

/** What an amount is compared with */
export type Goal = Pick<Target, 'target' | 'limit'> & Partial<Pick<Target, 'supplement_limit'>>;

/** How an amount compares with its target. Some limits only count what came from supplements. */
export function standing(amount: number, target: Goal | undefined, fromSupplements = 0): Standing {
  const over = (!!target?.limit && amount > target.limit)
    || (!!target?.supplement_limit && fromSupplements > target.supplement_limit);
  if (target?.target) {
    return {
      percent: (amount / target.target) * 100,
      of: 'target',
      state: over ? 'over' : amount >= target.target ? 'reached' : 'below',
    };
  }
  if (target?.limit) {
    return { percent: (amount / target.limit) * 100, of: 'limit', state: over ? 'over' : 'below' };
  }
  return { percent: null, of: null, state: 'none' };
}

/** Add up nutrients from several foods */
export function addUp(parts: Nutrients[]): Nutrients {
  const total: Nutrients = {};
  for (const part of parts) {
    for (const [key, amount] of Object.entries(part)) total[key] = (total[key] ?? 0) + amount;
  }
  return total;
}
