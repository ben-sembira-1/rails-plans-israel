import { useCallback, useEffect, useState, useSyncExternalStore } from 'react';
import { STALE_MS, type LocationState } from '../domain/location.ts';
import type { GeoError, Geolocator } from './geolocation.ts';

/** Only the user's choice (on or off) is remembered, never a position. */
export const PREF_KEY = 'rails-plans-israel:live-location';

function readPref(): boolean {
  try {
    return window.localStorage.getItem(PREF_KEY) === 'on';
  } catch {
    return false;
  }
}

function writePref(on: boolean): void {
  try {
    window.localStorage.setItem(PREF_KEY, on ? 'on' : 'off');
  } catch {
    // Storage can be blocked (private mode, in-app browsers); the choice is then not remembered.
  }
}

function subscribeVisibility(onChange: () => void): () => void {
  document.addEventListener('visibilitychange', onChange);
  return () => {
    document.removeEventListener('visibilitychange', onChange);
  };
}

const pageVisible = () => document.visibilityState !== 'hidden';

/** Errors after which watching again won't help until the user changes a setting. */
const FATAL: ReadonlySet<GeoError> = new Set(['denied', 'unsupported', 'insecure']);

export interface LiveLocation {
  readonly state: LocationState;
  /** Whether the user turned location on (it may still be failing: see `state`). */
  readonly enabled: boolean;
  /** Turns location on. Call it from a tap or click, so the browser's permission prompt follows a user action. */
  readonly start: () => void;
  /** Turns location off: stops watching and forgets the position. */
  readonly stop: () => void;
}

/**
 * Watches the user's position while location is turned on and the page is visible. Browsers stop giving web
 * pages positions in the background (and iOS does as soon as the screen locks), so watching pauses while the page
 * is hidden and resumes when it is shown again; the last position is marked stale meanwhile.
 *
 * It never asks for permission on its own: on load it resumes only when the user turned it on before and the
 * browser says permission is already granted (otherwise Safari, which forgets the permission, would prompt
 * unasked).
 */
export function useLiveLocation(geo: Geolocator): LiveLocation {
  const [enabled, setEnabled] = useState(false);
  const [state, setState] = useState<LocationState>({ kind: 'off' });
  const visible = useSyncExternalStore(subscribeVisibility, pageVisible, () => true);

  const start = useCallback(() => {
    writePref(true);
    setEnabled(true);
    setState((s) => (s.kind === 'tracking' ? s : { kind: 'locating' }));
  }, []);

  const stop = useCallback(() => {
    writePref(false);
    setEnabled(false);
    setState({ kind: 'off' });
  }, []);

  // Resume a choice from an earlier visit, but only without a prompt.
  useEffect(() => {
    if (!readPref()) return undefined;
    let live = true;
    geo
      .permission()
      .then((p) => {
        if (live && p === 'granted') {
          setEnabled(true);
          setState((s) => (s.kind === 'off' ? { kind: 'locating' } : s));
        }
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [geo]);

  useEffect(() => {
    if (!enabled || !visible) return undefined;
    let stale: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;
    const stopWatch = geo.watch(
      (fix) => {
        if (stopped) return;
        setState({ kind: 'tracking', fix, stale: false });
        clearTimeout(stale);
        stale = setTimeout(() => {
          setState((s) => (s.kind === 'tracking' ? { ...s, stale: true } : s));
        }, STALE_MS);
      },
      (error) => {
        if (stopped) return;
        if (FATAL.has(error)) {
          // Location was refused or can't work here: stop, and explain (the choice is kept off too).
          writePref(false);
          setEnabled(false);
          setState({ kind: 'error', error });
          return;
        }
        // A timeout or a lost signal after a good reading keeps the last one (it turns stale on its own).
        setState((s) => (s.kind === 'tracking' ? s : { kind: 'error', error }));
      },
    );
    return () => {
      stopped = true;
      clearTimeout(stale);
      stopWatch();
    };
  }, [enabled, visible, geo]);

  return { state, enabled, start, stop };
}
