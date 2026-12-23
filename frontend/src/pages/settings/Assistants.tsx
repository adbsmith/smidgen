import { Trash2 } from 'lucide-react';
import { useId, useState, type FormEvent, type ReactNode } from 'react';

import { useAssistants, useDisconnect, useMakeKey } from '../../api';
import { CopyField } from '../../components/CopyField';
import { useShowError, useToast } from '../../components/Toast';
import { Button, Checkbox, Choices, ErrorNote, External, IconButton, Loading, TextField } from '../../components/ui';
import { momentText } from '../../lib/dates';
import { isOnlyThisComputer } from '../../lib/phone';
import type { AssistantConnection } from '../../types';
import { SubPage } from './SubPage';

const GUIDE = 'https://github.com/adbsmith/smidgen/blob/release/docs/ai-assistants.md';

/** Connecting AI apps, such as Claude or ChatGPT, and the ones that are */
export function Assistants() {
  const { data, error } = useAssistants();
  return (
    <SubPage title="AI assistants">
      <div className="max-w-2xl space-y-8">
        <p className="max-w-prose">
          Connect an AI app, such as Claude or ChatGPT, to ask it about what you eat in plain words, have it log food,
          or plan meals that cover what you’re short on. It can use your Mealie recipes and meal plan too.
        </p>
        <ErrorNote error={error} />
        {!data && !error && <Loading />}
        {data && (
          <>
            <section>
              <Heading>The address to connect to</Heading>
              <Reachable address={data.address} apart={data.apart} privateAddress={data.private_address} />
              <CopyField label="Address" value={data.address} />
              {data.apart && (
                <p className="mt-2 text-sm text-quiet">
                  This address is the connector’s own. Only AI apps get answers there, and the rest of Smidgen stays
                  where it is.
                </p>
              )}
            </section>
            {data.connections.length > 0 && <Connected connections={data.connections} />}
            <HowTo />
          </>
        )}
        <p className="max-w-prose text-sm text-quiet">
          An app you connect sees what it asks Smidgen for, and its maker’s privacy policy applies to that. A model that
          runs on your own computer keeps it there. The <External href={GUIDE}>guide</External> has more.
        </p>
      </div>
    </SubPage>
  );
}

const Heading = ({ id, children }: { id?: string; children: ReactNode }) => (
  <h2 id={id} className="rule-medium mb-2 pt-2 text-xl">{children}</h2>
);

/**
 * Claude and ChatGPT reach Smidgen from the internet, which an address like
 * localhost can't be. Without an address of the connector's own, apps get the
 * one this page is open at.
 */
function Reachable({ address, apart, privateAddress }: { address: string; apart: boolean; privateAddress: string | null }) {
  const { hostname, protocol } = new URL(address);
  if (isOnlyThisComputer(hostname)) {
    return (
      <p className="mb-4 bg-wash p-3">
        {apart
          ? <>The connector’s address, <b>{hostname}</b>, only works on this computer. Claude and ChatGPT need one that
            works from the internet.</>
          : <>You’ve opened Smidgen as <b>{hostname}</b>, which only works on this computer. Apps like Claude and ChatGPT
            reach Smidgen from the internet, at the address you use for it elsewhere.</>}
      </p>
    );
  }
  if (privateAddress) {
    return (
      <p className="mb-4 bg-wash p-3">
        {hostname === privateAddress
          ? <><b>{hostname}</b> is a private address</>
          : <><b>{hostname}</b> points to {privateAddress}, which is a private address</>}, so Claude and ChatGPT probably
        can’t reach Smidgen. You can{' '}
        <External href={`${GUIDE}#if-smidgen-is-only-on-your-own-network`}>give them an address of their own</External>,
        without putting the rest of Smidgen on the internet.
      </p>
    );
  }
  if (protocol !== 'https:') {
    return (
      <p className="mb-4 bg-wash p-3">
        Claude and ChatGPT only connect over HTTPS, and {apart ? 'the connector’s address' : 'this page'} starts with
        http. The deployment guide explains how to add HTTPS.
      </p>
    );
  }
  return null;
}

