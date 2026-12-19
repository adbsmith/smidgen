import { Pencil } from 'lucide-react';
import { useMemo, useState, type FormEvent } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';

import { useAddMeal, useDeleteEntry, useMealFoods, useWaitingMeals } from '../api';
import { Dialog } from '../components/Dialog';
import { FactsLabel, MacroLine } from '../components/FactsLabel';
import { IngredientEditor } from '../components/IngredientEditor';
import { LeaveDialog } from '../components/LeaveDialog';
import { useToast } from '../components/Toast';
import { Button, ButtonLink, Empty, ErrorNote, Loading, PageHeader, SelectField, TextField } from '../components/ui';
import { addDays, currentMeal, isDay, momentText, toDay, today } from '../lib/dates';
import { count, mealName } from '../lib/format';
import { missingIn, rowFromMealie, stateOf, toInputs, totalOf, type Row } from '../lib/ingredients';
import { iphoneApp, type WaitingMeal } from '../lib/iphone';
import { useUnsaved } from '../lib/useUnsaved';
import { MEALS, type MatchedMeal, type Meal } from '../types';

/** What comes along in the browser's history, rather than in the address */
export interface MealState {
  /** What someone typed, or what they changed the phone's words to */
  words?: string;
  /** How many steps it is back to the diary */
  back?: number;
}

/**
 * Checks the foods in a meal before it goes in the diary: what the iPhone saw
 * on a photo, what someone told Siri, or what they typed instead of a search.
 *
 * The meal and day come from what they said, or from ?meal= and ?day= if they
 * were already adding to one, or else from when it was.
 */
export function CheckMeal() {
  const { id } = useParams();
  return <Check key={id} id={id} />;
}

function Check({ id }: { id: string | undefined }) {
  const state = useLocation().state as MealState | null;
  const waiting = useWaitingMeals();
  // All kept: a meal is gone from the list as soon as it's in the diary, and the words while a dialog is open
  const [kept, setKept] = useState<WaitingMeal | null>(null);
  const [words, setWords] = useState(state?.words);
  const [typed] = useState<WaitingMeal>(() => ({ id: '', at: new Date().toISOString(), title: '', foods: [], fresh: false }));
  const saved = waiting.data?.waiting.find((item) => item.id === id) ?? kept;
  if (saved && saved !== kept) setKept(saved);
  if (state?.words && state.words !== words) setWords(state.words);

  const meal = id ? saved : words ? typed : null;
  if (meal) {
    // New words take the place of what the phone made of the old ones
    const current = words && words !== meal.words ? { ...meal, words, foods: [] } : meal;
    return <Matched key={`${meal.id} ${current.words}`} meal={current} />;
  }
  if (id && waiting.isPending) return <Loading />;
  return (
    <Empty title={id ? 'This meal isn’t on your iPhone anymore' : 'There’s no meal to check here'} heading="h1">
      <ButtonLink to="/">Go to the diary</ButtonLink>
    </Empty>
  );
}

function Matched({ meal }: { meal: WaitingMeal }) {
  const { data, error, refetch } = useMealFoods(meal);
  if (error) return <ErrorNote error={error} retry={() => void refetch()} />;
  if (!data) return <Loading what="Finding the foods" />;
  return <Form meal={meal} found={data} />;
}

