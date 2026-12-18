import type { Blocker } from 'react-router';

import { Dialog } from './Dialog';
import { Button } from './ui';

/** Asks before throwing away what someone filled in */
export function LeaveDialog({ blocker }: { blocker: Blocker }) {
  if (blocker.state !== 'blocked') return null;
  return (
    <Dialog
      title="Leave without saving?" onClose={() => blocker.reset()}
      footer={(
        <div className="flex gap-2">
          <Button look="danger" className="flex-1" onClick={() => blocker.proceed()}>Leave</Button>
          <Button className="flex-1" onClick={() => blocker.reset()}>Keep editing</Button>
        </div>
      )}
    >
      <p>Your changes will be lost.</p>
    </Dialog>
  );
}
