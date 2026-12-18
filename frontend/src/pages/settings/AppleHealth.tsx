import {
  useAppleHealth, useConnectAppleHealth, useDisconnectAppleHealth, useSession, useSyncAppleHealth,
} from '../../api';
import { useShowError, useToast } from '../../components/Toast';
import { Button, ErrorNote, Loading } from '../../components/ui';
import { momentText } from '../../lib/dates';
import { count } from '../../lib/format';
import type { AppleHealth as Status } from '../../lib/iphone';

/** Connects the iPhone app to Apple Health, and shows how that's going. Only shown in the app. */
export function AppleHealth() {
  const { data: status, error } = useAppleHealth();
  const person = useSession().data?.user?.username ?? '';
  const connect = useConnectAppleHealth();

  if (error) return <ErrorNote error={error} />;
  if (!status) return <Loading />;
  if (!status.available) {
    return (
      <p className="max-w-prose">
        This copy of the app can’t use Apple Health. In Xcode, check that HealthKit is listed under Signing &amp;
        Capabilities, and install the app again. Everything else works without it.
      </p>
    );
  }
  if (status.connected) return <Connected status={status} person={person} />;
  return (
    <div className="space-y-4">
      <p className="max-w-prose">
        Your steps, active calories, weight, and workouts come here from Apple Health. The food you log goes the other
        way, with its vitamins and minerals. Your iPhone asks what Smidgen may read and write.
      </p>
      <ErrorNote error={connect.error ?? status.problem} />
      <Button busy={connect.isPending} onClick={() => connect.mutate(person)}>Connect Apple Health</Button>
    </div>
  );
}

function Connected({ status, person }: { status: Status; person: string }) {
  const sync = useSyncAppleHealth();
  const disconnect = useDisconnectAppleHealth();
  const toast = useToast();
  const showError = useShowError();
  const busy = sync.isPending || status.syncing;
  const { last } = status;
  const { person: connectedTo, server } = status.connected!;

  return (
    <div className="space-y-4">
      {server !== window.location.origin ? (
        <p>
          This iPhone still syncs with <b className="break-words">{server}</b>. To use this address instead, disconnect
          it and connect it again.
        </p>
      ) : connectedTo !== person && (
        <p>This iPhone is connected to <b>{connectedTo}</b>’s diary.</p>
      )}
      <ErrorNote error={status.problem} />
      <p role="status">
        {last ? (
          <>
            <b className="block">Last synced {momentText(last.at)}</b>
            <span className="text-sm text-quiet">
              Sent {last.sent}. Added {last.added ? count(last.added, 'food') : 'nothing new'} to Apple Health.
            </span>
          </>
        ) : busy ? 'Syncing for the first time. This can take a minute.' : 'Nothing has been synced yet.'}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button look="plain" busy={busy} onClick={() => sync.mutate(undefined, { onError: showError })}>Sync now</Button>
        <Button
          look="quiet" disabled={disconnect.isPending}
          onClick={() => disconnect.mutate(undefined, {
            onSuccess: () => toast('Disconnected. What was sent stays on both sides.'), onError: showError,
          })}
        >
          Disconnect
        </Button>
      </div>
      <p className="max-w-prose text-sm text-quiet">
        Something missing? Apple doesn’t tell apps what they aren’t allowed to read. In the Health app, press your
        picture, then Apps and Smidgen, and check that everything is turned on.
      </p>
    </div>
  );
}
