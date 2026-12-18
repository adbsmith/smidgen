import { useProfile, useSaveProfile } from '../api';
import { ProfileForm } from '../components/ProfileForm';
import { Button, ErrorNote, Loading } from '../components/ui';
import { today } from '../lib/dates';
import { readDraft, startDraft } from '../lib/profile';

/** The first thing someone sees in a new account */
export function Welcome() {
  const { data: profile, error } = useProfile();
  const save = useSaveProfile();

  return (
    <main className="mx-auto max-w-5xl px-4 pt-8 pb-16 sm:px-6">
      <h1 className="text-3xl">Set your daily targets</h1>
      <p className="mt-2 mb-8 max-w-prose">
        The app works out how much of everything you need. All of this is optional, and you can change it later.
      </p>
      <ErrorNote error={error} />
      {!profile && !error && <Loading />}
      {profile && (
        <ProfileForm profile={profile} formId="welcome" onSave={save.mutate}>
          <ErrorNote error={save.error} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" busy={save.isPending}>Save and start</Button>
            <Button
              look="quiet" disabled={save.isPending}
              onClick={() => save.mutate(readDraft(startDraft(profile), today()).input!)}
            >
              Skip for now
            </Button>
          </div>
        </ProfileForm>
      )}
    </main>
  );
}
