import { ArrowLeft, X } from 'lucide-react';
import { useEffect, useRef, type ReactNode } from 'react';

import { IconButton } from './ui';

/**
 * A panel over the page: the whole screen on a phone, a box on anything wider.
 * The browser's own dialog element keeps the keyboard inside it.
 */
export function Dialog({ title, heading, onClose, onBack, children, footer }: {
  title: string;
  /** Shown in place of the title, if there's something to press in it */
  heading?: ReactNode;
  onClose: () => void;
  /** Adds a Back button, for a second step */
  onBack?: () => void;
  children: ReactNode;
  /** Stays in view at the bottom */
  footer?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current!;
    if (!dialog.open) dialog.showModal();
    // Otherwise the browser picks the first thing that can be pressed
    (dialog.querySelector<HTMLElement>('[data-focus-first]') ?? dialog).focus();
    return () => dialog.close();
  }, []);

  return (
    <dialog
      ref={ref} aria-label={title} tabIndex={-1}
      // Escape, and Back on Android
      onCancel={(event) => { event.preventDefault(); (onBack ?? onClose)(); }}
      // Browsers close it anyway when Escape is pressed twice
      onClose={() => { if (!ref.current?.open) onClose(); }}
      onMouseDown={(event) => { if (event.target === ref.current) onClose(); }}
      className="sheet m-0 h-dvh max-h-none w-screen max-w-none bg-paper p-0 sm:m-auto sm:h-auto sm:max-h-[85dvh] sm:w-[34rem] sm:border sm:border-ink"
    >
      <div className="flex h-full flex-col sm:max-h-[calc(85dvh-2px)]">
        <header className="flex items-start gap-1 py-1 pr-1 pl-2 pt-[max(0.25rem,env(safe-area-inset-top))]">
          {onBack && <IconButton icon={ArrowLeft} label="Back" onClick={onBack} />}
          <h2 className="flex min-h-11 min-w-0 flex-1 items-center px-2 py-1 text-xl leading-tight">{heading ?? title}</h2>
          <IconButton icon={X} label="Close" onClick={onClose} />
        </header>
        <div className="rule-medium mx-4" />
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">{children}</div>
        {footer && (
          <footer className="rule-thin px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">{footer}</footer>
        )}
      </div>
    </dialog>
  );
}
