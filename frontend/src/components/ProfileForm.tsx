import { useState, type ReactNode } from 'react';

import { useProfilePreview } from '../api';
import { today } from '../lib/dates';
import { round } from '../lib/format';
import { goalText } from '../lib/nutrients';
import { hasLifeStages, hasUsualSplit, readDraft, startDraft, switchUnits, type ProfileDraft } from '../lib/profile';
import { useDebounced } from '../lib/useDebounced';
import type { EnergyEstimate, Profile, ProfileInput, ProfilePreview } from '../types';
import { Choices, Input, SelectField, TextField } from './ui';

const ACTIVITIES: [ProfileInput['activity'], string][] = [
  ['sedentary', 'Mostly sitting, little exercise'],
  ['light', 'Light exercise 1 to 3 days a week'],
  ['moderate', 'Moderate exercise 3 to 5 days a week'],
  ['very', 'Hard exercise 6 or 7 days a week'],
];

const GOALS: [ProfileInput['goal'], string, string][] = [
  ['lose_faster', 'Lose about 1 lb a week', 'Lose about 0.5 kg a week'],
  ['lose', 'Lose about ½ lb a week', 'Lose about 0.25 kg a week'],
  ['maintain', 'Stay at my weight', 'Stay at my weight'],
  ['gain', 'Gain about ½ lb a week', 'Gain about 0.25 kg a week'],
  ['gain_faster', 'Gain about 1 lb a week', 'Gain about 0.5 kg a week'],
];

/** Why the calories aren't simply what the goal comes to */
const ADJUSTMENTS: Record<NonNullable<EnergyEstimate['adjusted_for']>, string> = {
  minimum: 'Your goal would go lower than that, but eating less is something to plan with a doctor or dietitian.',
  underweight: 'You’re already light for your height, so this doesn’t aim for losing weight.',
  age: 'Under 19, this doesn’t aim for losing weight, because you may still be growing.',
  life_stage: 'This doesn’t aim for losing weight while you’re pregnant or breastfeeding.',
};

/**
 * What the daily targets are worked out from.
 *
 * Shows the targets as the form is filled in. Everything is optional: without
 * a full profile, the targets are the general ones food labels use.
 */
