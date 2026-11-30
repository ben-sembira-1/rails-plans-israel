import { AdvancedMarker, Circle, useMap } from '@vis.gl/react-google-maps';
import { useEffect, useRef } from 'react';
import { centerZoom, COARSE_M, type LocationState } from '../domain/location.ts';

/** Ink, like the rest of the UI: blue is the M1 line's color on this map, so Google's blue dot would mislead. */
const INK = '#17202a';
/** Above the lines and zones, under the place pins (900+), so a pin dropped here stays on top. */
const DOT_Z = 950;

/**
 * The user's position: a dot (gray when stale) inside a faint circle as wide as the reading's accuracy. It centers
 * the map on the position once for every new `center` request (a tap on "my location"), when a reading arrives.
 */
export function LocationLayer({
  state,
  center,
  onSelect,
}: {
  state: LocationState;
  /** Increase to center the map on the position (again). */
  center: number;
  /** A tap on the dot (e.g. to save the spot as a place); without it the dot isn't clickable. */
  onSelect?: () => void;
}) {
  const map = useMap();
  const fix = state.kind === 'tracking' ? state.fix : null;
  const stale = state.kind === 'tracking' && state.stale;
  const handled = useRef(0);

  useEffect(() => {
    if (map === null || fix === null || center === handled.current) return;
    handled.current = center;
    map.panTo({ lat: fix.lat, lng: fix.lng });
    const zoom = centerZoom(fix.accuracy);
    const now = map.getZoom() ?? 0;
    // Close in on a precise reading; zoom out for an approximate one, so its circle fits.
    if (fix.accuracy > COARSE_M ? now > zoom : now < zoom) map.setZoom(zoom);
  }, [map, fix, center]);

  if (fix === null) return null;
  const position = { lat: fix.lat, lng: fix.lng };
  return (
    <>
      {/* Every option that can change is passed on every render (Google merges `setOptions`). */}
      <Circle
        center={position}
        radius={fix.accuracy}
        strokeColor={INK}
        strokeOpacity={stale ? 0.2 : 0.35}
        strokeWeight={1}
        fillColor={INK}
        fillOpacity={stale ? 0.04 : 0.08}
        clickable={false}
        zIndex={20}
      />
      <AdvancedMarker
        position={position}
        anchorLeft="-50%"
        anchorTop="-50%"
        zIndex={DOT_Z}
        title={onSelect ? 'המיקום שלי: הקישו כדי לשמור כמקום מעניין' : 'המיקום שלי'}
        clickable={onSelect !== undefined}
        {...(onSelect ? { onClick: onSelect } : {})}
      >
        <span className={stale ? 'me-dot stale' : 'me-dot'} aria-hidden="true" />
      </AdvancedMarker>
    </>
  );
}
