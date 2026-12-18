import { BookPlus, Pencil, RefreshCw } from 'lucide-react';
import { useParams } from 'react-router';

import { useRecipe, useSession } from '../api';
import { FactsLabel } from '../components/FactsLabel';
import { ButtonLink, ErrorNote, Loading, PageHeader } from '../components/ui';
import { currentMeal } from '../lib/dates';
import { amountText, count, round, scale, servingText, short } from '../lib/format';

export function RecipePage() {
  const id = Number(useParams().id) || null;
  const { data: recipe, error } = useRecipe(id);
  const mealie = useSession().data?.mealie;

  if (error) return <ErrorNote error={error} />;
  if (!recipe) return <Loading />;
  const weight = recipe.base_unit === 'g' && `${round(recipe.serving_grams)} g`;

  return (
    <>
      <PageHeader title={recipe.name}>
        {recipe.can_edit && <ButtonLink to={`/recipes/${recipe.id}/edit`} look="plain" icon={Pencil}>Change</ButtonLink>}
        <ButtonLink to={`/?add=${currentMeal()}&food=${recipe.id}`} icon={BookPlus}>Add to today</ButtonLink>
      </PageHeader>
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_22rem] lg:gap-10">
        <div className="max-lg:mb-8">
          <p className="mb-5 text-lg">
            Makes {amountText(recipe.servings)} {recipe.servings === 1 ? 'serving' : 'servings'}
            {recipe.cooked_weight_g && `, ${round(recipe.cooked_weight_g)} g in all when cooked`}
          </p>
          {recipe.from_label ? (
            <p className="rule-medium pt-3">
              The numbers are the nutrition facts this recipe has in Mealie, so most vitamins and minerals are missing.
              {mealie && recipe.mealie_slug && ' Import it again to match its ingredients instead.'}
            </p>
          ) : (
            <section>
              <h2 className="rule-medium pt-2 pb-1 text-xl">Ingredients</h2>
              <ul>
                {recipe.ingredients.map((ingredient, index) => (
                  <li key={index} className="rule-thin flex items-baseline justify-between gap-3 py-2">
                    <span>
                      <span className="block leading-snug">{ingredient.food.name}</span>
                      <span className="text-sm text-quiet">{servingText(ingredient.amount, ingredient.unit)}</span>
                    </span>
                    <span className="whitespace-nowrap">
                      {short(((ingredient.food.calories ?? 0) * ingredient.amount * ingredient.unit_grams) / 100)}{' '}
                      <span className="text-sm text-quiet">kcal</span>
                    </span>
                  </li>
                ))}
              </ul>
              <p className="rule-thin pt-2 text-sm text-quiet">{count(recipe.ingredients.length, 'ingredient')}</p>
            </section>
          )}
          {recipe.notes && (
            <section className="mt-6">
              <h2 className="rule-medium pt-2 pb-1 text-xl">Notes</h2>
              <p className="max-w-prose whitespace-pre-line">{recipe.notes}</p>
            </section>
          )}
          {mealie && recipe.mealie_slug && recipe.can_edit && (
            <ButtonLink to={`/recipes/mealie/${recipe.mealie_slug}`} look="quiet" icon={RefreshCw} className="mt-4 -ml-4">
              Import it again from Mealie
            </ButtonLink>
          )}
        </div>
        <div className="lg:sticky lg:top-20 lg:self-start">
          <FactsLabel
            amounts={scale(recipe.nutrients, recipe.serving_grams)} incomplete={(key) => recipe.incomplete.includes(key)}
            onlyKnown per="Amount per serving" serving={<>1 serving{weight && ` (${weight})`}</>}
          />
        </div>
      </div>
    </>
  );
}
