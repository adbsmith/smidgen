import { Check, ListChecks, Plus, Search } from 'lucide-react';
import { useState, type ReactNode } from 'react';

import { useFoodSearch, useRecentFoods } from '../api';
import { round, servingText, soundsLikeMeal, usualServing } from '../lib/format';
import { useDebounced } from '../lib/useDebounced';
import type { FoodSummary, Meal, RecentFood } from '../types';
import { ErrorNote, IconButton, Loading, focusFirst } from './ui';

/** A food in a list, with the calories in some amount of it */
export function FoodRow({ food, detail, calories, onPick, action }: {
  food: FoodSummary;
  detail: string;
  calories: number | null;
  onPick: () => void;
  action?: ReactNode;
}) {
  return (
    <li className="rule-thin flex items-center first:border-t-0">
      <button type="button" onClick={onPick} className="flex min-h-14 min-w-0 flex-1 items-center gap-3 py-2 text-left hover:bg-wash">
        <span className="min-w-0 flex-1">
          <span className="block leading-snug font-bold">{food.name}</span>
          <span className="block text-sm text-quiet">
            {[food.brand ?? (food.source === 'recipe' && 'Recipe'), food.supplement && 'supplement', detail].filter(Boolean).join(', ')}
          </span>
        </span>
        {calories !== null && !(food.supplement && calories < 1) && (
          <span className="text-right whitespace-nowrap"><b>{round(calories)}</b> <span className="text-sm text-quiet">kcal</span></span>
        )}
      </button>
      {action}
    </li>
  );
}

/** A food with what's in its usual serving */
export function UsualFoodRow({ food, onPick }: { food: FoodSummary; onPick: () => void }) {
  const { amount, unit } = usualServing(food);
  return (
    <FoodRow
      food={food} onPick={onPick} detail={servingText(amount, unit.label)}
      calories={food.calories !== null && unit.grams ? (food.calories * unit.grams * amount) / 100 : null}
    />
  );
}

/** Finds a food by name */
export function FoodSearch({ onPick, cooking = false, initialQuery = '', onSearch, onMeal, beside, idle, children }: {
  onPick: (food: FoodSummary) => void;
  /** For recipes: "rice" means uncooked rice */
  cooking?: boolean;
  initialQuery?: string;
  /** Told what's being typed, for putting it back later */
  onSearch?: (text: string) => void;
  /** Takes what's typed as a whole meal, such as "two eggs and toast", rather than the name of one food */
  onMeal?: (words: string) => void;
  /** Shown next to the search box */
  beside?: ReactNode;
  /** Shown until something is typed */
  idle?: ReactNode;
  /** Shown under the results */
  children?: ReactNode;
}) {
  const [text, setText] = useState(initialQuery);
  const typed = text.trim();
  const query = useDebounced(typed, 150);
  const results = useFoodSearch(query, cooking);
  const isMeal = !!onMeal && soundsLikeMeal(typed);

  return (
    <div>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (isMeal) onMeal(typed);
        }}
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-5 -translate-y-1/2 text-quiet" aria-hidden />
          <input
            type="search" aria-label="Search foods" placeholder="Search foods" {...focusFirst()} autoComplete="off"
            enterKeyHint="search" value={text} onChange={(event) => { setText(event.target.value); onSearch?.(event.target.value); }}
            onFocus={(event) => event.target.select()} className="field pl-10" maxLength={1000}
          />
        </div>
        {beside}
      </form>

      <div className="mt-3">
        {!typed ? idle : (
          <>
            {isMeal && (
              <button
                type="button" onClick={() => onMeal(typed)}
                className="mb-2 flex min-h-14 w-full items-center gap-3 bg-wash px-3 py-2 text-left text-berry hover:underline"
              >
                <ListChecks className="size-5 shrink-0" aria-hidden />
                <span className="min-w-0 leading-snug"><b>Find each food in this</b><span className="block text-sm text-ink">{`“${typed}”`}</span></span>
              </button>
            )}
            <ErrorNote error={results.error} retry={() => void results.refetch()} />
            {!results.data && !results.error && <Loading what="Searching" />}
            {results.data?.length === 0 && query === typed && !isMeal && (
              <p className="py-4">No food matches “{query}”. Try fewer words, or add it yourself.</p>
            )}
            <ul aria-label="Search results">
              {results.data?.map((food) => <UsualFoodRow key={food.id} food={food} onPick={() => onPick(food)} />)}
            </ul>
          </>
        )}
      </div>
      {children}
    </div>
  );
}

/** What was logged lately, with the foods someone has for this meal first */
export function RecentFoods({ meal, added, onPick, onRepeat }: {
  meal: Meal;
  /** The foods that were just logged, which get a check mark */
  added: number[];
  onPick: (food: FoodSummary) => void;
  /** Logs a food again, with the same amount */
  onRepeat: (food: RecentFood) => void;
}) {
  const { data, error } = useRecentFoods(meal);
  if (!data) return <ErrorNote error={error} />;
  if (!data.length) {
    return (
      <p className="py-4 text-quiet">
        {meal === 'supplements'
          ? 'Scan the bottle, or create a supplement from its label. The ones you’ve logged before will show up here.'
          : 'Search for what you ate. Foods you’ve logged before will show up here.'}
      </p>
    );
  }
  return (
    <>
      <h3 className="pb-1 text-lg">Recent</h3>
      <ul>
        {data.map((food) => (
          <FoodRow
            key={food.id} food={food} onPick={() => onPick(food)} calories={food.last.calories}
            detail={servingText(food.last.amount, food.last.unit)}
            action={(
              <IconButton
                icon={added.includes(food.id) ? Check : Plus} label={`Add ${food.name} again`} onClick={() => onRepeat(food)}
                className="text-berry"
              />
            )}
          />
        ))}
      </ul>
    </>
  );
}
