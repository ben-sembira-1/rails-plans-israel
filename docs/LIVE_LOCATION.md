# My location

The map can show the user's own position, live, and save it as a place of interest. Browsers, and iOS and Android
on top of them, guard location closely, so most of this feature is about asking at the right moment, explaining a
refusal, and never keeping or sending the position.

## What the user sees

- **"My location" button** (המיקום שלי): a Google map control next to the zoom buttons. A tap turns location on (the
  browser's permission prompt appears then, after the tap) and centers the map on the position; another tap centers
  again. While it waits for the first reading the icon blinks; when location fails the button gets a dot and a
  **help card** opens above it, with the steps for the user's platform and a retry button.
- **The dot**: ink with a white ring (not Google's blue: blue is the M1 line on this map), inside a faint circle as
  wide as the reading's accuracy. It pulses gently (not with reduced motion) and turns gray when no new reading
  came for a minute (indoors, or after the phone was locked). It shows the position now, whatever time the
  timeline is on.
- **Layers picker**: a **מיקום** section with a "המיקום שלי" switch, the accuracy (or the error, with a link to the
  help card) and a privacy line. Turning it off hides the dot **and stops watching**. It doesn't count as a hidden
  layer (the dot on the layers button), since location is off until the user turns it on.
- **Saving the spot**: where places are available (signed in and approved; in memory locally), a tap on the dot
  opens the place card for it: an editable name (the street address from Google's Geocoder, or "מיקום שמור" with
  the date when there is none), the precision, and "save". The pin can be **dragged** to correct the spot.
  - above ±50 m the card says the location isn't precise and suggests dragging the pin;
  - above ±500 m (approximate location: iOS "Precise Location" off, or Android set to approximate) saving needs a
    drag first, and the card says how to turn precise location on;
  - the card uses the last reading if it is under 30 s old, otherwise it asks for a fresh one.

  A saved spot has no Google place (`googlePlaceId: ''`, which `firestore.rules` already allows), so its cards
  have no "Google details" button.

## Privacy

- The position is used only in the browser. It is never sent anywhere, logged, or put in the address or a copied
  link, unless the user **saves it as a place**: then it goes to their own `users/{uid}/places`, which only they can
  read (as with any saved place).
- Only the on/off choice is stored (`localStorage`). On the next visit location resumes by itself only if the
  user had it on **and** the Permissions API says it is already granted; otherwise it waits for a tap, so Safari
  (which forgets the permission) never prompts unasked.
- The About dialog says this in a paragraph.

## Platform rules it follows

| Rule                                                                                              | Where                | What the app does                                                      |
| ------------------------------------------------------------------------------------------------- | -------------------- | ---------------------------------------------------------------------- |
| Location works only on HTTPS pages (or `localhost`)                                               | all browsers         | `insecure` error with the dev steps; GitHub Pages is HTTPS             |
| Ask only after a user action; sites that prompt on load get a quieter prompt and are auto-blocked | Chrome, Safari       | asks only from the button or the switch                                |
| After a refusal the page can't ask again                                                          | all                  | help card with the steps to allow it in the browser and the system     |
| Location Services and the browser's own switch ("Safari Websites", or Chrome) in iOS Settings     | iOS (every browser)  | denied → the iOS steps, naming the right app                           |
| "Precise Location" off gives readings kilometers wide                                             | iOS, Android         | the circle shows it; saving needs the pin moved                        |
| Site permission, the browser app's permission (precise or approximate) and the device's location  | Android              | denied / unavailable → the three switches                              |
| No positions for hidden pages; iOS stops at once when the screen locks                            | all                  | pauses while hidden, resumes when shown; the dot turns gray when stale |
| iPadOS says it is a Mac                                                                           | iPad                 | detected by its touch screen                                           |
| In-app browsers (Instagram, Facebook, TikTok, Android web views) may have no location             | apps that open links | suggests opening the site in Safari or Chrome                          |

The help texts live in [`src/domain/location.ts`](../src/domain/location.ts) (`helpFor`), with tests per platform.

## Code

- [`src/location/geolocation.ts`](../src/location/geolocation.ts): the browser's Geolocation and Permissions APIs
  behind a small `Geolocator` interface (tests pass a fake through `App`'s `geolocator` prop).
- [`src/domain/location.ts`](../src/domain/location.ts): states, precision, help texts, platform detection.
- [`src/location/useLiveLocation.ts`](../src/location/useLiveLocation.ts): watching (`watchPosition`, a reading
  every 10 s at most, 20 s timeout), pausing while hidden, stale readings, the remembered choice.
- [`src/location/LocationLayer.tsx`](../src/location/LocationLayer.tsx) (dot and circle) and
  [`src/location/LocateControl.tsx`](../src/location/LocateControl.tsx) (button and help card); the layers row is
  in [`LayersControl.tsx`](../src/components/LayersControl.tsx).
- [`src/places/geocode.ts`](../src/places/geocode.ts): the street address of a saved spot.

## Setup (owner)

- **Geocoding API**, for the address of a saved spot: enable it in the Google Cloud project and add it to the
  site key's API restrictions ([GOOGLE_MAPS.md](GOOGLE_MAPS.md)). Without it, saved spots get the "מיקום שמור" name.

## Testing on a real phone

Location needs HTTPS, and a phone reaches the dev server on its network address, which plain `npm run dev` serves
over HTTP. So:

1. `npm run dev:cert` ([`scripts/dev-cert.sh`](../scripts/dev-cert.sh)) creates a local certificate authority and
   a certificate for `localhost`, `<computer>.local` and this computer's private IP addresses, in the git-ignored
   `.certs/` (never commit it; gitleaks would block the keys anyway). The authority is name-constrained to local
   names and private addresses, so it can't vouch for any real site. Run it again when the IP address changes.
2. Trust the authority on the phone once, with `.certs/dev-ca.crt` (AirDrop, email or cable):
   - **iPhone**: open the file → Settings → "Profile Downloaded" → Install; then Settings → General → About →
     Certificate Trust Settings → full trust for "rails-plans-israel local development CA".
   - **Android**: Settings → Security → Encryption & credentials → Install a certificate → CA certificate. Chrome
     trusts certificates installed this way.

   Clicking through a certificate warning instead isn't enough: browsers don't reliably treat such a page as
   secure, so location may stay blocked.

3. `npm run dev:https` (or `npm run build` then `npm run preview:https`) and open
   `https://<the address it prints>:5173/rails-plans-israel/` on the phone.
4. The local Google Maps key must allow `https://<that address>:5173/*` (website restrictions). Use a separate
   local key rather than the site's.
5. Leave the Firebase settings out of `.env.local` for this: places are then kept in memory and no sign-in is
   needed (Google sign-in doesn't accept an IP address as an origin).
6. Remove the profile / certificate from the phone when done. Inspect with Safari's Web Inspector (iPhone) or
   `chrome://inspect` (Android).

Checklist: iPhone with Safari and with Chrome; Android with Chrome and Samsung Internet; permission granted,
refused, and Location Services / device location off; Precise Location off; locking the phone and coming back;
saving a spot and dragging its pin; a link opened from WhatsApp or Instagram.

The regression ([REGRESSION.md](REGRESSION.md)) covers the dot, the layers row, the refused case and the save card
in Chromium, with a fixed position; it can't show iOS or Android's own prompts.
