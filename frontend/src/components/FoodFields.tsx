import { Plus, Trash2 } from 'lucide-react';
import type { KeyboardEvent } from 'react';

import type { FoodDraft } from '../lib/foodForm';
import { INDENT } from '../lib/nutrients';
import type { LabelReading, Nutrient } from '../types';
import { LabelLines } from './LabelPhoto';
import { Button, Checkbox, IconButton, Input, TextField, cx } from './ui';

/** What every part of the form for a food needs. With a photo of the label, they leave out what's only about typing. */
interface Part {
  draft: FoodDraft;
  set: (changes: Partial<FoodDraft>) => void;
  error?: string;
}

/** Something a label says, and which photo it's on. Null if it wasn't found, and undefined if there's no photo. */
type OnPhoto<Reading> = (Reading & { photo: number }) | null | undefined;
export type Seen = OnPhoto<LabelReading['nutrients'][number]>;
export type SeenServing = OnPhoto<NonNullable<LabelReading['serving']>>;

const HARD_TO_READ = 'This was hard to read, so check it.';
/** For numbers that aren't the ones on the photo */
const WHY: Record<NonNullable<NonNullable<Seen>['why']>, string> = {
  insignificant: 'The label says it’s not a significant source of this.',
  less_than: '“Less than” counts as half.',
  added_up: 'These lines, added up.',
  salt: '40% of the salt is sodium.',
  with_fiber: 'With the fiber, as US labels have it.',
  kilojoules: 'Converted from kilojoules.',
  iu: 'Converted from IU.',
  old_percentage: 'Worked out from the percentage.',
};
const NotFound = () => <p className="text-sm text-quiet">Not found on the photo</p>;

/** After a photo, there's more to check below a box. So the return key only closes the keyboard, and doesn't save yet. */
const CLOSES_KEYBOARD = {
  enterKeyHint: 'done',
  onKeyDown: (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    event.currentTarget.blur();
  },
} as const;

export const Name = ({ draft, set, error, autoFocus, photo }: Part & { autoFocus: boolean; photo: boolean }) => (
  <TextField
    label="Name" value={draft.name} error={error} onChange={(event) => set({ name: event.target.value })} autoFocus={autoFocus}
    maxLength={200} {...(photo && CLOSES_KEYBOARD)}
  />
);

/** What else isn't on the Nutrition Facts */
export function Basics({ draft, set, photo }: Part & { photo: boolean }) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-x-3 gap-y-4">
        <TextField label="Brand" value={draft.brand} onChange={(event) => set({ brand: event.target.value })} maxLength={200} />
        <TextField label="Barcode" value={draft.barcode} onChange={(event) => set({ barcode: event.target.value })} inputMode="numeric" autoComplete="off" maxLength={20} />
      </div>
      <Checkbox
        label="This is a supplement" checked={draft.supplement} onChange={(event) => set({ supplement: event.target.checked })}
        hint={!photo && 'Vitamins, fish oil, and the like. They get their own section in the diary.'}
      />
    </div>
  );
}

export function Serving({ draft, set, error, seen }: Part & { seen: SeenServing }) {
  const typing = seen === undefined;
  return (
    <div className="rule-thin mt-2 pt-2 pb-3">
      <div className="flex flex-wrap gap-3">
        <div className="min-w-38 flex-1">
          <p className="mb-1 font-bold">Serving size</p>
          <div className="flex gap-2">
            <Input
              aria-label="Serving size, amount" value={draft.servingAmount} inputMode="decimal" autoComplete="off" aria-invalid={!!error}
              onChange={(event) => set({ servingAmount: event.target.value })} className="w-17 shrink-0"
            />
            <Input
              aria-label="Serving size, unit" value={draft.servingUnit} autoComplete="off" maxLength={100}
              onChange={(event) => set({ servingUnit: event.target.value })} className="min-w-0 flex-1"
              {...(!typing && CLOSES_KEYBOARD)}
            />
          </div>
        </div>
        {(!draft.supplement || draft.weight) && (
          <div className="w-36">
            <p className="mb-1 font-bold">Weight of that</p>
            <div className="flex gap-2">
              <Input
                aria-label="Weight of a serving" value={draft.weight} inputMode="decimal" autoComplete="off"
                onChange={(event) => set({ weight: event.target.value })} className="min-w-0 flex-1"
              />
              <select
                aria-label="Weight unit" value={draft.weightUnit} className="field w-18 shrink-0"
                onChange={(event) => set({ weightUnit: event.target.value as 'g' | 'ml' })}
              >
                <option>g</option>
                <option>ml</option>
              </select>
            </div>
          </div>
        )}
      </div>
      {seen && <div className="mt-2"><LabelLines lines={seen.where} photo={seen.photo} className="gap-1" /></div>}
      {seen === null && <NotFound />}
      {seen && !seen.sure && <p className="text-sm font-bold">{HARD_TO_READ}</p>}
      {error && <p role="alert" className="mt-1 text-sm font-bold text-over">{error}</p>}
      {typing && (
        <p className="mt-1.5 text-sm text-quiet">
          {draft.supplement
            ? 'Write it like the label, such as 1 softgel or 2 gummies.'
            : 'Write it like the label: 2 cookies, 30 g. Without a weight, you can only log it by the serving.'}
        </p>
      )}
    </div>
  );
}

