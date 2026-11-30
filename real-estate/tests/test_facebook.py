from __future__ import annotations

import json

from ilre import fbparse
from ilre.sources.facebook import FacebookSource, marketplace_to_record, post_to_record
from ilre.store import Store, unpack


def test_parse_rent_post():
    text = "להשכרה בתל אביב! דירת 3.5 חדרים, 85 מ\"ר, קומה 2. מחיר: 7,200 ₪ לחודש. לפרטים 052-1234567"
    deal = fbparse.guess_deal(text)
    assert deal == "rent"
    assert fbparse.guess_price(text, deal) == 7200
    assert fbparse.guess_rooms(text) == 3.5
    assert fbparse.guess_sqm(text) == 85
    assert fbparse.guess_city(text) == "תל אביב יפו"


def test_parse_sale_post():
    text = "למכירה דירת 4 חדרים ברמת גן, 2.35 מיליון ש\"ח"
    assert fbparse.guess_deal(text) == "sale"
    assert fbparse.guess_price(text, "sale") == 2_350_000
    assert fbparse.guess_city(text) == "רמת גן"


def test_parse_no_false_city_and_hints():
    text = "מחפשת שותפה לדירה מהממת, 3000 שח"
    assert fbparse.is_wanted_ad(text)
    assert fbparse.guess_city(text, hint="חיפה") == "חיפה"
    assert fbparse.guess_deal("דירה יפה", hint="rent") == "rent"


def test_post_record_drops_people():
    item = {"postId": "123", "url": "https://www.facebook.com/groups/g/posts/123/", "time": "2026-11-29T10:00:00Z",
            "text": "להשכרה בחיפה 3 חדרים 4500 ₪ טל 054-7654321", "user": {"id": "9", "name": "Dana"},
            "topComments": [{"text": "x", "profileName": "Avi"}], "groupTitle": "דירות בחיפה"}
    rec = post_to_record(item, {"url": "https://www.facebook.com/groups/g"})
    assert (rec.id, rec.deal, rec.price, rec.rooms, rec.city) == ("123", "rent", 4500, 3, "חיפה")
    dumped = json.dumps(rec.raw, ensure_ascii=False)
    assert "Dana" not in dumped and "Avi" not in dumped and "054-7654321" not in dumped
    assert "054-7654321" not in rec.description


def test_marketplace_record():
    item = {"id": "777", "listingUrl": "https://www.facebook.com/marketplace/item/777/",
            "marketplace_listing_title": "דירת 2 חדרים להשכרה", "listing_price": {"amount": "4800.00"},
            "location": {"reverse_geocode": {"city": "Haifa"}}, "marketplace_listing_seller": {"name": "X"}}
    rec = marketplace_to_record(item, {"url": "https://fb/m", "deal": "rent"})
    assert (rec.id, rec.price, rec.rooms, rec.city, rec.deal) == ("777", 4800, 2, "Haifa", "rent")
    assert "marketplace_listing_seller" not in rec.raw


class FakeRun:
    status = "SUCCEEDED"
    default_dataset_id = "ds1"


class FakeApify:
    def __init__(self, items):
        self.items, self.inputs = items, []

    def actor(self, name):
        outer = self

        class A:
            def call(self, **kw):
                outer.inputs.append((name, kw))
                return FakeRun()
        return A()

    def dataset(self, _):
        outer = self

        class D:
            def iterate_items(self):
                return iter(outer.items)
        return D()


def test_facebook_source_incremental(tmp_path, cfg):
    cfg["facebook"]["groups"] = [{"url": "https://www.facebook.com/groups/g", "deal": "rent"}]
    items = [{"postId": "1", "url": "u1", "text": "להשכרה 3 חדרים 5000 ₪"},
             {"postId": "2", "url": "u2", "text": ""}]
    store = Store(tmp_path / "s.db")
    store.start_run()
    fake = FakeApify(items)
    rep = FacebookSource(cfg, client=fake).run(store, ["rent", "sale"])
    assert rep.ok and rep.counts["new"] == 1
    assert fake.inputs[0][1]["run_input"]["onlyPostsNewerThan"] == "7 days"
    assert fake.inputs[0][1]["max_items"] == 200
    store.start_run()
    FacebookSource(cfg, client=fake).run(store, ["rent"])
    since = fake.inputs[1][1]["run_input"]["onlyPostsNewerThan"]
    assert since[:2] == "20" and "T" in since  # an absolute timestamp from the previous run
    assert unpack(store.db.execute("SELECT raw FROM listings").fetchone()[0])["postId"] == "1"


def test_facebook_skipped_without_token(tmp_path, cfg, monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    cfg["facebook"]["groups"] = [{"url": "https://www.facebook.com/groups/g"}]
    store = Store(tmp_path / "s.db")
    store.start_run()
    rep = FacebookSource(cfg).run(store, ["rent"])
    assert rep.ok and "not set" in rep.notes[0]
