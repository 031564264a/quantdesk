"""12-31 オーナー指示「本番ダッシュボードをもっと見やすく…日毎のグラフも作って」「デプロイ代は損失に入れないで。別で表示して」。
損益の数え方（tools/pnl_watch.py の days、tools/live_now.py）。画面の形は test_dashboard_page_1231.py。ネットに出ない。"""
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import live_health as lh  # noqa: E402
import pnl_watch as pw  # noqa: E402

try:
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.ModuleType("requests")

# 日本時間の日ごとの表（12-17〜12-30）。取引 37 件は、チェーンの受領書・送信の履歴と 1 件ずつ合わせた値
DAYS = {  # 日: (成功の手取り, 失敗のガス代, 成功, 取り消し, デプロイ代, 回数)
    "2026-12-17": (0, 0, 0, 0, 0.028429, 1), "2026-12-19": (0.010504, 0, 1, 0, 0.252708, 4), "2026-12-20": (0.0006, 0, 1, 0, 0.567703, 7),
    "2026-12-21": (0.0049, 0, 2, 0, 0, 0), "2026-12-22": (0.0030, 0.0114, 3, 1, 0.043635, 1), "2026-12-23": (0.045917, 0.313104, 2, 9, 7.726859, 46),
    "2026-12-24": (0.020774, 2.313829, 1, 10, 1.251147, 5), "2026-12-25": (0.066871, 0.446627, 2, 1, 1.606825, 11), "2026-12-26": (0.019961, 0, 3, 0, 0.281059, 2),
    "2026-12-27": (0, 0.010778, 0, 1, 0, 0), "2026-12-29": (0, 0, 0, 0, 0.046721, 1), "2026-12-30": (0, 0, 0, 0, 0.240203, 4)}


def history():
    out = []
    for ln in (ROOT / "tests/data/pnl_events_20261230.txt").read_text(encoding="utf-8").splitlines():
        if ln.startswith("#"):
            continue
        d, t, bot, got, loss, sent, dep = ln.split()
        out.append({"at": f"{d} {t} JST", "bot": bot, "profit_usd": float(got), "loss_usd": float(loss), "sent": int(sent), "deploys": int(dep)})
    return out


def shown(days):
    """sUSDX の bot を除いた、日ごとの合計。"""
    out = {}
    for d, books in days.items():
        v = [x for b, x in books.items() if b != "morpho_hold_base"]
        out[d] = tuple(round(sum(x[k] for x in v), 6) for k in ("win_usd", "lose_usd", "landed", "reverted", "deploy_usd", "deploys"))
    return out


def test_history_becomes_the_table_checked_on_chain():
    days = shown(pw.fold(json.loads(json.dumps(pw.START)), history()))
    assert set(days) == set(DAYS)
    for d, want in DAYS.items():
        assert days[d] == pytest.approx(want, abs=2e-6), d
    s = [sum(v[i] for v in days.values()) for i in range(6)]
    assert s[2:4] == [15, 22] and s[0] - s[1] == pytest.approx(-2.923211, abs=1e-5) and s[5] == 82


@pytest.fixture
def watch(tmp_path, monkeypatch):
    """15 分ごとの見張りを、帳簿と送信の履歴を替えながら動かす。"""
    (tmp_path / "live" / "bots" / "liq_flash_l2").mkdir(parents=True)
    st = tmp_path / "wiki" / "status"
    st.mkdir(parents=True)
    monkeypatch.setattr(pw, "R", tmp_path)
    monkeypatch.setattr(pw, "OUT", st / "pnl.json")
    monkeypatch.setattr(pw, "START", {})
    txs = []

    def run(now, book, *new, flash=None):
        txs.extend(new)
        (tmp_path / "live" / "ai_ledger.json").write_text(json.dumps({"2027-01-05": book}))
        if flash:
            (tmp_path / "live" / "bots" / "liq_flash_l2" / "ledger.json").write_text(json.dumps({"2027-01-05": flash}))
        (st / "ai_live_sent.json").write_text(json.dumps({"sent": txs}))
        return pw.main(now)
    return run


