import { Camera, Images } from 'lucide-react';

import type { LabelPhoto as Photo } from '../lib/iphone';
import type { PhotoLine } from '../types';
import { Button, ErrorNote, IconButton } from './ui';

const PHOTO = 'label-photo';

/** Keeps the photo of a label on the page, for the pieces of it that show next to the numbers */
export const LabelPhoto = ({ photo, width, height }: Photo) => (
  <svg aria-hidden className="absolute size-0"><image id={PHOTO} href={photo} width={width} height={height} /></svg>
);

/** The line of a label that something was read from, turned straight */
export function LabelLine({ where: [x1, y1, x2, y2, height] }: { where: PhotoLine }) {
  const length = Math.hypot(x2 - x1, y2 - y1), around = height * 0.4;
  const turn = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
  const wide = length + 2 * around, high = height + 2 * around;
  return (
    <svg
      aria-hidden viewBox={`${-around} ${-high / 2} ${wide} ${high}`}
      className="my-1 block" style={{ width: `min(100%, ${((wide / high) * 1.75).toFixed(2)}rem)` }}
    >
      <use href={`#${PHOTO}`} transform={`rotate(${-turn}) translate(${-x1} ${-y1})`} />
    </svg>
  );
}

/** Opens the iPhone's camera for a label, or its photos */
export function PhotographLabel({ again, busy, error, onTake }: {
  /** There's one already */
  again: boolean;
  busy: boolean;
  error: unknown;
  onTake: (from: 'camera' | 'library') => void;
}) {
  return (
    <div className="space-y-2">
      <ErrorNote error={error} />
      <div className="flex gap-2">
        <Button icon={Camera} look={again ? 'plain' : 'primary'} busy={busy} onClick={() => onTake('camera')}>
          {again ? 'Photograph it again' : 'Photograph the label'}
        </Button>
        <IconButton
          icon={Images} label="Choose a photo of the label" disabled={busy} onClick={() => onTake('library')}
          className="border border-ink"
        />
      </div>
      {!again && <p className="text-sm text-quiet">It fills in the numbers below. You check them before you save.</p>}
    </div>
  );
}