export function NutrientField({ nutrient, depth, value, error, seen, onChange }: {
  nutrient: Nutrient;
  depth: number;
  value: string;
  error?: string;
  seen: Seen;
  onChange: (text: string) => void;
}) {
  const id = `nutrient-${nutrient.key}`;
  const main = ['energy', 'fat', 'carbs', 'protein'].includes(nutrient.key);
  const unit = /%|iu$/i.test(value.trim()) ? '' : nutrient.unit;
  // Once someone has changed it, they've checked it
  const asRead = !!seen && value === seen.text, unsure = asRead && !seen.sure, why = asRead && seen.why;
  return (
    <li
      className={cx(
        'rule-thin grid grid-cols-[minmax(0,1fr)_7rem] gap-x-2', seen === undefined ? 'items-center py-1' : 'items-end py-1.5',
        unsure && '-mx-3 bg-wash px-3',
      )}
    >
      <div className={INDENT[depth]}>
        <label htmlFor={id} className={cx('block leading-tight', main && 'font-extrabold')}>
          {nutrient.key === 'energy' ? 'Calories' : nutrient.name}
        </label>
        {seen && <LabelLines lines={seen.where} photo={seen.photo} className="justify-between gap-1" />}
        {seen === null && <NotFound />}
      </div>
      <div className="relative">
        <input
          id={id} value={value} onChange={(event) => onChange(event.target.value)} inputMode="decimal" autoComplete="off"
          aria-invalid={!!error} aria-describedby={cx((why || unsure) && `${id}-hint`, error && `${id}-error`) || undefined}
          className={cx('field min-h-10 text-right', unit && 'pr-12')}
        />
        <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-quiet">{unit}</span>
      </div>
      {(why || unsure) && (
        <p id={`${id}-hint`} className={cx('col-span-2 text-sm', INDENT[depth])}>
          {why && <span className="text-quiet">{WHY[why]}</span>} {unsure && <b>{HARD_TO_READ}</b>}
        </p>
      )}
      {error && <p id={`${id}-error`} className="col-span-2 text-right text-sm font-bold text-over">{error}</p>}
    </li>
  );
}

/** Other ways to measure a food, beyond the serving on its label */
export function Measures({ draft, set, error, photo }: Part & { photo: boolean }) {
  const { measures, weightUnit } = draft;
  const change = (index: number, changes: Partial<FoodDraft['measures'][number]>) =>
    set({ measures: measures.map((measure, i) => (i === index ? { ...measure, ...changes } : measure)) });
  if (!draft.weight.trim()) return null;
  const list = (
    <>
      <p className="mb-3 text-quiet">For logging it another way, such as a slice, a cup, or the whole package.</p>
      <ul className="space-y-2">
        {measures.map((measure, index) => (
          <li key={index} className="flex items-end gap-2">
            <TextField label="One" aria-label="Measure" value={measure.label} onChange={(event) => change(index, { label: event.target.value })} className="flex-1" maxLength={100} />
            <TextField label="Weighs" aria-label={`Weight of one ${measure.label}`} unit={weightUnit} value={measure.weight} onChange={(event) => change(index, { weight: event.target.value })} inputMode="decimal" className="w-32" />
            <IconButton icon={Trash2} label="Remove this measure" onClick={() => set({ measures: measures.filter((_, i) => i !== index) })} />
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="mt-1 text-sm font-bold text-over">{error}</p>}
      <Button look="quiet" icon={Plus} className="-ml-4" onClick={() => set({ measures: [...measures, { label: '', weight: '' }] })}>
        Add a measure
      </Button>
    </>
  );
  return photo ? (
    <details className="rule-thin mt-5 -mb-3" open={measures.length > 0 || undefined}>
      <summary className="py-2 font-extrabold text-berry">Other measures</summary>
      {list}
    </details>
  ) : (
    <fieldset className="rule-medium mt-8 pt-2">
      <legend className="sr-only">Other measures</legend>
      <h2 className="text-xl">Other measures</h2>
      {list}
    </fieldset>
  );
}
