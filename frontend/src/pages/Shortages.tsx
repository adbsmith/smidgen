import { ChevronLeft } from 'lucide-react';
import { Link } from 'react-router';

import { useDiet, useHelpfulFoods, useShortages } from '../api';
import { AddFood } from '../components/AddFood';
import { Dialog } from '../components/Dialog';
import { FillRule } from '../components/FactsLabel';
import { DietNote, HelpfulFoods, toLog } from '../components/Helpful';
import { ButtonLink, Empty, ErrorNote, Loading } from '../components/ui';
import { currentMeal, shortDay, today } from '../lib/dates';
import { avoidsAnything } from '../lib/diets';
import { count, listText, nutrientInText, nutrientText, originText, round } from '../lib/format';
import { useNutrientIndex } from '../lib/nutrients';
import { useOverlay } from '../lib/overlay';
import { SECTIONS, type Meal, type Shortage } from '../types';

/** The nutrients someone has had too little of in the last two weeks, and foods that would help */
export function Shortages() {
  const { data, error, refetch } = useShortages();
  const diet = useDiet();
  const nutrients = useNutrientIndex();
  const { params, open, close } = useOverlay();
  const nameOf = (key: string) => nutrientInText(nutrients.get(key)?.name ?? key);
  const adding = params.get('add') as Meal | null;
  const asked = data?.short.find(({ nutrient }) => nutrient === params.get('nutrient'));

  return (
    <div className="max-w-2xl">
      <Link to="/trends" className="-ml-1.5 inline-flex min-h-10 items-center font-bold text-berry">
        <ChevronLeft className="size-5" aria-hidden /> Trends
      </Link>
      <h1 className="mb-1 text-3xl">What you’re short on</h1>
      <ErrorNote error={error} retry={() => void refetch()} />
      {(!data || !nutrients.size) && !error && <Loading />}
      {data && data.days < data.days_needed && (
        <Empty title="A few more days, and this can tell">
          <p>
            It takes {data.days_needed} days from the last two weeks with all your meals logged.{' '}
            {data.days ? `So far, there ${data.days === 1 ? 'is 1' : `are ${data.days}`}.` : 'There aren’t any yet.'} Today
            counts once it’s over.
          </p>
          <ButtonLink to="/">Go to the diary</ButtonLink>
        </Empty>
      )}
      {data && data.days >= data.days_needed && nutrients.size > 0 && (
        <>
          <p className="mb-6 text-quiet">
            Your average of {count(data.days, 'day')} from {shortDay(data.start)} to {shortDay(data.end)}.
            {data.left_out > 0 && ` ${data.left_out === 1 ? 'A day' : `${data.left_out} days`} with less than half of your calories logged ${data.left_out === 1 ? 'is' : 'are'} left out.`}
          </p>
          {data.short.length === 0 ? (
            <p className="rule-thick pt-3 pb-8 text-xl font-extrabold">Nothing, as far as your diary can tell.</p>
          ) : (
            <ul className="rule-thick mb-8">
              {data.short.map((shortage) => (
                <Row key={shortage.nutrient} shortage={shortage} onPick={() => open({ nutrient: shortage.nutrient })} />
              ))}
            </ul>
          )}

          {(data.foods.length > 0 || (data.short.length > 0 && diet.data && avoidsAnything(diet.data))) && (
            <section aria-labelledby="helpful" className="rule-medium mb-8 pt-2">
              <h2 id="helpful" className="text-xl">What would help</h2>
              {data.foods.length > 0 ? (
                <>
                  <p className="pb-2 text-quiet">Foods for all of these together, with how much of a day’s target a portion has.</p>
                  <HelpfulFoods
                    foods={data.foods} onPick={(item) => open(toLog(item, currentMeal()))}
                    targets={Object.fromEntries(data.short.map(({ nutrient, target }) => [nutrient, target]))}
                  />
                </>
              ) : <p className="pt-1">Nothing that fits what you eat would help much.</p>}
              <DietNote className="mt-2" />
            </section>
          )}

          {data.covered.length > 0 && (
            <section aria-labelledby="covered" className="rule-medium mb-8 pt-2">
              <h2 id="covered" className="text-xl">Covered by your supplements</h2>
              <p className="pt-1">
                You’d be short on {data.covered.length === 1 ? 'this' : 'these'} without them:{' '}
                {listText(data.covered.map(({ nutrient, average, supplements, target }) =>
                  `${nameOf(nutrient)}, where food alone is ${round(((average - supplements) / target) * 100)}%`), ';')}.
              </p>
            </section>
          )}

          {data.unclear.length > 0 && (
            <section aria-labelledby="unclear" className="rule-medium mb-8 pt-2">
              <h2 id="unclear" className="text-xl">Can’t tell</h2>
              <p className="pt-1">
                Too much of what you ate has no data for {listText(data.unclear.map(nameOf), ',', 'or')}. The USDA doesn’t
                measure everything in every food, and scanned products only have what’s on their label.
              </p>
            </section>
          )}
          <p className="text-sm text-quiet">
            This is about what’s in your diary, with 80% of a target counted as enough. Only a test can tell whether your
            body is short of something. If you have a condition, or take medicine that limits what you can eat, ask your
            doctor before you change much.
          </p>
        </>
      )}
      {asked && !adding && <Sources shortage={asked} onClose={close} />}
      {adding && SECTIONS.includes(adding) && <AddFood day={today()} meal={adding} />}
    </div>
  );
}

function Row({ shortage, onPick }: { shortage: Shortage; onPick: () => void }) {
  const { average, supplements, target, known } = shortage;
  const nutrient = useNutrientIndex().get(shortage.nutrient);
  if (!nutrient) return null;
  const percent = (average / target) * 100;
  const notes = [
    supplements > average * 0.05 && originText(average, supplements, nutrient.unit),
    known < 0.9 && `${round((1 - known) * 100)}% of what you ate has no data for this`,
  ].filter(Boolean);
  return (
    <li className="rule-thin first:border-t-0">
      <button type="button" onClick={onPick} className="relative flex w-full items-baseline gap-3 py-2 text-left hover:bg-wash">
        <span className="min-w-0 flex-1">
          <b>{nutrient.name}</b>{' '}
          <span className="whitespace-nowrap">{nutrientText(average, nutrient.unit)} of {nutrientText(target, nutrient.unit)}</span>
          {notes.map((note) => <span key={String(note)} className="block text-sm text-quiet">{note}</span>)}
        </span>
        <span className="text-lg font-extrabold">{round(percent)}%</span>
        <FillRule percent={percent} food={((average - supplements) / target) * 100} />
      </button>
    </li>
  );
}

/** Foods with a lot of one nutrient */
function Sources({ shortage, onClose }: { shortage: Shortage; onClose: () => void }) {
  const nutrient = useNutrientIndex().get(shortage.nutrient);
  const { data, error } = useHelpfulFoods(shortage.nutrient);
  const { open } = useOverlay();
  return (
    <Dialog title={nutrient?.name ?? ''} onClose={onClose}>
      <ErrorNote error={error} />
      {!data && !error && <Loading />}
      {data && (
        <>
          <h3 className="pb-1 text-lg">{data.length ? 'Good sources' : 'No good sources among the foods here'}</h3>
          <HelpfulFoods foods={data} targets={{ [shortage.nutrient]: shortage.target }} onPick={(item) => open(toLog(item, currentMeal()))} />
          <DietNote className="mt-2" />
        </>
      )}
    </Dialog>
  );
}
