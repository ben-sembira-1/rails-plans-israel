import { ControlPosition, MapControl } from '@vis.gl/react-google-maps';
import { useEffect, useId, useRef, useState } from 'react';
import { ConstructionLegend, type ConstructionPanelInfo } from '../construction/ConstructionLegend.tsx';
import type { LineId } from '../domain/lines.ts';
import { statusLine, type LocationState } from '../domain/location.ts';
import { Legend, type LegendProps } from './Legend.tsx';
import { useRoomAbove } from './useRoomAbove.ts';

export interface LocationPanelInfo {
  readonly state: LocationState;
  /** Whether the user turned location on. */
  readonly enabled: boolean;
  /** Turning it on asks for permission (from this click) and starts watching; off stops watching. */
  readonly onToggle: (on: boolean) => void;
  /** Opens the "how to allow location" card. */
  readonly onHelp: () => void;
}

/** "My location": on or off, how precise it is, and help when it doesn't work. */
function LocationLegend({ state, enabled, onToggle, onHelp }: LocationPanelInfo) {
  return (
    <div className="legend" role="group" aria-label="מיקום">
      <label className="layer-row">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(e) => {
            onToggle(e.target.checked);
          }}
        />
        <span className="me-swatch" aria-hidden="true" />
        <span className="layer-name">המיקום שלי</span>
        {state.kind !== 'off' && <span className="count">{statusLine(state)}</span>}
      </label>
      {state.kind === 'error' && (
        <button type="button" className="link layer-help" onClick={onHelp}>
          איך מאפשרים מיקום?
        </button>
      )}
      <p className="note layer-note">המיקום מוצג רק במכשיר שלכם, ולא נשמר אלא אם תשמרו אותו כמקום מעניין.</p>
    </div>
  );
}

/**
 * The layers picker: a button on the map, always visible, that opens the line and construction toggles. A dot on
 * the button says some layers are hidden. It is a Google map control, so Google stacks it with its own controls
 * (map type, zoom) instead of it covering them.
 */
export function LayersControl({
  construction,
  location,
  ...legend
}: LegendProps & { readonly construction?: ConstructionPanelInfo; readonly location?: LocationPanelInfo }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  useRoomAbove(open, root, pop);
  const someHidden =
    legend.hidden.size > 0 ||
    (construction !== undefined && [...construction.hidden].some((l) => l !== 'requested'));

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e: MouseEvent) => {
      if (root.current && e.target instanceof Node && !root.current.contains(e.target)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <MapControl position={ControlPosition.LEFT_BOTTOM}>
      {/* Google lays out its controls left to right; the picker is Hebrew. */}
      <div className="layers-ctl" dir="rtl" ref={root}>
        {open && (
          <div className="layers-pop" id={id} role="region" aria-label="שכבות" ref={pop}>
            <h3>קווים</h3>
            <Legend
              {...legend}
              {...(legend.onFocusLine
                ? {
                    // Close the picker so it doesn't cover the line the map zooms to.
                    onFocusLine: (line: LineId) => {
                      setOpen(false);
                      legend.onHighlight?.(null);
                      legend.onFocusLine?.(line);
                    },
                  }
                : {})}
            />
            {construction && (
              <>
                <h3>בנייה ועבודות בתל אביב–יפו</h3>
                <ConstructionLegend {...construction} />
              </>
            )}
            {location && (
              <>
                <h3>מיקום</h3>
                <LocationLegend
                  {...location}
                  onHelp={() => {
                    // The help card opens over the "my location" button; close the picker so both aren't open.
                    setOpen(false);
                    location.onHelp();
                  }}
                />
              </>
            )}
          </div>
        )}
        <button
          type="button"
          className={open ? 'map-ctl-btn on' : 'map-ctl-btn'}
          aria-expanded={open}
          aria-controls={id}
          onClick={() => {
            setOpen((o) => !o);
          }}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="M10 3 2.5 7 10 11l7.5-4z" />
            <path d="m2.5 10.5 7.5 4 7.5-4M2.5 14l7.5 4 7.5-4" />
          </svg>
          שכבות
          {someHidden && <span className="ctl-dot" aria-label="חלק מהשכבות מוסתרות" />}
        </button>
      </div>
    </MapControl>
  );
}
