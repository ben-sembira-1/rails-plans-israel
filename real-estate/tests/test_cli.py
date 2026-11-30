from __future__ import annotations

import gzip
import json

from conftest import FakeMadlan, FakeRealEstate, FakeYad2, madlan_item, yad2_item

from ilre import cli
from ilre.sources import madlan as madlan_mod
from ilre.sources import yad2 as yad2_mod


def test_cli_run_end_to_end(tmp_path, monkeypatch):
    data = {(d, r, None): [[yad2_item(f"{d}{r}", 1000 * r, region=r)]] for d in ("rent", "sale") for r in range(1, 8)}
    monkeypatch.setattr(yad2_mod, "Yad2", lambda **kw: FakeYad2(FakeRealEstate(data)))
    monkeypatch.setattr(madlan_mod, "Madlan", lambda **kw: FakeMadlan(
        {"rent": [madlan_item("m1", 4000)], "sale": [madlan_item("m2", 2_000_000, "unitBuy")]}))
    summary_md = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_md))
    cfg = tmp_path / "config.yaml"
    cfg.write_text("yad2:\n  details_for_new: 0\n", "utf-8")
    code = cli.main(["run", "--config", str(cfg), "--db", str(tmp_path / "s.db"), "--out", str(tmp_path / "out"),
                     "--sources", "yad2,madlan,facebook"])
    assert code == 0
    summary = json.loads((tmp_path / "out" / "summary.json").read_text("utf-8"))
    assert summary["status"] == "ok"
    with gzip.open(tmp_path / "out" / "listings_active.csv.gz", "rt", encoding="utf-8") as fh:
        rows = fh.read().splitlines()
    assert len(rows) == 1 + 14 + 2
    assert "| yad2 | 14 | 14 |" in summary_md.read_text("utf-8")
