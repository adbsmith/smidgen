import { useCallback, useEffect } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router';

type Params = Record<string, string | null>;

// The entry in the browser's history that's being left. Going back takes a
// moment, and a second press in that time must not go back twice.
let leaving: string | null = null;

/**
 * Opens and closes things on top of a page by changing the address, so the
 * phone's Back button closes them, as people expect.
 */
export function useOverlay() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { key, state } = useLocation();
  const depth = (state as { overlayDepth?: number } | null)?.overlayDepth ?? 0;

  useEffect(() => {
    leaving = null;
  }, [key]);

  const goBack = useCallback(
    (steps: number) => {
      if (leaving === key) return;
      leaving = key;
      void navigate(-steps);
    },
    [key, navigate],
  );

  const change = useCallback(
    (changes: Params) => {
      const next = new URLSearchParams(params);
      for (const [name, value] of Object.entries(changes)) {
        if (value === null) next.delete(name);
        else next.set(name, value);
      }
      return next;
    },
    [params],
  );

  /** Open something, or go a step further inside it */
  const open = useCallback(
    (changes: Params) => setParams(change(changes), { state: { overlayDepth: depth + 1 }, preventScrollReset: true }),
    [change, depth, setParams],
  );

  /** Change what's open without adding a step to go back through */
  const swap = useCallback(
    (changes: Params) => setParams(change(changes), { replace: true, state, preventScrollReset: true }),
    [change, state, setParams],
  );

  /** Go back one step, as the Back button would */
  const back = useCallback(
    (changes: Params) => {
      if (depth > 0) goBack(1);
      else setParams(change(changes), { replace: true, preventScrollReset: true });
    },
    [change, depth, goBack, setParams],
  );

  /** Close everything that was opened on this page */
  const close = useCallback(() => {
    if (depth > 0) goBack(depth);
    else setParams({}, { replace: true, preventScrollReset: true });
  }, [depth, goBack, setParams]);

  return { params, open, swap, back, close, depth };
}
