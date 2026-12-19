import { Plus } from 'lucide-react';

import { useLibrary } from '../api';
import { FoodFacts } from '../components/FoodFacts';
import { FoodSearch, UsualFoodRow } from '../components/FoodSearch';
import { ButtonLink, ErrorNote, Loading, PageHeader } from '../components/ui';
import { useOverlay } from '../lib/overlay';
import type { FoodSummary } from '../types';

/** Look up any food, and see the ones added on this server */
export function Foods() {
  const { params, open, close } = useOverlay();
  const custom = useLibrary('custom');
  const scanned = useLibrary('scanned');
  const supplements = useLibrary('supplements');
  const show = (food: FoodSummary) => open({ food: String(food.id) });
  const selected = Number(params.get('food')) || null;

  return (
    <div className="max-w-2xl">
      <PageHeader title="Foods">
        <ButtonLink to="/foods/new" icon={Plus}>New food</ButtonLink>
      </PageHeader>
      <FoodSearch
        onPick={show}
        idle={(
          <>
            <ErrorNote error={custom.error ?? scanned.error ?? supplements.error} />
            {!custom.data && !custom.error && <Loading />}
            {custom.data && scanned.data && supplements.data && (
              <>
                <Group title="Added by hand" foods={custom.data} onPick={show}>
                  Foods you add from a label show up here. Anything in the USDA database can be found with the search above.
                </Group>
                <Group title="Scanned" foods={scanned.data} onPick={show}>
                  Products show up here after someone scans their barcode.
                </Group>
                {supplements.data.length > 0 && <Group title="Supplements" foods={supplements.data} onPick={show} />}
              </>
            )}
          </>
        )}
      />
      {selected && <FoodFacts foodId={selected} onClose={close} />}
    </div>
  );
}

function Group({ title, foods, onPick, children }: {
  title: string;
  foods: FoodSummary[];
  onPick: (food: FoodSummary) => void;
  children?: string;
}) {
  return (
    <section className="rule-medium mt-6 pt-2">
      <h2 className="pb-1 text-xl">{title}</h2>
      {foods.length === 0 && <p className="pb-2 text-quiet">{children}</p>}
      <ul>{foods.map((food) => <UsualFoodRow key={food.id} food={food} onPick={() => onPick(food)} />)}</ul>
    </section>
  );
}
