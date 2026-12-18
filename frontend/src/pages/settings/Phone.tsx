import { Trash2 } from 'lucide-react';
import { useState, type ReactNode } from 'react';

import { useAddToken, useAppleHealth, useDeleteToken, usePhoneTokens, useProfile, useSaveProfile } from '../../api';
import { CopyField } from '../../components/CopyField';
import { QrCode } from '../../components/QrCode';
import { useShowError, useToast } from '../../components/Toast';
import { Button, Checkbox, Choices, ErrorNote, IconButton, Loading } from '../../components/ui';
import { momentText } from '../../lib/dates';
import { bodyWeightText } from '../../lib/format';
import { iphoneApp } from '../../lib/iphone';
import { connectLink, isOnlyThisComputer } from '../../lib/phone';
import type { PhoneToken, Profile, ProfileInput } from '../../types';
import { AppleHealth } from './AppleHealth';
import { SubPage } from './SubPage';

type Kind = 'android' | 'iphone';

export function Phone() {
  const { data: tokens, error } = usePhoneTokens();
  const { data: profile } = useProfile();
  const thisPhone = useAppleHealth().data?.connected?.token_id;
  const others = tokens?.filter((token) => token.id !== thisPhone) ?? [];

  return (
    <SubPage title="Phone health data">
      <div className="max-w-2xl space-y-8">
        <p className="max-w-prose">
          Your phone can send your steps, active calories, weight, and workouts here. They show up in the diary and
          under Trends, and your calories can follow from them.
        </p>
        <ErrorNote error={error} />
        {!tokens && !error && <Loading />}
        {iphoneApp() && <section><Heading>Apple Health on this iPhone</Heading><AppleHealth /></section>}
        {others.length > 0 && <Connected tokens={others} />}
        {tokens && profile && tokens.length > 0 && <Uses profile={profile} />}
        {tokens && <Connect first={tokens.length === 0 && !iphoneApp()} />}
      </div>
    </SubPage>
  );
}

const Heading = ({ children }: { children: ReactNode }) => <h2 className="rule-medium mb-2 pt-2 text-xl">{children}</h2>;