function Connected({ connections }: { connections: AssistantConnection[] }) {
  const disconnect = useDisconnect();
  const toast = useToast();
  const showError = useShowError();
  const heading = useId();
  return (
    <section>
      <Heading id={heading}>Connected</Heading>
      <ul aria-labelledby={heading}>
        {connections.map((connection) => (
          <li key={connection.id} className="flex items-center justify-between gap-3 border-b border-hairline py-2">
            <p>
              <b className="block">
                {connection.name}
                {connection.from && <span className="font-normal text-quiet"> from {connection.from}</span>}
              </b>
              <span className="text-sm text-quiet">
                {connection.kind === 'key' ? 'With a key. ' : ''}
                {connection.can_change ? 'Can read and make changes. ' : 'Can only read. '}
                {connection.last_used_at ? `Last used ${momentText(connection.last_used_at)}` : `Connected ${momentText(connection.created_at)}`}
              </span>
            </p>
            <IconButton
              icon={Trash2} label={`Disconnect ${connection.name}`} disabled={disconnect.isPending}
              onClick={() => disconnect.mutate(connection.id, {
                onSuccess: () => toast(`${connection.name} can’t use Smidgen anymore.`), onError: showError,
              })}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}

type App = 'claude' | 'chatgpt' | 'other';

function HowTo() {
  const [app, setApp] = useState<App>('claude');
  return (
    <section>
      <Heading>How to connect an app</Heading>
      <Choices
        label="App" value={app} onChange={setApp} className="mt-1 mb-4 max-w-sm"
        options={[{ value: 'claude', label: 'Claude' }, { value: 'chatgpt', label: 'ChatGPT' }, { value: 'other', label: 'Another app' }]}
      />
      {app === 'claude' && (
        <Steps>
          <li>In Claude, open the connectors in its settings, and add a custom connector.</li>
          <li>Call it Smidgen, and paste the address above.</li>
          <li>
            Claude sends you here to sign in and asks whether to connect it. Choose whether it can make changes, then
            connect it.
          </li>
          <li className="list-none text-sm text-quiet">
            It then works in Claude on the web, on the desktop, and on your phone. The free plan has room for one
            custom connector.
          </li>
        </Steps>
      )}
      {app === 'chatgpt' && (
        <Steps>
          <li>
            In ChatGPT, go to <External href="https://chatgpt.com/plugins">chatgpt.com/plugins</External>, choose Add, and
            create a custom MCP server.
          </li>
          <li>Paste the address above, and sign in with OAuth.</li>
          <li>ChatGPT sends you here to sign in and asks whether to connect it.</li>
          <li className="list-none text-sm text-quiet">
            On some plans, ChatGPT can only read, so it can answer questions but not log food.
          </li>
        </Steps>
      )}
      {app === 'other' && <OtherApps />}
    </section>
  );
}

const Steps = ({ children }: { children: ReactNode }) => (
  <ol className="max-w-prose list-decimal space-y-3 pl-5 marker:font-bold">{children}</ol>
);

/** Apps that sign in like Claude, and apps for local models, which take a key */
function OtherApps() {
  const [name, setName] = useState('');
  const [canChange, setCanChange] = useState(true);
  const make = useMakeKey();
  const key = make.data?.key;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    make.mutate({ name: name.trim() || 'AI app', can_change: canChange });
  };
  return (
    <div className="max-w-prose space-y-4">
      <p>
        An app that signs in with OAuth connects the way Claude does: give it the address above. Apps for models that run
        on your own computer, such as Open WebUI, LM Studio, or Goose, take a key instead.
      </p>
      {key ? (
        <>
          <p>Give the app the address above, and this key in a header called Authorization:</p>
          <CopyField label="Header value" value={`Bearer ${key}`} />
          <p className="bg-wash p-3">This page shows the key only once. If you lose it, delete it and make another.</p>
          <Button look="plain" onClick={() => { make.reset(); setName(''); }}>Make another key</Button>
        </>
      ) : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          <TextField label="Which app it’s for" value={name} onChange={(event) => setName(event.target.value)}
            placeholder="Open WebUI" maxLength={60} autoComplete="off" />
          <Checkbox
            label="It can make changes" checked={canChange} onChange={(event) => setCanChange(event.target.checked)}
            hint="Log and remove food, add and change foods and recipes, and add meals to Mealie’s meal plan."
          />
          <ErrorNote error={make.error} />
          <Button type="submit" busy={make.isPending}>Make a key</Button>
        </form>
      )}
    </div>
  );
}
