import { act, renderHook } from '@testing-library/react';
import { STALE_MS } from '../domain/location.ts';
import { errorOf, type Fix, type GeoError, type Geolocator } from './geolocation.ts';
import { PREF_KEY, useLiveLocation } from './useLiveLocation.ts';

function fakeGeo() {
  const watchers: { onFix: (f: Fix) => void; onError: (e: GeoError) => void; stop: () => void }[] = [];
  const geo: Geolocator = {
    watch: vi.fn((onFix: (f: Fix) => void, onError: (e: GeoError) => void) => {
      const w = { onFix, onError, stop: vi.fn() };
      watchers.push(w);
      return w.stop;
    }),
    once: vi.fn(() => Promise.reject(new Error('unused'))),
    permission: vi.fn(() => Promise.resolve('prompt' as const)),
  };
  const last = () => {
    const w = watchers.at(-1);
    if (!w) throw new Error('not watching');
    return w;
  };
  return { geo, watchers, last };
}

const FIX: Fix = { lat: 32.0744, lng: 34.792, accuracy: 15, at: 0 };

function setVisibility(state: 'visible' | 'hidden') {
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => state });
  act(() => {
    document.dispatchEvent(new Event('visibilitychange'));
  });
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  setVisibility('visible');
  vi.useRealTimers();
});

describe('useLiveLocation', () => {
  it('watches from start to stop, and remembers only the choice', () => {
    const { geo, last } = fakeGeo();
    const { result } = renderHook(() => useLiveLocation(geo));
    expect(result.current.state).toEqual({ kind: 'off' });

    act(() => {
      result.current.start();
    });
    expect(result.current.state).toEqual({ kind: 'locating' });
    act(() => {
      last().onFix(FIX);
    });
    expect(result.current.state).toEqual({ kind: 'tracking', fix: FIX, stale: false });
    expect(window.localStorage.getItem(PREF_KEY)).toBe('on');

    const watcher = last();
    act(() => {
      result.current.stop();
    });
    expect(watcher.stop).toHaveBeenCalled();
    expect(result.current.state).toEqual({ kind: 'off' });
    expect(window.localStorage.getItem(PREF_KEY)).toBe('off');
  });

  it('stops for good when location is denied', () => {
    const { geo, last } = fakeGeo();
    const { result } = renderHook(() => useLiveLocation(geo));
    act(() => {
      result.current.start();
    });
    const watcher = last();
    act(() => {
      watcher.onError('denied');
    });
    expect(result.current.state).toEqual({ kind: 'error', error: 'denied' });
    expect(result.current.enabled).toBe(false);
    expect(watcher.stop).toHaveBeenCalled();
  });

  it('keeps the last reading through a timeout, and marks it stale after a while', () => {
    vi.useFakeTimers();
    const { geo, last } = fakeGeo();
    const { result } = renderHook(() => useLiveLocation(geo));
    act(() => {
      result.current.start();
    });
    act(() => {
      last().onFix(FIX);
      last().onError('timeout');
    });
    expect(result.current.state).toEqual({ kind: 'tracking', fix: FIX, stale: false });
    act(() => {
      vi.advanceTimersByTime(STALE_MS + 1);
    });
    expect(result.current.state).toEqual({ kind: 'tracking', fix: FIX, stale: true });
  });

  it('reports a timeout before any reading', () => {
    const { geo, last } = fakeGeo();
    const { result } = renderHook(() => useLiveLocation(geo));
    act(() => {
      result.current.start();
    });
    act(() => {
      last().onError('timeout');
    });
    expect(result.current.state).toEqual({ kind: 'error', error: 'timeout' });
    expect(result.current.enabled).toBe(true);
  });

  it('pauses while the page is hidden and resumes when it is shown', () => {
    const { geo, watchers } = fakeGeo();
    const { result } = renderHook(() => useLiveLocation(geo));
    act(() => {
      result.current.start();
    });
    expect(watchers).toHaveLength(1);
    setVisibility('hidden');
    expect(watchers[0]?.stop).toHaveBeenCalled();
    setVisibility('visible');
    expect(watchers).toHaveLength(2);
  });
});

describe('errorOf', () => {
  it('maps the browser error codes', () => {
    expect(errorOf(1)).toBe('denied');
    expect(errorOf(2)).toBe('unavailable');
    expect(errorOf(3)).toBe('timeout');
  });
});
