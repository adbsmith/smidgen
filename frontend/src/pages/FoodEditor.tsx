import { Trash2 } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';

import { readLabel, useCanReadLabels, useDeleteFood, useFood, useSaveFood } from '../api';
import { Dialog } from '../components/Dialog';
import { Basics, Name, NutrientField, Serving, type Seen } from '../components/FoodFields';
import { LabelPhotos, PhotographAgain, PhotographLabel } from '../components/LabelPhoto';
import { LeaveDialog } from '../components/LeaveDialog';
import { useToast } from '../components/Toast';
import { Button, Checkbox, ErrorNote, Loading, PageHeader, cx } from '../components/ui';
import { today } from '../lib/dates';
import {
  caloriesDisagree, draftFrom, emptyFood, parseNutrient, readFood, type FoodDraft, type FoodErrors,
} from '../lib/foodForm';
import { listText, nutrientInText, round } from '../lib/format';
import type { LabelPhoto as Photo } from '../lib/iphone';
import { ON_A_SUPPLEMENT, ON_THE_LABEL, atTheThickLine, fillIn, toCheck } from '../lib/label';
import { LABEL_SECTIONS, depthIn, useNutrientIndex } from '../lib/nutrients';
import { useOverlay } from '../lib/overlay';
import { useUnsaved } from '../lib/useUnsaved';
import { SECTIONS, type BarcodeResult, type Food, type LabelReading, type Meal, type Nutrients } from '../types';

/** What comes along in the browser's history, rather than in the address */
export interface EditorState {
  /** How many steps it is back to the diary */
  overlayDepth?: number;
  /** A scanned product that isn't complete enough to be a food yet */
  known?: BarcodeResult['known'];
}

/**
 * Adds a food from its label, or changes one. ?copy=12 starts from another
 * food, and ?barcode= from a scan. ?meal=lunch&day= says where to go back to
 * when it's done, and ?label=photo opens the iPhone's camera first.
 */
