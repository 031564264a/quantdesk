"""12-30 オーナーの指摘：借り手の名簿が変わったかを文字数で見分けていたので、同じ文字数のまま中身だけ直すと、動いている bot に入らなかった。
中身の印（seed_id）で見分ける。"""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# 審査の版が unit.py の中身に結び付いている単位。変えると審査が外れるので、次に審査に出す時に直す（それまでは、名簿を直す時に人数も変える）
WAIT_REVIEW = {"fb_liq_aave2_phiat_pls", "fb_liq_aave2_radiant_base", "fb_liq_aave3_ink", "fb_liq_aave3_megaeth", "fb_liq_aave3_neverland_monad",
               "fb_liq_aavefork_sake_soneium", "fb_liq_hypurrfi_hyperevm"}
BY_LEN = re.compile(r"seed_n\"\)?\]? (==|!=|=) len\(|n = len\(SEED|sum\(map\(len, SEEDS|sum\(len\(\w+\) for \w+ in SEEDS")
UNITS = sorted(p.parent.name for p in ROOT.glob("bots/*/unit.py") if '"seed_n"' in p.read_text(encoding="utf-8"))
A, B = "ab" * 20, "cd" * 20


def _load(unit):
    s = importlib.util.spec_from_file_location("seed_" + unit, ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_no_unit_tells_a_new_list_by_its_length():
    bad = {u for u in UNITS if BY_LEN.search((ROOT / "bots" / u / "unit.py").read_text(encoding="utf-8"))}
    assert len(UNITS) >= 40 and bad <= WAIT_REVIEW
    reviewed = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    for u in bad:      # 待っている理由が今も正しいか：審査の文に、今の unit.py の印が入っている
        assert hashlib.sha256((ROOT / "bots" / u / "unit.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest() in reviewed[u], u


@pytest.mark.parametrize("unit", [u for u in UNITS if u not in WAIT_REVIEW and hasattr(_load(u), "seed_id")])
def test_same_length_edit_changes_the_mark(unit, monkeypatch):
    m = _load(unit)
    name = next(n for n in ("SEED_HEX", "SEED_DEBTS", "SEED_ACCOUNTS", "SEEDS") if hasattr(m, n))
    text = name in ("SEED_HEX", "SEED_DEBTS")
    monkeypatch.setattr(m, name, A if text else {"m": A} if name == "SEED_ACCOUNTS" else {"m": ["0x" + A]})
    first = m.seed_id()
    assert m.seed_id() == first
    monkeypatch.setattr(m, name, B if text else {"m": B} if name == "SEED_ACCOUNTS" else {"m": ["0x" + B]})
    assert m.seed_id() != first


def test_running_moonwell_state_gets_the_corrected_list(monkeypatch):
    """動いている状態のまま、同じ文字数で 1 人を入れ替えると、次の回で新しい人が入る。前の版（文字数の印）の状態からも入る。"""
    m = _load("fb_liq_moonwell_base")
    st, known = {"markets": {str(i): 1 for i in range(21)}, "seed_n": 46}, {}
    monkeypatch.setattr(m, "SEED_DEBTS", A + "000100")
    m.apply_seed(st, known)
    assert set(known) == {"0x" + A} and st["seed_n"] == m.seed_id()
    monkeypatch.setattr(m, "SEED_DEBTS", B + "000100")
    m.apply_seed(st, known)
    assert set(known) == {"0x" + A, "0x" + B}


def test_early_and_split_use_the_mark():
    for unit in ("fb_liq_moonwell_early_base", "fb_liq_moonwell_split_base"):
        s = (ROOT / "bots" / unit / "unit.py").read_text(encoding="utf-8")
        assert 'if state.get("seed_n") != seed_id():' in s and re.search(r'state\["seed_n"\].* = seed_id\(\)', s)
