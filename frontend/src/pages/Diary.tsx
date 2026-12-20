import { ChevronLeft, ChevronRight, Copy, Footprints, Plus, Scale, Zap } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useNavigate, useParams } from 'react-router';

import { useCopyMeals, useDay, useSession, useWaitingMeals } from '../api';
import { AddFood } from '../components/AddFood';
import { EntryDialog } from '../components/EntryDialog';
import { FactsLabel, FillRule, Verdict } from '../components/FactsLabel';
import { ShortLately } from '../components/Helpful';
import { NutrientDetail } from '../components/NutrientDetail';
import { useShowError, useToast } from '../components/Toast';
import { Button, Choices, ErrorNote, IconButton, Loading, cx } from '../components/ui';
import { addDays, currentMeal, dayName, isDay, longDay, momentText, today } from '../lib/dates';
import { bodyWeightText, caloriesLeft, count, distanceText, mealName, round, servingText, short } from '../lib/format';
import { standing, useNutrientIndex } from '../lib/nutrients';
import { useOverlay } from '../lib/overlay';
import { SECTIONS, type Day, type Entry, type Meal } from '../types';

const isMeal = (text: string | null): text is Meal => SECTIONS.includes(text as Meal);

export function Diary() {
  const { date } = useParams();
  const day = isDay(date) ? date : today();
  const { data, error, refetch } = useDay(day);
  const { params, open, close } = useOverlay();
  const [view, setView] = useState<'meals' | 'nutrients'>('meals');

  // The shortcuts on a phone's app icon don't know which meal it is
  const adding = params.get('add') === 'now' ? currentMeal() : params.get('add');
  const entry = data && Object.values(data.meals).flat().find((item) => String(item.id) === params.get('entry'));
  const nutrient = params.get('nutrient');

  return (
    <>
      <DayPicker day={day} />
      <ErrorNote error={error} retry={() => void refetch()} />
      {!data && !error && <Loading />}
      {data && (
        <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_22rem] lg:gap-10">
          <div>
            <Choices
              label="View" className="mb-4 lg:hidden" value={view} onChange={setView}
              options={[{ value: 'meals', label: 'Meals' }, { value: 'nutrients', label: 'Nutrients' }]}
            />
            <div className={cx('max-lg:pb-12', view !== 'meals' && 'max-lg:hidden')}>
              <Summary data={data} over={day < today()} />
              {day === today() && <ToCheck />}
              {SECTIONS.map((meal) => (
                <MealSection
                  key={meal} meal={meal} entries={data.meals[meal]} onAdd={() => open({ add: meal })}
                  onOpen={(item) => open({ entry: String(item.id) })}
                >
                  {meal === 'supplements' && data.usual_supplements && <SupplementsAgain day={day} last={data.usual_supplements} />}
                </MealSection>
              ))}
              <CopyDay day={day} data={data} />
              <Activity data={data} />
            </div>
          </div>
          <div className={cx('lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:overflow-y-auto', view !== 'nutrients' && 'max-lg:hidden')}>
            {day === today() && <ShortLately />}
            <FactsLabel
              amounts={data.totals} supplements={data.supplements} targets={data.targets} incomplete={(key) => key in data.missing}
              per="Amount per day" over={day < today()} onPick={(key) => open({ nutrient: key })}
              serving={(
                <span className="flex justify-between">
                  <span>{longDay(day)}</span>
                  {data.grams > 0 && <span>{data.grams >= 1000 ? `${short(data.grams / 1000)} kg` : `${round(data.grams)} g`}</span>}
                </span>
              )}
            />
          </div>
        </div>
      )}
      {view === 'meals' && (
        <button
          type="button" aria-label="Add food" onClick={() => open({ add: currentMeal() })}
          className="fixed right-4 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] flex size-14 items-center justify-center rounded-[3px] bg-berry text-on-berry lg:hidden"
        >
          <Plus className="size-7" aria-hidden />
        </button>
      )}
      {isMeal(adding) && <AddFood day={day} meal={adding} />}
      {entry && <EntryDialog entry={entry} onClose={close} />}
      {data && nutrient && <NutrientDetail day={data} nutrient={nutrient} onClose={close} />}
    </>
  );
}

