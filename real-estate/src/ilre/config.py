"""Configuration: defaults, overridden by a YAML file, overridden by environment variables."""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "store_raw": True,
    "network": {
        # Main route. Empty = direct. e.g. "http://user:pass@il.residential-proxy:port". Env: PROXY_URL
        "proxy": None,
        # Tried when the main route is refused (e.g. local Cloudflare WARP). Env: FALLBACK_PROXIES (comma sep.)
        "fallback_proxies": [],
    },
    "yad2": {
        "enabled": True,
        "deals": ["rent", "sale"],
        "regions": [1, 2, 3, 4, 5, 6, 7],  # every Yad2 region = whole country
        "delay": 0.75,           # seconds between requests (measured safe up to ~3 req/s)
        "session_max_requests": 300,  # Yad2 refuses a session after ~450 requests
        "block_wait": 60,
        "block_retries": 2,
        "max_pages": None,       # per query; None = all (set small for a smoke test)
        # A region counts as fully crawled when we got at least this share of the reported total
        # (listings appear and disappear during a crawl). Below it, the region is re-read by area.
        "completeness": 0.97,
        "details_for_new": 300,  # detail requests per run, for new listings (description, dates)
    },
    "madlan": {
        "enabled": True,
        "deals": ["rent", "sale"],
        "delay": 1.0,
        "page_size": 1000,
        "completeness": 0.97,
        "max_listings": None,    # per deal; None = all
    },
    "facebook": {
        "enabled": True,
        "apify_token_env": "APIFY_TOKEN",
        "groups_actor": "apify/facebook-groups-scraper",
        "marketplace_actor": "apify/facebook-marketplace-scraper",
        "max_posts_per_group": 200,      # cost cap per group per run (~$2.6 / 1000 posts)
        "max_items_per_marketplace_url": 300,
        "first_run_lookback": "7 days",
        "overlap_hours": 24,             # re-read this much before the last run, to miss nothing
        "actor_timeout_secs": 1800,
        "max_charge_usd_per_call": 2.0,  # hard spending cap per actor run (Apify stops the run)
        "groups": [],
        "marketplace": [],
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load(path: str | Path | None) -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULTS)
    if path and Path(path).exists():
        cfg = _merge(cfg, yaml.safe_load(Path(path).read_text("utf-8")) or {})
    proxy = os.environ.get("PROXY_URL", "").strip()
    if proxy:
        cfg["network"]["proxy"] = proxy
    fallbacks = [p.strip() for p in os.environ.get("FALLBACK_PROXIES", "").split(",") if p.strip()]
    if fallbacks:
        cfg["network"]["fallback_proxies"] = fallbacks
    return cfg


def client_options(cfg: dict[str, Any], site: str) -> dict[str, Any]:
    """Options for israel_scraping's Yad2() / Madlan() constructors."""
    site_cfg = cfg[site]
    opts: dict[str, Any] = {
        "delay": float(site_cfg["delay"]),
        "proxy": cfg["network"]["proxy"] or None,
        "fallback_proxies": list(cfg["network"]["fallback_proxies"] or []),
    }
    for key in ("session_max_requests", "block_wait", "block_retries"):
        if key in site_cfg:
            opts[key] = site_cfg[key]
    return opts
