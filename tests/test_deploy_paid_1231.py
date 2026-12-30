"""12-31 監査：デプロイ代は、置く前の上限の見積もりでなく、受領書で数えた実際の額を書く。
前は「ガスの枠 1.2 倍 ×（基本料金の 2 倍＋チップ）」を払った額として書いていて、画面の 13.65 ドルは、実際には 6.45 ドルだった。"""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def _load(name, rel):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


AL, AR = _load("ail_paid", "live/ai_live.py"), _load("ar_paid", "live/auto_release.py")
# 自分の設置の取引の受領書（実物）と、そのブロックで財布から減った額（wei）
MANTLE = {"status": "0x1", "gasUsed": "0x19ebbf", "effectiveGasPrice": "0xba43cfaa0", "l1Fee": "0x2af1807a2c0548", "operatorFeeScalar": "0x5f5e100",
          "operatorFeeConstant": "0x0", "daFootprintGasScalar": "0x190"}
SCROLL = {"status": "0x1", "gasUsed": "0x1be584", "effectiveGasPrice": "0x1d52b", "l1Fee": "0xbfe53fb0b00"}
BASE = {"status": "0x1", "gasUsed": "0xc5536", "effectiveGasPrice": "0x5bca30", "l1Fee": "0x421bb71de", "daFootprintGasScalar": "0x94"}
REAL = [("mantle", MANTLE, 114012713004760744), ("scroll", SCROLL, 13406541540396), ("base", BASE, 4879778711550)]


@pytest.mark.parametrize("chain,rec,spent", REAL)
def test_fee_from_the_receipt_is_what_left_the_wallet(chain, rec, spent):
    assert AL.fee_paid_usd(chain, rec, 1.0) == pytest.approx(spent / 1e18, rel=1e-12)


def test_the_older_operator_fee_is_per_million():
    rec = {"gasUsed": hex(10 ** 6), "effectiveGasPrice": "0x0", "operatorFeeScalar": hex(3 * 10 ** 6), "operatorFeeConstant": "0x5"}
    assert AL.fee_paid_usd("base", rec, 1e18) == 3 * 10 ** 6 + 5 and AL.fee_paid_usd("polygon", rec, 1e18) == 0


def test_only_a_missing_or_broken_receipt_keeps_the_estimate():
    assert AL.paid_or_est("mantle", MANTLE, 0.7, 9.0) == pytest.approx(0.0798089, abs=1e-6)
    for rec in (None, {}, {"status": "0x0"}, {"gasUsed": "0x1", "effectiveGasPrice": "x"}):
        assert AL.paid_or_est("mantle", rec, 0.7, 9.0) == 9.0


@pytest.fixture
def m(tmp_path, monkeypatch):
    unit = tmp_path / "bots" / "fb_x" / "live"
    unit.mkdir(parents=True)
    (unit / "live.yaml").write_text("x")
    for k, v in {"ROOT": tmp_path, "LEDGER": tmp_path / "led.json", "REG": tmp_path / "reg.json", "ready": lambda r: "k", "load_limits": lambda: {},
                 "board": lambda: {"fb_x": {"totals": {"positive_verified": 1}}}, "finish": lambda r: r, "native_usd": lambda c: 1000.0,
                 "gate": lambda u, b: (True, [], {"chains": ["base"], "src": ""}), "fees": lambda c, lim: (10 ** 9, 0, 10 ** 9), "send_tx": lambda *a: "0xh",
                 "rpc": lambda c, meth, p: hex(10 ** 5) if meth == "eth_estimateGas" else hex(10 ** 18)}.items():
        monkeypatch.setattr(AL, k, v)
    return AL


@pytest.mark.parametrize("rec,usd", [
    ({"status": "0x1", "contractAddress": "0xabc", "gasUsed": hex(10 ** 5), "effectiveGasPrice": hex(5 * 10 ** 8), "l1Fee": hex(10 ** 12)}, 0.051),
    ({"status": "0x0", "gasUsed": hex(10 ** 5), "effectiveGasPrice": hex(5 * 10 ** 8)}, 0.05),      # 失敗しても、払ったガス代は書く
    (None, 0.12)])                                                                                  # 受領書が来ない：上限のまま（少なく書かない）
def test_the_sender_books_what_it_paid(m, monkeypatch, rec, usd):
    monkeypatch.setattr(m, "wait_receipt", lambda c, h: rec)
    m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")
    d = [v for k, v in json.loads(m.LEDGER.read_text()).items() if not k.startswith("_")][0]
    assert d["deploys"] == 1 and d["loss_usd"] == d["deploy_usd"] == pytest.approx(usd, abs=1e-9)