function DayPicker({ day }: { day: string }) {
  const navigate = useNavigate();
  const go = (to: string) => navigate(to === today() ? '/' : `/day/${to}`);
  return (
    <div className="mb-3 flex items-center gap-1 lg:mb-5">
      <IconButton icon={ChevronLeft} label="Previous day" onClick={() => go(addDays(day, -1))} className="-ml-3" />
      <div className="relative flex-1 text-center sm:min-w-52 sm:flex-none sm:text-left">
        <h1 className="text-2xl leading-tight sm:text-3xl">{dayName(day)}</h1>
        <p className="text-sm text-quiet">{longDay(day)}</p>
        {/* The browser's own calendar, opened by pressing the date */}
        <input
          type="date" aria-label="Go to a date" value={day} onChange={(event) => isDay(event.target.value) && go(event.target.value)}
          onClick={(event) => event.currentTarget.showPicker?.()}
          className="absolute inset-0 size-full cursor-pointer opacity-0"
        />
      </div>
      <IconButton icon={ChevronRight} label="Next day" onClick={() => go(addDays(day, 1))} className="max-sm:-mr-3" />
      {day !== today() && <Button look="quiet" onClick={() => go(today())} className="max-sm:hidden">Today</Button>}
    </div>
  );
}

/** Calories and macronutrients, for phones, where the whole label is on its own tab */
function Summary({ data, over }: { data: Day; over: boolean }) {
  const nutrients = useNutrientIndex();
  const calories = data.totals.energy ?? 0;
  const goal = data.targets.energy?.target ?? 0;
  return (
    <section aria-label="Summary" className="rule-thick mb-6 pt-2 lg:hidden">
      <div className="relative flex items-end justify-between pb-3 leading-none font-black">
        <span>
          <span className="block text-xl">Calories</span>
          <span className="mt-1.5 block text-base font-normal">{caloriesLeft(calories, goal, over)}</span>
        </span>
        <span className="text-5xl">{round(calories)}</span>
        <FillRule thick percent={goal && (calories / goal) * 100} />
      </div>
      <div className="mt-3 grid grid-cols-3 gap-4">
        {(['protein', 'carbs', 'fat'] as const).map((key) => {
          const amount = data.totals[key] ?? 0, nutrient = nutrients.get(key), target = data.targets[key];
          const compared = standing(key, amount, target, data.supplements[key]);
          return (
            <p key={key} className="relative pb-2.5">
              <span className="block text-sm font-bold">{{ protein: 'Protein', carbs: 'Carbs', fat: 'Fat' }[key]}</span>
              <span className="block text-lg leading-snug font-extrabold">{round(amount)} g</span>
              {nutrient && target && compared.aim && (
                <span className="block text-sm whitespace-nowrap max-[359px]:text-xs"><Verdict nutrient={nutrient} goal={target} standing={compared} /></span>
              )}
              <FillRule {...compared.line} state={compared.state} />
            </p>
          );
        })}
      </div>
    </section>
  );
}

