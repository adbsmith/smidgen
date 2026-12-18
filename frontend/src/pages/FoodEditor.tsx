import { Plus, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';

import { useDeleteFood, useFood, useSaveFood } from '../api';
import { Dialog } from '../components/Dialog';
import { LeaveDialog } from '../components/LeaveDialog';
import { useToast } from '../components/Toast';
import { Button, Checkbox, ErrorNote, IconButton, Input, Loading, PageHeader, TextField, cx } from '../components/ui';
import { today } from '../lib/dates';
import {
  caloriesDisagree, draftFrom, emptyFood, parseNutrient, readFood, type FoodDraft, type FoodErrors,
} from '../lib/foodForm';
import { round } from '../lib/format';
import { LABEL_SECTIONS, useNutrientIndex } from '../lib/nutrients';
import { useOverlay } from '../lib/overlay';
import { useUnsaved } from '../lib/useUnsaved';
import { MEALS, type Food, type Meal, type Nutrients } from '../types';

// The order on a US label
const ON_THE_LABEL = [
  'energy', 'fat', 'saturated_fat', 'trans_fat', 'cholesterol', 'sodium', 'carbs', 'fiber', 'sugars', 'added_sugars',
  'protein', 'vitamin_d', 'calcium', 'iron', 'potassium',
];

/** Adds a food from its label, or changes one. ?copy=12 starts from another food, and ?barcode= from a scan. */
export function FoodEditor() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const sourceId = Number(id ?? params.get('copy')) || null;
  const { data, error } = useFood(sourceId);
  const nutrients = useNutrientIndex();

  if (error) return <ErrorNote error={error} />;
  if ((sourceId && !data) || !nutrients.size) return <Loading />;
  const start = data ? draftFrom(data) : emptyFood({ barcode: params.get('barcode') ?? '' });
  // A copy is a different food, so it can't have the same barcode
  return <Form key={id ?? 'new'} start={id ? start : { ...start, barcode: params.get('barcode') ?? '' }} food={id ? data! : null} />;
}

