import { useMapsLibrary } from '@vis.gl/react-google-maps';
import { useEffect } from 'react';

interface GeocodeResult {
  readonly formatted_address: string;
  readonly types: readonly string[];
}

/**
 * The street address of a reverse-geocoding answer, without the country: the first result that isn't a plus code
 * ("8G4P+2X"). `null` when there is none.
 */
export function addressFrom(results: readonly GeocodeResult[]): string | null {
  const hit = results.find((r) => !r.types.includes('plus_code') && r.formatted_address.trim() !== '');
  if (!hit) return null;
  return hit.formatted_address.replace(/,\s*(ישראל|Israel)$/u, '').trim();
}

/**
 * Looks up the street address of a point with Google's Geocoder (the Geocoding API), and reports it once per point.
 * Failures (the API not enabled for the key, no address, offline) are silent: the place keeps its default name.
 */
export function useAddressOf(
  point: { readonly lat: number; readonly lng: number } | null,
  onAddress: (lat: number, lng: number, address: string) => void,
): void {
  const lib = useMapsLibrary('geocoding');
  const lat = point?.lat;
  const lng = point?.lng;
  useEffect(() => {
    if (lib === null || lat === undefined || lng === undefined) return undefined;
    let live = true;
    new lib.Geocoder()
      .geocode({ location: { lat, lng }, language: 'he' })
      .then(({ results }) => {
        const address = addressFrom(results);
        if (live && address !== null) onAddress(lat, lng, address);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [lib, lat, lng, onAddress]);
}
