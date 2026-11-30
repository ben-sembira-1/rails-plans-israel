"""SQLite state: current listings, price history, events (new / price_change / removed / relisted)
and a log of runs. One file, so it can be carried between CI runs as a single artifact."""

from __future__ import annotations

import json
import sqlite3
import zlib
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .record import Record

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    source TEXT NOT NULL,
    id TEXT NOT NULL,
    deal TEXT,
    url TEXT,
    price INTEGER,
    rooms REAL,
    sqm REAL,
    floor INTEGER,
    city TEXT,
    neighborhood TEXT,
    street TEXT,
    house_number TEXT,
    lat REAL,
    lon REAL,
    property_type TEXT,
    seller_type TEXT,
    title TEXT,
    description TEXT,
    site_created_at TEXT,
    site_updated_at TEXT,
    images TEXT,          -- JSON list
    extra TEXT,           -- JSON object
    raw BLOB,             -- zlib-compressed JSON (personal data already removed)
    scope TEXT,
    status TEXT NOT NULL DEFAULT 'active',   -- active | removed
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    removed_at TEXT,
    times_seen INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (source, id)
);
CREATE INDEX IF NOT EXISTS listings_status ON listings (source, deal, status);
CREATE INDEX IF NOT EXISTS listings_city ON listings (city);

CREATE TABLE IF NOT EXISTS price_history (
    source TEXT NOT NULL,
    id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    price INTEGER
);
CREATE INDEX IF NOT EXISTS price_history_key ON price_history (source, id);

CREATE TABLE IF NOT EXISTS events (
    run_id INTEGER NOT NULL,
    ts TEXT NOT NULL,
    source TEXT NOT NULL,
    id TEXT NOT NULL,
    type TEXT NOT NULL,            -- new | price_change | removed | relisted
    old_price INTEGER,
    new_price INTEGER
);
CREATE INDEX IF NOT EXISTS events_run ON events (run_id);

CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT,                   -- ok | partial | failed
    summary TEXT                   -- JSON
);

