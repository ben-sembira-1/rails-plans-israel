/**
 * Live location, as plain logic: its states, how precise a reading is, and what to tell the user when location
 * doesn't work, per platform (iOS and Android each have their own switches; see docs/LIVE_LOCATION.md).
 */

/** One position reading. `at` is a `Date.now()` timestamp. */
export interface Fix {
  readonly lat: number;
  readonly lng: number;
  /** Radius of the 95% confidence circle, in meters. */
  readonly accuracy: number;
  readonly at: number;
}

/**
 * Why there is no location:
 * - `denied`: the user, the browser or the system (iOS Location Services, Android app permission) refused;
 * - `unavailable`: the device couldn't get a position (location turned off on the device, no signal);
 * - `timeout`: no position in time;
 * - `unsupported`: the browser has no Geolocation API (or an in-app browser removed it);
 * - `insecure`: the page isn't served over HTTPS (or localhost), so browsers block location.
 */
export type GeoError = 'denied' | 'unavailable' | 'timeout' | 'unsupported' | 'insecure';

export type LocationState =
  | { readonly kind: 'off' }
  | { readonly kind: 'locating' }
  /** `stale`: no new reading for a while (e.g. indoors, or the phone was locked). */
  | { readonly kind: 'tracking'; readonly fix: Fix; readonly stale: boolean }
  | { readonly kind: 'error'; readonly error: GeoError };

/** A reading older than this is shown as stale. */
export const STALE_MS = 60_000;
/** Saving a place uses the last reading if it is newer than this; otherwise it asks for a new one. */
export const FRESH_MS = 30_000;
/** Above this the reading is rough: the place card suggests moving the pin. */
export const ROUGH_M = 50;
/** Above this (approximate location) the pin has to be moved before saving. */
export const COARSE_M = 500;

export type Precision = 'good' | 'rough' | 'coarse';

export function precisionOf(accuracy: number): Precision {
  if (accuracy <= ROUGH_M) return 'good';
  if (accuracy <= COARSE_M) return 'rough';
  return 'coarse';
}

export function isFresh(fix: Fix, now: number, maxAge = FRESH_MS): boolean {
  return now - fix.at <= maxAge;
}

/** "±12 מ׳", "±150 מ׳", "±3.2 ק״מ". */
export function formatAccuracy(meters: number): string {
  if (meters < 1000) {
    const m = meters < 100 ? Math.max(1, Math.round(meters)) : Math.round(meters / 10) * 10;
    return `±${String(m)} מ׳`;
  }
  return `±${(meters / 1000).toFixed(1)} ק״מ`;
}

/** How close to zoom when centering on a reading: closer the more precise it is. */
export function centerZoom(accuracy: number): number {
  if (accuracy <= ROUGH_M) return 17;
  if (accuracy <= 200) return 16;
  if (accuracy <= 1000) return 14;
  return 12;
}

const nameFormat = new Intl.DateTimeFormat('he-IL', { dateStyle: 'medium', timeStyle: 'short' });

const DEFAULT_NAME = 'מיקום שמור, ';

/** The name of a saved location when Google has no address for it. */
export function defaultName(date: Date): string {
  return `${DEFAULT_NAME}${nameFormat.format(date)}`;
}

/** Whether a name is still the one `defaultName` gave (so a found address may replace it). */
export function isDefaultName(name: string): boolean {
  return name.startsWith(DEFAULT_NAME);
}

export type Platform = 'ios' | 'android' | 'other';

export interface Device {
  readonly userAgent: string;
  readonly maxTouchPoints: number;
}

export function platformOf({ userAgent, maxTouchPoints }: Device): Platform {
  if (['iPhone', 'iPad', 'iPod'].some((d) => userAgent.includes(d))) return 'ios';
  // iPadOS asks for desktop sites by default and then says it is a Mac; only the touch screen gives it away.
  if (userAgent.includes('Macintosh') && maxTouchPoints > 1) return 'ios';
  if (userAgent.includes('Android')) return 'android';
  return 'other';
}

/** In-app browsers (Facebook, Instagram, TikTok, Android web views, …), where location often doesn't work. */
export function isInAppBrowser(userAgent: string): boolean {
  return /FBAN|FBAV|FB_IAB|Instagram|Line\/|TikTok|musical_ly|Snapchat|Twitter|; wv\)/.test(userAgent);
}

/** The iOS app that has its own Location Services switch: Safari for Safari, the app itself for the others. */
function iosApp(userAgent: string): string {
  if (userAgent.includes('CriOS')) return 'Chrome';
  if (userAgent.includes('FxiOS')) return 'Firefox';
  if (userAgent.includes('EdgiOS')) return 'Edge';
  return 'אתרי Safari (Safari Websites)';
}

export interface Help {
  readonly title: string;
  readonly steps: readonly string[];
}

/** A short status for the layers picker. */
export function statusLine(state: LocationState): string {
  switch (state.kind) {
    case 'off':
      return 'כבוי';
    case 'locating':
      return 'מאתר…';
    case 'tracking':
      return state.stale
        ? `${formatAccuracy(state.fix.accuracy)} · לא עודכן לאחרונה`
        : formatAccuracy(state.fix.accuracy);
    case 'error':
      return ERROR_TITLE[state.error];
  }
}

