/**
 * A thin wrapper around the browser's Geolocation and Permissions APIs, so the app (and its tests) work with plain
 * values and one error type. The location never leaves this module except as a `Fix` handed to the caller; nothing
 * here stores or sends it.
 */
import type { Device, Fix, GeoError } from '../domain/location.ts';

export type { Fix, GeoError };

/** The user's device, for platform-specific help. */
export function currentDevice(): Device {
  return {
    userAgent: typeof navigator === 'undefined' ? '' : navigator.userAgent,
    maxTouchPoints: typeof navigator === 'undefined' ? 0 : navigator.maxTouchPoints,
  };
}

/** What the Permissions API says; `unknown` where it isn't supported or doesn't answer. */
export type GeoPermission = 'granted' | 'denied' | 'prompt' | 'unknown';

export interface Geolocator {
  /** Starts watching; returns a function that stops. Errors are reported, the watch is not stopped by them. */
  watch(onFix: (fix: Fix) => void, onError: (error: GeoError) => void): () => void;
  /** One fresh reading. */
  once(): Promise<Fix>;
  /** A hint only: Safari may still ask again even when this says `granted`. */
  permission(): Promise<GeoPermission>;
}

/** Fresh readings are asked for every 10 s at most; 20 s without one counts as a timeout. */
export const WATCH_OPTIONS: PositionOptions = {
  enableHighAccuracy: true,
  maximumAge: 10_000,
  timeout: 20_000,
};

export class GeoFailure extends Error {
  readonly code: GeoError;
  constructor(code: GeoError) {
    super(code);
    this.code = code;
  }
}

/** `GeolocationPositionError` codes: 1 = permission denied, 2 = position unavailable, 3 = timeout. */
export function errorOf(code: number): GeoError {
  if (code === 1) return 'denied';
  if (code === 3) return 'timeout';
  return 'unavailable';
}

function fixOf(p: GeolocationPosition): Fix {
  return { lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy, at: Date.now() };
}

/** Whether location can be asked for at all, before asking: `null` when it can. */
export function blocker(): GeoError | null {
  if (typeof window !== 'undefined' && !window.isSecureContext) return 'insecure';
  if (typeof navigator === 'undefined' || !('geolocation' in navigator)) return 'unsupported';
  return null;
}

export function browserGeolocator(): Geolocator {
  return {
    watch(onFix, onError) {
      const blocked = blocker();
      if (blocked !== null) {
        // Asynchronously, like a real error, so callers handle both the same way.
        const id = setTimeout(() => {
          onError(blocked);
        }, 0);
        return () => {
          clearTimeout(id);
        };
      }
      const id = navigator.geolocation.watchPosition(
        (p) => {
          onFix(fixOf(p));
        },
        (e) => {
          onError(errorOf(e.code));
        },
        WATCH_OPTIONS,
      );
      return () => {
        navigator.geolocation.clearWatch(id);
      };
    },
    once() {
      const blocked = blocker();
      if (blocked !== null) return Promise.reject(new GeoFailure(blocked));
      return new Promise((ok, fail) => {
        navigator.geolocation.getCurrentPosition(
          (p) => {
            ok(fixOf(p));
          },
          (e) => {
            fail(new GeoFailure(errorOf(e.code)));
          },
          { ...WATCH_OPTIONS, maximumAge: 0 },
        );
      });
    },
    async permission() {
      if (blocker() !== null) return 'unknown';
      try {
        // `navigator.permissions` is missing in some in-app browsers and older Safari.
        if (!('permissions' in navigator)) return 'unknown';
        const status = await navigator.permissions.query({ name: 'geolocation' });
        return status.state;
      } catch {
        return 'unknown';
      }
    },
  };
}
