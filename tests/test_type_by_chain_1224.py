"""12-24 meta（P212）：型 × チェーンの表に、清算以外の型と、1 本で複数のチェーンを見る単位が載ること。"""
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def mod():
    s = importlib.util.spec_from_file_location("tbc", ROOT / "tools" / "type_by_chain.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_non_liquidation_rows_and_multi_chain_units(tmp_path, monkeypatch):
    m = mod()
    for u in ("keeper_paper_beefy", "fb_auction_folio_base"):
        (tmp_path / "bots" / u).mkdir(parents=True)
        (tmp_path / "bots" / u / "unit.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    p = tmp_path / "p.json"
    p.write_text(json.dumps([
        {"id": 1, "name": "Beefy", "chains": ["Base", "Monad"], "chainTvls": {"Base": 5000, "Monad": 9000}},
        {"id": 2, "name": "Reserve Protocol", "chains": ["Base", "Ethereum"], "chainTvls": {"Base": 5000, "Ethereum": 9000}}]), encoding="utf-8")
    monkeypatch.setattr(m.sys, "argv", ["x", str(p)])
    m.main()
    t = (tmp_path / "notes" / "coverage" / "type_by_chain.md").read_text(encoding="utf-8")
    assert re.search(r"Beefy \| Base .*keeper_paper_beefy_base", t) and re.search(r"Beefy \| Monad .*無し", t)
    assert re.search(r"Reserve Protocol \| Base .*fb_auction_folio_base", t) and re.search(r"Reserve Protocol \| Ethereum .*無し", t)


def test_multi_names_exist():
    for u in mod().MULTI:
        assert (ROOT / "bots" / u / "unit.py").exists(), u
