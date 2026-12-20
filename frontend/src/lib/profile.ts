import type { Profile, ProfileInput, UnitSystem } from '../types';
import { amountText, fromFeet, fromPounds, parseAmount, toFeet, toPounds } from './format';

/** The profile form's contents, the way they're typed */
export interface ProfileDraft {
  sex: '' | 'male' | 'female';
  birth_date: string;
  /** Feet, or centimeters */
  height: string;
  inches: string;
  weight: string;
  activity: ProfileInput['activity'];
  goal: ProfileInput['goal'];
  life_stage: ProfileInput['life_stage'];
  protein: string;
  carbs: string;
  fat: string;
  units: UnitSystem;
  use_phone_activity: boolean;
  use_phone_weight: boolean;
}

function heightFields(cm: number | null, units: UnitSystem) {
  if (!cm) return { height: '', inches: '' };
  if (units === 'metric') return { height: String(Math.round(cm)), inches: '' };
  const { feet, inches } = toFeet(cm);
  return { height: String(feet), inches: String(inches) };
}

const weightField = (kg: number | null, units: UnitSystem) =>
  kg ? amountText(Math.round((units === 'us' ? toPounds(kg) : kg) * 10) / 10) : '';

export function startDraft(profile: Profile): ProfileDraft {
  return {
    sex: profile.sex ?? '',
    birth_date: profile.birth_date ?? '',
    ...heightFields(profile.height_cm, profile.units),
    weight: weightField(profile.weight_kg, profile.units),
    activity: profile.activity,
    goal: profile.goal,
    life_stage: profile.life_stage,
    protein: amountText(profile.protein_pct),
    carbs: amountText(profile.carbs_pct),
    fat: amountText(profile.fat_pct),
    units: profile.units,
    use_phone_activity: profile.use_phone_activity,
    use_phone_weight: profile.use_phone_weight,
  };
}

export const ageOn = (birthDate: string, day: string) =>
  Number(day.slice(0, 4)) - Number(birthDate.slice(0, 4)) - (day.slice(5) < birthDate.slice(5) ? 1 : 0);

/** Whether the amounts for pregnancy and breastfeeding can apply, which are for women from 19 to 50 */
export function hasLifeStages(draft: ProfileDraft, day: string): boolean {
  if (draft.sex !== 'female' || !draft.birth_date) return false;
  const age = ageOn(draft.birth_date, day);
  return age >= 19 && age <= 50;
}

/** Whether nobody has changed where the calories come from. Then the recommended ranges apply: see targets.py. */
export const hasUsualSplit = ({ protein, carbs, fat }: ProfileDraft) =>
  [protein, carbs, fat].map(parseAmount).join() === '20,50,30';

export type ProfileErrors = Partial<Record<'height' | 'weight' | 'macros', string>>;

/** Turn what was typed into what the server takes, or say what's wrong with it. Anything can be left empty. */
export function readDraft(draft: ProfileDraft, day: string): { input: ProfileInput | null; errors: ProfileErrors } {
  const errors: ProfileErrors = {};

  let height: number | null = null;
  if (draft.height.trim() || draft.inches.trim()) {
    const whole = parseAmount(draft.height || '0');
    const inches = draft.units === 'us' ? parseAmount(draft.inches || '0') : 0;
    height = whole === null || inches === null ? null : draft.units === 'us' ? fromFeet(whole, inches) : whole;
    if (height === null || height < 100 || height > 250) errors.height = 'Check the height.';
  }

  let weight: number | null = null;
  if (draft.weight.trim()) {
    const value = parseAmount(draft.weight);
    weight = value === null ? null : draft.units === 'us' ? fromPounds(value) : value;
    if (weight === null || weight < 25 || weight > 400) errors.weight = 'Check the weight.';
  }

  const macros = [draft.protein, draft.carbs, draft.fat].map(parseAmount);
  const total = macros.reduce<number>((sum, value) => sum + (value ?? NaN), 0);
  if (!(Math.abs(total - 100) <= 0.5)) {
    errors.macros = Number.isNaN(total) ? 'Enter all three as percentages.' : `These add up to ${amountText(total)}%. They have to make 100%.`;
  }

  if (Object.keys(errors).length) return { input: null, errors };
  return {
    errors,
    input: {
      sex: draft.sex || null,
      birth_date: draft.birth_date || null,
      height_cm: height && Math.round(height * 10) / 10,
      weight_kg: weight && Math.round(weight * 100) / 100,
      activity: draft.activity,
      goal: draft.goal,
      life_stage: hasLifeStages(draft, day) ? draft.life_stage : 'none',
      protein_pct: macros[0]!,
      carbs_pct: macros[1]!,
      fat_pct: macros[2]!,
      units: draft.units,
      // Readings from a phone that don't say which time zone they're in use this one
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      use_phone_activity: draft.use_phone_activity,
      use_phone_weight: draft.use_phone_weight,
    },
  };
}

/** The draft with its height and weight in the other system */
export function switchUnits(draft: ProfileDraft, units: UnitSystem, day: string): ProfileDraft {
  if (units === draft.units) return draft;
  const { input } = readDraft({ ...draft, protein: '20', carbs: '50', fat: '30' }, day);
  return {
    ...draft,
    units,
    ...heightFields(input?.height_cm ?? null, units),
    weight: weightField(input?.weight_kg ?? null, units),
  };
}
