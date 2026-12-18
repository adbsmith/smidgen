import { useMemo } from 'react';

import { amountText, scale } from '../lib/format';
import { missingIn, stateOf, totalOf, type Row } from '../lib/ingredients';
import { FactsLabel } from './FactsLabel';

/** What's in one serving, worked out as the ingredients change */
export function RecipeTotals({ rows, servings }: { rows: Row[]; servings: number | null }) {
  const missing = useMemo(() => missingIn(rows), [rows]);
  const amounts = useMemo(() => (servings ? scale(totalOf(rows), 100 / servings) : {}), [rows, servings]);
  const left = rows.filter((row) => stateOf(row) !== 'counted').length;
  return (
    <>
      <FactsLabel
        amounts={amounts} incomplete={(key) => missing.has(key)} onlyKnown per="Amount per serving"
        serving={servings ? `1 of ${amountText(servings)} ${servings === 1 ? 'serving' : 'servings'}` : 'Enter how many servings it makes'}
      />
      {left > 0 && (
        <p className="mt-2 text-sm text-quiet">
          {left === 1 ? 'One ingredient isn’t' : `${left} ingredients aren’t`} counted yet.
        </p>
      )}
    </>
  );
}
