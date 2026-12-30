"""12-31：監査の資料（オーナーが渡した別の AI の指摘）で正しいと確かめた点の直し。
古い数字を「いま」として出さない（市場の表・調査表・機会カード）、票に期限を付ける、止めた作り手を同期が起こさない。"""
import datetime
import importlib.util
import json
import re
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


P = _load("prospect_1231", "tools/prospect.py")
POOL, OTHER = "0x" + "1a" * 20, "0x" + "2b" * 20


@pytest.fixture
def wd(monkeypatch):
    m = _load("wd_1231", "tools/wiki_digest.py")
    for k in ("covered_liq_aave", "off_chains"):
        monkeypatch.setattr(m, k, set)
    monkeypatch.setattr(m, "builder_attempts", dict)
    monkeypatch.setattr(m, "unit_pools", dict)
    return m


def board(age_sec, net=5.0):
    row = {"count": 4, "net_pos_usd": net, "n_liquidators": 1, "slow_share": 0.5, "chain": "sonic", "kind": "aave", "addr": POOL}
    return {"u_liq_missed": {"last_ok": time.time() - age_sec, "latest": {"summary_24h": {"aave_sonic": row}}}}


# ---- 1. 市場の表・調査表は、書き出した時刻でなく、測った時刻を出す ----
def test_tables_say_when_the_numbers_were_measured(wd):
    now, old = wd.markets(board(600), {}), wd.markets(board(5 * 86400), {})
    assert abs(old[0]["observed_at"] - (time.time() - 5 * 86400)) < 5
    head = lambda rows: wd.markets_md(rows).splitlines()[0]  # noqa: E731
    assert "止まっていて" not in head(now) and wd.jst(now[0]["observed_at"]) in head(now)
    assert "**計測は 5 日前から止まっていて、いまの値ではない**" in head(old) and wd.jst(old[0]["observed_at"]) in head(old)
    assert "測った時刻は不明" in head([]) and wd.jst() not in head(old)
    sv = {"protocol_chains": 1, "chains": 1, "researched": 0, "coverage_count": 0.0, "coverage_tvl": 0.0}
    assert "止まっていて" in wd.protocols_md(sv, time.time() - 5 * 86400).splitlines()[0] and "不明" in wd.protocols_md(sv).splitlines()[0]


# ---- 3. 機会カード：もう単位がある・古い・純益の無いものを「作れる」と数えない ----
REG = {"liq_aave_fork": {"status": "ready"}}


def test_a_card_is_ready_only_when_it_is_new_fresh_and_worth_something(wd, monkeypatch):
    st = lambda age, net=5.0: wd.cards(wd.markets(board(age, net), {}), board(age, net), REG)[0]["status"]  # noqa: E731
    assert (st(600), st(5 * 86400), st(600, 0.0)) == ("ready", "stale", "no_profit")
    monkeypatch.setattr(wd, "unit_pools", lambda: {("sonic", POOL): "fb_liq_x"})
    c = wd.cards(wd.markets(board(600), {}), board(600), REG)[0]
    assert (c["status"], c["unit"]) == ("has_unit", "fb_liq_x")


def test_unit_pools_need_the_same_chain_and_skip_scouts(wd, monkeypatch, tmp_path):
    m = _load("wd_pools", "tools/wiki_digest.py")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    for n, src in (("fb_a", f'CHAIN = "sonic"\nPOOL = "{POOL.upper().replace("0X", "0x")}"'), ("u_liq_missed", f'"base" "{POOL}"'), ("u_scout_x", f'"base" "{OTHER}"')):
        (tmp_path / "bots" / n).mkdir(parents=True)
        (tmp_path / "bots" / n / "unit.py").write_text(src)
    got = m.unit_pools()
    assert got[("sonic", POOL)] == "fb_a" and ("base", POOL) not in got and ("base", OTHER) not in got


def test_real_units_are_found_by_their_pool(monkeypatch):
    m = _load("wd_real", "tools/wiki_digest.py")
    monkeypatch.setattr(m, "ROOT", ROOT)
    got = m.unit_pools()
    assert got.get(("mantle", "0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3")), "Mantle の Lendle を見る単位がある（12-31 に「作れる」と出ていた）"


# ---- 4. 見込みの票の期限 ----
TODAY = datetime.date(2027, 1, 20)