# ---- 清算 bot の契約（live/auto_release.py） ----
TX = "0x" + "ab" * 32
SENT = f"送信: {TX}\nstatus 0x1 契約のアドレス: 0x{'11' * 20}\n"


def est(cost, gas=2_000_000, gwei=150.0):
    return f"polygon: owner 0x1 残高 $0.4000 / ガス {gas} / maxFee {gwei:.4f} gwei / 上限の費用 ${cost:.4f}\n"


def test_flash_contract_is_booked_at_the_receipt_too():
    rec = {"gasUsed": hex(1_600_000), "effectiveGasPrice": hex(80 * 10 ** 9)}
    seen = []
    got = AR.paid_usd("polygon", est(0.0168), SENT, 0.0168, read=lambda c, t: seen.append((c, t)) or rec)      # native 0.056 ドル
    assert got == pytest.approx(1_600_000 * 80e-9 * 0.056, abs=1e-6) and seen == [("polygon", TX)]


def test_l1_part_of_the_estimate_is_not_mistaken_for_the_native_price():
    """Base の見積もりには、L1 の分が一定の額で足してある。native の値段を逆算するときは引く。"""
    rec = {"gasUsed": hex(1_600_000), "effectiveGasPrice": hex(5 * 10 ** 6), "l1Fee": hex(10 ** 10)}
    for market, l1 in (("base", 0.02), ("liq_morpho_base", 0.001), ("base@aave_auto_base_0x8f44fd", 0.0)):
        cost = 2_000_000 * 0.01 / 1e9 * 1500 + l1
        assert AR.paid_usd(market, est(cost, gwei=0.01), SENT, cost, read=lambda c, t: rec if c == "base" else 1 / 0) == pytest.approx((8e12 + 1e10) / 1e18 * 1500, abs=1e-6)


def test_l1_parts_are_the_same_as_in_the_bots():
    bot, morpho = _load("lfl2_paid", "live/bots/liq_flash_l2/bot.py"), (ROOT / "live/bots/liq_morpho_base/bot.py").read_text(encoding="utf-8")
    want = {k: c["l1_fee_usd"] for k, c in {**bot.CHAINS, **bot.load_targets()}.items() if c["l1_fee_usd"]}
    want["liq_morpho_base"] = float(re.search(r"^L1_FEE_USD = ([0-9.]+)", morpho, re.M).group(1))
    assert AR.L1_IN_EST == want


def test_scroll_costs_more_than_the_estimate_and_is_booked_so():
    """Scroll は L1 の分が見積もりに入っていない。見積もりより高くても、そのまま書く。"""
    cost = round(2_000_000 * 0.00012 / 1e9 * 1500, 4)
    assert AR.paid_usd("scroll", est(cost, gwei=0.00012), SENT, cost, read=lambda c, t: SCROLL) > 10 * cost


@pytest.mark.parametrize("out,want", [
    ("断られた（出ていない）: insufficient funds\n" + f"送信: {TX}\n", 0.0),       # 番号は送る前に出る
    ("Traceback …\nRuntimeError: 停止スイッチ\n", 0.0),                               # 送る前に止まった
    (f"送信: {TX}\n受領書がまだ無い。少し待って tx を確かめる: {TX}\n", 0.3),         # 送ったが、まだ分からない
    ("時間切れ", 0.3), ("status 0x1 契約のアドレス: 0x" + "11" * 20, 0.3)])           # 送れたかもしれない：上限のまま
def test_nothing_sent_costs_nothing_and_the_unknown_keeps_the_estimate(monkeypatch, out, want):
    monkeypatch.setattr(AR.time, "sleep", lambda s: None)
    assert AR.paid_usd("polygon", est(0.3), out, 0.3, read=lambda c, t: {}) == want


def test_a_receipt_that_is_a_little_late_is_read_again(monkeypatch):
    monkeypatch.setattr(AR.time, "sleep", lambda s: None)
    got = iter([{}, {"gasUsed": hex(1_000_000), "effectiveGasPrice": hex(75 * 10 ** 9)}])
    assert AR.paid_usd("polygon", est(0.3), SENT, 0.3, read=lambda c, t: next(got)) == pytest.approx(0.075, abs=1e-6)


# ---- 表示（tools/pnl_watch.py と live/deploy_costs.json） ----
@pytest.fixture
def pw(tmp_path, monkeypatch):
    p = _load("pnl_watch_paid", "tools/pnl_watch.py")
    (tmp_path / "live" / "bots").mkdir(parents=True)
    st = tmp_path / "wiki" / "status"
    st.mkdir(parents=True)
    p.R, p.OUT, p.START = tmp_path, st / "pnl.json", {}
    return p


T = 1799118000      # 2027-01-05 12:00 JST


def _put(pw, rel, obj):
    (pw.R / rel).write_text(json.dumps(obj), encoding="utf-8")


