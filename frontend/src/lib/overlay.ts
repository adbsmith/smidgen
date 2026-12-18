import { useCallback } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router';

type Params = Record<string, string | null>;

/**
 * Opens and closes things on top of a page by changing the address, so the
 * phone's Back button closes them, as people expect.
 */
export function useOverlay() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const depth: number = location.state?.overlayDepth ?? 0;

  const change = useCallback(
    (changes: Params) => {
      const next = new URLSearchParams(params);
      for (const [key, value] of Object.entries(changes)) {
        if (value === null) next.delete(key);
        else next.set(key, value);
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
    (changes: Params) => setParams(change(changes), { replace: true, state: location.state, preventScrollReset: true }),
    [change, location.state, setParams],
  );

  /** Go back one step, as the Back button would */
  const back = useCallback(
    (changes: Params) => {
      if (depth > 0) navigate(-1);
      else setParams(change(changes), { replace: true, preventScrollReset: true });
    },
    [change, depth, navigate, setParams],
  );

  /** Close everything that was opened on this page */
  const close = useCallback(() => {
    if (depth > 0) navigate(-depth);
    else setParams({}, { replace: true, preventScrollReset: true });
  }, [depth, navigate, setParams]);

  return { params, open, swap, back, close, depth };
}
