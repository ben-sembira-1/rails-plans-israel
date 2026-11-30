"""Madlan: the whole country through its GraphQL API (POST /api2), up to 1,000 listings per request.

Anti-bot: the website is behind Cloudflare + PerimeterX, but the API answers plain HTTP clients
that send the site's own headers (x-source: web, x-requested-with). Cloudflare only rate-limits
bursts (~370 requests in 10 s); a whole-country crawl is ~50 requests. israel_scraping handles it.
"""

from __future__ import annotations

import logging
from typing import Any

from israel_scraping import BlockedError, ListingsError, Madlan
from israel_scraping.madlan import OVERLAP, STEP

from ..config import client_options
from ..record import Record
from ..store import Store
from . import SourceReport

log = logging.getLogger("ilre.madlan")


def to_record(listing: Any) -> Record:
    raw = listing.raw or {}
    return Record(
        source="madlan",
        id=listing.id,
        url=listing.url,
        deal=listing.deal,
        price=listing.price,
        rooms=listing.rooms,
        sqm=listing.square_meters,
        floor=listing.floor,
        city=listing.city,
        neighborhood=listing.neighborhood,
        street=listing.street,
        house_number=listing.house_number,
        lat=listing.lat,
        lon=listing.lon,
        description=listing.description,
        site_created_at=listing.first_seen,
        site_updated_at=listing.updated_at,
        images=list(listing.images or []),
        extra={
            "price_per_sqm": listing.price_per_sqm,
            "price_history": listing.price_history,
            "condition": listing.condition,
            "building_year": listing.building_year,
            "floors": listing.floors,
            "monthly_taxes": listing.monthly_taxes,
            "common_charges": listing.common_charges,
            "available_date": listing.available_date,
            "amenities": listing.amenities,
            "floor_plans": listing.floor_plans,
            "city_doc_id": listing.city_doc_id,
            "neighborhood_doc_id": listing.neighborhood_doc_id,
        },
        raw=raw,
        scope="country",
    )


class MadlanSource:
    name = "madlan"

    def __init__(self, cfg: dict[str, Any], client: Any | None = None):
        self.cfg = cfg["madlan"]
        self.client = client or Madlan(**client_options(cfg, "madlan"))
        self.requests = 0

    def _crawl(self, store: Store, deal: str, report: SourceReport) -> tuple[int | None, int]:
        """Same paging as israel_scraping's iter_search (offset steps of 34, overlapping edges),
        but keeps the reported total so completeness can be checked."""
        page_size = int(self.cfg["page_size"])
        cap = self.cfg.get("max_listings")
        seen: set[str] = set()
        start, total = 0, None
        while True:
            begin = max(0, start - OVERLAP) // STEP * STEP
            page = self.client.search(deal, page_size=page_size, start=begin)
            self.requests += 1
            total = page.total if page.total is not None else total
            new = [x for x in page.items if x.id not in seen]
            seen.update(x.id for x in new)
            if new:
                report.add(store.upsert(to_record(x) for x in new))
            if (cap and len(seen) >= cap) or len(seen) >= (total or 0):
                return total, len(seen)
            if not new:
                log.warning("madlan %s: stopped at %d of %s (pagination changed?)", deal, len(seen), total)
                return total, len(seen)
            start = begin + len(page.items)

    def run(self, store: Store, deals: list[str]) -> SourceReport:
        report = SourceReport(self.name)
        threshold = float(self.cfg["completeness"])
        for deal in [d for d in deals if d in self.cfg["deals"]]:
            crawl = store.start_crawl(self.name, deal, "country")
            before = self.requests
            total, got, error = None, 0, None
            try:
                total, got = self._crawl(store, deal, report)
            except (BlockedError, ListingsError) as exc:
                error = str(exc)
                report.errors.append(f"{deal}: {error}")
            complete = error is None and not self.cfg.get("max_listings") and bool(total) and got >= threshold * total
            store.finish_crawl(crawl, complete=complete, reported_total=total, collected=got,
                               requests=self.requests - before, error=error)
            log.info("madlan %s: %d / %s listings, %d requests%s", deal, got, total,
                     self.requests - before, "" if complete else "  (INCOMPLETE)")
            if complete and store.run_started:
                report.removed += store.mark_removed(self.name, deal, store.run_started)
            elif not complete:
                report.incomplete.append(deal)
        report.requests = self.requests
        report.ok = not report.errors
        return report
