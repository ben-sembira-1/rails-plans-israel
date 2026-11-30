import { ControlPosition, MapControl } from '@vis.gl/react-google-maps';
import { useEffect, useId, useRef } from 'react';
import { helpFor, type LocationState } from '../domain/location.ts';
import { useRoomAbove } from '../components/useRoomAbove.ts';
import { currentDevice } from './geolocation.ts';

/** How to turn location on, for the error in `state`, with the steps for this platform. */
export function LocationHelp({
  state,
  onRetry,
  onClose,
}: {
  state: LocationState & { kind: 'error' };
  onRetry: () => void;
  onClose: () => void;
}) {
  const help = helpFor(state.error, currentDevice());
  return (
    <>
      <b>{help.title}</b>
      <ol className="locate-steps">
        {help.steps.map((s) => (
          <li key={s} dir="auto">
            {s}
          </li>
        ))}
      </ol>
      <div className="place-actions">
        <button type="button" className="btn primary small" onClick={onRetry}>
          ניסיון חוזר
        </button>
        <button type="button" className="btn small" onClick={onClose}>
          סגירה
        </button>
      </div>
    </>
  );
}

/**
 * The "my location" button, a Google map control next to the zoom buttons. A tap turns location on (the browser
 * asks for permission then, after the user's action) and centers the map on it; another tap centers again. When
 * location fails, a card above the button explains how to allow it on this device.
 */
export function LocateControl({
  state,
  showHelp,
  onLocate,
  onCloseHelp,
}: {
  state: LocationState;
  /** Whether the help card is open (it opens after a failed attempt, and from the layers picker). */
  showHelp: boolean;
  onLocate: () => void;
  onCloseHelp: () => void;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  const help = showHelp && state.kind === 'error' ? state : null;
  const helpOpen = help !== null;
  useRoomAbove(helpOpen, root, pop);

  useEffect(() => {
    if (!helpOpen) return undefined;
    const onDown = (e: MouseEvent) => {
      if (root.current && e.target instanceof Node && !root.current.contains(e.target)) onCloseHelp();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCloseHelp();
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [helpOpen, onCloseHelp]);

  const tracking = state.kind === 'tracking';
  const label =
    state.kind === 'locating'
      ? 'מאתר את המיקום שלך…'
      : tracking
        ? 'מרכוז המפה במיקום שלי'
        : 'הצגת המיקום שלי';

  return (
    <MapControl position={ControlPosition.RIGHT_BOTTOM}>
      <div className="locate-ctl" dir="rtl" ref={root}>
        {help && (
          <div className="locate-pop" id={id} role="region" aria-label="עזרה במיקום" ref={pop}>
            <LocationHelp state={help} onRetry={onLocate} onClose={onCloseHelp} />
          </div>
        )}
        <button
          type="button"
          className={`map-ctl-btn locate-btn${tracking ? ' on' : ''}${state.kind === 'locating' ? ' busy' : ''}`}
          aria-label="המיקום שלי"
          title={label}
          {...(helpOpen ? { 'aria-controls': id, 'aria-expanded': true } : {})}
          onClick={onLocate}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <circle cx="10" cy="10" r="5.5" />
            <circle cx="10" cy="10" r="2" className={tracking ? 'fill' : ''} />
            <path d="M10 1.5v3M10 15.5v3M1.5 10h3M15.5 10h3" />
          </svg>
          {state.kind === 'error' && <span className="ctl-dot" aria-label="המיקום לא זמין" />}
        </button>
      </div>
    </MapControl>
  );
}