export const ERROR_TITLE: Readonly<Record<GeoError, string>> = {
  denied: 'הגישה למיקום חסומה',
  unavailable: 'לא הצלחנו לקבל מיקום',
  timeout: 'קבלת המיקום לוקחת יותר מדי זמן',
  unsupported: 'הדפדפן הזה לא מאפשר מיקום',
  insecure: 'מיקום עובד רק בכתובת מאובטחת',
};

function deniedSteps(platform: Platform, userAgent: string): readonly string[] {
  if (platform === 'ios') {
    const app = iosApp(userAgent);
    return [
      `בהגדרות של האייפון: פרטיות ואבטחה ← שירותי מיקום: ודאו ששירותי המיקום מופעלים, ותחת ${app} בחרו ״בזמן השימוש ביישום״ והפעילו ״מיקום מדויק״.`,
      app.startsWith('אתרי Safari')
        ? 'ב־Safari: הקישו על סמל הדף (aA) שליד הכתובת ← הגדרות אתר ← מיקום ← אישור.'
        : `ב־${app}: אפשרו מיקום לאתר בהגדרות האתר, אם נשאלתם וסירבתם.`,
      'חזרו לכאן ונסו שוב.',
    ];
  }
  if (platform === 'android') {
    return [
      'ב־Chrome: הקישו על הסמל שמשמאל לכתובת ← הרשאות ← מיקום ← לאפשר.',
      'בהגדרות הטלפון: אפליקציות ← Chrome (או הדפדפן שלכם) ← הרשאות ← מיקום ← ״לאפשר רק בזמן השימוש באפליקציה״, והפעילו ״שימוש במיקום מדויק״.',
      'ודאו שהמיקום מופעל בטלפון (בהגדרות המהירות), ונסו שוב.',
    ];
  }
  return [
    'לחצו על הסמל שמשמאל לכתובת האתר ← מיקום ← לאפשר.',
    'אם זה לא עוזר, אפשרו לדפדפן גישה למיקום בהגדרות הפרטיות של המחשב, ונסו שוב.',
  ];
}

function unavailableSteps(platform: Platform): readonly string[] {
  if (platform === 'ios') {
    return [
      'ודאו ששירותי המיקום מופעלים: הגדרות ← פרטיות ואבטחה ← שירותי מיקום.',
      'בתוך מבנה הקליטה חלשה: נסו ליד חלון או בחוץ, ונסו שוב.',
    ];
  }
  if (platform === 'android') {
    return [
      'הפעילו את המיקום בטלפון: החליקו מלמעלה ובחרו ״מיקום״.',
      'בתוך מבנה הקליטה חלשה: נסו ליד חלון או בחוץ, ונסו שוב.',
    ];
  }
  return ['ודאו ששירותי המיקום של המחשב מופעלים, ונסו שוב.'];
}

/** What to tell the user when location fails, with the steps for their platform. */
export function helpFor(error: GeoError, device: Device): Help {
  const platform = platformOf(device);
  const title = ERROR_TITLE[error];
  switch (error) {
    case 'denied':
      return { title, steps: deniedSteps(platform, device.userAgent) };
    case 'unavailable':
      return { title, steps: unavailableSteps(platform) };
    case 'timeout':
      return {
        title,
        steps: [
          'בתוך מבנה הקליטה חלשה: נסו ליד חלון או בחוץ.',
          platform === 'ios'
            ? 'ודאו ש״מיקום מדויק״ מופעל: הגדרות ← פרטיות ואבטחה ← שירותי מיקום ← הדפדפן.'
            : 'ודאו שהמיקום מופעל במכשיר, ונסו שוב.',
        ],
      };
    case 'unsupported':
      return {
        title,
        steps: isInAppBrowser(device.userAgent)
          ? [
              'נראה שהאתר נפתח בתוך אפליקציה (למשל מקישור ששותף).',
              `פתחו אותו בדפדפן: בתפריט של האפליקציה בחרו ״פתיחה ב־${platform === 'ios' ? 'Safari' : 'Chrome'}״ או ״פתיחה בדפדפן״.`,
            ]
          : ['נסו דפדפן עדכני: Safari, Chrome, Firefox או Edge.'],
      };
    case 'insecure':
      return {
        title,
        steps: [
          'הדפדפנים מאפשרים מיקום רק באתר שנפתח ב־https.',
          'בפיתוח מקומי: npm run dev:cert ואז npm run dev:https (ראו docs/LIVE_LOCATION.md).',
        ],
      };
  }
}

/** A note for the place card, by how precise the location is; `null` when it is precise. */
export function precisionNote(accuracy: number, moved: boolean, device: Device): string | null {
  if (moved) return 'הסיכה הוזזה ידנית.';
  const precision = precisionOf(accuracy);
  if (precision === 'good') return null;
  if (precision === 'rough') {
    return `המיקום לא מדויק (${formatAccuracy(accuracy)}). אפשר לגרור את הסיכה למקום הנכון.`;
  }
  const platform = platformOf(device);
  const precise =
    platform === 'ios'
      ? 'הפעילו ״מיקום מדויק״ בהגדרות ← פרטיות ואבטחה ← שירותי מיקום ← הדפדפן'
      : platform === 'android'
        ? 'הפעילו ״שימוש במיקום מדויק״ בהרשאות המיקום של הדפדפן'
        : 'אפשרו מיקום מדויק בדפדפן';
  return `המיקום משוער מאוד (${formatAccuracy(accuracy)}). גררו את הסיכה למקום הנכון כדי לשמור, או ${precise}.`;
}
