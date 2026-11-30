"""Exports for people (CSV) next to the SQLite state."""

from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path
from typing import Any

from .store import Store

COLUMNS = (
    "source", "id", "deal", "status", "url", "price", "rooms", "sqm", "floor", "city", "neighborhood",
    "street", "house_number", "lat", "lon", "property_type", "seller_type", "title", "site_created_at",
    "site_updated_at", "first_seen", "last_seen", "removed_at", "times_seen", "description",
)


def _write(path: Path, header: tuple[str, ...] | list[str], rows: Any) -> int:
    n = 0
    with gzip.open(path, "wt", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for row in rows:
            writer.writerow([row[c] for c in header])
            n += 1
    return n


def export(store: Store, out_dir: str | Path, run_summary: dict[str, Any]) -> dict[str, int]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    db = store.db
    written = {
        "listings_active.csv.gz": _write(
            out / "listings_active.csv.gz", COLUMNS,
            db.execute(f"SELECT {', '.join(COLUMNS)} FROM listings WHERE status='active' ORDER BY source, city, id"),
        ),
        "events_this_run.csv.gz": _write(
            out / "events_this_run.csv.gz",
            ["ts", "source", "id", "type", "old_price", "new_price", "deal", "city", "url"],
            db.execute(
                "SELECT e.ts, e.source, e.id, e.type, e.old_price, e.new_price, l.deal, l.city, l.url "
                "FROM events e LEFT JOIN listings l ON l.source=e.source AND l.id=e.id WHERE e.run_id=? "
                "ORDER BY e.type, e.source", (store.run_id,),
            ),
        ),
    }
    (out / "summary.json").write_text(json.dumps(run_summary, ensure_ascii=False, indent=2), "utf-8")
    return written


def markdown_summary(summary: dict[str, Any]) -> str:
    lines = [f"## Harvest run {summary['run_id']} — {summary['status']}", "",
             "| source | seen | new | price changes | relisted | removed | requests | incomplete |",
             "|---|---|---|---|---|---|---|---|"]
    for rep in summary["sources"]:
        c = rep["counts"]
        lines.append(
            f"| {rep['source']} | {c.get('seen', 0)} | {c.get('new', 0)} | {c.get('price_change', 0)} | "
            f"{c.get('relisted', 0)} | {rep['removed']} | {rep['requests']} | {', '.join(rep['incomplete']) or '-'} |"
        )
    lines += ["", "**Stored listings**", "", "| source | deal | status | n |", "|---|---|---|---|"]
    lines += [f"| {r['source']} | {r['deal']} | {r['status']} | {r['n']} |" for r in summary["totals"]]
    problems = [f"- {rep['source']}: {e}" for rep in summary["sources"] for e in rep["errors"]]
    notes = [f"- {rep['source']}: {n}" for rep in summary["sources"] for n in rep["notes"]]
    if problems:
        lines += ["", "**Errors**", "", *problems]
    if notes:
        lines += ["", "**Notes**", "", *notes]
    lines += ["", f"Duration: {summary['duration_min']} min"]
    return "\n".join(lines) + "\n"
