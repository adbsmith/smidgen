import { Camera, Images, ScanBarcode } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';

import {
  scanBarcode, useAddEntry, useAddQuickEntry, useDeleteEntry, useFood, useRecentFoods, useWaitingMeals,
} from '../api';
import { count, parseAmount, usualServing } from '../lib/format';
import { iphoneApp } from '../lib/iphone';
import { useOverlay } from '../lib/overlay';
import type { MealState } from '../pages/CheckMeal';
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

/** Opens the food editor, which comes back to this meal when it's done */
function useCreateFood(day: string, meal: Meal) {
  const { depth } = useOverlay();
  const navigate = useNavigate();
  return (barcode = '') =>
    navigate(`/foods/new?${new URLSearchParams({ day, meal, barcode })}`, { state: { overlayDepth: depth } });
}

function FindFood({ day, meal, query, setQuery, added, keepTrack }: Step & {
  query: string;
  setQuery: (query: string) => void;
  added: number[];
  keepTrack: (entry: Entry) => void;
}) {
  const { open, swap, close, depth } = useOverlay();
  const navigate = useNavigate();
  const createFood = useCreateFood(day, meal);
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
          <Button look="quiet" onClick={() => createFood()}>{isMeal ? 'Create a food' : 'Create a supplement'}</Button>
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

/** What was suggested, what it was the last time, or else the food's usual serving */
function firstAmount(food: Food, last: RecentFood['last'] | undefined, suggested: { amount: number; unit: string | null }) {
  for (const { amount, unit } of [suggested, ...(last ? [last] : [])]) {
    if (unit && amount > 0 && food.units.some(({ label }) => label === unit)) return { amount, unit };
  }
  const { amount, unit } = usualServing(food);
  return { amount, unit: unit.label };
}

function Scan({ day, meal }: Step) {
  const { open, back, close } = useOverlay();
  const createFood = useCreateFood(day, meal);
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

  return (
    <Dialog title="Scan a barcode" onClose={close} onBack={() => back({ with: null })}>
      <ErrorNote error={error} />
      {missing ? (
        <div className="space-y-4">
          <p className="text-xl font-extrabold">
            {missing.problem === 'offline' ? 'The food database can’t be reached' : 'This product isn’t in the database'}
          </p>
          <p>
            {missing.problem === 'offline'
              ? 'The server couldn’t connect to Open Food Facts. Try again, or add the food from its label.'
              : 'You can add it from its label. Next time you scan it, it’ll be there.'}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => createFood(missing.barcode)}>Add it from the label</Button>
            <Button look="plain" onClick={() => setMissing(null)}>Scan again</Button>
          </div>
        </div>
      ) : (
        <BarcodeScanner onCode={(code) => void lookUp(code)} busy={busy} />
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
