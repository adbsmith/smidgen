import { useState, type FormEvent, type ReactNode } from 'react';

import { useSignIn } from '../api';
import { Button, ErrorNote, TextField } from '../components/ui';

/** The frame around both ways in: a label with a form where the numbers go */
function Frame({ intro, children }: { intro: ReactNode; children: ReactNode }) {
  return (
    <main className="mx-auto w-full max-w-sm px-4 pt-[12dvh] pb-16">
      <div className="border border-ink p-2">
        <div className="@container">
          <h1 className="-ml-[0.035em] text-[24cqw] leading-none font-black tracking-[-0.02em] whitespace-nowrap">Smidgen</h1>
        </div>
        <p className="rule-thin mt-1.5 pt-1.5 pb-2.5">{intro}</p>
        <div className="rule-thick pt-3">{children}</div>
      </div>
    </main>
  );
}

const read = (form: HTMLFormElement) => {
  const data = new FormData(form);
  return { username: String(data.get('username')), password: String(data.get('password')), again: data.get('again') };
};

export function SignIn() {
  const signIn = useSignIn('/sign-in');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { username, password } = read(event.currentTarget);
    signIn.mutate({ username, password });
  }

  return (
    <Frame intro="Sign in to see your diary.">
      <form onSubmit={submit} className="space-y-4">
        <ErrorNote error={signIn.error} />
        <TextField label="Username" name="username" autoComplete="username" autoCapitalize="none" autoFocus required maxLength={50} />
        <TextField label="Password" name="password" type="password" autoComplete="current-password" required maxLength={200} />
        <Button type="submit" busy={signIn.isPending} className="w-full">Sign in</Button>
      </form>
    </Frame>
  );
}

export function SetUp() {
  const setUp = useSignIn('/setup');
  const [problem, setProblem] = useState<string | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { username, password, again } = read(event.currentTarget);
    if (password !== again) {
      setProblem('The two passwords aren’t the same.');
      return;
    }
    setProblem(null);
    setUp.mutate({ username, password });
  }

  return (
    <Frame intro="This is a new server. Make the first account, which can add others later.">
      <form onSubmit={submit} className="space-y-4">
        <ErrorNote error={problem ?? setUp.error} />
        <TextField label="Username" name="username" autoComplete="username" autoCapitalize="none" autoFocus required maxLength={50} />
        <TextField
          label="Password" name="password" type="password" autoComplete="new-password" required maxLength={200}
          hint="At least 8 characters."
        />
        <TextField label="Password again" name="again" type="password" autoComplete="new-password" required maxLength={200} />
        <Button type="submit" busy={setUp.isPending} className="w-full">Create account</Button>
      </form>
    </Frame>
  );
}
