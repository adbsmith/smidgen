import { useMemo, useState, type FormEvent } from 'react';
import { useNavigate, useParams } from 'react-router';

import { useImportFromMealie, useImportMealieLabel, useMealieDraft } from '../api';
import { FactsLabel } from '../components/FactsLabel';
import { IngredientEditor } from '../components/IngredientEditor';
import { LeaveDialog } from '../components/LeaveDialog';
import { RecipeTotals } from '../components/RecipeTotals';
import { useToast } from '../components/Toast';
import { Button, Choices, ErrorNote, Loading, PageHeader, TextField } from '../components/ui';
import { amountText, count, parseAmount, round } from '../lib/format';
import { rowFromMealie, stateOf, toInputs, totalOf, type Row } from '../lib/ingredients';
import { useUnsaved } from '../lib/useUnsaved';
import type { MealieDraft, Recipe } from '../types';

/** Checks a recipe's ingredients before saving it */
export function MealieImport() {
  const { slug = '' } = useParams();
  const { data, error, refetch } = useMealieDraft(slug);
  if (error) return <ErrorNote error={error} retry={() => void refetch()} />;
  if (!data) return <Loading what="Matching the ingredients" />;
  return <Form key={slug} slug={slug} draft={data} />;
}

type Method = 'ingredients' | 'label';

function Form({ slug, draft }: { slug: string; draft: MealieDraft }) {
  const start = useMemo(() => draft.ingredients.map(rowFromMealie), [draft]);
  const [rows, setRows] = useState<Row[]>(start);
  const [method, setMethod] = useState<Method>(start.length ? 'ingredients' : 'label');
  const [servingsText, setServingsText] = useState(amountText(draft.servings));
  const [problem, setProblem] = useState<string | null>(null);
  const importRecipe = useImportFromMealie(slug);
  const importLabel = useImportMealieLabel(slug);
  const navigate = useNavigate();
  const toast = useToast();
  const { blocker, letGo } = useUnsaved(rows !== start);
  const servings = parseAmount(servingsText) || null;
  const unsure = rows.filter((row) => row.check.length > 0 || stateOf(row) === 'needs weight').length;

  const onSuccess = (recipe: Recipe) => {
    letGo();
    toast(`Added ${recipe.name}`);
    void navigate(`/recipes/${recipe.id}`, { replace: true });
  };

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!servings) return setProblem('Enter how many servings it makes.');
    if (method === 'label') {
      setProblem(null);
      return importLabel.mutate(servings, { onSuccess });
    }
    const unweighed = rows.find((row) => stateOf(row) === 'needs weight');
    if (unweighed) return setProblem(`Enter how much 1 ${unweighed.unit} of ${unweighed.food!.name} weighs, or remove it.`);
    const ingredients = toInputs(rows);
    if (!ingredients.length) return setProblem('Pick a food for at least one ingredient.');
    setProblem(null);
    const matches = Object.fromEntries(rows.filter((row) => row.name && row.food).map((row) => [row.name!, row.food!.id]));
    importRecipe.mutate({ name: draft.name, servings, cooked_weight_g: null, ingredients, matches }, { onSuccess });
  }

  const label = draft.label && (
    <FactsLabel amounts={draft.label} onlyKnown per="Amount per serving" serving="From the recipe in Mealie" />
  );
  const totals = method === 'label' ? label : (
    <>
      {draft.label && servings && <Comparison label={draft.label.energy!} ours={(totalOf(rows).energy ?? 0) / servings} />}
      <RecipeTotals rows={rows} servings={servings} />
    </>
  );

  return (
    <>
      <PageHeader title={draft.name} />
      {draft.recipe_id && (
        <p className="mb-5 max-w-2xl bg-wash p-3">
          You’ve imported this before. Saving replaces that version. Days where you’ve logged it don’t change.
        </p>
      )}
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_22rem] lg:gap-10">
        <form onSubmit={submit} noValidate className="space-y-6">
          <TextField
            label="Servings" value={servingsText} onChange={(event) => setServingsText(event.target.value)} inputMode="decimal"
            autoComplete="off" hint="How many the ingredients make." className="max-w-64"
          />
          {draft.label && start.length > 0 && (
            <div>
              <p className="mb-1 font-bold">Take the nutrients from</p>
              <Choices
                label="Take the nutrients from" value={method} onChange={setMethod}
                options={[{ value: 'ingredients', label: 'Its ingredients' }, { value: 'label', label: 'Its nutrition facts' }]}
              />
            </div>
          )}
          {method === 'label' ? (
            <p className="max-w-prose">
              This is quick, but the recipe only lists a few nutrients. Vitamins and minerals are mostly missing.
            </p>
          ) : (
            <section>
              <h2 className="rule-medium pt-2 text-xl">Ingredients</h2>
              <p className="pt-1 pb-3 text-quiet">
                {unsure
                  ? `${unsure === 1 ? 'One ingredient needs' : `${unsure} ingredients need`} a look. The app remembers what you pick for the next recipe.`
                  : 'Each one has been matched to a food. Press a name to pick another.'}
              </p>
              <IngredientEditor rows={rows} onChange={setRows} />
            </section>
          )}
          <div className="lg:hidden">{totals}</div>
          <div className="rule-medium space-y-4 pt-4">
            <ErrorNote error={problem ?? importRecipe.error ?? importLabel.error} />
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" busy={importRecipe.isPending || importLabel.isPending}>Save recipe</Button>
              <Button look="quiet" onClick={() => navigate(-1)}>Cancel</Button>
              {method === 'ingredients' && <LeftOut rows={rows} />}
            </div>
          </div>
        </form>
        <div className="hidden lg:sticky lg:top-20 lg:block lg:max-h-[calc(100dvh-6rem)] lg:self-start lg:overflow-y-auto">{totals}</div>
      </div>
      <LeaveDialog blocker={blocker} />
    </>
  );
}

function LeftOut({ rows }: { rows: Row[] }) {
  const left = rows.filter((row) => stateOf(row) === 'left out').length;
  return left > 0 ? <p className="text-sm text-quiet">{count(left, 'ingredient')} left out</p> : null;
}

/** Checks the total against what the recipe says, which catches a wrong food or weight */
function Comparison({ label, ours }: { label: number; ours: number }) {
  const far = Math.abs(ours - label) > label * 0.25;
  return (
    <p className="mb-3 bg-wash p-3 text-sm">
      The recipe itself says <b>{round(label)} calories</b> a serving.{' '}
      {far ? 'That’s far from what the ingredients come to, so check the foods, amounts, and weights.' : 'The ingredients come close to that.'}
    </p>
  );
}