export function FoodEditor() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const known = (useLocation().state as EditorState | null)?.known;
  const sourceId = Number(id ?? params.get('copy')) || null;
  const { data, error } = useFood(sourceId);
  const nutrients = useNutrientIndex();

  if (error) return <ErrorNote error={error} />;
  if ((sourceId && !data) || !nutrients.size) return <Loading />;
  const start = data || known ? draftFrom((data ?? known)!) : emptyFood({ supplement: params.get('meal') === 'supplements' });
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
  // After a photo of the label, the form is for checking it: what's on it, in its order
  const [listed, setListed] = useState<string[]>([]);
  const label = useLabel((reading) => {
    setListed(toCheck(listed, reading, draft));
    setDraft((current) => fillIn(current, reading, nutrients));
  }, params.get('label') === 'photo');
  const checking = label.photos.length > 0;

  // What isn't filled in right can be far from the button that was just pressed
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), [errors]);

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
        if (SECTIONS.includes(meal)) {
          // Back to the meal it was made for, to say how much of it. After a change, that's where it was opened from.
          const day = params.get('day') ?? today();
          const depth = (location.state as EditorState | null)?.overlayDepth;
          if (food && depth) return void navigate(-1);
          void navigate(`/day/${day}?add=${saved.supplement ? 'supplements' : meal}&food=${saved.id}`, {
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
  const row = (key: string, _: number, list: string[]) => (
    <NutrientField
      key={key} nutrient={nutrients.get(key)!} depth={depthIn(list, key, nutrients)} value={draft.nutrients[key] ?? ''}
      error={errors.nutrients[key]} seen={seen(key)} onChange={(text) => setNutrient(key, text)}
    />
  );
  // What to show right away, above and below the label's thick line
  const groups = (checking ? (draft.supplement ? [listed] : atTheThickLine(listed)) : draft.supplement ? ON_A_SUPPLEMENT : ON_THE_LABEL)
    .map((keys) => keys.filter((key) => nutrients.has(key)));
  const shown = new Set(groups.flat());
  const rest = LABEL_SECTIONS.map(({ title, keys }) => ({
    title: title ?? (draft.supplement ? 'Calories, fat, carbohydrate, and protein' : 'More about fat and carbohydrate'),
    keys: (title === null ? ['energy', ...keys] : keys).filter((key) => !shown.has(key) && nutrients.has(key)),
  })).filter(({ keys }) => keys.length);
  function seen(key: string): Seen {
    return checking ? label.found.get(key) ?? (shown.has(key) ? null : undefined) : undefined;
  }
  // After saving with a mistake in the serving sizes, each message goes as soon as that's put right
  const now = errors.serving || errors.weight || errors.measures ? readFood(draft, nutrients).errors : errors;
  const live: FoodErrors = { ...errors, serving: now.serving, weight: now.weight, measures: now.measures };
  const hasErrors = !!(live.name || live.serving || live.weight || live.measures || Object.keys(live.nutrients).length);

  const basics = <Basics draft={draft} set={set} photo={checking} />;
  return (
    <form ref={form} onSubmit={submit} noValidate className="max-w-xl">
      <PageHeader title={checking ? 'Check the label' : `${food ? 'Change' : 'New'} ${draft.supplement ? 'supplement' : 'food'}`}>
        {checking && <PhotographAgain busy={label.busy} onTake={label.take} />}
      </PageHeader>
      <div className="space-y-4">
        <ErrorNote error={label.error} />
        {!checking && label.canRead && <PhotographLabel busy={label.busy} onTake={label.take} />}
        <Name draft={draft} set={set} error={errors.name} autoFocus={!food && !checking} photo={checking} />
        {checking ? (
          <>
            <LabelPhotos photos={label.photos} />
            <WhatToCheck keys={[...shown]} found={label.found} usual={label.usual} />
          </>
        ) : basics}
      </div>

      <div className={cx(checking ? 'my-6' : 'mt-8', 'border border-ink p-3')}>
        <div className="@container">
          <h2 className={cx('leading-none font-black tracking-[-0.02em] whitespace-nowrap', draft.supplement ? 'text-[11.6cqw]' : 'text-[13.9cqw]')}>
            {draft.supplement ? 'Supplement Facts' : 'Nutrition Facts'}
          </h2>
        </div>
        <Serving draft={draft} set={set} errors={live} seen={checking ? label.serving : undefined} />
        <div className="rule-thick pt-1.5">
          <p className="mb-1 text-sm font-extrabold">Amount per {serving}</p>
          {!checking && (
            <p className="mb-1 text-sm text-quiet">
              For vitamins and minerals, you can type the percentage from the label, like 15%
              {draft.supplement && ', or an amount in IU, like 2000 IU'}. Leave out what the label doesn’t say.
            </p>
          )}
          {groups.map((keys, index) => keys.length > 0 && <ul key={index} className={cx(index > 0 && 'rule-thick')}>{keys.map(row)}</ul>)}
          {expected !== null && (
            <p role="status" className="my-2 bg-wash p-3 text-sm">
              The protein, carbohydrate, and fat come to about {round(expected)} calories. Check that the numbers are right.
            </p>
          )}
          <details className="rule-medium" open={Object.keys(errors.nutrients).some((key) => !shown.has(key)) || undefined}>
            <summary className="py-2 font-extrabold text-berry">
              {checking ? 'Something else on the label'
                : draft.supplement ? 'Calories, amino acids, and others' : 'More vitamins, minerals, and others'}
            </summary>
            {rest.map(({ title, keys }) => (
              <section key={title} className="mb-3">
                <h3 className="text-base">{title}</h3>
                <ul>{keys.map(row)}</ul>
              </section>
            ))}
          </details>
        </div>
      </div>

      {checking && basics}

      <div className={cx('rule-medium space-y-4 pt-4', checking ? 'mt-5' : 'mt-8')}>
        {food && (
          <Checkbox
            label="Also correct it where it’s already logged" checked={fixDiary} onChange={(event) => setFixDiary(event.target.checked)}
            hint={draft.supplement && !start.supplement
              ? 'It moves to Supplements there, too.' : 'For fixing a mistake. If the product itself changed, leave this off.'}
          />
        )}
        <ErrorNote error={save.error ?? (hasErrors ? 'Something isn’t filled in right. Look for the red text above.' : null)} />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={save.isPending}>{food ? 'Save' : `Add ${draft.supplement ? 'supplement' : 'food'}`}</Button>
          <Button look="quiet" onClick={() => navigate(-1)}>Cancel</Button>
          {food && <Button look="danger" icon={Trash2} className="ml-auto" onClick={() => open({ delete: 'yes' })}>Delete</Button>}
        </div>
      </div>

      {food && overlay.has('delete') && <DeleteFood food={food} onClose={close} onDeleted={letGo} />}
      <LeaveDialog blocker={blocker} />
    </form>
  );
}

/** Says what to look at after a photo of a label */
function WhatToCheck({ keys, found, usual }: {
  keys: string[];
  found: Map<string, NonNullable<Seen>>;
  /** What's on every label like this one */
  usual: readonly string[];
}) {
  const nutrients = useNutrientIndex();
  const list = (title: string, some: string[]) => some.length > 0 && (
    <p><b>{title}</b> {listText(some.map((key) => nutrientInText(nutrients.get(key)!.name)))}</p>
  );
  return (
    <div role="status" className="space-y-1 bg-wash p-3">
      <p>Check each number against the photo.</p>
      {list('Hard to read:', keys.filter((key) => found.get(key)?.sure === false))}
      {list('Not found:', keys.filter((key) => !found.has(key) && usual.includes(key)))}
    </div>
  );
}

/** Photographs labels for a form, and remembers what was found where */
function useLabel(onRead: (reading: LabelReading) => void, openNow: boolean) {
  const canRead = useCanReadLabels();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  // There can be more than one, for a label that goes around a bottle
  const [taken, setTaken] = useState<{ photo: Photo; reading: LabelReading }[]>([]);
  const latest = useRef(onRead);
  useEffect(() => {
    latest.current = onRead;
  });

  const take = useCallback(async (from: 'camera' | 'library') => {
    setBusy(true);
    setError(null);
    try {
      const result = await readLabel(from);
      if (result) {
        setTaken((before) => [...before, result]);
        latest.current(result.reading);
      }
    } catch (problem) {
      setError(problem);
    } finally {
      setBusy(false);
    }
  }, []);

  // Pressing "Photograph the label" was asking for the camera, so it opens by itself the first time
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current || !openNow || !canRead) return;
    opened.current = true;
    void take('camera');
  }, [canRead, openNow, take]);

  return {
    canRead, busy, error, take,
    photos: taken.map(({ photo }) => photo),
    serving: taken.flatMap(({ reading }, photo) => (reading.serving ? [{ ...reading.serving, photo }] : [])).at(-1) ?? null,
    found: new Map(taken.flatMap(({ reading }, photo) => reading.nutrients.map((nutrient) => [nutrient.key, { ...nutrient, photo }]))),
    usual: taken.flatMap(({ reading }) => reading.order),
  };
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
