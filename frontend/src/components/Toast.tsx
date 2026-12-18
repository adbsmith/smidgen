import { X } from 'lucide-react';
import { createContext, use, useCallback, useEffect, useRef, useState, type ReactNode } from 'react';

interface Message {
  id: number;
  text: string;
  action?: { label: string; run: () => void };
  problem?: boolean;
}

type Show = (text: string, options?: Omit<Message, 'id' | 'text'>) => void;

const ToastContext = createContext<Show>(() => {});

/**
 * Shows a short message, sometimes with one thing to do about it. On a phone
 * it's at the top, because the buttons to press next are at the bottom.
 */
export const useToast = () => use(ToastContext);

/** Shows an error as a message, for changes made without a form to show it in. */
export function useShowError() {
  const show = useToast();
  return useCallback(
    (error: unknown) => show(error instanceof Error ? error.message : 'Something went wrong.', { problem: true }),
    [show],
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<Message | null>(null);
  const ref = useRef<HTMLDivElement>(null);

  const show = useCallback<Show>((text, options) => setMessage({ id: Date.now(), text, ...options }), []);

  useEffect(() => {
    const popover = ref.current;
    if (!message || !popover) return;
    // A popover shows above dialogs that were opened before it
    popover.showPopover?.();
    // Longer when there's something to press, or something went wrong
    const timer = setTimeout(() => setMessage(null), message.action || message.problem ? 7000 : 3500);
    return () => {
      clearTimeout(timer);
      popover.hidePopover?.();
    };
  }, [message]);

  return (
    <ToastContext value={show}>
      {children}
      {/* Always there, so screen readers notice when it changes */}
      <p role="status" className="sr-only">{message?.text}</p>
      <div
        ref={ref} popover="manual"
        className="fixed inset-x-0 top-[max(0.5rem,env(safe-area-inset-top))] bottom-auto mx-auto w-fit max-w-[calc(100vw-1rem)] bg-transparent p-0 lg:top-auto lg:bottom-6"
      >
        {message && (
          <div className="flex min-h-12 max-w-md items-center gap-3 bg-ink py-1 pr-1 pl-4 text-paper">
            <span aria-hidden className="py-2 font-bold">{message.text}</span>
            {message.action && (
              <button
                type="button" onClick={() => { message.action!.run(); setMessage(null); }}
                className="min-h-10 px-2 font-bold underline underline-offset-4"
              >
                {message.action.label}
              </button>
            )}
            <button type="button" aria-label="Dismiss" onClick={() => setMessage(null)} className="flex size-10 items-center justify-center">
              <X className="size-4" aria-hidden />
            </button>
          </div>
        )}
      </div>
    </ToastContext>
  );
}
