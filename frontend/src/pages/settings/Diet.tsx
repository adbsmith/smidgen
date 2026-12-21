import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { useNavigate } from 'react-router';

import { useDiet, useSaveDiet } from '../../api';
import { useToast } from '../../components/Toast';
import { Button, Checkbox, ErrorNote, Loading, TextField } from '../../components/ui';
import { AVOIDABLE, DIETS, wordsFrom } from '../../lib/diets';
import type { Diet } from '../../types';
import { SubPage } from './SubPage';

/** What someone doesn't eat, which suggestions leave out */
export function DietSettings() {
  const { data, error } = useDiet();
  return (
    <SubPage title="Diet and allergies">
      <ErrorNote error={error} />
      {!data && !error && <Loading />}
      {data && <DietForm diet={data} />}
    </SubPage>
  );
}

function DietForm({ diet }: { diet: Diet }) {
  const [draft, setDraft] = useState(diet);
  const [words, setWords] = useState(diet.words.join(', '));
  const [tried, setTried] = useState(false);
  const save = useSaveDiet();
  const toast = useToast();
  const navigate = useNavigate();

  const typed = wordsFrom(words);
  const tooLong = typed.find((word) => word.length > 40);
  const problem = tooLong ? `“${tooLong.length > 30 ? `${tooLong.slice(0, 30)}…` : tooLong}” is too long. Each one can have up to 40 letters.`
    : typed.length > 20 ? `That’s ${typed.length}. There can be up to 20.` : null;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setTried(true);
    if (problem) return;
    // In the order they're listed in
    const avoid = AVOIDABLE.map(({ value }) => value).filter((key) => draft.avoid.includes(key));
    save.mutate({ ...draft, avoid, words: typed }, { onSuccess: () => { toast('Saved'); void navigate('/settings'); } });
  };

  return (
    <form onSubmit={submit} className="max-w-2xl space-y-8" noValidate>
      <p>
        When Smidgen suggests foods for what you’re short on, it leaves out what doesn’t fit here. You can still find
        and log any food.
      </p>

      <fieldset className="space-y-3">
        <Legend>Diet</Legend>
        {DIETS.map((option) => (
          <Choice
            key={option.value} name="diet" label={option.label} hint={option.hint}
            checked={draft.diet === option.value} onChange={() => setDraft({ ...draft, diet: option.value })}
          />
        ))}
      </fieldset>

      <fieldset className="space-y-4">
        <Legend>Allergies and foods you avoid</Legend>
        <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {AVOIDABLE.map((option) => (
            <Checkbox
              key={option.value} label={option.label} hint={option.hint} checked={draft.avoid.includes(option.value)}
              onChange={(event) => setDraft({
                ...draft,
                avoid: event.target.checked ? [...draft.avoid, option.value] : draft.avoid.filter((key) => key !== option.value),
              })}
            />
          ))}
        </div>
        <TextField
          label="Anything else" value={words} onChange={(event) => setWords(event.target.value)} autoComplete="off"
          hint="Other foods, with commas between them, such as mushrooms, kiwi. Foods with these words in their name are left out."
          error={tried ? problem : null}
        />
      </fieldset>

      <p className="text-sm text-quiet">
        Smidgen goes by the names of foods and what recipes are made of, so it can’t be perfect. To be safe, it leaves
        out what it can’t tell, such as scanned products, foods you added yourself, and most dishes. It also counts bread
        from a store as having milk, eggs, soy, and sesame. Coconut isn’t counted as a tree nut. Always check the label.
      </p>

      <div className="space-y-4">
        <ErrorNote error={save.error} />
        <Button type="submit" busy={save.isPending}>Save</Button>
      </div>
    </form>
  );
}

const Legend = ({ children }: { children: ReactNode }) => (
  <legend className="rule-medium mb-3 w-full pt-2 text-xl font-extrabold">{children}</legend>
);

/** One of a few, with a line about it */
function Choice({ name, label, hint, checked, onChange }: {
  name: string;
  label: string;
  hint: string;
  checked: boolean;
  onChange: () => void;
}) {
  const id = useId();
  return (
    <div className="flex gap-3">
      <input
        type="radio" id={id} name={name} checked={checked} onChange={onChange} aria-describedby={`${id}-hint`}
        className="mt-0.5 size-5 shrink-0 accent-berry"
      />
      <div>
        <label htmlFor={id} className="font-bold">{label}</label>
        <p id={`${id}-hint`} className="text-sm text-quiet">{hint}</p>
      </div>
    </div>
  );
}
