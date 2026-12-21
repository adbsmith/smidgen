import type { Avoidable, Diet, DietName } from '../types';
import { listText } from './format';

export const DIETS: readonly { value: DietName; label: string; hint: string }[] = [
  { value: 'everything', label: 'No particular diet', hint: 'Meat, fish, and anything else can be suggested.' },
  { value: 'pescatarian', label: 'Pescatarian', hint: 'No meat or poultry. Fish and seafood are fine.' },
  { value: 'vegetarian', label: 'Vegetarian', hint: 'No meat, poultry, fish, or seafood.' },
  { value: 'vegan', label: 'Vegan', hint: 'Nothing from animals: no meat, fish, dairy, eggs, or honey.' },
];

export const AVOIDABLE: readonly { value: Avoidable; label: string; hint?: string }[] = [
  { value: 'milk', label: 'Milk', hint: 'And what’s made with it, like cheese, butter, and yogurt.' },
  { value: 'egg', label: 'Eggs' },
  { value: 'fish', label: 'Fish' },
  { value: 'shellfish', label: 'Shellfish', hint: 'Shrimp, crab, clams, and the like.' },
  { value: 'tree_nut', label: 'Tree nuts', hint: 'Almonds, walnuts, cashews, and others, but not coconut.' },
  { value: 'peanut', label: 'Peanuts' },
  { value: 'wheat', label: 'Wheat' },
  { value: 'gluten', label: 'Gluten', hint: 'Wheat, barley, rye, and oats.' },
  { value: 'soy', label: 'Soy' },
  { value: 'sesame', label: 'Sesame' },
  { value: 'pork', label: 'Pork' },
  { value: 'beef', label: 'Beef' },
];

/** Whether suggestions leave anything out */
export const avoidsAnything = (diet: Diet) => diet.diet !== 'everything' || diet.avoid.length > 0 || diet.words.length > 0;

/** "Vegetarian, without peanuts and mushrooms", in a line */
export function dietText(diet: Diet): string {
  if (!avoidsAnything(diet)) return 'Nothing is left out of suggestions';
  const others = [
    ...AVOIDABLE.filter(({ value }) => diet.avoid.includes(value)).map(({ label }) => label.toLowerCase()),
    ...diet.words,
  ];
  const shown = others.length > 4 ? [...others.slice(0, 3), `${others.length - 3} more`] : others;
  const name = DIETS.find(({ value }) => value === diet.diet)!.label;
  if (diet.diet === 'everything') return `Without ${listText(shown)}`;
  return shown.length ? `${name}, without ${listText(shown)}` : name;
}

/** The other foods someone avoids, from what they typed: "mushrooms, kiwi" */
export const wordsFrom = (text: string) =>
  text.split(/[,;\n]/).map((word) => word.trim().replace(/\s+/g, ' ')).filter(Boolean);
