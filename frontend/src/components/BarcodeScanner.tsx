import { Camera } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';

import { iphoneApp } from '../lib/iphone';
import { Button, ErrorNote, TextField, cx } from './ui';

// Browsers only give out the camera over HTTPS (or on the computer itself)
const canUseCamera = () => window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;

interface ScannerProps {
  onCode: (code: string) => void;
  /** Looking up the last one */
  busy: boolean;
}

/** Reads a product's barcode with the camera, from a photo, or typed in. */
export function BarcodeScanner(props: ScannerProps) {
  return (
    <div className="space-y-5">
      {iphoneApp() ? <PhoneCamera {...props} /> : <PageCamera {...props} />}
      <TypedIn {...props} />
    </div>
  );
}

function TypedIn({ onCode, busy }: ScannerProps) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get('code');
    if (typeof code === 'string' && code.trim()) onCode(code.trim());
  }

  return (
    <form onSubmit={submit} className="flex items-end gap-2">
      <TextField label="Or type the number" name="code" inputMode="numeric" autoComplete="off" className="flex-1" />
      <Button type="submit" look="plain" busy={busy}>Look up</Button>
    </form>
  );
}

/** The iPhone app's camera, which opens over the page. It works without https, too. */
function PhoneCamera({ onCode, busy }: ScannerProps) {
  const [problem, setProblem] = useState<unknown>(null);

  const open = useCallback(async () => {
    setProblem(null);
    try {
      const code = await iphoneApp()!.scan();
      if (code) onCode(code);
    } catch (error) {
      setProblem(error);
    }
  }, [onCode]);

  // Pressing "Scan a barcode" was asking for the camera, so it opens by itself the first time
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current) return;
    opened.current = true;
    void open();
  }, [open]);

  return (
    <>
      <ErrorNote error={problem} />
      <Button icon={Camera} busy={busy} onClick={() => void open()} className="w-full">
        {busy ? 'Looking it up…' : 'Open the camera'}
      </Button>
    </>
  );
}

function PageCamera({ onCode, busy }: ScannerProps) {
  const [problem, setProblem] = useState<string | null>(null);
  const [reading, setReading] = useState(false);

  async function readPhoto(file: File | undefined) {
    if (!file) return;
    setReading(true);
    setProblem(null);
    try {
      const { readProductCode } = await import('../lib/scanner');
      const code = await readProductCode(file);
      if (code) onCode(code);
      else setProblem('No barcode could be read in that photo. Get closer, and keep the bars flat and sharp.');
    } catch {
      setProblem('That photo couldn’t be read. Try another, or type the number.');
    } finally {
      setReading(false);
    }
  }

  return (
    <>
      {canUseCamera() ? (
        <LiveCamera onCode={onCode} paused={busy} />
      ) : (
        <p>
          The live camera needs a secure (https) address. You can still take a photo of the barcode, or type the number
          under it.
        </p>
      )}
      <ErrorNote error={problem} />
      <div>
        <label
          className={cx(
            'inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-[3px] border border-ink px-4 font-bold hover:bg-wash',
            'has-focus-visible:outline-3 has-focus-visible:outline-berry', reading && 'opacity-50',
          )}
        >
          <Camera className="size-5" aria-hidden /> {reading ? 'Reading the photo…' : 'Take or choose a photo'}
          <input
            type="file" accept="image/*" capture="environment" className="sr-only" disabled={reading || busy}
            onChange={(event) => { void readPhoto(event.target.files?.[0]); event.target.value = ''; }}
          />
        </label>
      </div>
    </>
  );
}

const CAMERA_PROBLEMS = {
  refused: 'The app isn’t allowed to use the camera. You can change that in your browser’s settings for this site.',
  broken: 'The camera couldn’t be started. Another app may be using it.',
};

function LiveCamera({ onCode, paused }: { onCode: (code: string) => void; paused: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const [problem, setProblem] = useState<'refused' | 'missing' | 'broken' | null>(null);
  // The loop below keeps running between renders, so it reads these through refs
  const latest = useRef({ onCode, paused });
  useEffect(() => {
    latest.current = { onCode, paused };
  });

  useEffect(() => {
    let stopped = false;
    let stream: MediaStream | undefined;
    const canvas = document.createElement('canvas');

    async function run() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } },
        });
      } catch (error) {
        const name = error instanceof DOMException ? error.name : '';
        setProblem(name === 'NotAllowedError' ? 'refused' : name === 'NotFoundError' ? 'missing' : 'broken');
        return;
      }
      const element = video.current;
      if (stopped || !element) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      element.srcObject = stream;
      await element.play().catch(() => {});
      const { readProductCode } = await import('../lib/scanner');
      const context = canvas.getContext('2d', { willReadFrequently: true })!;
      let last: string | null = null;
      while (!stopped) {
        if (!latest.current.paused && element.videoWidth) {
          canvas.width = element.videoWidth;
          canvas.height = element.videoHeight;
          context.drawImage(element, 0, 0);
          const code = await readProductCode(context.getImageData(0, 0, canvas.width, canvas.height)).catch(() => null);
          // Two readings that agree, because a blurry frame can be misread
          if (code && code === last && !stopped) {
            navigator.vibrate?.(60);
            latest.current.onCode(code);
            last = null;
            await new Promise((resolve) => setTimeout(resolve, 1500));
          } else if (code) {
            last = code;
          }
        }
        await new Promise((resolve) => setTimeout(resolve, 80));
      }
    }

    void run();
    return () => {
      stopped = true;
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  if (problem === 'missing') return <p>This device has no camera. You can use a photo, or type the number under the bars.</p>;
  if (problem) return <ErrorNote error={CAMERA_PROBLEMS[problem]} />;
  return (
    <div className="relative aspect-[4/3] overflow-hidden bg-[#000]">
      <video ref={video} muted playsInline className="size-full object-cover" aria-label="Camera" />
      {/* The opposite of whatever is behind it, so it shows on any package */}
      <div aria-hidden className="absolute inset-x-8 top-1/2 h-0.5 -translate-y-1/2 bg-[#fff] mix-blend-difference" />
      <p className="absolute inset-x-0 bottom-0 bg-[#000a] px-3 py-2 text-center text-[#fff]">
        {paused ? 'Looking it up…' : 'Hold the barcode across the line'}
      </p>
    </div>
  );
}
