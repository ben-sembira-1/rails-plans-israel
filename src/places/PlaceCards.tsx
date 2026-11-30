import { useState } from 'react';
import { MAX_COMMENT_LENGTH, type NewPlace, type PlacesStore, type SavedPlace } from './types.ts';
import { useComments } from './usePlaces.ts';

const dateFormat = new Intl.DateTimeFormat('he-IL', { dateStyle: 'medium', timeStyle: 'short' });

function errorText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

/** Longest name a place can have (firestore.rules). */
export const MAX_NAME_LENGTH = 300;

/**
 * A place that isn't saved yet: a search result, a clicked point of interest, or the user's own location (which
 * has no Google place, so no Google details, and whose name the user can edit).
 */
export function CandidateCard({
  place,
  onSave,
  onShowDetails,
  onCancel,
  onRename,
  notice,
  canSave = true,
}: {
  place: NewPlace;
  onSave: () => Promise<void>;
  /** Without it (a place with no Google place ID) there is no "Google details" button. */
  onShowDetails?: () => void;
  onCancel: () => void;
  /** Makes the name editable. */
  onRename?: (name: string) => void;
  /** A note under the name, e.g. how precise the location is. */
  notice?: string | null;
  /** `false` keeps "save" disabled (e.g. a location too approximate to save as it is). */
  canSave?: boolean;
}) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  return (
    <div className="place-card" role="group" aria-label={place.name === '' ? 'מקום חדש' : place.name}>
      {onRename ? (
        <input
          className="place-name-input"
          aria-label="שם המקום"
          value={place.name}
          maxLength={MAX_NAME_LENGTH}
          dir="auto"
          onChange={(e) => {
            onRename(e.target.value);
          }}
        />
      ) : (
        <b dir="auto">{place.name}</b>
      )}
      {place.address !== '' && place.address !== place.name && (
        <div className="muted" dir="auto">
          {place.address}
        </div>
      )}
      {notice !== undefined && notice !== null && (
        <div className="place-notice" role="note">
          {notice}
        </div>
      )}
      <div className="place-actions">
        <button
          type="button"
          className="btn primary small"
          disabled={saving || !canSave || place.name.trim() === ''}
          onClick={() => {
            setSaving(true);
            setError(null);
            onSave().catch((e: unknown) => {
              setError(errorText(e));
              setSaving(false);
            });
          }}
        >
          שמירה כמקום מעניין
        </button>
        {onShowDetails && (
          <button type="button" className="btn small" onClick={onShowDetails}>
            פרטים מגוגל
          </button>
        )}
        <button type="button" className="btn small" onClick={onCancel}>
          ביטול
        </button>
      </div>
      {error !== null && (
        <div className="admin-error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
}

/** A saved place: its comments, a form to add one, Google details and removal. */
export function SavedPlaceCard({
  store,
  place,
  onShowDetails,
}: {
  store: PlacesStore;
  place: SavedPlace;
  /** Without it (a saved location, not a Google place) there is no "Google details" button. */
  onShowDetails?: () => void;
}) {
  const comments = useComments(store, place.id);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState<string | null>(null);
  const run = (p: Promise<void>, after?: () => void) => {
    setError(null);
    p.then(after).catch((e: unknown) => {
      setError(errorText(e));
    });
  };

  return (
    <div className="place-card" role="group" aria-label={place.name}>
      <b dir="auto">{place.name}</b>
      {place.address !== '' && (
        <div className="muted" dir="auto">
          {place.address}
        </div>
      )}

      <ul className="comments" aria-label="הערות">
        {comments.items.length === 0 && <li className="muted">אין הערות עדיין.</li>}
        {comments.items.map((c) => (
          <li key={c.id}>
            <span dir="auto" className="comment-text">
              {c.text}
            </span>
            {c.createdAt && <span className="muted">{dateFormat.format(c.createdAt)}</span>}
            <button
              type="button"
              className="link-btn"
              aria-label={`מחיקת ההערה: ${c.text}`}
              onClick={() => {
                run(store.removeComment(place.id, c.id));
              }}
            >
              מחיקה
            </button>
          </li>
        ))}
      </ul>

      <form
        className="comment-form"
        onSubmit={(e) => {
          e.preventDefault();
          run(store.addComment(place.id, draft), () => {
            setDraft('');
          });
        }}
      >
        <textarea
          aria-label="הערה חדשה"
          placeholder="הוספת הערה…"
          value={draft}
          maxLength={MAX_COMMENT_LENGTH}
          rows={2}
          dir="auto"
          onChange={(e) => {
            setDraft(e.target.value);
          }}
        />
        <button type="submit" className="btn primary small" disabled={draft.trim() === ''}>
          הוספה
        </button>
      </form>

      <div className="place-actions">
        {onShowDetails && (
          <button type="button" className="btn small" onClick={onShowDetails}>
            פרטים מגוגל
          </button>
        )}
        <button
          type="button"
          className="btn danger small"
          onClick={() => {
            run(store.removePlace(place.id));
          }}
        >
          הסרת המקום
        </button>
      </div>
      {(error ?? comments.error) !== null && (
        <div className="admin-error" role="alert">
          {error ?? comments.error}
        </div>
      )}
    </div>
  );
}
