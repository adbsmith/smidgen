import { useMemo, useState, type FormEvent } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';

import { useAddMeal, useDeleteEntry, useMealPhotos, usePhotoFoods } from '../api';
import { Dialog } from '../components/Dialog';
import { FactsLabel, MacroLine } from '../components/FactsLabel';
import { IngredientEditor } from '../components/IngredientEditor';
import { LeaveDialog } from '../components/LeaveDialog';
import { useToast } from '../components/Toast';
import { Button, ButtonLink, Empty, ErrorNote, Loading, PageHeader, SelectField, TextField } from '../components/ui';
import { currentMeal, isDay, momentText, toDay, today } from '../lib/dates';
import { count, mealName } from '../lib/format';
import { missingIn, rowFromMealie, stateOf, toInputs, totalOf, type Row } from '../lib/ingredients';
import { iphoneApp, type MealPhoto } from '../lib/iphone';
import { useUnsaved } from '../lib/useUnsaved';
import { MEALS, type Meal, type MealieIngredient } from '../types';

/**
 * Checks what the iPhone saw on a photo of a meal before it goes in the diary.
 *
 * The meal and day come from when the photo was taken, or from ?meal= and
 * ?day= if someone was already adding to one.
 */
export function CheckPhoto() {
  const { id } = useParams();
  const photos = useMealPhotos();
  // Kept, because it's gone from the list as soon as it's in the diary
  const [kept, setKept] = useState<MealPhoto | null>(null);
  const photo = photos.data?.waiting.find((item) => item.id === id) ?? (kept?.id === id ? kept : null);
  if (photo && photo !== kept) setKept(photo);

  if (photo) return <Matched key={photo.id} photo={photo} />;
  if (photos.isPending) return <Loading />;
  return (
    <Empty title="This photo isn’t on your iPhone anymore" heading="h1">
      <ButtonLink to="/">Go to the diary</ButtonLink>
    </Empty>
  );
}

function Matched({ photo }: { photo: MealPhoto }) {
  const { data, error, refetch } = usePhotoFoods(photo);
  if (error) return <ErrorNote error={error} retry={() => void refetch()} />;
  if (!data) return <Loading what="Finding the foods" />;
  return <Form photo={photo} found={data} />;
}

function Form({ photo, found }: { photo: MealPhoto; found: MealieIngredient[] }) {
  const [search] = useSearchParams();
  const taken = new Date(photo.at);
  const [guess] = useState<Row[]>(() => found.map(rowFromMealie));
  const [rows, setRows] = useState(guess);
  const [day, setDay] = useState(search.get('day') ?? toDay(taken));
  const [meal, setMeal] = useState<Meal>((search.get('meal') as Meal | null) ?? currentMeal(taken));
  const [problem, setProblem] = useState<string | null>(null);
  const [discarding, setDiscarding] = useState(false);
  const { blocker, letGo } = useUnsaved(rows !== guess);
  const { state } = useLocation();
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
    const steps = (state as { back?: number } | null)?.back;
    if (steps && to === search.get('day')) void navigate(-steps);
    else void navigate(to === today() ? '/' : `/day/${to}`, { replace: true });
    iphoneApp()?.photoDone(photo.id);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!isDay(day)) return setProblem('Pick the day.');
    const unclear = rows.find((row) => stateOf(row) === 'needs weight');
    if (unclear) return setProblem(`Pick a unit for ${unclear.food!.name}, or remove it.`);
    if (!foods.length) return setProblem('There’s nothing to add yet. Pick a food, or fill in how much you had.');
    setProblem(null);
    const body = foods.map(({ food_id, amount, unit }) => ({ food_id, amount, unit }));
    add.mutate({ day, meal, foods: body }, {
      onSuccess: (entries) => {
        finish(day);
        toast(`Added ${count(entries.length, 'food')} to ${meal}`, {
          action: { label: 'Undo', run: () => entries.forEach((entry) => remove.mutate(entry.id)) },
        });
      },
    });
  }

  return (
    <form onSubmit={submit} noValidate className="max-w-2xl">
      <PageHeader title="Check your meal" />
      <LeaveDialog blocker={blocker} />
      {discarding && (
        <Dialog
          title="Discard this photo?" onClose={() => setDiscarding(false)}
          footer={(
            <Button look="danger" className="w-full" onClick={() => finish(search.get('day') ?? today())}>Discard</Button>
          )}
        >
          <p>It isn’t in your diary yet, and this deletes it from your iPhone.</p>
        </Dialog>
      )}
      <img src={photo.picture} alt={photo.title} className="max-h-72 w-full object-cover" />
      <p className="pt-2 pb-5 text-quiet">
        {photo.title}, {momentText(photo.at)}. The foods and amounts are guesses, so correct what’s off. Add what a photo
        can’t show, such as oil, butter, or sugar.
      </p>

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
        <SelectField label="Meal" value={meal} onChange={(event) => setMeal(event.target.value as Meal)}>
          {MEALS.map((name) => <option key={name} value={name}>{mealName(name)}</option>)}
        </SelectField>
        <TextField label="Day" type="date" value={day} max={toDay(new Date())} onChange={(event) => setDay(event.target.value)} />
      </div>
      <div className="mt-4 space-y-4">
        <ErrorNote error={problem ?? add.error} />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={add.isPending}>Add to {meal}</Button>
          <Button look="quiet" onClick={() => setDiscarding(true)}>Discard this photo</Button>
        </div>
      </div>
    </form>
  );
}