def ticket(**kw):
    p = {"kind": "repeat", "chain": "avalanche", "copied_from": "notes/earners/x.md", "measured_at": "2027-01-10", "decision": "build", "why": "x", "window_days": 30,
         "events": 120, "winners": 6, "winner_net_usd": 900.0, "max_day_usd": 500.0, "open_sec": {"p10": 1, "p50": 14, "measured": 60}, "our_delay_sec": 8.2,
         "catchable_events": 40, "catchable_usd": 260.0, "catchable_max_day_usd": 150.0, "unseen_usd": 90.0, "deploy_usd": 0.4, "evidence_txs": ["0x" + f"{i:064x}" for i in (1, 2, 3)],
         "source": {"what": "清算の上乗せ", "refills": True, "now": "借金 12 万ドル", "checked_at": "2027-01-15"}}
    p.update(kw)
    return p


def src(day):
    return {**ticket()["source"], "checked_at": day}


def test_a_ticket_expires_after_14_days_when_it_is_used_to_build():
    assert P.check(ticket(), today=TODAY, fresh=True) == []
    old = P.check(ticket(measured_at="2027-01-05"), today=TODAY, fresh=True)
    assert len(old) == 1 and "14 日より古い" in old[0] and P.check(ticket(measured_at="2027-01-06"), today=TODAY, fresh=True) == []
    assert any("checked_at" in b and "14 日より古い" in b for b in P.check(ticket(source=src("2027-01-05")), today=TODAY, fresh=True))
    assert P.check(ticket(measured_at="2026-12-01", source=src("2026-12-01")), today=TODAY) == []             # もう作った単位の票は、古くなっても落とさない
    assert P.check(ticket(decision="watch", measured_at="2026-12-01", revisit="開いていた秒の中央が 8 秒を超えたら"), today=TODAY, fresh=True) == []          # 見張りだけの票も


@pytest.mark.parametrize("day", ["2027-01-21", "2027-02-30", "2027-13-01", "", None, 20270110])
def test_future_and_impossible_dates_never_pass(day):
    assert any("measured_at" in b for b in P.check(ticket(measured_at=day), today=TODAY))
    assert any("checked_at" in b for b in P.check(ticket(source=src(day)), today=TODAY))


def test_checking_one_unit_looks_at_the_age_and_checking_all_does_not(monkeypatch, tmp_path):
    monkeypatch.setattr(P, "ROOT", tmp_path)
    monkeypatch.setattr(P, "GRANDFATHERED", tmp_path / "none.txt")
    d = tmp_path / "bots" / "fb_new"
    d.mkdir(parents=True)
    (d / "unit.py").write_text("")
    old = (P.jst_today() - datetime.timedelta(days=30)).isoformat()
    (d / "prospect.json").write_text(json.dumps(ticket(measured_at=old, source=src(old))), encoding="utf-8")
    assert P.problems() == {} and "14 日より古い" in "".join(P.problems({"fb_new"})["fb_new"])


# ---- 止めた作り手 ----
def test_sync_never_starts_a_builder_directly():
    """止めた係（deploy/stopped.txt）を、コードが変わっただけで起こさない。前は agents_ds/ が変わると qd-ds-builder を 1 回動かした。"""
    for f in ("deploy/qd-sync.sh", "deploy/qd-pull.sh"):
        for ln in (ROOT / f).read_text(encoding="utf-8").splitlines():
            assert not re.search(r"systemctl (re)?start .*qd-\w+-(builder|judge|earner)\.service", ln.split("#")[0]), ln


def test_codex_builder_reads_the_market_table_as_it_is_written(monkeypatch, tmp_path):
    cx = _load("cx_1231", "agents_cx/builder.py")
    monkeypatch.setattr(cx, "ROOT", tmp_path)
    st = tmp_path / "wiki" / "status"
    st.mkdir(parents=True)
    (st / "markets.json").write_text(json.dumps([{"addr": POOL, "top_liquidators": [OTHER, "0x12"]}, {"addr": None, "top_liquidators": None}, {"top_liquidators": [{"addr": POOL}]}]))
    assert cx.market_addrs() == [POOL, OTHER, POOL]


# ---- 画面 ----
def test_page_shows_deploys_as_paid_and_marks_old_markets():
    s = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "置く前の見積もり" not in s and "deploy_est_usd" not in s and "実際に払った額です" in s
    assert 'id="mk-s"' in s and "停止中・最後に測ったのは" in s and "observed_at" in s
