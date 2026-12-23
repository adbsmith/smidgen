import { useState, type FormEvent, type ReactNode } from 'react';

import { amountText, mealName, parseAmount, scale, servingText, unitNames } from '../lib/format';
import { SECTIONS, type Meal, type Nutrients, type UnitOption } from '../types';
import { FactsLabel, MacroLine } from './FactsLabel';
import { SelectField, TextField } from './ui';

export interface Amount {
  amount: number;
  unit: string;
  meal: Meal;
}

/**
 * How much of a food, and for which meal, with what that comes to.
 *
 * The button that submits it is passed in, because it sits at the bottom of
 * the dialog; `formId` connects the two.
 */
export function AmountForm({ formId, units, nutrients, start, onSubmit, children }: {
  formId: string;
  units: UnitOption[];
  /** Per 100 of the base unit, or null for an entry that only knows its own total */
  nutrients: Nutrients;
  start: Amount;
  /** The second argument is the name of the button that was pressed */
  onSubmit: (value: Amount, button?: string) => void;
  children?: ReactNode;
}) {
  const [text, setText] = useState(amountText(start.amount));
  const [unitLabel, setUnitLabel] = useState(start.unit);
  const [meal, setMeal] = useState(start.meal);
  const [tried, setTried] = useState(false);

  const unit = units.find((option) => option.label === unitLabel) ?? units[0]!;
  const amount = parseAmount(text);
  const valid = amount !== null && amount > 0;
  const amounts = valid && unit.grams ? scale(nutrients, amount * unit.grams) : {};

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { submitter } = event.nativeEvent as SubmitEvent;
    if (valid) onSubmit({ amount, unit: unit.label, meal }, (submitter as HTMLButtonElement | null)?.name);
    else setTried(true);
  }

  function pickUnit(label: string) {
    const next = units.find((option) => option.label === label)!;
    // 1 slice makes sense, but 1 gram doesn't, so start from a likely amount
    // unless they've typed one of their own
    if (parseAmount(text) === unit.default_amount) setText(amountText(next.default_amount));
    setUnitLabel(label);
  }

  return (
    <form id={formId} onSubmit={submit}>
      <div className="grid grid-cols-[7rem_1fr] gap-3">
        <TextField
          label="Amount" inputMode="decimal" autoComplete="off" autoFocus value={text}
          onChange={(event) => setText(event.target.value)} onFocus={(event) => event.target.select()}
          error={tried && !valid ? 'Enter a number, like 1.5 or 1/2.' : null}
        />
        <SelectField label="Unit" value={unit.label} onChange={(event) => pickUnit(event.target.value)}>
          {unitNames(units).map((name, index) => <option key={units[index]!.label} value={units[index]!.label}>{name}</option>)}
        </SelectField>
      </div>
      <SelectField label="Meal" value={meal} onChange={(event) => setMeal(event.target.value as Meal)} className="mt-3">
        {SECTIONS.map((name) => <option key={name} value={name}>{mealName(name)}</option>)}
      </SelectField>
      <div className="rule-medium mt-5 pt-2">
        <MacroLine amounts={amounts} />
      </div>
      <details className="mt-4">
        <summary className="font-bold text-berry">All nutrients</summary>
        <FactsLabel
          className="mt-3" amounts={amounts} onlyKnown per="Amount per serving"
          serving={valid ? servingText(amount, unit.label) : unit.label}
        />
      </details>
      {children}
    </form>
  );
}
