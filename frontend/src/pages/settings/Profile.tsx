import { useNavigate } from 'react-router';

import { useProfile, useSaveProfile } from '../../api';
import { ProfileForm } from '../../components/ProfileForm';
import { useToast } from '../../components/Toast';
import { Button, ErrorNote, Loading } from '../../components/ui';
import { SubPage } from './SubPage';

export function ProfileSettings() {
  const { data: profile, error } = useProfile();
  const save = useSaveProfile();
  const toast = useToast();
  const navigate = useNavigate();

  return (
    <SubPage title="Profile and goal">
      <ErrorNote error={error} />
      {!profile && !error && <Loading />}
      {profile && (
        <ProfileForm
          profile={profile} formId="profile"
          onSave={(input) => save.mutate(input, {
            onSuccess: () => { toast('Saved'); void navigate('/settings'); },
          })}
        >
          <ErrorNote error={save.error} />
          <Button type="submit" busy={save.isPending}>Save</Button>
        </ProfileForm>
      )}
    </SubPage>
  );
}
