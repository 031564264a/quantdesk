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


def test_skip_list_and_named_words(tmp_path, monkeypatch):
    """12-25 meta（P218）：作らないと決めた行は「見た」に、別のプロトコルの名前の単位は当てない。"""
    m = mod()
    for u in ("fb_liq_venus_arb", "fb_liq_morpho_flr"):
        (tmp_path / "bots" / u).mkdir(parents=True)
        (tmp_path / "bots" / u / "unit.py").write_text("", encoding="utf-8")
    d = tmp_path / "notes" / "coverage"
    d.mkdir(parents=True)
    d.joinpath("type_by_chain_skip.md").write_text(
        "| 日付 | 型 | プロトコル@チェーン | 理由 |\n|---|---|---|---|\n"
        "| 12-24 | Compound v2 型の清算 | Keom ＠ Polygon・MachFi ＠ Sonic・Base | 保留。小さい |\n"
        "| 12-25 | Compound v2 型の清算 | Hundred・Keom（古い） ＠ Polygon | 作らない（現金 0）。くわしく |\n", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    row = lambda i, n, src, chains: {"id": i, "name": n, "forkedFromIds": src, "chains": chains, "chainTvls": {c: 5000 for c in chains}}  # noqa: E731
    p = tmp_path / "p.json"
    p.write_text(json.dumps([
        row(1, "Compound V2", [], []), row(2, "Venus Core Pool", [], ["Arbitrum"]), row(3, "Tender Finance", [1], ["Arbitrum"]),
        row(4, "Keom Protocol", [1], ["Polygon", "Base"]), row(5, "MachFi", [1], ["Sonic", "Base"]), row(6, "Hundred Finance", [1], ["Polygon"]),
        row(7, "Morpho Blue", [], ["Flare"])]), encoding="utf-8")
    monkeypatch.setattr(m.sys, "argv", ["x", str(p)])
    m.main()
    t = (d / "type_by_chain.md").read_text(encoding="utf-8")
    cell = {tuple(c.strip() for c in x.split("|")[1:3]): x.split("|")[4].strip() for x in t.splitlines() if x.count("|") == 5}
    assert cell["Venus Core Pool", "Arbitrum"] == "fb_liq_venus_arb" and cell["Tender Finance", "Arbitrum"] == "**無し**"
    assert cell["Keom Protocol", "Polygon"] == cell["Hundred Finance", "Polygon"] == "見た（12-25 作らない）"
    assert cell["MachFi", "Sonic"] == cell["MachFi", "Base"] == "見た（12-24 保留）" and cell["Keom Protocol", "Base"] == "**無し**"
    assert cell["Morpho Blue", "Flare"] == "fb_liq_morpho_flr"
    assert "まだ見ていないのは **2 行**（見て作らないと決めた・保留は 4 行）" in t


def test_live_targets_are_counted():
    """12-25：本番の清算 bot が targets.json で見ている本体の市場が表に出る。名前の無い分家は出ない。"""
    names = [u for u, off in mod().units() if u.startswith("live:")]
    assert {"live:liq_flash_l2_aave3_bsc", "live:liq_flash_l2_aave3_op", "live:liq_flash_l2_aave3_avax",
            "live:liq_flash_l2_aave3_eth", "live:liq_flash_l2_spark_eth"} <= set(names)
    assert not any("auto" in u for u in names)


def test_short_chain_names_of_units(tmp_path, monkeypatch):
    """12-25 meta：単位の名前のチェーンの略し方（esc・btt・wan）が、表のチェーンの名前に当たること。"""
    m = mod()
    for u in ("fb_liq_comp2_filda_esc", "fb_liq_comp2_filda_btt", "fb_liq_comp2_wanlend_wan"):
        assert (ROOT / "bots" / u / "unit.py").exists()
    assert [m.CHAIN[c] for c in ("elastos", "bittorrent", "wanchain")] == ["esc", "btt", "wan"]


def test_multi_unit_of_another_type_is_not_counted(tmp_path, monkeypatch):
    """12-25：_multi の単位は、型の語が名前に合う時だけ数える（前は、別の型の _multi がチェーン名だけで「単位あり」になり、無しの行が 0 に見えた）。"""
    m = mod()
    for u in ("fb_auction_comet_multi", "fb_liq_euler_multi"):
        (tmp_path / "bots" / u).mkdir(parents=True)
        (tmp_path / "bots" / u / "unit.py").write_text('C = {"ethereum": 1}', encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    p = tmp_path / "p.json"
    p.write_text(json.dumps([{"id": i, "name": n, "chains": ["Ethereum"], "chainTvls": {"Ethereum": 5000}} for i, n in ((1, "Reserve Protocol"), (2, "Euler V2"))]), encoding="utf-8")
    monkeypatch.setattr(m.sys, "argv", ["x", str(p)])
    m.main()
    t = (tmp_path / "notes" / "coverage" / "type_by_chain.md").read_text(encoding="utf-8")
    assert re.search(r"Reserve Protocol \| Ethereum .*無し", t) and re.search(r"Euler V2 \| Ethereum .*fb_liq_euler_multi", t)
    assert "まだ見ていないのは **1 行**" in t


def test_rows_with_only_stopped_units_are_marked(tmp_path, monkeypatch):
    """12-25：止めた単位しか無い行は「止めた単位だけ」と出る。動いている単位が 1 本でもあれば出ない。"""
    m = mod()
    for u, stop in (("fb_liq_comp2_a_eth", 1), ("fb_liq_comp2_a_base", 1), ("fb_liq_comp2_b_base", 0)):
        (tmp_path / "bots" / u).mkdir(parents=True)
        (tmp_path / "bots" / u / "unit.py").write_text("", encoding="utf-8")
        if stop:
            (tmp_path / "bots" / u / "DISABLED").write_text("x", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    p = tmp_path / "p.json"
    p.write_text(json.dumps([{"id": 1, "name": "Compound V2", "chains": ["Ethereum", "Base"], "chainTvls": {"Ethereum": 5000, "Base": 5000}}]), encoding="utf-8")
    monkeypatch.setattr(m.sys, "argv", ["x", str(p)])
    m.main()
    t = (tmp_path / "notes" / "coverage" / "type_by_chain.md").read_text(encoding="utf-8")
    assert "| Ethereum | 5,000（預かり） | 止めた単位だけ：fb_liq_comp2_a_eth |" in t and "| Base | 5,000（預かり） | fb_liq_comp2_b_base、fb_liq_comp2_a_base |" in t
    assert "止めた単位しか無い行が 1 行" in t


def test_multi_unit_native_price_name_is_not_a_chain(tmp_path, monkeypatch):
    """12-25：_multi の単位の「ガス代の通貨の名前」（"native": "ethereum"）を、見ているチェーンと数えない。"""
    m = mod()
    d = tmp_path / "bots" / "fb_liq_euler_multi"
    d.mkdir(parents=True)
    (d / "unit.py").write_text('C = {"linea": {"native": "ethereum", "cash": {"0x1": (18, "ethereum")}}}', encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "_TXT", {})
    assert m.multi_has("fb_liq_euler_multi", "linea", "Linea") and not m.multi_has("fb_liq_euler_multi", "eth", "Ethereum")
