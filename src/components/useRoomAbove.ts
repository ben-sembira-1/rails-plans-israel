import { useLayoutEffect, type RefObject } from 'react';

/** The popup's gap above its button (`bottom: calc(100% + 8px)` in styles.css). */
const GAP = 8;
/** Room kept between the popup and what is above it. */
const CLEARANCE = 8;
/** Never squeeze a popup below this; it scrolls instead. */
const MIN_ROOM = 120;

/**
 * Popups that open above a map control (the layers picker, the location help card) must not run under the place
 * search box or past the top of the map, which happens on a phone, where the map is short. While `open`, this sets
 * `--room` on the popup to the height between its button and the lowest of those two, and styles.css caps the
 * popup's `max-height` with it (the popup scrolls).
 */
export function useRoomAbove(
  open: boolean,
  anchor: RefObject<HTMLElement | null>,
  popup: RefObject<HTMLElement | null>,
): void {
  useLayoutEffect(() => {
    if (!open) return undefined;
    const fit = () => {
      const a = anchor.current;
      const p = popup.current;
      if (!a || !p) return;
      const area = a.closest('.map-area');
      let top = area ? area.getBoundingClientRect().top : 0;
      const search = area?.querySelector('.map-search');
      if (search) top = Math.max(top, search.getBoundingClientRect().bottom);
      const room = Math.floor(a.getBoundingClientRect().top - GAP - CLEARANCE - top);
      p.style.setProperty('--room', `${String(Math.max(MIN_ROOM, room))}px`);
    };
    fit();
    window.addEventListener('resize', fit);
    return () => {
      window.removeEventListener('resize', fit);
    };
  }, [open, anchor, popup]);
}
