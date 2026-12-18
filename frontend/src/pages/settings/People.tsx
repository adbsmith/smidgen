import { UserPlus } from 'lucide-react';
import type { FormEvent } from 'react';

import { useAddUser, useChangeUser, useDeleteUser, useResetPassword, useSession, useUsers } from '../../api';
import { Dialog } from '../../components/Dialog';
import { useToast } from '../../components/Toast';
import { Button, Checkbox, ErrorNote, Loading, TextField } from '../../components/ui';
import { useOverlay } from '../../lib/overlay';
import type { User } from '../../types';
import { SubPage } from './SubPage';

export function People() {
  const { data: session } = useSession();
  const { data: users, error } = useUsers();
  const { params, open, close } = useOverlay();
  const selected = users?.find((user) => String(user.id) === params.get('person'));

  return (
    <SubPage title="People">
      <div className="max-w-2xl">
        <p className="mb-5 max-w-prose">
          Everyone has their own diary, which nobody else can see. Foods and recipes are shared, so a product one person
          adds is there for everyone.
        </p>
        <ErrorNote error={error} />
        {!users && !error && <Loading />}
        <ul className="rule-medium">
          {users?.map((user) => (
            <li key={user.id} className="flex min-h-14 items-center justify-between gap-3 border-b border-hairline">
              <p>
                <b>{user.username}</b>
                <span className="text-quiet">{user.is_admin && ', admin'}{user.id === session?.user?.id && ', you'}</span>
              </p>
              {user.id !== session?.user?.id && (
                <Button look="quiet" onClick={() => open({ person: String(user.id) })}>Change</Button>
              )}
            </li>
          ))}
        </ul>
        {users && <Button icon={UserPlus} className="mt-5" onClick={() => open({ person: 'new' })}>Add someone</Button>}
      </div>
      {params.get('person') === 'new' && <AddPerson onClose={close} />}
      {selected && <ChangePerson user={selected} onClose={close} />}
    </SubPage>
  );
}

function AddPerson({ onClose }: { onClose: () => void }) {
  const add = useAddUser();
  const toast = useToast();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    add.mutate(
      { username: String(data.get('username')), password: String(data.get('password')), is_admin: data.has('admin') },
      { onSuccess: (user) => { onClose(); toast(`Added ${user.username}`); } },
    );
  }

  return (
    <Dialog
      title="Add someone" onClose={onClose}
      footer={<Button type="submit" form="person" busy={add.isPending} className="w-full">Add</Button>}
    >
      <form id="person" onSubmit={submit} className="space-y-4">
        <ErrorNote error={add.error} />
        <TextField label="Username" name="username" autoComplete="off" autoCapitalize="none" required autoFocus maxLength={50} />
        <TextField
          label="Password" name="password" type="password" autoComplete="new-password" required
          hint="At least 8 characters. They can change it after signing in."
        />
        <Checkbox label="Admin" name="admin" hint="Can add and remove people, and change every food and recipe." />
      </form>
    </Dialog>
  );
}

function ChangePerson({ user, onClose }: { user: User; onClose: () => void }) {
  const change = useChangeUser();
  const reset = useResetPassword();
  const remove = useDeleteUser();
  const toast = useToast();
  const { params, open } = useOverlay();
  const deleting = params.has('delete');

  function setPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get('password'));
    reset.mutate({ id: user.id, password }, {
      onSuccess: () => { onClose(); toast(`${user.username} has a new password and has to sign in again`); },
    });
  }

  if (deleting) {
    return (
      <Dialog
        title={`Delete ${user.username}?`} onClose={onClose}
        footer={(
          <Button
            look="danger" busy={remove.isPending} className="w-full"
            onClick={() => remove.mutate(user.id, { onSuccess: () => { onClose(); toast(`Deleted ${user.username}`); } })}
          >
            Delete the account and its diary
          </Button>
        )}
      >
        <ErrorNote error={remove.error} />
        <p>
          This deletes everything {user.username} has logged, and can’t be undone. Foods and recipes they added stay.
        </p>
      </Dialog>
    );
  }

  return (
    <Dialog title={user.username} onClose={onClose}>
      <div className="space-y-6">
        <ErrorNote error={change.error ?? reset.error} />
        <Checkbox
          label="Admin" checked={user.is_admin} disabled={change.isPending}
          onChange={(event) => change.mutate({ id: user.id, is_admin: event.target.checked })}
          hint="Can add and remove people, and change every food and recipe."
        />
        <form onSubmit={setPassword} className="flex items-end gap-2">
          <TextField label="New password" name="password" type="password" autoComplete="new-password" required className="flex-1" />
          <Button type="submit" look="plain" busy={reset.isPending}>Set</Button>
        </form>
        <Button look="danger" onClick={() => open({ delete: 'yes' })}>Delete account</Button>
      </div>
    </Dialog>
  );
}
