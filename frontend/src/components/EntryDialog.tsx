import { Trash2 } from 'lucide-react';

import { useChangeEntry, useDeleteEntry, useEntryUnits, useRestoreEntry } from '../api';
import type { Entry } from '../types';
import { AmountForm, type Amount } from './AmountForm';
import { Dialog } from './Dialog';
import { useToast } from './Toast';
import { Button, ErrorNote, Loading } from './ui';

/** Changes how much of something was eaten, moves it to another meal, or deletes it. */
export function EntryDialog({ entry, onClose }: { entry: Entry; onClose: () => void }) {
  const units = useEntryUnits(entry.id);
  const change = useChangeEntry();
  const remove = useDeleteEntry();
  const restore = useRestoreEntry();
  const toast = useToast();

  // What it was logged with, per 100, which may not be what the food has now
  const grams = entry.amount * entry.unit_grams;
  const nutrients = Object.fromEntries(Object.entries(entry.nutrients).map(([key, value]) => [key, (value / grams) * 100]));

  function save({ amount, unit, meal }: Amount) {
    const changes = {
      ...(amount !== entry.amount && { amount }),
      ...(unit !== entry.unit && { unit, amount }),
      ...(meal !== entry.meal && { meal }),
    };
    if (!Object.keys(changes).length) return onClose();
    change.mutate({ id: entry.id, ...changes }, { onSuccess: onClose });
  }

  const drop = () =>
    remove.mutate(entry.id, {
      onSuccess: (deleted) => {
        onClose();
        toast(`Deleted ${entry.name}`, { action: { label: 'Undo', run: () => restore.mutate(deleted) } });
      },
    });

  return (
    <Dialog
      title={entry.name} onClose={onClose}
      footer={(
        <div className="flex gap-2">
          <Button look="danger" icon={Trash2} onClick={drop} busy={remove.isPending}>Delete</Button>
          <Button type="submit" form="entry" busy={change.isPending} className="flex-1">Save</Button>
        </div>
      )}
    >
      <ErrorNote error={units.error ?? change.error ?? remove.error} />
      {entry.brand && <p className="mb-4 text-quiet">{entry.brand}</p>}
      {units.isPending ? <Loading /> : units.data && (
        <AmountForm
          formId="entry" units={units.data} nutrients={nutrients} onSubmit={save}
          start={{ amount: entry.amount, unit: entry.unit, meal: entry.meal }}
        />
      )}
    </Dialog>
  );
}
