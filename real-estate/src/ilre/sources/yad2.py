"""Yad2: the whole country, region by region, through the JSON API the site uses (gw.yad2.co.il).

Anti-bot: Yad2 sits behind Radware Bot Manager. israel_scraping handles it (Chrome TLS fingerprint
via curl_cffi, the site's own headers, a new session every 300 requests, detection of the four
refusal shapes, waiting out blocks, and switching to fallback proxies).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from israel_scraping import BlockedError, ListingsError, Yad2
from israel_scraping.locations import all_cities, regions
from israel_scraping.models import dig

from ..config import client_options
from ..record import Record
from ..store import Store
from . import SourceReport

log = logging.getLogger("ilre.yad2")


def to_record(listing: Any, scope: str | None) -> Record:
    raw = listing.raw or {}
    return Record(
        source="yad2",
        id=listing.id,
        url=listing.url,
        deal=listing.deal,
        price=listing.price,
        rooms=listing.rooms,
        sqm=listing.square_meters,
        floor=listing.floor if isinstance(listing.floor, int) else None,
        city=listing.city,
        neighborhood=listing.neighborhood,
        street=listing.street,
        house_number=listing.house_number,
        lat=listing.lat,
        lon=listing.lon,
        property_type=listing.property_type,
        seller_type=listing.ad_type,
        images=list(listing.images or []),
        extra={
            "city_id": listing.city_id,
            "neighborhood_id": listing.neighborhood_id,
            "tags": listing.tags,
            "agency_name": listing.agency_name,
            "cover_image": listing.cover_image,
            "price_before": raw.get("priceBeforeTag"),
            "region_id": dig(raw, "address", "region", "id"),
        },
        raw=raw,
        scope=scope,
    )


class Yad2Source:
    name = "yad2"

    def __init__(self, cfg: dict[str, Any], client: Any | None = None):
        self.cfg = cfg["yad2"]
        self.client = client or Yad2(**client_options(cfg, "yad2"))
        self.requests = 0

    # -- one query, all its pages ------------------------------------------------------------
    def _crawl_query(self, deal: str, emit: Callable[[list[Any]], None], seen: set[str],
                     **params: Any) -> tuple[int | None, int, bool]:
        """Read every page of one search. Returns (reported total, new unique tokens, reached end)."""
        page, total, got = 1, None, 0
        max_pages = self.cfg.get("max_pages")
        while True:
            result = self.client.realestate.search(deal, page=page, **params)
            self.requests += 1
            if total is None:
                total = result.total
            fresh = [x for x in result.items if x.id not in seen]
            seen.update(x.id for x in fresh)
            got += len(fresh)
            if fresh:
                emit(fresh)
            last = result.total_pages or 0
            if not result.items and page < last:
                log.warning("yad2 %s %s: empty page %d of %d, stopping this query", deal, params, page, last)
                return total, got, False
            if page >= last:
                return total, got, True
            if max_pages and page >= max_pages:
                return total, got, False
            page += 1

    def _areas(self, region: int) -> list[int]:
        return sorted({c.area_id for c in all_cities() if c.region_id == region and c.area_id})

    # -- whole run ------------------------------------------------------------------------------
    def run(self, store: Store, deals: list[str], only_regions: list[int] | None = None) -> SourceReport:
        report = SourceReport(self.name)
        region_names = regions()
        wanted_regions = only_regions or [int(r) for r in self.cfg["regions"]]
        threshold = float(self.cfg["completeness"])
        blocked = False
        for deal in [d for d in deals if d in self.cfg["deals"]]:
            started = store.run_started or ""
            complete_scopes: list[str] = []
            for region in wanted_regions:
                if blocked:
                    report.incomplete.append(f"{deal}/region:{region}")
                    continue
                scope = f"region:{region}"
                crawl = store.start_crawl(self.name, deal, scope)
                before = self.requests
                seen: set[str] = set()

                def emit(items: list[Any], _scope: str = scope) -> None:
                    report.add(store.upsert(to_record(x, _scope) for x in items))

                error = None
                total, complete = None, False
                try:
                    total, _got, reached_end = self._crawl_query(deal, emit, seen, region=region)
                    complete = reached_end and (not total or len(seen) >= threshold * total)
                    if reached_end and not complete:
                        # Fewer listings than announced: a page cap or a shifting order. Re-read the
                        # region area by area; known tokens are skipped, missing ones get added.
                        log.warning("yad2 %s region %s: %d of %d, re-reading by area", deal, region, len(seen), total)
                        for area in self._areas(region):
                            self._crawl_query(deal, emit, seen, region=region, area=area)
                        complete = len(seen) >= threshold * total
                except BlockedError as exc:
                    error, blocked = f"blocked: {exc}", True
                    report.errors.append(f"{deal}/region:{region}: {error}")
                except ListingsError as exc:
                    error = str(exc)
                    report.errors.append(f"{deal}/region:{region}: {error}")
                store.finish_crawl(crawl, complete=complete, reported_total=total, collected=len(seen),
                                   requests=self.requests - before, error=error)
                log.info("yad2 %s %-30s %6d / %s listings, %d requests%s", deal,
                         region_names.get(region, region), len(seen), total, self.requests - before,
                         "" if complete else "  (INCOMPLETE)")
                if complete:
                    complete_scopes.append(scope)
                else:
                    report.incomplete.append(f"{deal}/{scope}")
            if started:
                report.removed += store.mark_removed(self.name, deal, started, complete_scopes)

        if not blocked:
            self._details(store, report)
        report.requests = self.requests
        report.ok = not report.errors
        return report

    def _details(self, store: Store, report: SourceReport) -> None:
        """Description and dates for new listings (one request each, capped per run)."""
        limit = int(self.cfg.get("details_for_new") or 0)
        if limit <= 0:
            return
        done = 0
        for token in store.new_ids_without_description(self.name, limit):
            try:
                detail = self.client.realestate.get(token)
                self.requests += 1
            except BlockedError as exc:
                report.notes.append(f"details stopped after {done}: {exc}")
                return
            except ListingsError as exc:  # listing gone meanwhile, etc.
                log.info("yad2 detail %s: %s", token, exc)
                continue
            store.update_details(
                self.name, token,
                description=detail.description,
                site_created_at=detail.created_at,
                site_updated_at=detail.updated_at,
                extra={"features": detail.features},
            )
            done += 1
        report.notes.append(f"details fetched for {done} new listings")