T = 1799118000      # 2027-01-05 12:00 JST
Z = {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0, "landed": 0, "reverted": 0, "deploys": 0, "deploy_usd": 0.0}


def tx(h, ok, gas):
    return {"tx": h, "status": "0x1" if ok else "0x0", "gas_usd": gas}


def test_success_failure_and_deploy_in_the_same_15_minutes_are_split(watch):
    watch(T, Z, tx("0xa", True, 0.1))
    r = watch(T + 900, {**Z, "profit_usd": 5.0, "loss_usd": 0.9, "sent": 3, "landed": 1, "reverted": 2, "deploys": 1, "deploy_usd": 0.3},
              tx("0xb", True, 0.2), tx("0xc", False, 0.25), tx("0xd", False, 0.15))
    d = r["days"]["2027-01-05"]["ai_live"]
    assert d == pytest.approx({"win_usd": 4.8, "lose_usd": 0.4, "sent": 3, "landed": 1, "reverted": 2, "deploy_usd": 0.3, "deploys": 1})
    assert r["last_tx"] == "0xd"


def test_deploy_alone_is_not_a_loss(watch):
    watch(T, Z)
    d = watch(T + 900, {**Z, "loss_usd": 0.7, "deploys": 2, "deploy_usd": 0.7})["days"]["2027-01-05"]["ai_live"]
    assert (d["win_usd"], d["lose_usd"], d["deploy_usd"], d["deploys"]) == (0, 0, 0.7, 2)


def test_assumed_loss_given_back_later_lowers_the_loss(watch):
    """結果を待つ間は多めの損で数え、受領書を読んだら戻す（本数は増えない）。"""
    watch(T, Z)
    watch(T + 900, {**Z, "loss_usd": 0.5, "sent": 1, "reverted": 1})
    d = watch(T + 1800, {**Z, "loss_usd": 0.2, "sent": 1, "reverted": 1})["days"]["2027-01-05"]["ai_live"]
    assert d["lose_usd"] == pytest.approx(0.2) and d["win_usd"] == 0 and (d["sent"], d["reverted"]) == (1, 1)


def test_flash_bot_profit_is_already_net(watch):
    """liq_flash_l2 の帳簿の profit_usd は、もうガス代を引いた手取り。"""
    f = {"profit_usd": 0.0, "loss_usd": 0.0, "sent": 0, "landed": 0, "reverted": 0}
    watch(T, Z, flash=f)
    d = watch(T + 900, Z, flash={"profit_usd": 120.0, "loss_usd": 0.6, "sent": 3, "landed": 1, "reverted": 2})["days"]["2027-01-05"]["liq_flash_l2"]
    assert (d["win_usd"], d["lose_usd"], d["landed"], d["reverted"]) == (120.0, 0.6, 1, 2)


def test_trade_sent_before_midnight_stays_on_the_day_it_was_sent(watch):
    """15 分ごとの見張りが日付の変わった後に気づいても、送った日に数える。"""
    night = T + 12 * 3600 + 300      # 2027-01-06 00:05 JST
    watch(night - 900, Z, {**tx("0xa", True, 0.1), "at": "2027-01-05 23:40 JST"})
    r = watch(night, {**Z, "loss_usd": 0.2, "sent": 1, "reverted": 1}, {**tx("0xb", False, 0.2), "at": "2027-01-05 23:58 JST"})
    assert r["days"]["2027-01-05"]["ai_live"]["reverted"] == 1 and "2027-01-06" not in r["days"]
    r = watch(night + 900, {**Z, "loss_usd": 0.5, "sent": 2, "reverted": 2}, {**tx("0xc", False, 0.3), "at": "2027-01-06 00:12 JST"})
    assert (r["days"]["2027-01-05"]["ai_live"]["lose_usd"], r["days"]["2027-01-06"]["ai_live"]["lose_usd"]) == pytest.approx((0.2, 0.3))