function Form({ start, food }: { start: FoodDraft; food: Food | null }) {
  const [draft, setDraft] = useState(start);
  const [errors, setErrors] = useState<FoodErrors>({ nutrients: {} });
  const [fixDiary, setFixDiary] = useState(false);
  const nutrients = useNutrientIndex();
  const save = useSaveFood(food?.id ?? null);
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const [params] = useSearchParams();
  const { params: overlay, open, close } = useOverlay();
  const { blocker, letGo } = useUnsaved(draft !== start);

  const set = (changes: Partial<FoodDraft>) => setDraft((current) => ({ ...current, ...changes }));
  const setNutrient = (key: string, text: string) =>
    setDraft((current) => ({ ...current, nutrients: { ...current.nutrients, [key]: text } }));

  function submit(event: FormEvent) {
    event.preventDefault();
    const { input, errors: found } = readFood(draft, nutrients);
    setErrors(found);
    if (!input) return;
    save.mutate({ ...input, ...(food && { update_diary: fixDiary }) }, {
      onSuccess: (saved) => {
        letGo();
        const meal = params.get('meal') as Meal;
        if (!food && MEALS.includes(meal)) {
          // Back to the meal it was made for, to say how much of it
          const day = params.get('day') ?? today();
          const depth = (location.state as { overlayDepth?: number } | null)?.overlayDepth;
          void navigate(`/day/${day}?add=${meal}&food=${saved.id}`, {
            replace: true, state: depth ? { overlayDepth: depth + 1 } : null,
          });
        } else {
          toast(food ? 'Saved' : `Added ${saved.name}`);
          void navigate('/foods', { replace: true });
        }
      },
    });
  }

  const typed = Object.fromEntries(
    Object.entries(draft.nutrients).map(([key, text]) => [key, parseNutrient(text, nutrients.get(key)!)] as const)
      .filter(([, value]) => value !== null),
  ) as Nutrients;
  const expected = caloriesDisagree(typed);
  const serving = [draft.servingAmount, draft.servingUnit].join(' ').trim() || 'serving';
  const row = (key: string) => (
    <NutrientField
      key={key} nutrient={nutrients.get(key)!} value={draft.nutrients[key] ?? ''} error={errors.nutrients[key]}
      onChange={(text) => setNutrient(key, text)}
    />
  );
  const rest = LABEL_SECTIONS
    .map(({ title, keys }) => ({ title: title ?? 'More about fat and carbohydrate', keys: keys.filter((key) => !ON_THE_LABEL.includes(key)) }));
  const hasErrors = !!(errors.name || errors.serving || errors.measures || Object.keys(errors.nutrients).length);

  return (
    <form onSubmit={submit} noValidate className="max-w-xl">
      <PageHeader title={food ? 'Change food' : 'New food'} />
      <div className="space-y-4">
        <TextField label="Name" value={draft.name} error={errors.name} onChange={(event) => set({ name: event.target.value })} autoFocus={!food} maxLength={200} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Brand" value={draft.brand} onChange={(event) => set({ brand: event.target.value })} maxLength={200} />
          <TextField label="Barcode" value={draft.barcode} onChange={(event) => set({ barcode: event.target.value })} inputMode="numeric" autoComplete="off" maxLength={20} />
        </div>
      </div>

      <div className="mt-8 border border-ink p-3">
        <div className="@container">
          <h2 className="text-[13.9cqw] leading-none font-black tracking-[-0.02em] whitespace-nowrap">Nutrition Facts</h2>
        </div>
        <div className="rule-thin mt-2 pt-2 pb-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <p className="mb-1 font-bold">Serving size</p>
              <div className="flex gap-2">
                <Input
                  aria-label="Serving size, amount" value={draft.servingAmount} inputMode="decimal" autoComplete="off"
                  onChange={(event) => set({ servingAmount: event.target.value })} className="w-20"
                />
                <Input
                  aria-label="Serving size, unit" value={draft.servingUnit} autoComplete="off" maxLength={100}
                  onChange={(event) => set({ servingUnit: event.target.value })} className="min-w-0 flex-1"
                />
              </div>
            </div>
            <div>
              <p className="mb-1 font-bold">Weight of that</p>
              <div className="flex gap-2">
                <Input
                  aria-label="Weight of a serving" value={draft.weight} inputMode="decimal" autoComplete="off"
                  onChange={(event) => set({ weight: event.target.value })} className="min-w-0 flex-1"
                />
                <select
                  aria-label="Weight unit" value={draft.weightUnit} className="field w-20 shrink-0"
                  onChange={(event) => set({ weightUnit: event.target.value as 'g' | 'ml' })}
                >
                  <option>g</option>
                  <option>ml</option>
                </select>
              </div>
            </div>
          </div>
          {errors.serving && <p role="alert" className="mt-1 text-sm font-bold text-over">{errors.serving}</p>}
          <p className="mt-1.5 text-sm text-quiet">
            Write it like the label: 2 cookies, 30 g. Without a weight, you can only log it by the serving.
          </p>
        </div>
        <div className="rule-thick pt-1.5">
          <p className="text-sm font-extrabold">Amount per {serving}</p>
          <p className="mb-1 text-sm text-quiet">
            For vitamins and minerals, you can type the percentage from the label, like 15%. Leave out what the label
            doesn’t say.
          </p>
          <ul>{ON_THE_LABEL.slice(0, 11).map(row)}</ul>
          <ul className="rule-thick">{ON_THE_LABEL.slice(11).map(row)}</ul>
          {expected !== null && (
            <p role="status" className="my-2 bg-wash p-3 text-sm">
              The protein, carbohydrate, and fat come to about {round(expected)} calories. Check that the numbers are right.
            </p>
          )}
          <details className="rule-medium" open={Object.keys(errors.nutrients).some((key) => !ON_THE_LABEL.includes(key)) || undefined}>
            <summary className="py-2 font-extrabold text-berry">More vitamins, minerals, and others</summary>
            {rest.map(({ title, keys }) => (
              <section key={title} className="mb-3">
                <h3 className="text-base">{title}</h3>
                <ul>{keys.filter((key) => nutrients.has(key)).map(row)}</ul>
              </section>
            ))}
          </details>
        </div>
      </div>

      <Measures draft={draft} set={set} error={errors.measures} />

      <div className="rule-medium mt-8 space-y-4 pt-4">
        {food && (
          <Checkbox
            label="Also correct it where it’s already logged" checked={fixDiary} onChange={(event) => setFixDiary(event.target.checked)}
            hint="For fixing a mistake. If the product itself changed, leave this off."
          />
        )}
        <ErrorNote error={save.error ?? (hasErrors ? 'Something isn’t filled in right. Look for the red text above.' : null)} />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={save.isPending}>{food ? 'Save' : 'Add food'}</Button>
          <Button look="quiet" onClick={() => navigate(-1)}>Cancel</Button>
          {food && <Button look="danger" icon={Trash2} className="ml-auto" onClick={() => open({ delete: 'yes' })}>Delete</Button>}
        </div>
      </div>

      {food && overlay.has('delete') && <DeleteFood food={food} onClose={close} onDeleted={letGo} />}
      <LeaveDialog blocker={blocker} />
    </form>
  );
}

