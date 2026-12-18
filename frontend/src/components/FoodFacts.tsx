import { Copy, Pencil } from 'lucide-react';

import { useFood } from '../api';
import { scale, servingText, usualServing } from '../lib/format';
import type { Food } from '../types';
import { Dialog } from './Dialog';
import { FactsLabel } from './FactsLabel';
import { ButtonLink, ErrorNote, Loading } from './ui';

const SOURCES: Record<Food['source'], string> = {
  usda: 'From the USDA', usda_branded: 'From the USDA’s branded foods', openfoodfacts: 'From Open Food Facts',
  custom: 'Added by hand', recipe: 'Recipe',
};

/** Who makes a food, and where its numbers are from */
export const Origin = ({ food }: { food: Food }) => (
  <p className="mb-4 text-quiet">{food.brand && `${food.brand}. `}{SOURCES[food.source]}</p>
);

/** What's in a food, without logging it */
export function FoodFacts({ foodId, onClose }: { foodId: number; onClose: () => void }) {
  const { data: food, error } = useFood(foodId);
  return (
    <Dialog title={food?.name ?? 'Food'} onClose={onClose} footer={food && <Actions food={food} />}>
      <ErrorNote error={error} />
      {!food && !error && <Loading />}
      {food && <Facts food={food} />}
    </Dialog>
  );
}

function Facts({ food }: { food: Food }) {
  const { amount, unit } = usualServing(food);
  const grams = amount * (unit.grams ?? 0);
  const weighs = food.base_unit !== 'serving' && unit.label !== food.base_unit && ` (${Math.round(grams)} ${food.base_unit})`;
  return (
    <>
      <Origin food={food} />
      <FactsLabel
        amounts={scale(food.nutrients, grams)} incomplete={(key) => food.incomplete.includes(key)} onlyKnown
        per="Amount per serving" serving={<>{servingText(amount, unit.label)}{weighs}</>}
      />
    </>
  );
}

function Actions({ food }: { food: Food }) {
  if (food.source === 'recipe') {
    return <ButtonLink to={`/recipes/${food.id}`} className="w-full">Open the recipe</ButtonLink>;
  }
  return (
    <div className="flex gap-2">
      <ButtonLink to={`/foods/new?copy=${food.id}`} look="plain" icon={Copy} className="flex-1">Copy</ButtonLink>
      {food.can_edit && <ButtonLink to={`/foods/${food.id}/edit`} icon={Pencil} className="flex-1">Change</ButtonLink>}
    </div>
  );
}
