"""Command line: ``python -m ilre run`` (the CI job), ``python -m ilre stats``."""

from __future__ import annotations

import argparse
import logging
import os
import time
from typing import Any

from . import config as config_mod
from .export import export, markdown_summary
from .sources import SourceReport
from .store import Store

log = logging.getLogger("ilre")
ALL_SOURCES = ("yad2", "madlan", "facebook")


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def cmd_run(args: argparse.Namespace) -> int:
    cfg = config_mod.load(args.config)
    if args.max_pages is not None:
        cfg["yad2"]["max_pages"] = args.max_pages
        cfg["madlan"]["max_listings"] = args.max_pages * 1000
    sources = _csv(args.sources)
    unknown = set(sources) - set(ALL_SOURCES)
    if unknown:
        raise SystemExit(f"unknown source(s): {', '.join(sorted(unknown))}")
    deals = ["sale" if d in ("buy", "forsale") else d for d in _csv(args.deals)]
    regions = [int(r) for r in _csv(args.yad2_regions)] if args.yad2_regions else None

    store = Store(args.db, store_raw=cfg["store_raw"])
    run_id = store.start_run()
    t0 = time.monotonic()
    log.info("run %d: sources=%s deals=%s proxy=%s fallbacks=%d", run_id, sources, deals,
             "yes" if cfg["network"]["proxy"] else "direct", len(cfg["network"]["fallback_proxies"]))
    reports: list[SourceReport] = []
    for name in sources:
        if not cfg[name].get("enabled", True):
            continue
        try:
            if name == "yad2":
                from .sources.yad2 import Yad2Source
                reports.append(Yad2Source(cfg).run(store, deals, regions))
            elif name == "madlan":
                from .sources.madlan import MadlanSource
                reports.append(MadlanSource(cfg).run(store, deals))
            else:
                from .sources.facebook import FacebookSource
                reports.append(FacebookSource(cfg).run(store, deals))
        except Exception as exc:  # one broken source must not lose the others' data
            log.exception("%s failed", name)
            reports.append(SourceReport(name, ok=False, errors=[f"{type(exc).__name__}: {exc}"]))

    ok = [r for r in reports if r.ok and not r.incomplete]
    status = "ok" if len(ok) == len(reports) else ("failed" if not any(r.counts.get("seen") for r in reports)
                                                   else "partial")
    summary: dict[str, Any] = {
        "run_id": run_id,
        "status": status,
        "started_at": store.run_started,
        "duration_min": round((time.monotonic() - t0) / 60, 1),
        "sources": [r.as_dict() for r in reports],
        "totals": store.counts(),
    }
    store.finish_run(status, summary)
    files = export(store, args.out, summary)
    store.close()
    text = markdown_summary(summary)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text)
    log.info("exports: %s", files)
    # Exit 0 on partial runs so CI still saves the state; exit 1 only when nothing worked.
    return 1 if status == "failed" else 0


def cmd_stats(args: argparse.Namespace) -> int:
    store = Store(args.db)
    for row in store.counts():
        print(f"{row['source']:22} {row['deal'] or '-':5} {row['status']:8} {row['n']:>8}")
    for row in store.db.execute("SELECT run_id, started_at, status, finished_at FROM runs ORDER BY run_id DESC LIMIT 10"):
        print(dict(row))
    store.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ilre", description=__doc__)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="crawl and update the state database")
    run.add_argument("--config", default="config.yaml")
    run.add_argument("--db", default="state/listings.db")
    run.add_argument("--out", default="out")
    run.add_argument("--sources", default=",".join(ALL_SOURCES))
    run.add_argument("--deals", default="rent,sale")
    run.add_argument("--yad2-regions", default="", help="comma separated region ids (default: all)")
    run.add_argument("--max-pages", type=int, default=None,
                     help="smoke test: limit Yad2 pages per query (and Madlan to N*1000 listings)")
    run.set_defaults(func=cmd_run)

    stats = sub.add_parser("stats", help="what is in the state database")
    stats.add_argument("--db", default="state/listings.db")
    stats.set_defaults(func=cmd_stats)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    return args.func(args)