export function ProfileForm({ profile, formId, onSave, children }: {
  profile: Profile;
  formId: string;
  onSave: (input: ProfileInput) => void;
  children?: ReactNode;
}) {
  const [draft, setDraft] = useState(() => startDraft(profile));
  const [tried, setTried] = useState(false);
  const day = today();
  const { input, errors } = readDraft(draft, day);
  const set = (changes: Partial<ProfileDraft>) => setDraft((current) => ({ ...current, ...changes }));
  const text = (key: 'height' | 'inches' | 'weight' | 'protein' | 'carbs' | 'fat') => ({
    value: draft[key],
    onChange: (event: { target: { value: string } }) => set({ [key]: event.target.value }),
    inputMode: 'decimal' as const,
    autoComplete: 'off',
  });
  const us = draft.units === 'us';

  return (
    <form
      id={formId} className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-x-10"
      onSubmit={(event) => { event.preventDefault(); if (input) onSave(input); else setTried(true); }}
    >
      <div className="space-y-8">
        <fieldset className="space-y-4">
          <Legend>About you</Legend>
          <Choices
            label="Units" value={draft.units} onChange={(units) => setDraft(switchUnits(draft, units, day))}
            options={[{ value: 'us', label: 'Pounds and feet' }, { value: 'metric', label: 'Metric' }]}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField label="Sex" value={draft.sex} onChange={(event) => set({ sex: event.target.value as ProfileDraft['sex'] })} hint="The recommended amounts differ.">
              <option value="">Not set</option>
              <option value="female">Female</option>
              <option value="male">Male</option>
            </SelectField>
            <TextField label="Birth date" type="date" value={draft.birth_date} max={day} onChange={(event) => set({ birth_date: event.target.value })} />
            <div>
              <p className="mb-1 font-bold">Height</p>
              <div className="flex gap-2">
                <Input aria-label={us ? 'Height, feet' : 'Height'} unit={us ? 'ft' : 'cm'} className="flex-1" {...text('height')} />
                {us && <Input aria-label="Height, inches" unit="in" className="flex-1" {...text('inches')} />}
              </div>
              {tried && errors.height && <FieldError>{errors.height}</FieldError>}
            </div>
            <TextField
              label="Weight" unit={us ? 'lb' : 'kg'} {...text('weight')} error={tried ? errors.weight : null}
              hint={draft.use_phone_weight && profile.phone_weight_kg ? 'Your phone’s latest weight is used instead.' : undefined}
            />
          </div>
          {hasLifeStages(draft, day) && (
            <SelectField label="Pregnancy and breastfeeding" value={draft.life_stage} onChange={(event) => set({ life_stage: event.target.value as ProfileDraft['life_stage'] })}>
              <option value="none">Neither</option>
              <option value="pregnant">Pregnant</option>
              <option value="breastfeeding">Breastfeeding</option>
            </SelectField>
          )}
        </fieldset>

        <fieldset className="space-y-4">
          <Legend>Calories</Legend>
          <SelectField
            label="Activity" value={draft.activity} onChange={(event) => set({ activity: event.target.value as ProfileDraft['activity'] })}
            disabled={draft.use_phone_activity}
            hint={draft.use_phone_activity ? 'Your phone’s active calories are added each day instead.' : undefined}
          >
            {ACTIVITIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </SelectField>
          <SelectField label="Goal" value={draft.goal} onChange={(event) => set({ goal: event.target.value as ProfileDraft['goal'] })}>
            {GOALS.map(([value, pounds, kilograms]) => <option key={value} value={value}>{us ? pounds : kilograms}</option>)}
          </SelectField>
          <div>
            <p className="mb-1 font-bold">Where the calories come from</p>
            <div className="grid grid-cols-3 gap-3">
              <TextField label="Protein" unit="%" {...text('protein')} />
              <TextField label="Carbs" unit="%" {...text('carbs')} />
              <TextField label="Fat" unit="%" {...text('fat')} />
            </div>
            {errors.macros ? <FieldError>{errors.macros}</FieldError> : (
              <p className="mt-1 text-sm text-quiet">
                {hasUsualSplit(draft) ? 'This split comes with the recommended ranges, such as 45% to 65% for carbs.'
                  : 'Carbs and fat can be 5 points more or less than this. Protein can be more.'}
              </p>
            )}
          </div>
        </fieldset>
      </div>
      <Preview input={input} />
      <div className="space-y-4">{children}</div>
    </form>
  );
}

const Legend = ({ children }: { children: ReactNode }) => (
  <legend className="rule-medium mb-3 w-full pt-2 text-xl font-extrabold">{children}</legend>
);

const FieldError = ({ children }: { children: ReactNode }) => (
  <p role="alert" className="mt-1 text-sm font-bold text-over">{children}</p>
);

/** The targets the form comes to, as it's filled in */
function Preview({ input }: { input: ProfileInput | null }) {
  // Compared as text, because a new object is made at every keystroke
  const settled = useDebounced(JSON.stringify(input), 300);
  const { data, error } = useProfilePreview(JSON.parse(settled) as ProfileInput | null);
  return (
    <aside aria-label="Your targets" aria-live="polite" className="border border-ink p-3 lg:sticky lg:top-20 lg:row-span-2 lg:self-start">
      <h2 className="text-xl">Your daily targets</h2>
      {error ? <p className="mt-2 font-bold text-over">{error.message}</p> : data && <Amounts {...data} />}
    </aside>
  );
}

function Amounts({ energy, targets }: ProfilePreview) {
  const calories = targets.energy.target!;
  return (
    <>
      <p className="rule-thick mt-1 flex items-end justify-between pt-2 leading-none font-black">
        <span className="text-2xl">Calories</span>
        <span className="text-4xl">{round(calories)}</span>
      </p>
      <ul className="rule-medium mt-2">
        {([['protein', 'Protein'], ['carbs', 'Carbohydrate'], ['fat', 'Fat'], ['fiber', 'Fiber']] as const).map(([key, name]) => (
          <li key={key} className="flex justify-between border-b border-hairline py-1.5">
            <b>{name}</b> {goalText(key, targets[key], 'g')}
          </li>
        ))}
      </ul>
      <div className="mt-3 space-y-2 text-sm">
        {energy ? (
          <>
            <p>You use about {round(energy.maintenance)} calories a day. This is an estimate, so adjust it if your weight goes another way than you want.</p>
            {Math.round(calories) !== Math.round(energy.calories) ? (
              <p>You set the calories yourself, under Daily targets. From this form they’d be {round(energy.calories)}.</p>
            ) : energy.adjusted_for && <p>{ADJUSTMENTS[energy.adjusted_for]}</p>}
          </>
        ) : (
          <p>These are the general amounts from food labels. Fill in sex, birth date, height, and weight to get your own.</p>
        )}
        <p className="text-quiet">Vitamins and minerals get a target too, for your age and sex.</p>
      </div>
    </>
  );
}