CREATE TABLE IF NOT EXISTS crawls (
    run_id INTEGER NOT NULL,
    source TEXT NOT NULL,
    deal TEXT,
    scope TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    complete INTEGER NOT NULL DEFAULT 0,
    reported_total INTEGER,
    collected INTEGER,
    requests INTEGER,
    error TEXT
);
"""

FIELDS = (
    "deal", "url", "price", "rooms", "sqm", "floor", "city", "neighborhood", "street", "house_number",
    "lat", "lon", "property_type", "seller_type", "title", "description", "site_created_at",
    "site_updated_at", "images", "extra", "raw", "scope",
)
# Fields a later, poorer observation must not erase (Yad2 search results have no description;
# the description comes from a detail request made once).
STICKY = {"description", "site_created_at", "site_updated_at", "title"}


def utcnow() -> str:
    # Fixed width (always with microseconds) so timestamps compare correctly as strings.
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def _pack(value: dict | None) -> bytes | None:
    if not value:
        return None
    return zlib.compress(json.dumps(value, ensure_ascii=False, default=str).encode(), 6)


def unpack(blob: bytes | None) -> dict:
    return json.loads(zlib.decompress(blob)) if blob else {}


class Store:
    def __init__(self, path: str | Path, store_raw: bool = True):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.store_raw = store_raw
        self.run_id: int | None = None
        self.run_started: str | None = None

    # ---- runs -----------------------------------------------------------------------------
    def start_run(self) -> int:
        self.run_started = utcnow()
        cur = self.db.execute("INSERT INTO runs (started_at) VALUES (?)", (self.run_started,))
        self.db.commit()
        self.run_id = int(cur.lastrowid)
        return self.run_id

    def finish_run(self, status: str, summary: dict[str, Any]) -> None:
        self.db.execute(
            "UPDATE runs SET finished_at=?, status=?, summary=? WHERE run_id=?",
            (utcnow(), status, json.dumps(summary, ensure_ascii=False), self.run_id),
        )
        self.db.commit()

    def start_crawl(self, source: str, deal: str | None, scope: str | None) -> int:
        cur = self.db.execute(
            "INSERT INTO crawls (run_id, source, deal, scope, started_at) VALUES (?, ?, ?, ?, ?)",
            (self.run_id, source, deal, scope, utcnow()),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def finish_crawl(self, rowid: int, *, complete: bool, reported_total: int | None, collected: int,
                     requests: int, error: str | None = None) -> None:
        self.db.execute(
            "UPDATE crawls SET finished_at=?, complete=?, reported_total=?, collected=?, requests=?, error=? "
            "WHERE rowid=?",
            (utcnow(), int(complete), reported_total, collected, requests, error, rowid),
        )
        self.db.commit()

    def last_successful_crawl(self, source: str, scope: str | None = None) -> str | None:
        """Start time of the last complete crawl of ``source`` (and ``scope``), for incremental sources."""
        sql = "SELECT MAX(started_at) FROM crawls WHERE source=? AND complete=1"
        args: list[Any] = [source]
        if scope is not None:
            sql += " AND scope=?"
            args.append(scope)
        row = self.db.execute(sql, args).fetchone()
        return row[0] if row else None

    # ---- listings -------------------------------------------------------------------------
    def upsert(self, records: Iterable[Record]) -> dict[str, int]:
        """Insert or update records and log events. Returns counts per event type."""
        now = utcnow()
        counts = {"seen": 0, "new": 0, "price_change": 0, "relisted": 0}
        with self.db:
            for rec in records:
                counts["seen"] += 1
                values = self._values(rec)
                old = self.db.execute(
                    "SELECT price, status FROM listings WHERE source=? AND id=?", (rec.source, rec.id)
                ).fetchone()
                if old is None:
                    cols = ("source", "id", *FIELDS, "status", "first_seen", "last_seen")
                    self.db.execute(
                        f"INSERT INTO listings ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                        (rec.source, rec.id, *values, "active", now, now),
                    )
                    self._event(now, rec, "new", None, rec.price)
                    self._price(now, rec)
                    counts["new"] += 1
                    continue
                if old["status"] == "removed":
                    self._event(now, rec, "relisted", old["price"], rec.price)
                    counts["relisted"] += 1
                if rec.price is not None and rec.price != old["price"]:
                    if old["price"] is not None:
                        self._event(now, rec, "price_change", old["price"], rec.price)
                        counts["price_change"] += 1
                    self._price(now, rec)
                sets = ", ".join(
                    f"{f}=COALESCE(?, {f})" if f in STICKY else f"{f}=?" for f in FIELDS
                )
                self.db.execute(
                    f"UPDATE listings SET {sets}, status='active', removed_at=NULL, last_seen=?, "
                    "times_seen=times_seen+1 WHERE source=? AND id=?",
                    (*values, now, rec.source, rec.id),
                )
        return counts

    def update_details(self, source: str, id_: str, **fields: Any) -> None:
        allowed = {k: v for k, v in fields.items() if k in FIELDS and v is not None}
        if not allowed:
            return
        if "extra" in allowed:
            row = self.db.execute("SELECT extra FROM listings WHERE source=? AND id=?", (source, id_)).fetchone()
            merged = {**(json.loads(row["extra"]) if row and row["extra"] else {}), **allowed["extra"]}
            allowed["extra"] = json.dumps(merged, ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in allowed)
        with self.db:
            self.db.execute(f"UPDATE listings SET {sets} WHERE source=? AND id=?", (*allowed.values(), source, id_))

    def mark_removed(self, source: str, deal: str | None, seen_since: str,
                     scopes: Sequence[str] | None = None) -> int:
        """Listings of ``source``/``deal`` (and ``scopes``) not seen since ``seen_since`` are gone.

        Only call this after a *complete* crawl of those scopes, or a partial crawl would mark
        everything it did not reach as removed.
        """
        where = "source=? AND status='active' AND last_seen < ?"
        args: list[Any] = [source, seen_since]
        if deal is not None:
            where += " AND deal=?"
            args.append(deal)
        if scopes is not None:
            if not scopes:
                return 0
            where += f" AND scope IN ({', '.join('?' * len(scopes))})"
            args.extend(scopes)
        now = utcnow()
        with self.db:
            gone = self.db.execute(f"SELECT id, price FROM listings WHERE {where}", args).fetchall()
            for row in gone:
                self.db.execute(
                    "INSERT INTO events (run_id, ts, source, id, type, old_price) VALUES (?, ?, ?, ?, 'removed', ?)",
                    (self.run_id, now, source, row["id"], row["price"]),
                )
            self.db.execute(f"UPDATE listings SET status='removed', removed_at=? WHERE {where}", [now, *args])
        return len(gone)

    def new_ids_without_description(self, source: str, limit: int) -> list[str]:
        rows = self.db.execute(
            "SELECT l.id FROM listings l JOIN events e ON e.source=l.source AND e.id=l.id "
            "WHERE l.source=? AND e.type='new' AND l.status='active' AND l.description IS NULL "
            "ORDER BY e.ts DESC LIMIT ?",
            (source, limit),
        ).fetchall()
        return [r["id"] for r in rows]

    def counts(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT source, deal, status, COUNT(*) n FROM listings GROUP BY source, deal, status ORDER BY 1, 2, 3"
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self.db.commit()
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.close()

    # ---- helpers --------------------------------------------------------------------------
    def _values(self, rec: Record) -> tuple:
        d = rec.as_dict()
        out = []
        for f in FIELDS:
            v = d.get(f)
            if f == "images":
                v = json.dumps(v or [], ensure_ascii=False)
            elif f == "extra":
                v = json.dumps(v or {}, ensure_ascii=False, default=str)
            elif f == "raw":
                v = _pack(v) if self.store_raw else None
            out.append(v)
        return tuple(out)

    def _event(self, ts: str, rec: Record, kind: str, old: int | None, new: int | None) -> None:
        self.db.execute(
            "INSERT INTO events (run_id, ts, source, id, type, old_price, new_price) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (self.run_id, ts, rec.source, rec.id, kind, old, new),
        )

    def _price(self, ts: str, rec: Record) -> None:
        self.db.execute(
            "INSERT INTO price_history (source, id, observed_at, price) VALUES (?, ?, ?, ?)",
            (rec.source, rec.id, ts, rec.price),
        )
