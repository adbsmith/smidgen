import { Camera, Images, Pencil, ScanBarcode } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';

import {
  scanBarcode, useAddEntry, useAddQuickEntry, useCanReadLabels, useDeleteEntry, useFood, useRecentFoods,
  useWaitingMeals,
} from '../api';
import { count, listText, nutrientInText, parseAmount, usualServing } from '../lib/format';
import { iphoneApp } from '../lib/iphone';
import { missingOnline } from '../lib/label';
import { useNutrientIndex } from '../lib/nutrients';
import { useOverlay } from '../lib/overlay';
import type { MealState } from '../pages/CheckMeal';
import type { EditorState } from '../pages/FoodEditor';
import { SECTIONS, type BarcodeResult, type Entry, type Food, type Meal, type Nutrients, type RecentFood } from '../types';
import { AmountForm, type Amount } from './AmountForm';
import { BarcodeScanner } from './BarcodeScanner';
import { Dialog } from './Dialog';
import { Origin } from './FoodFacts';
import { FoodSearch, RecentFoods } from './FoodSearch';
import { useShowError, useToast } from './Toast';
import { Button, ErrorNote, IconButton, Loading, TextField } from './ui';

/** Picks a food, and forgets the amount that came with another one */
const picked = (food: { id: number }) => ({ food: String(food.id), amount: null, unit: null });

/**
 * Adds a food to a meal: find it, then say how much.
 *
 * Which step it's on is in the address: ?add=lunch, then &food=12, or
 * &with=scan, &with=photo, or &with=calories. A suggestion also has the
 * &amount= and &unit= to start from.
 */
export function AddFood({ day, meal }: { day: string; meal: Meal }) {
  const { params, back, close } = useOverlay();
  const toast = useToast();
  const remove = useDeleteEntry();
  const [query, setQuery] = useState('');
  // What was logged without closing this
  const [added, setAdded] = useState<number[]>([]);
  const foodId = Number(params.get('food')) || null;

  function done(entry: Entry) {
    close();
    toast(`Added to ${entry.meal}`, { action: { label: 'Undo', run: () => remove.mutate(entry.id) } });
  }

  const keepTrack = (entry: Entry) => setAdded((before) => [...before, entry.food_id!]);

  function more(entry: Entry) {
    keepTrack(entry);
    setQuery('');
    // To the search, or to the camera for the next barcode
    back({ food: null });
  }

  if (foodId) return <HowMuch key={foodId} {...{ day, meal, foodId, done, more }} />;
  if (params.get('with') === 'scan') return <Scan {...{ day, meal }} />;
  if (params.get('with') === 'photo') return <FromPhoto {...{ day, meal }} />;
  if (params.get('with') === 'calories') return <JustCalories {...{ day, meal, done }} />;
  return <FindFood {...{ day, meal, query, setQuery, added, keepTrack }} />;
}

interface Step {
  day: string;
  meal: Meal;
}

/** Opens the food editor, which comes back to this meal when it's done. It can start with a photo of the label. */
function useFoodEditor(day: string, meal: Meal) {
  const { depth } = useOverlay();
  const navigate = useNavigate();
  return (photo: boolean, more: Record<string, string> = {}, { page = 'new', known }: { page?: string; known?: BarcodeResult['known'] } = {}) => {
    const state: EditorState = { overlayDepth: depth, known };
    return void navigate(`/foods/${page}?${new URLSearchParams({ day, meal, ...more, ...(photo && { label: 'photo' }) })}`, { state });
  };
}

