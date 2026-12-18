import { ChevronLeft, ChevronRight, ImageOff, Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';

import { useMealieRecipes } from '../api';
import { Button, ErrorNote, Loading, PageHeader, cx } from '../components/ui';
import { amountText, count } from '../lib/format';
import { useDebounced } from '../lib/useDebounced';
import type { MealiePage } from '../types';

/** Pick a recipe to bring over */
export function MealieRecipes() {
  // In the address, so going back from a recipe lands on the same page of the list
  const [params, setParams] = useSearchParams();
  const search = params.get('search') ?? '';
  const page = Number(params.get('page')) || 1;
  const [text, setText] = useState(search);
  const settled = useDebounced(text.trim(), 300);
  const { data, error, refetch, isPlaceholderData } = useMealieRecipes(search, page);

  useEffect(() => {
    if (settled !== search) setParams(settled ? { search: settled } : {}, { replace: true });
  }, [settled, search, setParams]);

  const go = (to: number) => setParams({ ...(search && { search }), page: String(to) });

  return (
    <div className="max-w-2xl">
      <PageHeader title="Import from Mealie" />
      <div className="relative mb-4">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-5 -translate-y-1/2 text-quiet" aria-hidden />
        <input
          type="search" aria-label="Search Mealie" placeholder="Search Mealie" value={text} autoComplete="off"
          onChange={(event) => setText(event.target.value)} className="field pl-10"
        />
      </div>
      <ErrorNote error={error} retry={() => void refetch()} />
      {!data && !error && <Loading what="Asking Mealie" />}
      {data?.recipes.length === 0 && <p className="py-4">{search ? `No recipe in Mealie matches “${search}”.` : 'There are no recipes in Mealie yet.'}</p>}
      {data && data.recipes.length > 0 && (
        <>
          <ul className={cx('rule-medium', isPlaceholderData && 'opacity-60')}>
            {data.recipes.map((recipe) => <RecipeRow key={recipe.mealie_id} recipe={recipe} />)}
          </ul>
          {data.pages > 1 && (
            <div className="mt-4 flex items-center justify-between">
              <Button look="plain" icon={ChevronLeft} disabled={page <= 1} onClick={() => go(page - 1)}>Previous</Button>
              <p>Page {page} of {data.pages}</p>
              <Button look="plain" icon={ChevronRight} disabled={page >= data.pages} onClick={() => go(page + 1)}>Next</Button>
            </div>
          )}
          <p className="mt-4 text-sm text-quiet">{count(data.total, 'recipe')}</p>
        </>
      )}
    </div>
  );
}

function RecipeRow({ recipe }: { recipe: MealiePage['recipes'][number] }) {
  return (
    <li className="border-b border-hairline">
      <Link to={recipe.recipe_id ? `/recipes/${recipe.recipe_id}` : `/recipes/mealie/${recipe.slug}`} className="flex items-center gap-3 py-2 hover:bg-wash">
        {recipe.image ? (
          <img
            src={`/api/mealie/images/${recipe.mealie_id}?v=${encodeURIComponent(recipe.image)}`} alt="" loading="lazy"
            className="size-14 shrink-0 object-cover"
          />
        ) : (
          <span className="flex size-14 shrink-0 items-center justify-center bg-wash text-quiet"><ImageOff className="size-5" aria-hidden /></span>
        )}
        <span className="min-w-0 flex-1">
          <span className="block leading-snug font-bold">{recipe.name}</span>
          <span className="text-sm text-quiet">{amountText(recipe.servings)} {recipe.servings === 1 ? 'serving' : 'servings'}</span>
        </span>
        {recipe.recipe_id && <span className="text-sm font-bold">Imported</span>}
      </Link>
    </li>
  );
}
