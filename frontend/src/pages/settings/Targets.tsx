import { useState, type FormEvent } from 'react';
import { Link } from 'react-router';

import { useResetTarget, useSetTarget, useTargets } from '../../api';
import { Dialog } from '../../components/Dialog';
import { useToast } from '../../components/Toast';
import { Button, ErrorNote, Loading, TextField } from '../../components/ui';
import { amountText, nutrientText, parseAmount, round } from '../../lib/format';
import { INDENT, LABEL_SECTIONS, useNutrientIndex } from '../../lib/nutrients';
import { useOverlay } from '../../lib/overlay';
import type { Nutrient, TargetSetting } from '../../types';
import { SubPage } from './SubPage';

const amount = (value: number, unit: Nutrient['unit']) => (unit === 'kcal' ? `${round(value)} kcal` : nutrientText(value, unit));

export function Targets() {
  const { data, error } = useTargets();
  const nutrients = useNutrientIndex();
  const { params, open, close } = useOverlay();
  const targets = new Map(data?.map((target) => [target.nutrient, target]));
  const editing = targets.get(params.get('nutrient') ?? '');
  const nutrient = nutrients.get(params.get('nutrient') ?? '');

  return (
    <SubPage title="Daily targets">
      <p className="mb-6 max-w-prose">
        These follow from your <Link to="/settings/profile" className="font-bold text-berry underline underline-offset-4">profile</Link>.
        Press one to set your own, if a doctor or dietitian gave you another number, for example.
      </p>
      <ErrorNote error={error} />
      {!data && !error && <Loading />}
      {data && nutrients.size > 0 && (
        <div className="max-w-2xl">
          {LABEL_SECTIONS.map(({ title, keys }) => (
            <section key={title ?? 'main'} className="mb-8">
              <h2 className="rule-medium flex items-baseline pt-2 pb-1 text-xl">
                <span className="flex-1">{title ?? 'Calories and macronutrients'}</span>
                <span className="w-24 text-right text-sm font-bold sm:w-32">Target</span>
                <span className="w-24 text-right text-sm font-bold sm:w-32">Limit</span>
              </h2>
              <ul>
                {(title === null ? ['energy', ...keys] : keys).map((key) => {
                  const nutrient = nutrients.get(key);
                  const target = targets.get(key);
                  if (!nutrient || !target) return null;
                  return (
                    <li key={key} className="rule-thin">
                      <button type="button" onClick={() => open({ nutrient: key })} className="flex min-h-11 w-full items-center py-1.5 text-left hover:bg-wash">
                        <span className={`flex-1 ${INDENT[nutrient.depth]}`}>
                          {nutrient.name}
                          {target.basis === 'custom' && <span className="ml-2 text-sm font-bold text-berry">Set by you</span>}
                        </span>
                        {[target.target, target.limit ?? target.supplement_limit].map((value, index) => (
                          <span key={index} className="w-24 text-right sm:w-32">
                            {value ? amount(value, nutrient.unit) : <span className="text-quiet" aria-label="None">–</span>}
                            {index === 1 && !target.limit && value && <span className="block text-sm leading-tight text-quiet">supplements</span>}
                          </span>
                        ))}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
          <p className="text-sm text-quiet">
            Vitamins and minerals come from the Dietary Reference Intakes of the US National Academies. Limits that say
            “supplements” don’t count what’s naturally in food, so they’re only compared with what you log under
            Supplements. Vitamin A has a limit that isn’t shown, because it leaves out the kind that’s in plants, which
            the app can’t tell apart.
          </p>
        </div>
      )}
      {editing && nutrient && <EditTarget key={nutrient.key} target={editing} nutrient={nutrient} onClose={close} />}
    </SubPage>
  );
}

function EditTarget({ target, nutrient, onClose }: { target: TargetSetting; nutrient: Nutrient; onClose: () => void }) {
  const set = useSetTarget();
  const reset = useResetTarget();
  const toast = useToast();
  const [problem, setProblem] = useState<string | null>(null);
  const custom = target.basis === 'custom';
  const recommended = [
    target.calculated.target && `at least ${amount(target.calculated.target, nutrient.unit)}`,
    target.calculated.limit && `at most ${amount(target.calculated.limit, nutrient.unit)}`,
    target.calculated.supplement_limit && `at most ${amount(target.calculated.supplement_limit, nutrient.unit)} from supplements`,
  ].filter(Boolean).join(' and ');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const values = ['target', 'limit'].map((name) => {
      const text = String(data.get(name)).trim();
      return text ? parseAmount(text) ?? NaN : null;
    });
    if (values.some((value) => value !== null && !(value > 0))) {
      setProblem('Enter a number above 0, or leave it empty for none.');
      return;
    }
    setProblem(null);
    set.mutate({ nutrient: target.nutrient, target: values[0]!, limit: values[1]! }, {
      onSuccess: () => { onClose(); toast('Saved'); },
    });
  }

  return (
    <Dialog
      title={nutrient.name} onClose={onClose}
      footer={<Button type="submit" form="target" busy={set.isPending} className="w-full">Save</Button>}
    >
      <form id="target" onSubmit={submit} className="space-y-4">
        <ErrorNote error={problem ?? set.error ?? reset.error} />
        <p>
          {recommended ? `The recommended amount is ${recommended}.` : 'There’s no recommended amount for this one.'}
          {target.note && ` ${target.note}`}
        </p>
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label="Target" name="target" unit={nutrient.unit} inputMode="decimal" autoComplete="off" autoFocus
            defaultValue={target.target ? amountText(target.target) : ''} hint="The least to aim for"
          />
          <TextField
            label="Limit" name="limit" unit={nutrient.unit} inputMode="decimal" autoComplete="off"
            defaultValue={target.limit ? amountText(target.limit) : ''} hint="The most to have"
          />
        </div>
        {custom && (
          <Button
            look="quiet" busy={reset.isPending} className="-ml-4"
            onClick={() => reset.mutate(target.nutrient, { onSuccess: () => { onClose(); toast('Back to the recommended amount'); } })}
          >
            Go back to the recommended amount
          </Button>
        )}
      </form>
    </Dialog>
  );
}
