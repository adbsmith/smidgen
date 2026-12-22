import { ChevronRight, Download } from 'lucide-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';

import {
  changeServer, useAssistants, useChangePassword, useDiet, usePhoneTokens, useSession, useSignOut, useTargets,
} from '../../api';
import { Dialog } from '../../components/Dialog';
import { useToast } from '../../components/Toast';
import { Button, ErrorNote, External, PageHeader, TextField } from '../../components/ui';
import { momentText } from '../../lib/dates';
import { dietText } from '../../lib/diets';
import { count, listText, round } from '../../lib/format';
import { iphoneApp } from '../../lib/iphone';
import { useOverlay } from '../../lib/overlay';

export function Settings() {
  const { data: session } = useSession();
  const targets = useTargets();
  const diet = useDiet();
  const assistants = useAssistants();
  const phones = usePhoneTokens();
  const signOut = useSignOut();
  const navigate = useNavigate();
  const { params, open, close } = useOverlay();
  if (!session?.user) return null;

  const energy = targets.data?.find((target) => target.nutrient === 'energy');
  const changed = targets.data?.filter((target) => target.basis === 'custom').length;
  const lastUsed = phones.data?.map((phone) => phone.last_used_at).filter((at) => at !== null).sort().at(-1);

  return (
    <div className="max-w-2xl">
      <PageHeader title="Settings" />

      <Section title="You">
        <Row to="/settings/profile" name="Profile and goal">
          {energy?.target && `${round(energy.target)} calories a day`}
        </Row>
        <Row to="/settings/targets" name="Daily targets">
          {changed !== undefined && (changed ? `${count(changed, 'nutrient')} set by you` : 'The recommended amounts')}
        </Row>
        <Row to="/settings/diet" name="Diet and allergies">{diet.data && dietText(diet.data)}</Row>
      </Section>

      <Section title="Connections">
        <Row to="/settings/phone" name="Phone health data">
          {phones.data && (lastUsed ? `Last received ${momentText(lastUsed)}` : phones.data.length ? 'Waiting for the first data' : 'Not connected')}
        </Row>
        {session.mealie ? (
          <Row to="/recipes/mealie" name="Mealie">Connected. Import a recipe</Row>
        ) : (
          <Line name="Mealie">
            Not connected. Set MEALIE_URL and MEALIE_API_TOKEN on the server to bring your recipes over.
          </Line>
        )}
        <Row to="/settings/assistants" name="AI assistants">
          {assistants.data && (assistants.data.connections.length
            ? `${listText(assistants.data.connections.map(({ name }) => name))} connected`
            : 'Ask Claude, ChatGPT, or another AI app about what you eat')}
        </Row>
        {iphoneApp() && (
          <Line name="Server">
            <span className="flex flex-wrap items-center justify-between gap-x-5">
              <span className="min-w-0 break-words">{window.location.origin}</span>
              <button
                type="button" onClick={() => void changeServer()}
                className="min-h-10 text-base font-bold text-berry"
              >
                Use another server
              </button>
            </span>
          </Line>
        )}
      </Section>

      <Section title="Your data">
        <Line name="Download your diary">
          <span className="flex flex-wrap gap-x-5">
            <FileLink href="/api/export/diary.csv">Every food (CSV)</FileLink>
            <FileLink href="/api/export/days.csv">Daily totals (CSV)</FileLink>
          </span>
        </Line>
      </Section>

      <Section title="Account">
        {session.user.is_admin && <Row to="/settings/people" name="People">Who can sign in to this server</Row>}
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          <p>Signed in as <b>{session.user.username}</b></p>
          <div className="flex gap-2">
            <Button look="plain" onClick={() => open({ change: 'password' })}>Change password</Button>
            {/* To the diary first, so that's where whoever signs in next starts */}
            <Button look="plain" onClick={() => { void navigate('/'); signOut.mutate(); }}>Sign out</Button>
          </div>
        </div>
      </Section>

      <div className="rule-medium space-y-2 pt-3 text-sm text-quiet">
        <p>
          Smidgen {session.version}{session.released ? '' : ', built from the code'}.{' '}
          <External href="https://github.com/adbsmith/smidgen/releases">What’s new</External>
        </p>
        <p>
          {session.foods?.status === 'ready' && session.foods.count
            ? `Its ${round(session.foods.count)} foods come from USDA FoodData Central. ` : ''}
          Barcodes are looked up in Open Food Facts.
        </p>
      </div>

      {params.get('change') === 'password' && <PasswordDialog onClose={close} />}
    </div>
  );
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="mb-8">
    <h2 className="rule-medium pt-2 pb-1 text-xl">{title}</h2>
    <div className="divide-y divide-hairline">{children}</div>
  </section>
);

const Row = ({ to, name, children }: { to: string; name: string; children?: ReactNode }) => (
  <Link to={to} className="flex min-h-14 items-center gap-3 py-2 hover:bg-wash">
    <span className="flex-1">
      <span className="block font-bold">{name}</span>
      {children && <span className="block text-sm text-quiet">{children}</span>}
    </span>
    <ChevronRight className="size-5 text-berry" aria-hidden />
  </Link>
);

const Line = ({ name, children }: { name: string; children: ReactNode }) => (
  <div className="py-2.5">
    <p className="font-bold">{name}</p>
    <div className="text-sm text-quiet">{children}</div>
  </div>
);

const FileLink = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} download className="inline-flex min-h-10 items-center gap-1.5 text-base font-bold text-berry">
    <Download className="size-4" aria-hidden /> {children}
  </a>
);

function PasswordDialog({ onClose }: { onClose: () => void }) {
  const change = useChangePassword();
  const toast = useToast();
  const [problem, setProblem] = useState<string | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const password = String(data.get('password'));
    if (password !== data.get('again')) {
      setProblem('The two new passwords aren’t the same.');
      return;
    }
    setProblem(null);
    change.mutate({ current_password: String(data.get('current')), password }, {
      onSuccess: () => { onClose(); toast('Password changed. Your other devices are signed out.'); },
    });
  }

  return (
    <Dialog
      title="Change password" onClose={onClose}
      footer={<Button type="submit" form="password" busy={change.isPending} className="w-full">Change password</Button>}
    >
      <form id="password" onSubmit={submit} className="space-y-4">
        <ErrorNote error={problem ?? change.error} />
        <TextField label="Current password" name="current" type="password" autoComplete="current-password" required autoFocus />
        <TextField label="New password" name="password" type="password" autoComplete="new-password" required hint="At least 8 characters." />
        <TextField label="New password again" name="again" type="password" autoComplete="new-password" required />
      </form>
    </Dialog>
  );
}
