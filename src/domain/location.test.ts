import {
  centerZoom,
  defaultName,
  formatAccuracy,
  helpFor,
  isDefaultName,
  isFresh,
  isInAppBrowser,
  platformOf,
  precisionNote,
  precisionOf,
  statusLine,
} from './location.ts';

const IPHONE_SAFARI =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1';
const IPHONE_CHROME =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 Mobile/15E148 Safari/604.1';
const IPAD_DESKTOP =
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15';
const ANDROID_CHROME =
  'Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';
const ANDROID_INSTAGRAM =
  'Mozilla/5.0 (Linux; Android 14; SM-S918B Build/UP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.0.0 Mobile Safari/537.36 Instagram 357.0.0.0';
const DESKTOP_CHROME =
  'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

const device = (userAgent: string, maxTouchPoints = 0) => ({ userAgent, maxTouchPoints });

describe('platformOf', () => {
  it('tells iPhones, iPads (even as a "Mac"), Android and the rest apart', () => {
    expect(platformOf(device(IPHONE_SAFARI, 5))).toBe('ios');
    expect(platformOf(device(IPHONE_CHROME, 5))).toBe('ios');
    expect(platformOf(device(IPAD_DESKTOP, 5))).toBe('ios');
    expect(platformOf(device(IPAD_DESKTOP, 0))).toBe('other');
    expect(platformOf(device(ANDROID_CHROME, 5))).toBe('android');
    expect(platformOf(device(DESKTOP_CHROME))).toBe('other');
  });

  it('recognizes in-app browsers', () => {
    expect(isInAppBrowser(ANDROID_INSTAGRAM)).toBe(true);
    expect(isInAppBrowser(ANDROID_CHROME)).toBe(false);
    expect(isInAppBrowser(IPHONE_SAFARI)).toBe(false);
  });
});

describe('precision', () => {
  it('grades readings: precise, rough, approximate', () => {
    expect(precisionOf(12)).toBe('good');
    expect(precisionOf(50)).toBe('good');
    expect(precisionOf(120)).toBe('rough');
    expect(precisionOf(3000)).toBe('coarse');
  });

  it('formats the accuracy in meters, then kilometers', () => {
    expect(formatAccuracy(0.4)).toBe('±1 מ׳');
    expect(formatAccuracy(12.4)).toBe('±12 מ׳');
    expect(formatAccuracy(154)).toBe('±150 מ׳');
    expect(formatAccuracy(3240)).toBe('±3.2 ק״מ');
  });

  it('zooms closer the more precise the reading is', () => {
    expect(centerZoom(10)).toBe(17);
    expect(centerZoom(150)).toBe(16);
    expect(centerZoom(800)).toBe(14);
    expect(centerZoom(5000)).toBe(12);
  });

  it('knows a fresh reading from an old one', () => {
    const fix = { lat: 32, lng: 34.8, accuracy: 10, at: 1_000_000 };
    expect(isFresh(fix, 1_000_000 + 29_000)).toBe(true);
    expect(isFresh(fix, 1_000_000 + 31_000)).toBe(false);
  });

  it('asks to move the pin when the location is rough, and requires it when it is approximate', () => {
    expect(precisionNote(12, false, device(IPHONE_SAFARI, 5))).toBeNull();
    expect(precisionNote(120, false, device(IPHONE_SAFARI, 5))).toMatch(/לא מדויק \(±120 מ׳\)/);
    expect(precisionNote(3000, false, device(IPHONE_SAFARI, 5))).toMatch(/״מיקום מדויק״/);
    expect(precisionNote(3000, false, device(ANDROID_CHROME, 5))).toMatch(/״שימוש במיקום מדויק״/);
    expect(precisionNote(3000, true, device(ANDROID_CHROME, 5))).toBe('הסיכה הוזזה ידנית.');
  });
});

describe('help', () => {
  it('gives the iOS steps for a denied location, for Safari and for other iOS browsers', () => {
    const safari = helpFor('denied', device(IPHONE_SAFARI, 5));
    expect(safari.title).toBe('הגישה למיקום חסומה');
    expect(safari.steps.join(' ')).toMatch(/שירותי מיקום/);
    expect(safari.steps.join(' ')).toMatch(/אתרי Safari/);
    expect(safari.steps.join(' ')).toMatch(/aA/);
    const chrome = helpFor('denied', device(IPHONE_CHROME, 5));
    expect(chrome.steps.join(' ')).toMatch(/תחת Chrome/);
  });

  it('gives the Android steps: the site, the app permission and the device switch', () => {
    const steps = helpFor('denied', device(ANDROID_CHROME, 5)).steps.join(' ');
    expect(steps).toMatch(/הרשאות ← מיקום/);
    expect(steps).toMatch(/אפליקציות ← Chrome/);
    expect(steps).toMatch(/המיקום מופעל בטלפון/);
  });

  it('suggests opening the site in a browser from an in-app browser', () => {
    expect(helpFor('unsupported', device(ANDROID_INSTAGRAM, 5)).steps.join(' ')).toMatch(/פתיחה ב־Chrome/);
  });

  it('explains https for an insecure page', () => {
    expect(helpFor('insecure', device(DESKTOP_CHROME)).steps.join(' ')).toMatch(/npm run dev:https/);
  });

  it('has a short status for the layers picker', () => {
    expect(statusLine({ kind: 'off' })).toBe('כבוי');
    expect(statusLine({ kind: 'locating' })).toBe('מאתר…');
    const fix = { lat: 32, lng: 34.8, accuracy: 8, at: 0 };
    expect(statusLine({ kind: 'tracking', fix, stale: false })).toBe('±8 מ׳');
    expect(statusLine({ kind: 'tracking', fix, stale: true })).toBe('±8 מ׳ · לא עודכן לאחרונה');
    expect(statusLine({ kind: 'error', error: 'timeout' })).toBe('קבלת המיקום לוקחת יותר מדי זמן');
  });
});

describe('names', () => {
  it('names a saved location by its date, and recognizes that name', () => {
    const name = defaultName(new Date(2026, 10, 30, 9, 15));
    expect(name).toMatch(/^מיקום שמור, /);
    expect(isDefaultName(name)).toBe(true);
    expect(isDefaultName('הבית')).toBe(false);
  });
});