/** Meals from the iPhone that nobody has checked yet, such as ones from away from home */
function ToCheck() {
  const navigate = useNavigate();
  const waiting = useWaitingMeals().data?.waiting ?? [];
  if (!waiting.length) return null;
  return (
    <section aria-labelledby="to-check" className="mb-6 bg-wash px-3 pt-2 max-sm:-mx-4 max-sm:px-4">
      <h2 id="to-check" className="pb-1 text-xl">{waiting.length === 1 ? 'A meal to check' : `${waiting.length} meals to check`}</h2>
      <ul>
        {waiting.map((meal) => (
          <li key={meal.id} className="rule-thin">
            <button type="button" onClick={() => navigate(`/meal/${meal.id}`)} className="flex w-full items-center gap-3 py-2 text-left hover:underline">
              {meal.picture && <img src={meal.picture} alt="" className="size-14 object-cover" />}
              <span className="min-w-0">
                <span className="block leading-snug font-bold">{meal.words ? `“${meal.words}”` : meal.title}</span>
                <span className="block text-sm text-quiet">{momentText(meal.at)}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function MealSection({ meal, entries, onAdd, onOpen, children }: {
  meal: Meal;
  entries: Entry[];
  onAdd: () => void;
  onOpen: (entry: Entry) => void;
  /** Shown at the end of the list */
  children?: ReactNode;
}) {
  const calories = entries.reduce((sum, entry) => sum + (entry.nutrients.energy ?? 0), 0);
  // Nearly every supplement has none, which needn't be said each time
  const kcal = (value: number) => (meal !== 'supplements' || value >= 1) && round(value);
  return (
    <section aria-labelledby={`meal-${meal}`} className="rule-medium mb-5">
      <div className="flex items-center">
        <h2 id={`meal-${meal}`} className="flex-1 text-xl">{mealName(meal)}</h2>
        {entries.length > 0 && <span className="text-xl font-extrabold">{kcal(calories)}</span>}
        <IconButton icon={Plus} label={`Add to ${meal}`} onClick={onAdd} className="-mr-3 ml-1 text-berry" />
      </div>
      {entries.length === 0 ? !children && (
        <button type="button" onClick={onAdd} className="rule-thin w-full py-2.5 text-left text-quiet hover:bg-wash">
          Nothing yet
        </button>
      ) : (
        <ul>
          {entries.map((entry) => (
            <li key={entry.id} className="rule-thin">
              <button type="button" onClick={() => onOpen(entry)} className="flex w-full items-baseline gap-3 py-2 text-left hover:bg-wash">
                <span className="min-w-0 flex-1">
                  <span className="block leading-snug">{entry.name}</span>
                  <span className="block text-sm text-quiet">
                    {[entry.brand, servingText(entry.amount, entry.unit)].filter(Boolean).join(', ')}
                  </span>
                </span>
                <span className="pr-9">{kcal(entry.nutrients.energy ?? 0)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {children}
    </section>
  );
}

/** Logs the supplements from the last day that had any, without the ones that are there already */
function SupplementsAgain({ day, last }: { day: string; last: NonNullable<Day['usual_supplements']> }) {
  const copy = useCopyMeals();
  const toast = useToast();
  const showError = useShowError();
  const names = last.names.length > 4 ? [...last.names.slice(0, 3), `${last.names.length - 3} more`] : last.names;
  return (
    <div className="rule-thin pt-2">
      <Button
        look="plain" icon={Copy} busy={copy.isPending} className="text-left"
        onClick={() => copy.mutate({ day, from_day: last.day, meal: 'supplements', only_missing: true }, {
          onSuccess: ({ copied }) => toast(`Added ${count(copied, 'supplement')}`), onError: showError,
        })}
      >
        <span className="min-w-0">Add again: <span className="font-normal">{names.join(', ')}</span></span>
      </Button>
    </div>
  );
}

/** Offers the day before when there's nothing on this one */
function CopyDay({ day, data }: { day: string; data: Day }) {
  const before = addDays(day, -1);
  const empty = Object.values(data.meals).every((entries) => entries.length === 0);
  const previous = useDay(before);
  const copy = useCopyMeals();
  const toast = useToast();
  const showError = useShowError();
  const foods = previous.data ? Object.values(previous.data.meals).flat().length : 0;
  if (!empty || !foods) return null;
  return (
    <Button
      look="plain" icon={Copy} busy={copy.isPending} className="mb-6"
      onClick={() => copy.mutate({ day, from_day: before }, {
        onSuccess: ({ copied }) => toast(`Copied ${count(copied, 'food')}`), onError: showError,
      })}
    >
      Copy {dayName(before) === 'Yesterday' ? 'yesterday' : dayName(before)} ({count(foods, 'food')})
    </Button>
  );
}

/** What the phone sent about this day */
function Activity({ data }: { data: Day }) {
  const units = useSession().data?.units ?? 'us';
  const { steps, active_kcal: active, weight_kg: weight, workouts } = data.activity;
  if (steps === null && active === null && !workouts.length) return null;
  return (
    <section aria-labelledby="activity" className="rule-medium mb-6 pt-1.5">
      <h2 id="activity" className="text-xl">Activity</h2>
      <ul className="mt-1 flex flex-wrap gap-x-8 gap-y-2 pb-2">
        {steps !== null && <Reading icon={Footprints} name="Steps" value={round(steps)} />}
        {active !== null && <Reading icon={Zap} name="Active calories" value={round(active)} />}
        {weight !== null && <Reading icon={Scale} name="Weight" value={bodyWeightText(weight, units)} />}
      </ul>
      <ul>
        {workouts.map((workout) => (
          <li key={workout.id} className="rule-thin flex justify-between gap-3 py-2">
            <span>{workout.name}</span>
            <span className="text-quiet">
              {[
                `${workout.minutes} min`,
                workout.distance_m && distanceText(workout.distance_m, units),
                workout.energy_kcal && `${round(workout.energy_kcal)} kcal`,
              ].filter(Boolean).join(', ')}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Reading({ icon: Icon, name, value }: { icon: typeof Scale; name: string; value: string }) {
  return (
    <li className="flex items-center gap-2">
      <Icon className="size-5 text-quiet" aria-hidden />
      <span>
        <span className="block text-lg leading-tight font-extrabold">{value}</span>
        <span className="block text-sm text-quiet">{name}</span>
      </span>
    </li>
  );
}
