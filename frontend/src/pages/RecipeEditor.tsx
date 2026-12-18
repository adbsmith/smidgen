import { Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useNavigate, useParams } from 'react-router';

import { useDeleteRecipe, useRecipe, useSaveRecipe } from '../api';
import { Dialog } from '../components/Dialog';
import { IngredientEditor } from '../components/IngredientEditor';
import { LeaveDialog } from '../components/LeaveDialog';
import { RecipeTotals } from '../components/RecipeTotals';
import { useToast } from '../components/Toast';
import { Button, Checkbox, ErrorNote, Loading, PageHeader, TextField } from '../components/ui';
import { amountText, parseAmount } from '../lib/format';
import { rowFrom, stateOf, toInputs, type Row } from '../lib/ingredients';
import { useOverlay } from '../lib/overlay';
import { useUnsaved } from '../lib/useUnsaved';
import type { Recipe } from '../types';

export function RecipeEditor() {
  const id = Number(useParams().id) || null;
  const { data, error } = useRecipe(id);
  if (error) return <ErrorNote error={error} />;
  if (id && !data) return <Loading />;
  return <Form key={id ?? 'new'} recipe={data ?? null} />;
}

interface Draft {
  name: string;
  servings: string;
  cooked: string;
  notes: string;
  rows: Row[];
}

const startFrom = (recipe: Recipe | null): Draft => ({
  name: recipe?.name ?? '',
  servings: amountText(recipe?.servings ?? 4),
  cooked: recipe?.cooked_weight_g ? amountText(recipe.cooked_weight_g) : '',
  notes: recipe?.notes ?? '',
  rows: recipe?.ingredients.map(rowFrom) ?? [],
});

function Form({ recipe }: { recipe: Recipe | null }) {
  const [start] = useState(() => startFrom(recipe));
  const [draft, setDraft] = useState(start);
  const [problem, setProblem] = useState<string | null>(null);
  const [fixDiary, setFixDiary] = useState(false);
  const save = useSaveRecipe(recipe?.id ?? null);
  const navigate = useNavigate();
  const toast = useToast();
  const { params, open, close } = useOverlay();
  const { blocker, letGo } = useUnsaved(draft !== start);
  const set = (changes: Partial<Draft>) => setDraft((current) => ({ ...current, ...changes }));
  const servings = parseAmount(draft.servings) || null;

  function submit(event: FormEvent) {
    event.preventDefault();
    const cooked = draft.cooked.trim() ? parseAmount(draft.cooked) : null;
    const found = findProblem(draft, servings, cooked);
    setProblem(found);
    if (found) return;
    save.mutate(
      {
        name: draft.name.trim(), servings: servings!, cooked_weight_g: cooked, notes: draft.notes.trim() || null,
        ingredients: toInputs(draft.rows), ...(recipe && { update_diary: fixDiary }),
      },
      {
        onSuccess: (saved) => {
          letGo();
          toast(recipe ? 'Saved' : `Added ${saved.name}`);
          void navigate(`/recipes/${saved.id}`, { replace: true });
        },
      },
    );
  }

  return (
    <>
      <PageHeader title={recipe ? 'Change recipe' : 'New recipe'} />
      {recipe?.from_label && (
        <p className="mb-5 max-w-2xl bg-wash p-3">
          This recipe uses the nutrition facts it came with. Once you add ingredients and save, it uses those instead.
        </p>
      )}
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_22rem] lg:gap-10">
        <form onSubmit={submit} noValidate className="space-y-8">
          <div className="space-y-4">
            <TextField label="Name" value={draft.name} onChange={(event) => set({ name: event.target.value })} autoFocus={!recipe} maxLength={200} />
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label="Servings" value={draft.servings} onChange={(event) => set({ servings: event.target.value })} inputMode="decimal" autoComplete="off" hint="How many it makes." />
              <TextField
                label="Weight when cooked" unit="g" value={draft.cooked} onChange={(event) => set({ cooked: event.target.value })}
                inputMode="decimal" autoComplete="off" hint="Optional. Lets you log it by weight too."
              />
            </div>
          </div>
          <section>
            <h2 className="rule-medium pt-2 pb-1 text-xl">Ingredients</h2>
            <IngredientEditor rows={draft.rows} onChange={(rows) => set({ rows })} />
          </section>
          <div className="lg:hidden"><RecipeTotals rows={draft.rows} servings={servings} /></div>
          <div>
            <label htmlFor="notes" className="mb-1 block font-bold">Notes</label>
            <textarea id="notes" rows={4} value={draft.notes} onChange={(event) => set({ notes: event.target.value })} className="field" />
          </div>
          <div className="rule-medium space-y-4 pt-4">
            {recipe && (
              <Checkbox
                label="Also correct it where it’s already logged" checked={fixDiary} onChange={(event) => setFixDiary(event.target.checked)}
                hint="For fixing a mistake. If you now make it another way, leave this off."
              />
            )}
            <ErrorNote error={problem ?? save.error} />
            <div className="flex flex-wrap gap-2">
              <Button type="submit" busy={save.isPending}>{recipe ? 'Save' : 'Add recipe'}</Button>
              <Button look="quiet" onClick={() => navigate(-1)}>Cancel</Button>
              {recipe && <Button look="danger" icon={Trash2} className="ml-auto" onClick={() => open({ delete: 'yes' })}>Delete</Button>}
            </div>
          </div>
        </form>
        <div className="hidden lg:sticky lg:top-20 lg:block lg:max-h-[calc(100dvh-6rem)] lg:self-start lg:overflow-y-auto">
          <RecipeTotals rows={draft.rows} servings={servings} />
        </div>
      </div>
      {recipe && params.has('delete') && <DeleteRecipe recipe={recipe} onClose={close} onDeleted={letGo} />}
      <LeaveDialog blocker={blocker} />
    </>
  );
}

function findProblem({ name, rows, cooked: typed }: Draft, servings: number | null, cooked: number | null): string | null {
  if (!name.trim()) return 'Enter a name.';
  if (!servings) return 'Enter how many servings it makes.';
  if (typed.trim() && !cooked) return 'Enter the cooked weight as a number, or leave it empty.';
  const unweighed = rows.find((row) => stateOf(row) === 'needs weight');
  if (unweighed) return `Enter how much 1 ${unweighed.unit} of ${unweighed.food!.name} weighs, or remove it.`;
  const empty = rows.find((row) => stateOf(row) === 'left out');
  if (empty) return `Enter how much ${empty.food?.name ?? 'of each ingredient'} goes in, or remove it.`;
  if (!rows.length) return 'Add at least one ingredient.';
  return null;
}

function DeleteRecipe({ recipe, onClose, onDeleted }: { recipe: Recipe; onClose: () => void; onDeleted: () => void }) {
  const remove = useDeleteRecipe();
  const navigate = useNavigate();
  const toast = useToast();
  return (
    <Dialog
      title="Delete this recipe?" onClose={onClose}
      footer={(
        <Button
          look="danger" className="w-full" busy={remove.isPending}
          onClick={() => remove.mutate(recipe.id, {
            onSuccess: () => { onDeleted(); toast(`Deleted ${recipe.name}`); void navigate('/recipes', { replace: true }); },
          })}
        >
          Delete
        </Button>
      )}
    >
      <ErrorNote error={remove.error} />
      <p><b>{recipe.name}</b> won’t come up in search anymore. Diaries that have it keep it{recipe.mealie_id && ', and so does Mealie'}.</p>
    </Dialog>
  );
}
