import { Plus, Trash2 } from 'lucide-react';
import type { ReactNode } from 'react';

import { useFetchFood } from '../api';
import { parseAmount, round, scale, short, unitNames } from '../lib/format';
import { asksWeight, gramsOf, rowFor, stateOf, unitOf, withFood, withUnit, type Row } from '../lib/ingredients';
import { useOverlay } from '../lib/overlay';
import type { BaseUnit, FoodSummary } from '../types';
import { Dialog } from './Dialog';
import { FoodSearch } from './FoodSearch';
import { useShowError } from './Toast';
import { Button, IconButton, TextField, cx } from './ui';

/** A recipe's ingredients, or the foods on a photo. Asks about the ones that aren't clear. */
export function IngredientEditor({ rows, onChange, what = 'ingredient' }: {
  rows: Row[];
  onChange: (rows: Row[]) => void;
  what?: 'ingredient' | 'food';
}) {
  const { params, open, close } = useOverlay();
  const fetchFood = useFetchFood();
  const showError = useShowError();
  const picking = params.get('pick');
  const replaced = rows.find((row) => String(row.id) === picking);
  const change = (row: Row) => onChange(rows.map((other) => (other.id === row.id ? row : other)));
  const add = what === 'food' ? 'Add a food' : 'Add an ingredient';

  async function pick({ id }: FoodSummary) {
    try {
      const food = await fetchFood(id);
      if (replaced) change(withFood(replaced, food));
      else onChange([...rows, rowFor(food)]);
      close();
    } catch (error) {
      showError(error);
    }
  }

  return (
    <div>
      {rows.length === 0 && (
        <p className="rule-thin py-4 text-quiet">
          {what === 'food' ? 'Nothing here. Add what you had.' : 'Nothing yet. Add everything that goes in.'}
        </p>
      )}
      <ul>
        {rows.map((row) => (
          <IngredientRow
            key={row.id} row={row} onChange={change} onPick={() => open({ pick: String(row.id) })}
            onRemove={() => onChange(rows.filter((other) => other !== row))}
          />
        ))}
      </ul>
      <div className="rule-thin pt-3">
        <Button look="plain" icon={Plus} onClick={() => open({ pick: 'new' })}>{add}</Button>
      </div>
      {picking && (
        <Dialog title={replaced ? 'Pick another food' : add} onClose={close}>
          {replaced?.text && <p className="mb-3">For “{replaced.text}”</p>}
          <FoodSearch
            cooking={what === 'ingredient'} onPick={(food) => void pick(food)}
            initialQuery={replaced?.name ?? replaced?.food?.name ?? ''}
          />
        </Dialog>
      )}
    </div>
  );
}

function IngredientRow({ row, onChange, onPick, onRemove }: {
  row: Row;
  onChange: (row: Row) => void;
  onPick: () => void;
  onRemove: () => void;
}) {
  const { food } = row;
  const state = stateOf(row);
  const unit = unitOf(row);
  const grams = gramsOf(row);
  const name = food?.name ?? row.text ?? 'Ingredient';
  const done = (what: Row['check'][number]) => onChange({ ...row, check: row.check.filter((item) => item !== what) });
  const asking = state === 'needs weight' || row.check.length > 0;

  return (
    <li className={cx('rule-thin py-3', asking && 'bg-wash px-3 max-sm:-mx-4 max-sm:px-4')}>
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          {row.text && <p className="text-sm text-quiet">{row.text}</p>}
          {food ? (
            <button type="button" onClick={onPick} title="Pick another food" className="text-left leading-snug font-bold hover:underline">
              {food.name}{food.brand && <span className="font-normal text-quiet">, {food.brand}</span>}
            </button>
          ) : (
            <p className="font-bold">No food found for this</p>
          )}
        </div>
        <span className="pt-0.5 text-right whitespace-nowrap">
          {food && grams ? <><b>{round(scale(food.nutrients, grams).energy ?? 0)}</b> <span className="text-sm text-quiet">kcal</span></> : (
            <span className="text-sm text-quiet">{state === 'left out' ? 'Left out' : ''}</span>
          )}
        </span>
        <IconButton icon={Trash2} label={`Remove ${name}`} onClick={onRemove} className="-my-2 -mr-3" />
      </div>

      {!food && <Button look="plain" className="mt-2" onClick={onPick}>Pick a food</Button>}
      {food && row.check.includes('food') && (
        <Question text="Is this the right food?">
          <Button look="plain" onClick={() => done('food')}>Yes</Button>
          <Button look="plain" onClick={onPick}>Pick another</Button>
        </Question>
      )}

      {food && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <input
            aria-label={`Amount of ${name}`} inputMode="decimal" autoComplete="off" value={row.amount} placeholder="0"
            onChange={(event) => onChange({
              ...row, amount: event.target.value, check: row.check.filter((item) => item !== 'amount' || !parseAmount(event.target.value)),
            })}
            aria-invalid={row.amount.trim() !== '' && parseAmount(row.amount) === null} className="field w-20"
          />
          <select
            aria-label={`Unit for ${name}`} value={row.unit} onChange={(event) => onChange(withUnit(row, event.target.value))}
            className="field min-w-0 flex-1 sm:max-w-64"
          >
            {!unit && <option value={row.unit}>{row.unit || 'Pick a unit'}</option>}
            {unitNames(food.units).map((name, index) => <option key={food.units[index]!.label} value={food.units[index]!.label}>{name}</option>)}
          </select>
          {grams !== null && food.base_unit !== 'serving' && row.unit !== food.base_unit && (
            <span className="text-sm text-quiet">{short(grams)} {food.base_unit}</span>
          )}
        </div>
      )}
      {food && row.check.includes('amount') && (
        <p className="mt-2 text-sm">The recipe doesn’t say how much. It’s left out unless you fill that in.</p>
      )}
      {food && unit && asksWeight(row) && (
        <div className="mt-2 flex items-end gap-2">
          <TextField
            {...weightQuestion(food.base_unit, row.unit)}
            inputMode="decimal" autoComplete="off" value={row.weight} className="w-60"
            onChange={(event) => onChange({ ...row, weight: event.target.value, check: row.check.filter((item) => item !== 'weight') })}
          />
          {row.check.includes('weight') && row.weight && <Button look="plain" className="shrink-0" onClick={() => done('weight')}>That’s right</Button>}
        </div>
      )}
    </li>
  );
}

/** Some foods are only known by the serving, so they can't be asked about in grams */
const weightQuestion = (base: BaseUnit, unit: string) => {
  const one = unit === 'whole' ? 'one' : `1 ${unit}`;
  return base === 'serving'
    ? { label: `How many servings is ${one}?` }
    : { label: `How much does ${one} weigh?`, unit: base };
};

const Question = ({ text, children }: { text: string; children: ReactNode }) => (
  <div className="mt-2 flex flex-wrap items-center gap-2">
    <p className="mr-1">{text}</p>
    {children}
  </div>
);
