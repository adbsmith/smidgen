import { useState, type FormEvent } from 'react';
import { Link } from 'react-router';

import { useResetTarget, useSetTarget, useTargets } from '../../api';
import { Dialog } from '../../components/Dialog';
import { useToast } from '../../components/Toast';
import { Button, ErrorNote, Loading, TextField } from '../../components/ui';
import { amountText, nutrientText, parseAmount, round } from '../../lib/format';
import { aimOf, INDENT, LABEL_SECTIONS, useNutrientIndex } from '../../lib/nutrients';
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
                <span className="w-24 text-right text-sm font-bold sm:w-32">At least</span>
                <span className="w-24 text-right text-sm font-bold sm:w-32">At most</span>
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
                        {key === 'energy' ? <span>About {amount(target.target!, nutrient.unit)}</span> : (
                          [target.target, target.limit ?? target.supplement_limit].map((value, index) => (
                            <span key={index} className="w-24 text-right sm:w-32">
                              {value ? amount(value, nutrient.unit) : <span className="text-quiet" aria-label="None">–</span>}
                              {index === 1 && !target.limit && value && <span className="block text-sm leading-tight text-quiet">supplements</span>}
                            </span>
                          ))
                        )}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
          <p className="text-sm text-quiet">
            The ranges, vitamins, and minerals come from the Dietary Reference Intakes of the US National Academies. Where it
            says “supplements”, what’s naturally in food doesn’t count, so it’s only compared with what you log under
            Supplements. Vitamin A has a limit that isn’t shown, because it leaves out the kind that’s in plants, which the
            app can’t tell apart.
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
  const custom = target.basis === 'custom', calories = nutrient.key === 'energy';
  const { target: least, limit: most, supplement_limit: pills } = target.calculated;
  const recommended = [
    least && `at least ${amount(least, nutrient.unit)}`, most && `at most ${amount(most, nutrient.unit)}`,
    pills && `at most ${amount(pills, nutrient.unit)} from supplements`,
  ].filter(Boolean).join(' and ');
  const ranges = aimOf(nutrient.key, target.calculated) === 'between';
  const says = calories ? `From your profile, it’s about ${amount(least!, nutrient.unit)} a day.`
    : ranges ? `From your profile, it’s ${amount(least!, nutrient.unit)} to ${amount(most!, nutrient.unit)}.`
      : recommended ? `The recommended amount is ${recommended}.` : 'There’s no recommended amount for this one.';
  const usual = calories || ranges ? 'the amount from your profile' : 'the recommended amount';

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const values = ['target', 'limit'].map((name) => {
      const text = String(data.get(name) ?? '').trim();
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
          {says}{target.note && ` ${target.note}`}
        </p>
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={calories ? 'A day' : 'At least'} name="target" unit={nutrient.unit} inputMode="decimal" autoComplete="off" autoFocus
            defaultValue={target.target ? amountText(target.target) : ''}
          />
          {!calories && (
            <TextField
              label="At most" name="limit" unit={nutrient.unit} inputMode="decimal" autoComplete="off"
              defaultValue={target.limit ? amountText(target.limit) : ''}
            />
          )}
        </div>
        {!calories && <p className="text-sm text-quiet">Leave one empty if it doesn’t matter.</p>}
        {custom && (
          <Button
            look="quiet" busy={reset.isPending} className="-ml-4"
            onClick={() => reset.mutate(target.nutrient, { onSuccess: () => { onClose(); toast(`Back to ${usual}`); } })}
          >
            Go back to {usual}
          </Button>
        )}
      </form>
    </Dialog>
  );
}