function Form({ meal, found }: { meal: WaitingMeal; found: MatchedMeal }) {
  const [search] = useSearchParams();
  const taken = new Date(meal.at);
  const [guess] = useState<Row[]>(() => found.foods.map(rowFromMealie));
  const [rows, setRows] = useState(guess);
  const [day, setDay] = useState(found.yesterday ? addDays(toDay(taken), -1) : search.get('day') ?? toDay(taken));
  const [which, setWhich] = useState<Meal>(found.meal ?? (search.get('meal') as Meal | null) ?? currentMeal(taken));
  const [problem, setProblem] = useState<string | null>(null);
  const [discarding, setDiscarding] = useState(false);
  const { blocker, letGo } = useUnsaved(rows !== guess);
  const state = (useLocation().state ?? {}) as MealState;
  const navigate = useNavigate();
  const toast = useToast();
  const add = useAddMeal();
  const remove = useDeleteEntry();
  const total = useMemo(() => totalOf(rows), [rows]);
  const missing = useMemo(() => missingIn(rows), [rows]);
  const foods = toInputs(rows);

  /** To the diary, and to the same place in the browser's history if it was opened from there */
  function finish(to: string) {
    letGo();
    if (state.back && to === search.get('day')) void navigate(-state.back);
    else void navigate(to === today() ? '/' : `/day/${to}`, { replace: true });
    if (meal.id) iphoneApp()?.mealDone(meal.id);
  }

  function changeWords(words: string) {
    letGo();
    void navigate({ search: search.toString() }, { replace: true, state: { ...state, words } satisfies MealState });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!isDay(day)) return setProblem('Pick the day.');
    const unclear = rows.find((row) => stateOf(row) === 'needs weight');
    if (unclear) return setProblem(`Pick a unit for ${unclear.food!.name}, or remove it.`);
    if (!foods.length) return setProblem('There’s nothing to add yet. Pick a food, or fill in how much you had.');
    setProblem(null);
    const body = foods.map(({ food_id, amount, unit }) => ({ food_id, amount, unit }));
    add.mutate({ day, meal: which, foods: body }, {
      onSuccess: (entries) => {
        finish(day);
        toast(`Added ${count(entries.length, 'food')} to ${which}`, {
          action: { label: 'Undo', run: () => entries.forEach((entry) => remove.mutate(entry.id)) },
        });
      },
    });
  }

  return (
    <div className="max-w-2xl">
      <PageHeader title="Check your meal" />
      <LeaveDialog blocker={blocker} />
      {discarding && (
        <Dialog
          title={meal.picture ? 'Discard this photo?' : 'Discard this meal?'} onClose={() => setDiscarding(false)}
          footer={(
            <Button look="danger" className="w-full" onClick={() => finish(search.get('day') ?? today())}>Discard</Button>
          )}
        >
          <p>It isn’t in your diary yet, and this deletes it from your iPhone.</p>
        </Dialog>
      )}
      {meal.picture && <img src={meal.picture} alt={meal.title} className="max-h-72 w-full object-cover" />}
      {meal.words && <Words words={meal.words} onChange={changeWords} />}
      <p className="pt-2 pb-5 text-quiet">
        {meal.words
          ? 'If you didn’t say how much of something you had, this is what people usually have. Correct what’s off.'
          : `${meal.title}, ${momentText(meal.at)}. The foods and amounts are guesses, so correct what’s off. Add what a
             photo can’t show, such as oil, butter, or sugar.`}
      </p>

      <form onSubmit={submit} noValidate>
        <h2 className="rule-medium pt-2 pb-2 text-xl">Foods</h2>
        <IngredientEditor what="food" rows={rows} onChange={setRows} />

        <div className="rule-medium mt-6 pt-2">
          <MacroLine amounts={total} />
          {foods.length < rows.length && (
            <p className="mt-2 text-sm text-quiet">{count(rows.length - foods.length, 'food')} left out</p>
          )}
          <details className="mt-3">
            <summary className="font-bold text-berry">All nutrients</summary>
            <FactsLabel
              className="mt-3" amounts={total} incomplete={(key) => missing.has(key)} onlyKnown per="Amount in this meal"
              serving={count(foods.length, 'food')}
            />
          </details>
        </div>

        <div className="mt-6 grid grid-cols-2 gap-3">
          <SelectField label="Meal" value={which} onChange={(event) => setWhich(event.target.value as Meal)}>
            {MEALS.map((name) => <option key={name} value={name}>{mealName(name)}</option>)}
          </SelectField>
          <TextField label="Day" type="date" value={day} max={toDay(new Date())} onChange={(event) => setDay(event.target.value)} />
        </div>
        <div className="mt-4 space-y-4">
          <ErrorNote error={problem ?? add.error} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" busy={add.isPending}>Add to {which}</Button>
            <Button look="quiet" onClick={() => (meal.id ? setDiscarding(true) : finish(search.get('day') ?? today()))}>
              {meal.picture ? 'Discard this photo' : 'Discard this meal'}
            </Button>
          </div>
        </div>
      </form>
    </div>
  );
}

/** What someone said, which they can correct if it was heard wrong */
function Words({ words, onChange }: { words: string; onChange: (words: string) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  if (draft === null) {
    return (
      <div className="flex flex-wrap items-baseline gap-x-3">
        <p className="text-lg leading-snug font-bold">{`“${words}”`}</p>
        <Button look="quiet" icon={Pencil} onClick={() => setDraft(words)} className="-ml-3">Change this</Button>
      </div>
    );
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (draft.trim() && draft.trim() !== words) onChange(draft.trim());
        else setDraft(null);
      }}
    >
      <label htmlFor="words" className="mb-1 block font-bold">What did you have?</label>
      <textarea
        id="words" rows={3} maxLength={1000} autoFocus value={draft} onChange={(event) => setDraft(event.target.value)}
        className="field"
      />
      <div className="mt-2 flex flex-wrap gap-2">
        <Button type="submit">Find the foods</Button>
        <Button look="quiet" onClick={() => setDraft(null)}>Cancel</Button>
      </div>
    </form>
  );
}