def test_days_survive_when_events_fall_off_the_list(watch, monkeypatch):
    monkeypatch.setattr(pw, "KEEP", 3)
    watch(T, Z)
    for i in range(1, 9):
        r = watch(T + 900 * i, {**Z, "profit_usd": 1.0 * i, "loss_usd": 0.1 * i, "sent": i, "landed": i}, tx(f"0x{i}", True, 0.1))
    d = r["days"]["2027-01-05"]["ai_live"]
    assert len(r["events"]) == 3 and d["landed"] == 8 and d["win_usd"] == pytest.approx(7.2) and d["lose_usd"] == 0
    assert watch(T + 9000, {**Z, "profit_usd": 8.0, "loss_usd": 0.8, "sent": 8, "landed": 8})["days"] == r["days"]      # 何も無い回は変わらない


# ---- 画面のデータ（tools/live_now.py） ----
@pytest.fixture
def ln(tmp_path, monkeypatch):
    s = importlib.util.spec_from_file_location("live_now_1231", ROOT / "tools/live_now.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.R, m.OUT = tmp_path, tmp_path / "livestatus" / "live_now.json"
    (tmp_path / "wiki" / "status").mkdir(parents=True)
    (tmp_path / "live" / "bots" / "liq_flash_l2").mkdir(parents=True)
    monkeypatch.setattr(lh, "R", tmp_path)
    return m


def test_trading_view_keeps_deploys_apart_and_leaves_out_the_susdx_bot(ln):
    ev = history()
    tot = {b: {k: round(sum(e[k] for e in ev if e["bot"] == b), 6) for k in ("profit_usd", "loss_usd", "sent", "deploys")} for b in ("ai_live", "morpho_hold_base", "liq_flash_l2")}
    auto = {"2026-12-19": {"deploy_usd": 0.2, "deploys": 2}, "2026-12-28": {"deploy_usd": 0.1, "deploys": 1}}
    now = ln.time.mktime(ln.time.strptime("2026-12-31", "%Y-%m-%d"))
    v = ln.trading_view({"events": ev, "totals": tot}, {}, [], auto, now)
    t = v["total"]
    assert (t["profit_usd"], t["loss_usd"], t["sent"], t["landed"], t["reverted"]) == pytest.approx((0.172527, 3.095738, 37, 15, 22), abs=2e-6)
    assert t["deploy_usd"] == pytest.approx(12.045289 + 0.3, abs=2e-6) and t["deploys"] == 85
    d = {r["day"]: r for r in v["days"]}
    assert d["2026-12-28"]["deploys"] == 1 and d["2026-12-28"]["loss_usd"] == 0 and d["2026-12-24"]["loss_usd"] == pytest.approx(2.313829)
    assert v["today"]["sent"] == 0 and v["today"]["profit_usd"] == 0


def test_trading_view_adds_what_happened_after_the_last_15_minute_record(ln):
    old = {**{k: 0.0 for k in ("profit_usd", "loss_usd", "deploy_usd")}, "sent": 0, "deploys": 0, "landed": 0, "reverted": 0}
    pnl = {"events": [{"x": 1}], "days": {}, "totals": {"ai_live": old, "liq_flash_l2": old}, "last_tx": "0xa"}
    raw = {"ai_live": {"2027-01-05": {**Z, "profit_usd": 5.0, "loss_usd": 0.6, "sent": 2, "landed": 1, "reverted": 1}}, "liq_flash_l2": {}}      # 空＝読めなかった帳簿は比べない
    v = ln.trading_view(pnl, raw, [tx("0xa", True, 9), tx("0xb", True, 0.2), tx("0xc", False, 0.4)], {}, T)
    assert v["today"] == pytest.approx({"day": "2027-01-05", "profit_usd": 4.8, "loss_usd": 0.4, "sent": 2, "landed": 1, "reverted": 1, "deploy_usd": 0, "deploys": 0})


def test_all_of_todays_trades_are_handed_to_the_page(ln):
    row = lambda day, i: {"at": f"{day} 12:{i % 60:02d} JST"}  # noqa: E731
    old, new = [row("2027-01-04", i) for i in range(200)], [row("2027-01-05", i) for i in range(300)]
    assert len(ln.shown(old, T)) == 120 and len(ln.shown(new[:5] + old, T)) == 120
    assert ln.shown(new + old, T) == new and len(ln.shown(new * 2, T)) == 400


def test_trades_view_shows_net_and_groups_one_attempt(ln):
    st = ln.R / "wiki" / "status"
    (st / "ai_live_sent.json").write_text(json.dumps({"sent": [
        {"at": "2026-12-22 19:58 JST", "unit": "fb_a", "chain": "base", "tx": "0x1", "status": "0x1", "gas_usd": 0.0112, "why": "純益 0.0021 ドル", "profit_is": "estimate_before_send"},
        {"at": "2026-12-26 23:30 JST", "unit": "fb_a", "chain": "base", "tx": "0x2", "status": "0x1", "gas_usd": 0.01, "received_usd": 0.03},
        {"at": "2026-12-27 11:21 JST", "unit": "fb_a", "chain": "base", "tx": "0x3", "status": "0x0", "gas_usd": 0.02},
        {"at": "2026-12-28 11:21 JST", "unit": "fb_a", "chain": "base", "tx": "0x4", "status": "0x1", "gas_usd": 0.02}]}))
    (st / "ai_live_burst.json").write_text(json.dumps({"rows": [
        {"at": "2026-12-23 09:00 JST", "unit": "fb_rain", "chain": "polygon", "txs": [{"tx": f"0x{i}0", "status": "0x0", "gas_usd": 0.01} for i in range(8)]}, {"at": "x", "note": "送らなかった"}]}))
    (ln.R / "live/bots/liq_flash_l2/send.jsonl").write_text("\n".join(json.dumps(x) for x in (
        {"event": "sent", "tx": "0xf1", "chain": "polygon", "at": 1799118000}, {"event": "landed", "tx": "0xf1", "fee_usd": 0.05, "received_usd": 12.05},
        {"event": "sent", "tx": "0xf2", "chain": "polygon", "at": 1799118060}, {"event": "reverted", "tx": "0xf2", "fee_usd": 0.03})) + "\n{壊れた行")
    v = {x["tx"]: x for x in ln.trades_view()}
    assert v["0x1"]["net_usd"] == pytest.approx(0.0021) and v["0x2"]["net_usd"] == pytest.approx(0.02) and v["0x3"]["net_usd"] == pytest.approx(-0.02) and v["0x3"]["ok"] is False
    assert v["0x4"]["ok"] is True and v["0x4"]["net_usd"] is None      # 受け取りを読めない成功は、推測しない
    assert v["0x00"]["n"] == 8 and v["0x00"]["net_usd"] == pytest.approx(-0.08) and v["0x00"]["ok"] is False
    assert v["0xf1"]["net_usd"] == pytest.approx(12.0) and v["0xf1"]["at"] == "2027-01-05 12:00 JST" and v["0xf2"]["ok"] is False
    ats = [x["at"] for x in ln.trades_view()]
    assert ats == sorted(ats, reverse=True)


def test_a_scene_of_the_ahead_of_update_sender_is_one_row_and_never_breaks_the_page(ln):
    """12-31 審査の指摘：直前から並べる分の記録は、1 本が一覧の形（[差, チップ, 遅れ, …]）。前はここで落ちて、最初の場面の後、画面の更新が止まる所だった。"""
    lite = [[k, 2500000, 3, 0, 5, 60000, 1.2 if k == 0 else ""] for k in range(-3, 4)]
    rows = [{"at": "2027-01-05 09:00 JST", "unit": "fb_liq_moonwell_early_base", "txs": lite, "gas_usd": 0.2, "received_usd": 1.2, "landed": 1, "unknown": 0},
            {"at": "2027-01-05 09:10 JST", "unit": "fb_liq_moonwell_early_base", "txs": lite, "gas_usd": 0.3, "received_usd": 0.0, "landed": 0, "unknown": 0},
            {"at": "2027-01-05 09:20 JST", "unit": "fb_liq_moonwell_early_base", "txs": lite, "gas_usd": 0.4, "landed": 0, "unknown": 2},
            {"at": "2027-01-05 09:30 JST", "unit": "fb_liq_moonwell_early_base", "txs": [], "skipped": "期待純利益がマイナス"}]
    (ln.R / "wiki/status/ai_live_moon.json").write_text(json.dumps({"rows": rows, "practice": [{"at": "x", "ok": True}], "total": {"scenes": 3}}))
    v = {x["at"]: x for x in ln.trades_view() if x["bot"] == "fb_liq_moonwell_early_base"}
    assert sorted(v) == ["2027-01-05 09:00 JST", "2027-01-05 09:10 JST", "2027-01-05 09:20 JST"]      # 送らなかった場面は出さない
    a, b, c = (v[k] for k in sorted(v))
    assert (a["ok"], a["n"], a["won"], a["net_usd"], a["chain"], a["tx"]) == (True, 7, 1, pytest.approx(1.0), "base", None)
    assert (b["ok"], b["won"], b["net_usd"]) == (False, 0, pytest.approx(-0.3)) and c["ok"] is None
    u = {x["id"]: x for x in ln.units_view({"fb_liq_moonwell_early_base": {"base": "0x1"}}, [], {}, list(v.values()))}["fb_liq_moonwell_early_base"]
    assert (u["n"], u["ok"], u["net_usd"]) == (21, 1, pytest.approx(0.3))


def test_a_send_right_behind_the_price_update_is_shown(ln):
    """12-31 12:50 の Polygon の最初の送信が、取引の一覧に出ていなかった（follow.py の記録は、送信と結果が 1 行）。送らずに測っただけの行は出さない。"""
    base = {"event": "follow", "chain": "polygon", "t": 1798689028.3, "gas_cost_usd": 0.027}
    (ln.R / "live/bots/liq_flash_l2/send.jsonl").write_text("\n".join(json.dumps(x) for x in (
        {**base, "race": "won_race", "profit_usd": 40.1}, {**base, "tx": "0xf1", "result": "reverted", "fee_usd": 0.009025, "received_usd": None},
        {**base, "tx": "0xf2", "result": "landed", "fee_usd": 0.02, "received_usd": 28.02}, {**base, "tx": "0xf3", "result": "no_receipt"}, {**base, "tx": "0xf4", "result": "landed", "fee_usd": 0.02, "received_usd": None})))
    v = {x["tx"]: x for x in ln.trades_view() if x["bot"] == "liq_flash_l2"}
    assert sorted(v) == ["0xf1", "0xf2", "0xf3", "0xf4"] and all(x["at"] == "2026-12-31 12:50 JST" and x["chain"] == "polygon" for x in v.values())
    assert (v["0xf1"]["ok"], v["0xf1"]["net_usd"]) == (False, pytest.approx(-0.009025)) and (v["0xf2"]["ok"], v["0xf2"]["net_usd"]) == (True, pytest.approx(28.0))
    assert (v["0xf3"]["ok"], v["0xf3"]["gas_usd"]) == (None, pytest.approx(0.027)) and v["0xf4"]["net_usd"] is None      # 受け取りを読めない成功は、推測しない


def test_a_book_without_success_counts_is_counted_by_what_came_in(ln):
    """清算 bot の帳簿は、成功・取り消しの数を書かない。前は 12-31 の 1 件が、送信 1・成功 0・失敗 0 と出ていた。"""
    import pnl_watch as pw
    row = {"at": "2026-12-31 13:00 JST", "bot": "liq_flash_l2", "deploys": 0, "deploy_usd": 0, "landed": 0, "reverted": 0}
    assert {k: pw.parts({**row, "sent": 1, "profit_usd": 0, "loss_usd": 0.009025})[k] for k in ("landed", "reverted", "lose_usd")} == {"landed": 0, "reverted": 1, "lose_usd": 0.009025}
    assert {k: pw.parts({**row, "sent": 1, "profit_usd": 28.0, "loss_usd": 0})[k] for k in ("landed", "reverted", "win_usd")} == {"landed": 1, "reverted": 0, "win_usd": 28.0}
    x = pw.parts({**row, "bot": "ai_live", "sent": 1, "profit_usd": 0, "loss_usd": 0.5})      # 送る係は自分で数えている：受領書を読めていない分を、失敗と言わない
    assert (x["landed"], x["reverted"]) == (0, 0)


def test_units_view_says_live_only_for_bots_that_can_really_send(ln):
    (ln.R / "live" / "only_units.txt").write_text("fb_a\npaper:fb_p\nfb_w  # 残高待ち\n", encoding="utf-8")
    (ln.R / "wiki/status/ai_live.json").write_text(json.dumps({"units": {"fb_w": {"sei": "deposit_needed 0.1"}}}))
    (ln.R / "live/bots/liq_flash_l2/rest_chains.json").write_text(json.dumps({"rest": {"base": "休み"}}))
    rows = [{"bot": "liq_flash_l2", "chain": "polygon", "watching": 144}, {"bot": "liq_flash_l2", "chain": "base"}, {"bot": "morpho_hold_base", "chain": "base"}]
    trades = [{"bot": "fb_a", "chain": "base", "n": 1, "ok": True, "net_usd": 0.5}, {"bot": "fb_a", "chain": "base", "n": 8, "ok": False, "net_usd": -0.1}]
    u = {(x["id"], *x["chains"]): x for x in ln.units_view({"fb_a": {"base": "0x1"}, "fb_old": {"base": "0x2"}, "fb_p": {"sonic": "0x3"}}, rows, {"fb_a": {"updated": 5}}, trades)}
    assert {k: v["state"] for k, v in u.items()} == {("fb_a", "base"): "live", ("fb_old", "base"): "off", ("fb_p", "sonic"): "paper", ("fb_w", "sei"): "deposit",
                                                    ("liq_flash_l2", "polygon"): "live", ("liq_flash_l2", "base"): "off"}
    a = u[("fb_a", "base")]
    assert (a["n"], a["ok"], a["net_usd"], a["seen"]) == (9, 1, pytest.approx(0.4), 5)


def test_switch_is_unknown_when_the_folder_cannot_be_read(ln, tmp_path):
    assert ln.switch("KILL", tmp_path / "none") is None
    (tmp_path / "etc").mkdir()
    assert ln.switch("KILL", tmp_path / "etc") is False
    (tmp_path / "etc" / "KILL").write_text("")
    assert ln.switch("KILL", tmp_path / "etc") is True


def test_resting_markets_are_not_reported_as_stale(tmp_path, monkeypatch):
    """12-31：わざと休ませている 15 市場を「見張りの一覧が古い」と出し続けていた。"""
    import os
    now = 1799118000.0
    b = tmp_path / "live" / "bots" / "liq_flash_l2"
    b.mkdir(parents=True)
    one = {"watching": 50, "seeded_from_dryrun": 38}
    (b / "stats_send.json").write_text(json.dumps({"updated": now, "polygon": one, "base": one}))
    (b / "stats_dryrun.json").write_text("{}")
    for c in ("polygon", "base"):
        (b / f"watch_{c}.json").write_text("{}")
        os.utime(b / f"watch_{c}.json", (now - 7200, now - 7200))
    (b / "rest_chains.json").write_text(json.dumps({"rest": {"base": "理由"}}))
    monkeypatch.setattr(lh, "R", tmp_path)
    monkeypatch.setattr(lh, "LIVE", tmp_path / "live" / "bots")
    probs, _ = lh.check(now, {}, {"providers": [], "usage": {}, "denied": {"live": 0}})
    assert [(p["chain"], p["kind"]) for p in probs] == [("polygon", "seed_stale")]