function NutrientField({ nutrient, value, error, onChange }: {
  nutrient: { key: string; name: string; unit: string; depth: number };
  value: string;
  error?: string;
  onChange: (text: string) => void;
}) {
  const id = `nutrient-${nutrient.key}`;
  const main = ['energy', 'fat', 'carbs', 'protein'].includes(nutrient.key);
  return (
    <li className="rule-thin py-1">
      <div className="flex items-center gap-3">
        <label htmlFor={id} className={cx('flex-1', main && 'font-extrabold', nutrient.depth === 1 && 'pl-4', nutrient.depth === 2 && 'pl-8')}>
          {nutrient.key === 'energy' ? 'Calories' : nutrient.name}
        </label>
        <div className="relative w-32">
          <input
            id={id} value={value} onChange={(event) => onChange(event.target.value)} inputMode="decimal" autoComplete="off"
            aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined} className="field min-h-10 pr-12 text-right"
          />
          <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-quiet">
            {value.trim().endsWith('%') ? '' : nutrient.unit}
          </span>
        </div>
      </div>
      {error && <p id={`${id}-error`} className="text-right text-sm font-bold text-over">{error}</p>}
    </li>
  );
}

/** Other ways to measure a food, beyond the serving on its label */
function Measures({ draft, set, error }: { draft: FoodDraft; set: (changes: Partial<FoodDraft>) => void; error?: string }) {
  const { measures, weightUnit } = draft;
  const change = (index: number, changes: Partial<FoodDraft['measures'][number]>) =>
    set({ measures: measures.map((measure, i) => (i === index ? { ...measure, ...changes } : measure)) });
  if (!draft.weight.trim()) return null;
  return (
    <fieldset className="rule-medium mt-8 pt-2">
      <legend className="sr-only">Other measures</legend>
      <h2 className="text-xl">Other measures</h2>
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
    </fieldset>
  );
}

function DeleteFood({ food, onClose, onDeleted }: { food: Food; onClose: () => void; onDeleted: () => void }) {
  const remove = useDeleteFood();
  const navigate = useNavigate();
  const toast = useToast();
  return (
    <Dialog
      title="Delete this food?" onClose={onClose}
      footer={(
        <Button
          look="danger" className="w-full" busy={remove.isPending}
          onClick={() => remove.mutate(food.id, {
            onSuccess: () => { onDeleted(); toast(`Deleted ${food.name}`); void navigate('/foods', { replace: true }); },
          })}
        >
          Delete
        </Button>
      )}
    >
      <ErrorNote error={remove.error} />
      <p><b>{food.name}</b> won’t come up in search anymore. Diaries and recipes that have it keep it.</p>
    </Dialog>
  );
}
