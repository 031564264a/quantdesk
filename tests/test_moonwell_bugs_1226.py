"""12-26 オーナー指示「バグがないか再度確認してください」で見つけた取り逃しのバグ。"""
import importlib.util
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPLIT = "fb_liq_moonwell_split_base"


def load(path, name):
    s = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    return load(f"bots/{SPLIT}/unit.py", "bug_split")


def test_no_hole_between_expected_gas_and_gas_limit():
    """実際に使う見込みのガス代の 1.2 倍から上は、どの利益でも送る。前は 2.1〜2.4 倍の幅だけ断っていた。"""
    a = load("live/ai_live.py", "bug_live")
    est, base, tip, npx = 900_000, 5 * 10 ** 6, 10 ** 6, 1575.0
    fee, lim = 2 * base + tip, int(est * 1.2)
    for tp in (0, tip):
        for k in range(125, 400, 5):
            got = k / 100 * est * (base + tp) / 1e18 * npx
            why, mf, _, _ = a.fee_plan(SPLIT, "base", {"big_bid_max_gwei": {"base": 5}}, "0x", "0x", got, got > lim * (2 * base + tp) / 1e18 * npx, "dry run", 5,
                                       lim, 2 * base + tp, tp, 2 * 10 ** 9, (2 * base + tp, tp), base * 9 // 8 + tp, npx, 10 ** 18, 0.952, est)
            assert why is None and est * mf / 1e18 * npx <= got, (tp, k, why)
    assert fee == 2 * base + tip


def test_thin_line_is_forgotten_after_a_while_or_when_the_margin_changes(u, monkeypatch):
    e = u.thin_entry(1_000_000, 0.01, 0.0314, 6_000_000)
    assert u.thin_need(e, 6_000_000) > 1_000_000
    assert u.thin_need(e[:2], 6_000_000) == 0                                 # 前の版が残した線
    assert u.thin_need([*e[:2], 1.8, e[3]], 6_000_000) == 0                   # 下限を変えた
    assert u.thin_need([*e[:3], e[3] - u.THIN_TTL - 1], 6_000_000) == 0       # 古い
    m = next(iter(u.SPLITTERS))
    st = {"inc": 11 * 10 ** 17, "split_cash": {m: [0, 10 ** 6]}, "cash_wait": {"b": [m, 10 ** 12, 10 ** 30, 6_000_000]}}
    skip = {"b": time.time() + 999}
    u.release_cash_wait(st, skip, {}, 6_000_000)
    assert "b" not in skip                                                    # 前の版の線で待っていた人も見直す


def test_base_releases_on_the_whole_cash(monkeypatch):
    b = load("bots/fb_liq_moonwell_base/unit.py", "bug_base")
    price = 10 ** 30                                                          # USDC：1 ドル ＝ 10^6
    for now, freed in ((190_000, False), (230_000, True)):
        monkeypatch.setattr(b, "multicall", lambda calls: [(True, now.to_bytes(32, "big"))])
        st, skip = {"inc": 11 * 10 ** 17, "cash_wait": {"b": ["m", 189_000, price]}}, {"b": 1}
        b.release_cash_wait(st, skip, {})
        assert ("b" not in skip) is freed


def test_early_profit_token_is_the_debt():
    s = (ROOT / "bots/fb_liq_moonwell_early_base/unit.py").read_text(encoding="utf-8")
    assert '"ptoken": state["markets"][d]["u"]' in s


def test_age_rank_ignores_small_differences():
    from quantdesk.agentdesk.rpc_relay import age_rank
    p = lambda a, ms: SimpleNamespace(age_ew=a, lat_ew=ms, lates=0, late_ew=0.0)                    # noqa: E731
    assert age_rank(p(0.48, 15)) < age_rank(p(0.40, 90))                      # 測り方のぶれの範囲：速い方
    assert age_rank(p(0.40, 90)) < age_rank(p(0.75, 15))                      # 本当に古い所は後
