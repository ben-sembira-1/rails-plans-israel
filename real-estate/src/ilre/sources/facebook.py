"""Facebook: public groups and Marketplace (property rentals / for sale), through Apify actors.

Why Apify and not our own browser: Facebook shows almost nothing to logged-out visitors from a
datacenter IP, and automating a logged-in account (cookies c_user/xs + a stealth browser) breaks
Facebook's terms and gets the account checkpointed or banned, usually within days in CI. Apify's
maintained actors run on residential proxies and need no account for public groups/Marketplace;
cost is per result (~$2.6 per 1,000 posts or listings at the time of writing).

Group posts are free text: deal/price/rooms/size/city are guessed (see ``fbparse``), the text is
kept. Author names/ids, comments and phone numbers are dropped.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from israel_scraping.privacy import redact_phones, scrub

from .. import fbparse
from ..record import Record
from ..store import Store
from . import SourceReport

log = logging.getLogger("ilre.facebook")

PERSONAL_KEYS = {
    "user", "author", "authors", "profile", "topComments", "comments", "commenters", "reactors",
    "seller", "marketplace_listing_seller", "story", "messaging_enabled", "owner", "ownerName", "ownerId",
}


def _first(d: dict, *keys: str) -> Any:
    for key in keys:
        cur: Any = d
        for part in key.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if cur not in (None, "", [], {}):
            return cur
    return None


def _clean(item: dict) -> dict:
    def walk(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: walk(v) for k, v in obj.items() if k not in PERSONAL_KEYS}
        if isinstance(obj, list):
            return [walk(v) for v in obj]
        if isinstance(obj, str):
            return redact_phones(obj)
        return obj
    return scrub(walk(item))


def _post_id(item: dict) -> str:
    pid = _first(item, "postId", "legacyId", "id", "facebookId")
    if pid:
        return str(pid)
    url = str(item.get("url") or "")
    m = re.search(r"/(?:posts|permalink)/(\d+)", url)
    return m.group(1) if m else hashlib.sha1(url.encode() or repr(sorted(item)).encode()).hexdigest()[:16]


def _images(item: dict) -> list[str]:
    out = []
    for att in item.get("attachments") or []:
        if isinstance(att, dict):
            url = _first(att, "photo_image.uri", "image.uri", "thumbnail", "url")
            if isinstance(url, str) and url.startswith("http"):
                out.append(url)
    return out


def post_to_record(item: dict, group: dict) -> Record | None:
    text = redact_phones(str(_first(item, "text", "message", "postText") or "")) or ""
    if not text.strip():
        return None
    deal = fbparse.guess_deal(text, group.get("deal"))
    return Record(
        source="facebook_group",
        id=_post_id(item),
        url=str(item.get("url") or _first(item, "facebookUrl") or ""),
        deal=deal,
        price=fbparse.guess_price(text, deal),
        rooms=fbparse.guess_rooms(text),
        sqm=fbparse.guess_sqm(text),
        city=fbparse.guess_city(text, group.get("city")),
        title=(text.splitlines() or [""])[0][:200],
        description=text,
        site_created_at=_first(item, "time", "date", "timestamp"),
        images=_images(item),
        extra={
            "group_url": group["url"],
            "group_title": item.get("groupTitle"),
            "wanted_ad": fbparse.is_wanted_ad(text),
            "parsed": "heuristic",
        },
        raw=_clean(item),
        scope=group["url"],
    )


def _price(item: dict) -> int | None:
    value = _first(item, "listing_price.amount", "listingPrice.amount", "price.amount", "price")
    try:
        return int(float(str(value).replace(",", ""))) if value is not None else None
    except ValueError:
        return None


def marketplace_to_record(item: dict, entry: dict) -> Record | None:
    lid = _first(item, "id", "listingId", "listing_id")
    url = _first(item, "listingUrl", "url", "listing_url")
    if not lid and url:
        m = re.search(r"/item/(\d+)", str(url))
        lid = m.group(1) if m else None
    if not lid:
        return None
    title = _first(item, "marketplace_listing_title", "custom_title", "title")
    description = redact_phones(_first(item, "description", "redacted_description.text", "listingDescription"))
    text = " ".join(str(x) for x in (title, description) if x)
    city = _first(item, "location.reverse_geocode.city", "location.city", "locationText", "location_text.text")
    photo = _first(item, "primary_listing_photo.photo_image_url", "primary_listing_photo.image.uri", "image")
    return Record(
        source="facebook_marketplace",
        id=str(lid),
        url=str(url or f"https://www.facebook.com/marketplace/item/{lid}/"),
        deal=entry.get("deal") or fbparse.guess_deal(text),
        price=_price(item),
        rooms=fbparse.guess_rooms(text),
        sqm=fbparse.guess_sqm(text),
        city=city if isinstance(city, str) else entry.get("city"),
        lat=_first(item, "location.latitude", "latitude"),
        lon=_first(item, "location.longitude", "longitude"),
        title=str(title)[:200] if title else None,
        description=description,
        site_created_at=_first(item, "creation_time", "timestamp", "listingDate"),
        images=[photo] if isinstance(photo, str) else [],
        extra={"marketplace_url": entry["url"], "is_sold": _first(item, "is_sold", "isSold")},
        raw=_clean(item),
        scope=entry["url"],
    )


class FacebookSource:
    name = "facebook"

    def __init__(self, cfg: dict[str, Any], client: Any | None = None):
        self.cfg = cfg["facebook"]
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            from apify_client import ApifyClient

            self._client = ApifyClient(os.environ[self.cfg["apify_token_env"]])
        return self._client

    def _since(self, store: Store, source: str, scope: str) -> str:
        last = store.last_successful_crawl(source, scope)
        if not last:
            return self.cfg["first_run_lookback"]
        when = datetime.fromisoformat(last) - timedelta(hours=int(self.cfg["overlap_hours"]))
        return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

    def _call(self, actor: str, run_input: dict, max_items: int) -> list[dict]:
        """Run an actor and return its dataset. apify-client 3.x: the result is a pydantic ``Run``."""
        kwargs: dict[str, Any] = {
            "run_input": run_input,
            "max_items": max_items,  # the actor stops (and stops charging) after this many results
            "run_timeout": timedelta(seconds=int(self.cfg["actor_timeout_secs"])),
        }
        if self.cfg.get("max_charge_usd_per_call"):
            kwargs["max_total_charge_usd"] = Decimal(str(self.cfg["max_charge_usd_per_call"]))
        run = self.client.actor(actor).call(**kwargs)
        if run is None:
            raise RuntimeError(f"actor {actor}: no run returned")
        get = run.get if isinstance(run, dict) else lambda k: getattr(run, k, None)
        status = get("status")
        status = getattr(status, "value", status)
        if status not in ("SUCCEEDED", None):
            raise RuntimeError(f"actor {actor} ended with status {status}")
        dataset = get("default_dataset_id") or get("defaultDatasetId")
        return list(self.client.dataset(dataset).iterate_items())

    def run(self, store: Store, deals: list[str]) -> SourceReport:
        report = SourceReport(self.name)
        groups, market = self.cfg.get("groups") or [], self.cfg.get("marketplace") or []
        if not groups and not market:
            report.notes.append("no Facebook groups or Marketplace URLs configured; skipped")
            return report
        if not os.environ.get(self.cfg["apify_token_env"]) and self._client is None:
            report.notes.append(f"{self.cfg['apify_token_env']} not set; Facebook skipped")
            return report

        for group in groups:
            if group.get("deal") and group["deal"] not in deals:
                continue
            crawl = store.start_crawl("facebook_group", group.get("deal"), group["url"])
            limit = int(group.get("max_posts") or self.cfg["max_posts_per_group"])
            run_input = {
                "startUrls": [{"url": group["url"]}],
                "resultsLimit": limit,
                "viewOption": "CHRONOLOGICAL",
                "onlyPostsNewerThan": self._since(store, "facebook_group", group["url"]),
            }
            n, error = 0, None
            try:
                items = self._call(self.cfg["groups_actor"], run_input, limit)
                records = [r for r in (post_to_record(i, group) for i in items) if r]
                records = [r for r in records if r.deal is None or r.deal in deals]
                report.add(store.upsert(records))
                n = len(records)
            except Exception as exc:  # noqa: BLE001 - actor failure, quota, network: go on with the next group
                error = f"{type(exc).__name__}: {exc}"
                report.errors.append(f"group {group['url']}: {error}")
            store.finish_crawl(crawl, complete=error is None, reported_total=None, collected=n, requests=1,
                               error=error)
            log.info("facebook group %s: %d posts%s", group["url"], n, f"  ERROR {error}" if error else "")

        for entry in market:
            if entry.get("deal") and entry["deal"] not in deals:
                continue
            crawl = store.start_crawl("facebook_marketplace", entry.get("deal"), entry["url"])
            limit = int(entry.get("max_items") or self.cfg["max_items_per_marketplace_url"])
            run_input = {
                "startUrls": [{"url": entry["url"]}],
                "resultsLimit": limit,
                "includeListingDetails": bool(entry.get("details", True)),
            }
            n, error = 0, None
            try:
                items = self._call(self.cfg["marketplace_actor"], run_input, limit)
                records = [r for r in (marketplace_to_record(i, entry) for i in items) if r]
                report.add(store.upsert(records))
                n = len(records)
            except Exception as exc:  # noqa: BLE001
                error = f"{type(exc).__name__}: {exc}"
                report.errors.append(f"marketplace {entry['url']}: {error}")
            store.finish_crawl(crawl, complete=error is None, reported_total=None, collected=n, requests=1,
                               error=error)
            log.info("facebook marketplace %s: %d listings%s", entry["url"], n, f"  ERROR {error}" if error else "")
            # Marketplace results are capped and ranked, so absence is not removal: nothing is marked removed.

        report.requests = len(groups) + len(market)
        report.ok = not report.errors
        return report
