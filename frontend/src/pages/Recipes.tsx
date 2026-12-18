import { ChefHat, Plus } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';

import { useRecipes, useSession } from '../api';
import { ButtonLink, Empty, ErrorNote, Loading, PageHeader, TextField } from '../components/ui';
import { amountText, round } from '../lib/format';

export function Recipes() {
  const { data: recipes, error } = useRecipes();
  const mealie = useSession().data?.mealie;
  const [filter, setFilter] = useState('');
  const shown = recipes?.filter((recipe) => recipe.name.toLowerCase().includes(filter.trim().toLowerCase()));

  return (
    <div className="max-w-2xl">
      <PageHeader title="Recipes">
        {mealie && <ButtonLink to="/recipes/mealie" look="plain" icon={ChefHat}>From Mealie</ButtonLink>}
        <ButtonLink to="/recipes/new" icon={Plus}>New recipe</ButtonLink>
      </PageHeader>
      <ErrorNote error={error} />
      {!recipes && !error && <Loading />}
      {recipes?.length === 0 && (
        <Empty title="No recipes yet">
          <p>
            Add what goes into something you cook, and you can log it by the serving, with all of its vitamins and
            minerals.{mealie && ' Recipes you have in Mealie can be brought over.'}
          </p>
        </Empty>
      )}
      {recipes && recipes.length > 8 && (
        <TextField label="Find a recipe" type="search" value={filter} onChange={(event) => setFilter(event.target.value)} className="mb-4" />
      )}
      {shown && shown.length > 0 && (
        <ul className="rule-medium">
          {shown.map((recipe) => (
            <li key={recipe.id} className="border-b border-hairline">
              <Link to={`/recipes/${recipe.id}`} className="flex min-h-14 items-center gap-3 py-2 hover:bg-wash">
                <span className="min-w-0 flex-1">
                  <span className="block leading-snug font-bold">{recipe.name}</span>
                  <span className="text-sm text-quiet">{amountText(recipe.servings)} {recipe.servings === 1 ? 'serving' : 'servings'}</span>
                </span>
                <span className="text-right whitespace-nowrap">
                  <b>{round(recipe.calories_per_serving)}</b> <span className="text-sm text-quiet">kcal each</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {recipes && recipes.length > 0 && shown?.length === 0 && <p className="py-4">No recipe matches “{filter.trim()}”.</p>}
    </div>
  );
}
