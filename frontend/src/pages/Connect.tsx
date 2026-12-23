import { Check } from 'lucide-react';
import { useState } from 'react';
import { useParams, useSearchParams } from 'react-router';

import { ApiError, useAnswerConnect, useConnectRequest, useSession } from '../api';
import { Button, ButtonLink, Checkbox, Empty, ErrorNote, Loading } from '../components/ui';
import { browser } from '../lib/browser';

const PROBLEMS: Record<string, string> = {
  'unknown-app': 'Smidgen doesn’t know the app that sent you here. Go back to it and connect again.',
  'wrong-address': 'The app asked to be sent back to an address it didn’t register. Go back to it and connect again.',
};

/** Where an AI app sends someone to ask whether it may use their Smidgen */
export function Connect() {
  const { id } = useParams();
  const [search] = useSearchParams();
  if (!id) {
    return (
      <Empty title="The app couldn’t be connected" heading="h1">
        <p>{PROBLEMS[search.get('problem') ?? ''] ?? PROBLEMS['unknown-app']}</p>
      </Empty>
    );
  }
  return <Ask id={id} />;
}

function Ask({ id }: { id: string }) {
  const { data, error } = useConnectRequest(id);
  const user = useSession().data?.user;
  const answer = useAnswerConnect(id);
  const [canChange, setCanChange] = useState(true);
  const [leaving, setLeaving] = useState<'yes' | 'no' | null>(null);

  if (error) {
    return (
      <Empty title="The app couldn’t be connected" heading="h1">
        {error instanceof ApiError && error.status === 404 ? <p>{error.message}</p> : <ErrorNote error={error} />}
        <ButtonLink to="/settings/assistants" look="plain">AI assistants in Settings</ButtonLink>
      </Empty>
    );
  }
  if (!data) return <Loading />;

  const send = (allow: boolean) => answer.mutate({ allow, can_change: allow && canChange }, {
    onSuccess: ({ redirect }) => {
      setLeaving(allow ? 'yes' : 'no');
      browser.go(redirect);
    },
  });

  if (leaving) {
    return (
      <Empty title={leaving === 'yes' ? `${data.app} is connected` : `${data.app} wasn’t connected`} heading="h1">
        <p>Taking you back to {data.app}…</p>
      </Empty>
    );
  }

  return (
    <div className="max-w-prose pt-2">
      <h1 className="text-3xl">Connect {data.app}?</h1>
      <p className="mt-3">
        <b>{data.app}</b>{data.from && <> from <b>{data.from}</b></>} wants to use your Smidgen
        {user && <> as <b>{user.username}</b></>}. It will be able to:
      </p>
      <ul className="mt-4 space-y-3">
        <li className="flex gap-3">
          <Check aria-hidden className="mt-0.5 size-5 shrink-0" strokeWidth={2.5} />
          <span>See your food diary, targets, diet and allergies, recipes, and Mealie’s meal plan.</span>
        </li>
        {data.wants_changes && (
          <li className="pl-0.5">
            <Checkbox
              label="Make changes" checked={canChange} onChange={(event) => setCanChange(event.target.checked)}
              hint="Log and remove food, add and change foods and recipes, and add meals to Mealie’s meal plan. The app should check with you first."
            />
          </li>
        )}
      </ul>
      <p className="mt-6 text-sm text-quiet">
        {data.from
          ? `Smidgen checked that this app is from ${data.from}. `
          : 'Smidgen can’t check who made this app, so only connect it if you just started connecting it yourself. '}
        Afterwards, you go back to {data.returns_to}.
        {data.connected && ` ${data.app} is already connected, and this replaces what it may do.`} You can disconnect it
        any time in Settings, under AI assistants.
      </p>
      <ErrorNote error={answer.error} />
      <div className="mt-6 flex flex-wrap gap-3">
        <Button onClick={() => send(true)} busy={answer.isPending && answer.variables?.allow}>Connect</Button>
        <Button look="plain" onClick={() => send(false)} disabled={answer.isPending}>Cancel</Button>
      </div>
    </div>
  );
}
