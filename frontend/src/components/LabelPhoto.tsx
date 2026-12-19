import { Camera, Images } from 'lucide-react';

import type { LabelPhoto as Photo } from '../lib/iphone';
import type { PhotoLine, PhotoPart } from '../types';
import { Button, IconButton, cx } from './ui';

const id = (index: number) => `label-photo-${index}`;

/** Keeps the photos of a label on the page, for the pieces of them that show next to the numbers */
export const LabelPhotos = ({ photos }: { photos: Photo[] }) => (
  <svg aria-hidden className="absolute size-0">
    {photos.map(({ photo, width, height }, index) => <image key={index} id={id(index)} href={photo} width={width} height={height} />)}
  </svg>
);

/** The lines of a label that something was read from */
export const LabelLines = ({ lines, photo, className }: {
  lines: PhotoLine[];
  /** Which of the photos they're on */
  photo: number;
  /** For a line in two pieces */
  className?: string;
}) => lines.map((line, index) => {
  const [name, amount] = inPieces(line);
  return (
    <div key={index} aria-hidden className={cx('mt-0.5 leading-0', amount && cx('flex', className))}>
      <PhotoPiece part={name} photo={photo} canBeCut={!!amount} />
      {amount && <PhotoPiece part={amount} photo={photo} />}
    </div>
  );
});

/** A line as one piece, or without what's between the name and the amount if it's long */
function inPieces([name, amount]: PhotoLine): PhotoLine {
  if (!amount) return [name];
  const [x1, y1, x2, y2, height] = name, [x3, y3, x4, y4, other] = amount, highest = Math.max(height, other);
  const short = Math.hypot(x3 - x2, y3 - y2) < 1.5 * highest && Math.hypot(x4 - x1, y4 - y1) < 11.5 * highest;
  return short ? [[x1, y1, x4, y4, highest]] : [name, amount];
}

/** A piece of a photo, turned straight, at a size where its letters are as high as the ones around it */
function PhotoPiece({ part: [x1, y1, x2, y2, height], photo, canBeCut = false }: {
  part: PhotoPart;
  photo: number;
  /** A long name can do without its end, which fades out then */
  canBeCut?: boolean;
}) {
  const turn = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
  const wide = Math.hypot(x2 - x1, y2 - y1) + (canBeCut ? 1.8 : 0.8) * height, high = 1.25 * height;
  return (
    <svg
      viewBox={`${-0.4 * height} ${-high / 2} ${wide} ${high}`} preserveAspectRatio={canBeCut ? 'xMinYMid slice' : undefined}
      className={cx(
        'inline-block rounded-xs align-top',
        canBeCut ? 'h-5 min-w-0 mask-r-from-[calc(100%-1.25rem)]' : 'max-w-full shrink-0 mask-r-from-[calc(100%-0.4rem)]',
      )}
      style={{ width: `${(wide / height).toFixed(2)}rem` }}
    >
      <use href={`#${id(photo)}`} transform={`rotate(${-turn}) translate(${-x1} ${-y1})`} />
    </svg>
  );
}

interface PhotographProps {
  busy: boolean;
  onTake: (from: 'camera' | 'library') => void;
}

/** Opens the iPhone's camera for a label, or its photos */
export const PhotographLabel = ({ busy, onTake }: PhotographProps) => (
  <div className="space-y-2">
    <div className="flex gap-2">
      <Button icon={Camera} busy={busy} onClick={() => onTake('camera')}>Photograph the label</Button>
      <IconButton
        icon={Images} label="Choose a photo of the label" disabled={busy} onClick={() => onTake('library')}
        className="border border-ink"
      />
    </div>
    <p className="text-sm text-quiet">It fills in the numbers below. You check them before you save.</p>
  </div>
);

/** The same for when there's a photo already */
export const PhotographAgain = ({ busy, onTake }: PhotographProps) => (
  <>
    <IconButton icon={Camera} label="Photograph it again" disabled={busy} onClick={() => onTake('camera')} className="border border-ink" />
    <IconButton icon={Images} label="Choose another photo" disabled={busy} onClick={() => onTake('library')} className="border border-ink" />
  </>
);
