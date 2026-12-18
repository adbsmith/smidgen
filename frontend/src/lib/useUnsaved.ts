import { useEffect, useRef } from 'react';
import { useBlocker } from 'react-router';

/**
 * Asks before leaving a form with changes in it.
 *
 * Returns the blocker for <LeaveDialog>, and a function that lets the next
 * move through, to call right before going on after saving.
 */
export function useUnsaved(changed: boolean) {
  const free = useRef(false);
  const blocker = useBlocker(({ currentLocation, nextLocation }) =>
    // Dialogs inside the form change the address too, but not its path
    changed && !free.current && currentLocation.pathname !== nextLocation.pathname);

  useEffect(() => {
    if (!changed) return;
    const warn = (event: BeforeUnloadEvent) => {
      if (!free.current) event.preventDefault();
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [changed]);

  return { blocker, letGo: () => { free.current = true; } };
}