/** The phones that have been set up, with when they last sent something */
function Connected({ tokens }: { tokens: PhoneToken[] }) {
  const remove = useDeleteToken();
  const toast = useToast();
  const showError = useShowError();
  return (
    <section>
      <Heading>Connected</Heading>
      <ul>
        {tokens.map((token) => (
          <li key={token.id} className="flex items-center justify-between gap-3 border-b border-hairline py-2">
            <p>
              <b className="block">{token.name}</b>
              <span className="text-sm text-quiet">
                {token.last_used_at
                  ? `Last sent ${momentText(token.last_used_at)}: ${token.last_summary}`
                  : `Nothing received yet. Added ${momentText(token.created_at)}`}
              </span>
            </p>
            <IconButton
              icon={Trash2} label={`Disconnect ${token.name}`} disabled={remove.isPending}
              onClick={() => remove.mutate(token.id, {
                onSuccess: () => toast(`${token.name} can’t send data anymore. What it sent stays.`), onError: showError,
              })}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}

/** What the phone's data is used for */
function Uses({ profile }: { profile: Profile }) {
  const save = useSaveProfile();
  const showError = useShowError();
  const { phone_weight_kg, energy, ...current } = profile;
  const change = (changes: Partial<ProfileInput>) => save.mutate({ ...current, ...changes }, { onError: showError });
  return (
    <section>
      <Heading>What it’s used for</Heading>
      <div className="space-y-4 pt-1">
        <Checkbox
          label="Use the latest weight for my targets" checked={profile.use_phone_weight} disabled={save.isPending}
          onChange={(event) => change({ use_phone_weight: event.target.checked })}
          hint={phone_weight_kg ? `Now ${bodyWeightText(phone_weight_kg, profile.units)}.` : 'No weight has been received yet.'}
        />
        <Checkbox
          label="Add active calories to my calorie target" checked={profile.use_phone_activity} disabled={save.isPending}
          onChange={(event) => change({ use_phone_activity: event.target.checked })}
          hint="Starts each day from a day of sitting, and goes up as you move, instead of using the activity in your profile."
        />
      </div>
    </section>
  );
}

function Connect({ first }: { first: boolean }) {
  const [kind, setKind] = useState<Kind>(/iPhone|iPad|Mac/.test(navigator.userAgent) ? 'iphone' : 'android');
  const add = useAddToken();
  const start = () => add.mutate(kind === 'android' ? 'Android phone' : 'iPhone');
  const token = add.data?.token;

  return (
    <section>
      <Heading>{first ? 'Connect a phone' : 'Connect another phone'}</Heading>
      <Choices
        label="Kind of phone" value={kind} onChange={(value) => { setKind(value); add.reset(); }} className="mt-1 mb-4 max-w-xs"
        options={[{ value: 'android', label: 'Android' }, { value: 'iphone', label: 'iPhone' }]}
      />
      <ErrorNote error={add.error} />
      {isOnlyThisComputer(window.location.hostname) && (
        <p className="mb-4 bg-wash p-3">
          You’ve opened the app as <b>{window.location.hostname}</b>, which only works on this computer. To connect a
          phone, open this page at the address your phone uses for it.
        </p>
      )}
      {!token && (
        <>
          {kind === 'android' ? (
            <p className="mb-4 max-w-prose">
              On Android, the free app Health Connect Webhook sends what’s in Health Connect. It’s set up with one link.
            </p>
          ) : (
            <div className="mb-4 max-w-prose space-y-3">
              {!iphoneApp() && (
                <p>
                  Smidgen has an <External href={IPHONE_GUIDE}>iPhone app</External> that does this for free, and adds
                  your food to Apple Health too. Installing it takes a Mac.
                </p>
              )}
              <p>
                The app Health Auto Export sends what’s in Apple Health. Sending by itself needs its Premium version. A
                shortcut in Apple’s own Shortcuts app works too.
              </p>
            </div>
          )}
          <Button onClick={start} busy={add.isPending}>Set up {kind === 'android' ? 'an Android phone' : 'an iPhone'}</Button>
        </>
      )}
      {token && (kind === 'android' ? <AndroidSteps token={token} /> : <IphoneSteps token={token} />)}
    </section>
  );
}

const IPHONE_GUIDE = 'https://github.com/adbsmith/smidgen/blob/main/docs/iphone-app.md';

const address = () => `${window.location.origin}/api/health/import`;

const Steps = ({ children }: { children: ReactNode }) => <ol className="list-decimal space-y-5 pl-5 marker:font-bold">{children}</ol>;

const External = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer" className="font-bold text-berry underline underline-offset-4">{children}</a>
);

const OnlyOnce = () => (
  <p className="bg-wash p-3">This page shows the key only once. If you lose it, disconnect the phone and set it up again.</p>
);

function AndroidSteps({ token }: { token: string }) {
  const link = connectLink(address(), token);
  return (
    <Steps>
      <li>
        Install <External href="https://play.google.com/store/apps/details?id=com.hcwebhook.app">Health Connect Webhook</External> on
        the phone.
      </li>
      <li className="space-y-3">
        <p>
          On the phone, <a href={link} className="font-bold text-berry underline underline-offset-4">press this link</a>. If you’re
          reading this on another screen, scan the code with the phone’s camera.
        </p>
        <QrCode text={link} label="QR code that sets up Health Connect Webhook" />
      </li>
      <li>Allow the app to read steps, active calories, weight, and exercise.</li>
      <li>Send once from the app to check that it works. This page then shows what arrived.</li>
      <li className="list-none"><OnlyOnce /></li>
    </Steps>
  );
}

function IphoneSteps({ token }: { token: string }) {
  return (
    <Steps>
      <li>
        Install <External href="https://apps.apple.com/app/id1115567069">Health Auto Export</External> on the iPhone, and
        let it read steps, active energy, weight, and workouts.
      </li>
      <li className="space-y-3">
        <p>In the app, add an automation that sends to a REST API, with this address:</p>
        <CopyField label="Address" value={address()} />
        <p>Add a header with this name and value:</p>
        <CopyField label="Header name" value="X-API-Key" />
        <CopyField label="Header value" value={token} />
      </li>
      <li>
        Choose JSON as the format. Make one automation for health metrics, with step count, active energy, and weight,
        and one for workouts.
      </li>
      <li>Send once from the app to check that it works. This page then shows what arrived.</li>
      <li className="list-none space-y-3">
        <p>
          With Apple’s Shortcuts instead, use “Get Contents of URL” with the same address and header, the method POST,
          and JSON with <code>date</code>, <code>steps</code>, <code>active_calories</code>, <code>weight</code>, and{' '}
          <code>weight_unit</code>. Send only what you have. Without a date, it counts for today.
        </p>
        <OnlyOnce />
      </li>
    </Steps>
  );
}