function FindFood({ day, meal, query, setQuery, added, keepTrack }: Step & {
  query: string;
  setQuery: (query: string) => void;
  added: number[];
  keepTrack: (entry: Entry) => void;
}) {
  const { open, swap, close, depth } = useOverlay();
  const navigate = useNavigate();
  const editFood = useFoodEditor(day, meal);
  const canReadLabels = useCanReadLabels();
  const add = useAddEntry();
  const showError = useShowError();
  const photos = useWaitingMeals().data;
  const isMeal = meal !== 'supplements';

  function check(words: string) {
    const state: MealState = { words, back: depth && depth + 1 };
    void navigate(`/meal?${new URLSearchParams({ day, meal })}`, { state, replace: !depth });
  }

  const repeat = (food: RecentFood) =>
    add.mutate(
      { day, meal, food_id: food.id, amount: food.last.amount, unit: food.last.unit },
      { onSuccess: keepTrack, onError: showError },
    );

  return (
    <Dialog
      title={`Add to ${meal}`} onClose={close}
      heading={(
        <label>
          Add to{' '}
          <select
            aria-label="Meal" value={meal} onChange={(event) => swap({ add: event.target.value })}
            className="min-h-11 bg-paper font-[inherit] text-berry"
          >
            {SECTIONS.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
      )}
      footer={added.length > 0 && (
        <div className="flex items-center justify-between gap-3">
          <p role="status" className="font-bold">Added {count(added.length, 'food')}</p>
          <Button onClick={close}>Done</Button>
        </div>
      )}
    >
      <FoodSearch
        onPick={(food) => open(picked(food))} initialQuery={query} onSearch={setQuery}
        onMeal={isMeal ? check : undefined}
        idle={(
          <>
            {isMeal && (
              <p className="pb-3 text-sm text-quiet">Or say it all at once, such as “two eggs, toast with butter, and a coffee”.</p>
            )}
            <RecentFoods meal={meal} added={added} onPick={(food) => open(picked(food))} onRepeat={repeat} />
          </>
        )}
        beside={(
          <>
            {isMeal && (photos?.ready || photos?.problem) && (
              <IconButton
                icon={Camera} label="Take a photo of a meal" onClick={() => open({ with: 'photo' })}
                className="border border-ink"
              />
            )}
            <IconButton
              icon={ScanBarcode} label="Scan a barcode" onClick={() => open({ with: 'scan' })}
              className="border border-ink"
            />
          </>
        )}
      >
        <div className="rule-medium mt-4 flex flex-wrap gap-x-2 pt-2">
          {isMeal && <Button look="quiet" onClick={() => open({ with: 'calories' })}>Just log calories</Button>}
          <Button look="quiet" onClick={() => editFood(false)}>{isMeal ? 'Create a food' : 'Create a supplement'}</Button>
          {canReadLabels && <Button look="quiet" onClick={() => editFood(true)}>Photograph a label</Button>}
        </div>
      </FoodSearch>
    </Dialog>
  );
}

function HowMuch({ day, meal, foodId, done, more }: Step & {
  foodId: number;
  done: (entry: Entry) => void;
  more: (entry: Entry) => void;
}) {
  const { params, back, close } = useOverlay();
  const food = useFood(foodId);
  // If it's been logged before, start from that amount
  const recent = useRecentFoods(meal);
  const add = useAddEntry();
  const goBack = () => back({ food: null, amount: null, unit: null });
  const suggested = { amount: Number(params.get('amount')), unit: params.get('unit') };

  const submit = (value: Amount, button?: string) =>
    add.mutate({ day, food_id: foodId, ...value }, { onSuccess: button === 'more' ? more : done });

  return (
    <Dialog
      title={food.data?.name ?? 'Food'} onClose={close} onBack={goBack}
      footer={(
        // Add comes first, so that's what the Enter key does
        <div className="flex flex-row-reverse gap-2">
          <Button type="submit" form="how-much" busy={add.isPending} className="flex-1">Add</Button>
          <Button type="submit" form="how-much" name="more" look="plain" disabled={add.isPending}>Add and pick more</Button>
        </div>
      )}
    >
      <ErrorNote error={food.error ?? add.error} />
      {(food.isPending || recent.isPending) && !food.error && <Loading />}
      {food.data && !recent.isPending && <Origin food={food.data} />}
      {food.data && !recent.isPending && <Gaps {...{ day, meal, food: food.data }} />}
      {food.data && !recent.isPending && (
        <AmountForm
          formId="how-much" units={food.data.units} nutrients={food.data.nutrients} onSubmit={submit}
          start={{
            ...firstAmount(food.data, recent.data?.find((item) => item.id === foodId)?.last, suggested),
            meal: food.data.supplement ? 'supplements' : meal,
          }}
        />
      )}
    </Dialog>
  );
}

/** What a scanned product has no data for, and the way to fill that in from its label */
function Gaps({ day, meal, food }: Step & { food: Food }) {
  const editFood = useFoodEditor(day, meal);
  const canReadLabels = useCanReadLabels();
  const nutrients = useNutrientIndex();
  const names = missingOnline(food).filter((key) => nutrients.has(key)).map((key) => nutrientInText(nutrients.get(key)!.name));
  if (!names.length) return null;
  const shown = names.length > 4 ? [...names.slice(0, 3), `${names.length - 3} more`] : names;
  // Only whoever scanned it first can change it. Anyone else gets a copy, which wins over it the next time.
  const open = () => (food.can_edit
    ? editFood(canReadLabels, {}, { page: `${food.id}/edit` })
    : editFood(canReadLabels, { copy: String(food.id), barcode: food.barcode ?? '' }));
  return (
    <div className="mb-4 bg-wash px-3 pt-2 pb-1">
      <p>{food.source === 'openfoodfacts' ? 'Open Food Facts' : 'The USDA'} has no data for its {listText(shown)}.</p>
      <Button look="quiet" icon={canReadLabels ? Camera : Pencil} className="-ml-4" onClick={open}>
        {canReadLabels ? 'Photograph the label' : 'Add it from the label'}
      </Button>
    </div>
  );
}

/** What was suggested, what it was the last time, or else the food's usual serving */
function firstAmount(food: Food, last: RecentFood['last'] | undefined, suggested: { amount: number; unit: string | null }) {
  for (const { amount, unit } of [suggested, ...(last ? [last] : [])]) {
    if (unit && amount > 0 && food.units.some(({ label }) => label === unit)) return { amount, unit };
  }
  const { amount, unit } = usualServing(food);
  return { amount, unit: unit.label };
}

function explainScan({ problem, known }: BarcodeResult) {
  if (problem === 'offline') {
    return ['The food database can’t be reached', 'The server couldn’t connect to Open Food Facts. Try again, or add the food from its label.'];
  }
  if (problem === 'incomplete') {
    const missing = known!.nutrients.energy === undefined ? 'calories' : 'name';
    return ['This product isn’t complete', `The database knows it, but not its ${missing}. Fill in the rest from the label, and next time it’ll be there.`];
  }
  return ['This product isn’t in the database', 'You can add it from its label. Next time you scan it, it’ll be there.'];
}

function Scan({ day, meal }: Step) {
  const { open, back, close } = useOverlay();
  const editFood = useFoodEditor(day, meal);
  const canReadLabels = useCanReadLabels();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [missing, setMissing] = useState<BarcodeResult | null>(null);

  async function lookUp(code: string) {
    setBusy(true);
    setError(null);
    setMissing(null);
    try {
      const result = await scanBarcode(code);
      if (result.food) open({ ...picked(result.food), with: null });
      else setMissing(result);
    } catch (problem) {
      setError(problem);
    } finally {
      setBusy(false);
    }
  }

  const [title, text] = missing ? explainScan(missing) : [];
  const fromLabel = (photo: boolean) => editFood(photo, { barcode: missing?.barcode ?? '' }, { known: missing?.known });

  return (
    <Dialog title="Scan a barcode" onClose={close} onBack={() => back({ with: null })}>
      <ErrorNote error={error} />
      {missing ? (
        <div className="space-y-4">
          <p className="text-xl font-extrabold">{title}</p>
          {missing.known?.name && <p className="font-bold">{missing.known.name}</p>}
          <p>{text}</p>
          <div className="flex flex-wrap gap-2">
            {canReadLabels && <Button icon={Camera} onClick={() => fromLabel(true)}>Photograph the label</Button>}
            <Button look={canReadLabels ? 'plain' : 'primary'} onClick={() => fromLabel(false)}>
              {canReadLabels ? 'Type it in' : 'Add it from the label'}
            </Button>
            <Button look="plain" onClick={() => setMissing(null)}>Scan again</Button>
          </div>
        </div>
      ) : (
        <>
          <BarcodeScanner onCode={(code) => void lookUp(code)} busy={busy} />
          {canReadLabels && (
            <div className="rule-medium mt-5 pt-3">
              <p>No barcode? Photograph the label, and Smidgen fills in the numbers.</p>
              <Button look="quiet" icon={Camera} className="-ml-4" onClick={() => fromLabel(true)}>Photograph the label</Button>
            </div>
          )}
        </>
      )}
    </Dialog>
  );
}

/** Takes a photo with the iPhone app, which says what's on it */
function FromPhoto({ day, meal }: Step) {
  const { back, close, depth } = useOverlay();
  const navigate = useNavigate();
  const { data: photos } = useWaitingMeals();
  const problem = photos === null ? 'This takes the iPhone app.' : photos?.problem;
  const [error, setError] = useState<unknown>(null);

  const take = useCallback(async (from: 'camera' | 'library') => {
    setError(null);
    try {
      const id = await iphoneApp()!.photograph(from);
      const state: MealState = { back: depth };
      if (id) void navigate(`/meal/${id}?${new URLSearchParams({ day, meal })}`, { replace: true, state });
    } catch (reason) {
      setError(reason);
    }
  }, [day, depth, meal, navigate]);

  // Pressing the camera was asking for it, so it opens by itself the first time
  const opened = useRef(false);
  const ready = problem === null;
  useEffect(() => {
    if (opened.current || !ready) return;
    opened.current = true;
    void take('camera');
  }, [ready, take]);

  return (
    <Dialog title="Take a photo of a meal" onClose={close} onBack={() => back({ with: null })}>
      <div className="space-y-4">
        <ErrorNote error={problem ?? error} />
        <p>
          Your iPhone looks at the photo, and guesses the foods and how much there is of each. You check that before it’s
          added. The photo stays on your iPhone.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button icon={Camera} disabled={!ready} onClick={() => void take('camera')}>Open the camera</Button>
          <Button icon={Images} look="plain" disabled={!ready} onClick={() => void take('library')}>Choose a photo</Button>
        </div>
      </div>
    </Dialog>
  );
}

const QUICK_FIELDS = [
  ['energy', 'Calories', 'kcal'], ['protein', 'Protein', 'g'], ['carbs', 'Carbohydrate', 'g'], ['fat', 'Fat', 'g'],
] as const;

function JustCalories({ day, meal, done }: Step & { done: (entry: Entry) => void }) {
  const { back, close } = useOverlay();
  const add = useAddQuickEntry();
  const [problem, setProblem] = useState<string | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const nutrients: Nutrients = {};
    for (const [key, name] of QUICK_FIELDS) {
      const text = String(form.get(key) ?? '').trim();
      if (!text) continue;
      const value = parseAmount(text);
      if (value === null) {
        setProblem(`${name} has to be a number.`);
        return;
      }
      nutrients[key] = value;
    }
    if (nutrients.energy === undefined) {
      setProblem('Enter the calories.');
      return;
    }
    setProblem(null);
    add.mutate({ day, meal, name: String(form.get('name')).trim() || 'Quick entry', nutrients }, { onSuccess: done });
  }

  return (
    <Dialog
      title="Just log calories" onClose={close} onBack={() => back({ with: null })}
      footer={<Button type="submit" form="just-calories" busy={add.isPending} className="w-full">Add</Button>}
    >
      <form id="just-calories" onSubmit={submit} className="space-y-4">
        <p>For when you know roughly what something had, but not what was in it.</p>
        <ErrorNote error={problem ?? add.error} />
        <TextField label="What was it?" name="name" placeholder="Quick entry" maxLength={200} autoComplete="off" />
        <div className="grid grid-cols-2 gap-3">
          {QUICK_FIELDS.map(([key, name, unit]) => (
            <TextField
              key={key} label={name} name={key} unit={unit} inputMode="decimal" autoComplete="off"
              autoFocus={key === 'energy'}
            />
          ))}
        </div>
      </form>
    </Dialog>
  );
}
