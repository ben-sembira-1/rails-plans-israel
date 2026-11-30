"""Fake Yad2 / Madlan / Apify clients, so the pipeline is tested offline."""

from __future__ import annotations

import copy

import pytest
from israel_scraping import BlockedError
from israel_scraping.madlan.models import MadlanListing
from israel_scraping.models import Page
from israel_scraping.yad2.models import Yad2Listing

from ilre import config


def yad2_item(token: str, price: int, region: int = 3, city: str = "תל אביב יפו") -> dict:
    return {
        "token": token,
        "price": price,
        "adType": "private",
        "subcategoryId": 2,
        "address": {
            "city": {"id": "5000", "text": city},
            "region": {"id": region, "text": "x"},
            "street": {"text": "דיזנגוף"},
            "house": {"number": 10, "floor": 2},
            "coords": {"lat": 32.08, "lon": 34.78},
        },
        "additionalDetails": {"roomsCount": 3, "squareMeter": 70, "property": {"text": "דירה"}},
        "metaData": {"images": ["https://img/1.jpg"], "coverImage": "https://img/1.jpg"},
        "customer": {"agencyName": None, "name": "SHOULD BE DROPPED"},
    }


class FakeRealEstate:
    """``data[(deal, region, area)] = [page1 items, page2 items, ...]``; ``totals`` overrides the
    announced total; ``block_regions`` raise BlockedError."""

    def __init__(self, data, totals=None, block_regions=(), details=None):
        self.data, self.totals, self.block_regions = data, totals or {}, set(block_regions)
        self.details = details or {}
        self.calls = []

    def search(self, deal, *, page=1, region=None, area=None, **_):
        self.calls.append((deal, region, area, page))
        if region in self.block_regions:
            raise BlockedError("refused")
        pages = self.data.get((deal, region, area), [])
        items = pages[page - 1] if page <= len(pages) else []
        total = self.totals.get((deal, region, area), sum(len(p) for p in pages))
        return Page([Yad2Listing.from_api(copy.deepcopy(i), deal=deal) for i in items], page, total, len(pages))

    def get(self, token):
        from israel_scraping.yad2.models import Yad2ListingDetail

        item = {**yad2_item(token, 1), "metaData": {"description": f"desc {token}"},
                "dates": {"createdAt": "2026-11-01"}, "inProperty": {"includeParking": True}}
        return Yad2ListingDetail.from_api(item)


class FakeYad2:
    def __init__(self, realestate):
        self.realestate = realestate


def madlan_item(lid: str, price: int, deal: str = "unitRent") -> dict:
    return {
        "id": lid, "dealType": deal, "price": price, "beds": 3, "area": 80, "floor": "2",
        "addressDetails": {"city": "חיפה", "neighbourhood": "כרמל", "streetName": "הנשיא", "streetNumber": "5"},
        "locationPoint": {"lat": 32.8, "lng": 35.0},
        "description": "התקשרו 050-1234567", "eventsHistory": [{"eventType": "new", "date": "2026-10-01", "price": price}],
        "amenities": {"elevator": True, "parking": False}, "images": [],
    }


class FakeMadlan:
    def __init__(self, by_deal):
        self.by_deal = by_deal  # deal -> list of items (all on one "page")
        self.calls = 0

    def search(self, deal, *, page_size=1000, start=0, **_):
        self.calls += 1
        items = self.by_deal.get(deal, [])
        chunk = items[start:start + page_size]
        return Page([MadlanListing.from_api(i) for i in chunk], start // 34 + 1, len(items), None)


@pytest.fixture
def cfg():
    c = config.load(None)
    c["yad2"]["regions"] = [3, 5]
    c["yad2"]["details_for_new"] = 0
    return c
