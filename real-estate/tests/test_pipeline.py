from __future__ import annotations

import json

from conftest import FakeMadlan, FakeRealEstate, FakeYad2, madlan_item, yad2_item

from ilre.sources.madlan import MadlanSource
from ilre.sources.yad2 import Yad2Source
from ilre.store import Store, unpack


def events(store, run_id):
    return sorted((r["source"], r["id"], r["type"]) for r in
                  store.db.execute("SELECT * FROM events WHERE run_id=?", (run_id,)))


def run_yad2(cfg, store, data, **kw):
    store.start_run()
    src = Yad2Source(cfg, client=FakeYad2(FakeRealEstate(data, **kw)))
    return src.run(store, ["rent"]), src


def test_yad2_new_price_change_removed_relisted(tmp_path, cfg):
    store = Store(tmp_path / "s.db")
    data1 = {
        ("rent", 3, None): [[yad2_item("a", 5000), yad2_item("b", 6000)], [yad2_item("c", 7000)]],
        ("rent", 5, None): [[yad2_item("h1", 4000, region=5)]],
    }
    rep, src = run_yad2(cfg, store, data1)
    assert rep.ok and rep.counts["new"] == 4 and not rep.incomplete
    assert src.requests == 3  # 2 pages + 1 page

    # second run: b's price drops, c disappears, d is new
    data2 = {
        ("rent", 3, None): [[yad2_item("a", 5000), yad2_item("b", 5500)], [yad2_item("d", 8000)]],
        ("rent", 5, None): [[yad2_item("h1", 4000, region=5)]],
    }
    rep, _ = run_yad2(cfg, store, data2)
    assert events(store, store.run_id) == [
        ("yad2", "b", "price_change"), ("yad2", "c", "removed"), ("yad2", "d", "new"),
    ]
    assert rep.removed == 1
    status = dict(store.db.execute("SELECT id, status FROM listings").fetchall())
    assert status == {"a": "active", "b": "active", "c": "removed", "d": "active", "h1": "active"}
    prices = [r[0] for r in store.db.execute("SELECT price FROM price_history WHERE id='b' ORDER BY observed_at")]
    assert prices == [6000, 5500]

    # third run: c is back
    rep, _ = run_yad2(cfg, store, {**data2, ("rent", 3, None): [[yad2_item("a", 5000), yad2_item("c", 7000)]]})
    assert ("yad2", "c", "relisted") in events(store, store.run_id)


def test_yad2_blocked_region_is_not_marked_removed(tmp_path, cfg):
    store = Store(tmp_path / "s.db")
    data = {("rent", 3, None): [[yad2_item("a", 1)]], ("rent", 5, None): [[yad2_item("h", 1, region=5)]]}
    run_yad2(cfg, store, data)
    # region 3 is now refused: its listing must stay active; region 5 still crawled? no: after a
    # block the source stops (the client already waited and retried), so 5 is skipped too.
    rep, _ = run_yad2(cfg, store, data, block_regions=[3])
    assert not rep.ok and "rent/region:3" in rep.incomplete[0]
    assert rep.removed == 0
    assert {r[0] for r in store.db.execute("SELECT status FROM listings")} == {"active"}


def test_yad2_shortfall_rereads_by_area(tmp_path, cfg):
    store = Store(tmp_path / "s.db")
    cfg["yad2"]["regions"] = [5]
    areas = Yad2Source(cfg, client=FakeYad2(FakeRealEstate({})))._areas(5)
    assert areas, "the bundled city table has areas for region 5"
    data = {
        ("rent", 5, None): [[yad2_item("x", 1, region=5)]],      # the feed stops after one listing
        ("rent", 5, areas[0]): [[yad2_item("x", 1, region=5), yad2_item("y", 2, region=5)]],
    }
    rep, src = run_yad2(cfg, store, data, totals={("rent", 5, None): 2})
    assert rep.counts["new"] == 2 and not rep.incomplete
    assert len(src.client.realestate.calls) == 1 + len(areas)


def test_personal_data_dropped_and_raw_kept(tmp_path, cfg):
    store = Store(tmp_path / "s.db")
    run_yad2(cfg, store, {("rent", 3, None): [[yad2_item("a", 1)]]})
    raw = unpack(store.db.execute("SELECT raw FROM listings WHERE id='a'").fetchone()[0])
    assert raw["token"] == "a" and "SHOULD BE DROPPED" not in json.dumps(raw, ensure_ascii=False)


def test_yad2_details_for_new(tmp_path, cfg):
    cfg["yad2"]["details_for_new"] = 5
    store = Store(tmp_path / "s.db")
    _rep, _ = run_yad2(cfg, store, {("rent", 3, None): [[yad2_item("a", 1)]]})
    row = store.db.execute("SELECT description, site_created_at, extra FROM listings WHERE id='a'").fetchone()
    assert row["description"] == "desc a" and row["site_created_at"] == "2026-11-01"
    assert json.loads(row["extra"])["features"] == {"includeParking": True}
    # a later search result (no description) must not erase it
    run_yad2(cfg, store, {("rent", 3, None): [[yad2_item("a", 2)]]})
    assert store.db.execute("SELECT description FROM listings WHERE id='a'").fetchone()[0] == "desc a"


def test_madlan_complete_and_removed(tmp_path, cfg):
    store = Store(tmp_path / "s.db")
    store.start_run()
    rep = MadlanSource(cfg, client=FakeMadlan({"rent": [madlan_item("m1", 4000), madlan_item("m2", 5000)]})) \
        .run(store, ["rent"])
    assert rep.ok and rep.counts["new"] == 2
    desc = store.db.execute("SELECT description FROM listings WHERE id='m1'").fetchone()[0]
    assert "050-1234567" not in desc
    store.start_run()
    rep = MadlanSource(cfg, client=FakeMadlan({"rent": [madlan_item("m1", 3900)]})).run(store, ["rent"])
    assert rep.removed == 1
    assert events(store, store.run_id) == [("madlan", "m1", "price_change"), ("madlan", "m2", "removed")]