def test_the_flash_contracts_are_counted_and_old_ones_are_not_todays_loss(pw):
    _put(pw, "live/ai_ledger.json", {"2027-01-04": {"loss_usd": 0.5, "deploy_usd": 0.5, "deploys": 2}})
    pw.main(T - 900)
    _put(pw, "live/auto_release_state.json", {"days": {"2027-01-03": {"deploys": 3, "spent_est_usd": 0.9}}, "history": []})
    d = json.loads(pw.OUT.read_text())
    d["totals"].pop("auto_release", None)      # この帳簿を数えていなかった前の版の記録
    pw.OUT.write_text(json.dumps(d))
    r = pw.main(T)
    assert r["new_events"] == [] and r["days"]["2027-01-03"]["auto_release"]["deploy_usd"] == 0.9 and "2027-01-05" not in r["days"]
    _put(pw, "live/auto_release_state.json", {"days": {"2027-01-03": {"deploys": 3, "spent_est_usd": 0.9}, "2027-01-05": {"deploys": 1, "spent_est_usd": 0.04}}})
    r = pw.main(T + 900)
    assert [(e["bot"], e["loss_usd"], e["deploys"]) for e in r["new_events"]] == [("auto_release", 0.04, 1)]
    assert r["days"]["2027-01-05"]["auto_release"]["deploy_usd"] == 0.04 and r["sum"]["deploys"] == 2 + 3 + 1 and pw.main(T + 1800)["days"] == r["days"]


def test_an_unreadable_flash_record_does_not_make_or_undo_events(pw):
    _put(pw, "live/ai_ledger.json", {})
    _put(pw, "live/auto_release_state.json", {"days": {"2027-01-03": {"deploys": 1, "spent_est_usd": 0.9}}})
    pw.main(T)
    (pw.R / "live/auto_release_state.json").write_text("{こわれた")
    r = pw.main(T + 900)
    assert r["new_events"] == [] and r["unreadable"] == ["auto_release"] and r["sum"]["deploys"] == 1


def test_the_recount_changes_what_is_shown_but_not_the_ledgers(pw):
    _put(pw, "live/ai_ledger.json", {"2027-01-04": {"profit_usd": 0.2, "loss_usd": 1.3, "deploy_usd": 1.0, "deploys": 2, "sent": 1, "landed": 0, "reverted": 1}})
    _put(pw, "live/auto_release_state.json", {"days": {"2027-01-03": {"deploys": 3, "spent_est_usd": 0.9}}})
    pw.START = {"2027-01-04": {"ai_live": {"win_usd": 0.0, "lose_usd": 0.1, "sent": 1, "landed": 0, "reverted": 1, "deploy_usd": 1.0, "deploys": 2}}}
    pw.main(T)
    before = json.loads(pw.OUT.read_text())
    _put(pw, "live/deploy_costs.json", {"books": {"ai_live": {"2027-01-04": {"recorded": 1.0, "paid": 0.45, "n_recorded": 2, "n": 3}},
                                                 "auto_release": {"2027-01-03": {"recorded": 0.9, "paid": 0.4, "n_recorded": 3, "n": 3}},
                                                 "by_hand": {"2027-01-01": {"recorded": 0.0, "paid": 0.02, "n_recorded": 0, "n": 1}}}})
    r = pw.main(T + 900)
    assert r["new_events"] == [] and r["totals"] == before["totals"]                      # 帳簿の数と出来事はそのまま
    assert r["sum"]["deploys"] == 7 and r["sum"]["loss_usd"] == pytest.approx(2.2 - 0.55 - 0.5 + 0.02)
    v = r["view"]
    assert v["deploy_usd"] == pytest.approx(0.87) and v["deploys"] == 7 and v["net_usd"] == pytest.approx(v["trade_usd"] - 0.87)
    assert r["days"]["2027-01-01"]["by_hand"]["deploys"] == 1 and pw.main(T + 1800)["days"] == r["days"]      # 毎回足しても、二重にならない


def test_the_recount_file_matches_the_old_ledgers():
    """数え直した表の「帳簿の額」は、12-31 までの記録（画面に出ていた 101 回・13.65 ドル）と同じ。実際の額は 106 本・6.45 ドル。"""
    b = json.loads((ROOT / "live" / "deploy_costs.json").read_text(encoding="utf-8"))["books"]
    rows = [v for d in b.values() for v in d.values()]
    assert round(sum(v["recorded"] for v in rows), 2) == 13.65 and sum(v["n_recorded"] for v in rows) == 101
    assert round(sum(v["paid"] for v in rows), 2) == 6.45 and sum(v["n"] for v in rows) == 106
    assert all(v["paid"] > 0 and v["n"] > 0 for v in rows)
