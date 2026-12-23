"""12-23 オーナー許可の 2 つ：利息だけで割れる清算を割れる最初のブロックに合わせて送る（interest.py）／Polygon を分けて売る契約に入れ替える。"""
import importlib.util
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / "live" / "bots" / "liq_flash_l2"


def _mod(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    sys.modules[name] = m
    s.loader.exec_module(m)
    return m


I = _mod("interest_1223", BOT / "interest.py")
F = _mod("follow_1223", BOT / "follow.py")
A = "0x" + "aa" * 20
U = "0x" + "11" * 20


@pytest.fixture
def b(monkeypatch, tmp_path):
    m = _mod("bot_1223", BOT / "bot.py")
    monkeypatch.setattr(m, "MODE", "send")
    monkeypatch.setattr(m, "HERE", tmp_path)
    monkeypatch.setattr(m, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(m, "CASH_TOKENS", {"polygon": {A}, "arbitrum": {A}})
    monkeypatch.setattr(m, "log_event", lambda ev: None)
    monkeypatch.setattr(m, "quiet", lambda *a: False)
    return m


def _it(b, chain="polygon", profit=50_000_000, opens=1000, native=0.054, base=250e9, tip=30e9, limits=None):
    lim = {"x_per_tx_usd": 2, "n_daily_loss_usd": 20, **(limits or {})}
    ch = b.Chain(chain, dict(b.CHAINS[chain]), {}, lim, b.Ledger(b.HERE / "l.json"), None)
    ch.contract, ch.reserves = "0x" + "cc" * 20, {A: 1}
    ch.positions = lambda u: ([(A, 1_000_000_000, 6, 10 ** 8, 1000.0)], [(A, 1_300_000_000, 6, 10 ** 8, 1300.0)])
    ch.native_usd, ch.tip_quote, ch.balance_quote = lambda: native, lambda: int(tip), lambda: 10 ** 20
    it = I.Interest(ch, b)
    asked = []

    def rpc(c, m, p, *a, **k):
        if m == "eth_call":
            at = int(p[3]["time"], 16)
            asked.append(at)
            if at < opens:
                raise RuntimeError("execution reverted 0x930bb771")
            return hex(profit)
        if m == "eth_getBlockByNumber":
            return {"number": "0x64", "timestamp": hex(998), "baseFeePerGas": hex(int(base))}
        raise AssertionError(m)
    b.rpc = rpc
    out = []
    ch.send = lambda best, ev, mf, tip_, n, cur=None, limits=None: out.append((best, ev, mf, tip_, cur)) or NS()
    return it, out, asked


def test_next_block_times():
    assert I.next_times([0, 1, 3, 4, 6, 7, 9]) == (10, 12, 11.0 - 0.5 + 0.0)      # 9 の次は 1 秒後、その次は 2 秒後
    assert I.next_times([0, 2, 3, 5, 6, 8, 9]) == (11, 12, 11.0)
    assert I.next_times([0, 12, 24, 36]) == (48, 60, 48.0)


def test_waits_until_it_opens_then_sends_exactly_one(b):
    it, out, asked = _it(b)
    due = [{"user": U, "due_at": 1000}]
    assert it.try_all(due, 999) == [] and not out            # まだ割れていない時刻：送らない
    it.try_all(due, 1000)
    it.try_all(due, 1002)
    assert len(out) == 1
    best, ev, mf, tip, cur = out[0]
    assert best["amount"] == 1_001_000_001 and ev["interest"] and cur == {"before": None, "sent": False}
    assert ev["early_loss_usd"] <= I.EARLY_USD + 1e-6 and mf >= 250e9 * 1.125 + 30e9 and tip >= 30e9


@pytest.mark.parametrize("kw,why", [({"base": 1e14}, "early_loss|cost"), ({"profit": 20_000}, "cost"), ({"limits": {"n_daily_loss_usd": 0}}, "cost|daily")])
def test_does_not_send_when_it_could_lose_too_much(b, kw, why):
    it, out, _ = _it(b, **kw)
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out and U not in it.ch.inflight and any(k.startswith(tuple(why.split("|"))) for k in it.s["skipped"])


def test_bids_up_to_two_dollars_but_never_more(b):
    """12-23 オーナー許可「2ドルに上げてください」：早すぎた・負けた時の損は 1 回 2 ドルまで。Polygon はガス価格の上限も別。"""
    lim = {"max_gas_gwei": {"polygon": 500, "arbitrum": 3}, "interest_max_gwei": {"polygon": 60000}}
    it, out, _ = _it(b, limits=lim)
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    best, ev, mf, tip, _ = out[0]
    assert ev["cap_gas"] == 700_000 and tip > 20_000e9 and 0.5 < ev["early_loss_usd"] <= 2 and ev["gas_cost_cap_usd"] <= 2
    assert it.ch.limits["max_gas_gwei"]["polygon"] == 500            # ふつうの清算の上限は変えない
    it.ch.limits["max_gas_gwei"]["polygon"] = 0
    assert it.limits()["max_gas_gwei"]["polygon"] == 0               # 出さないと決めたチェーンには出さない
    ar, sent, _ = _it(b, chain="arbitrum", profit=8_300_000, native=1476, base=0.02e9, tip=0, limits=lim)
    ar.try_all([{"user": U, "due_at": 1000}], 1000)
    assert sent[0][1]["cap_gas"] == 2_500_000                        # L1 の分が聞けないときは前と同じ上限
    fake = b.rpc
    b.rpc = lambda c, m, p, *a, **k: "0x" + f"{1302:064x}" * 3 if m == "eth_call" and p[0]["to"].endswith("C8") else fake(c, m, p, *a, **k)
    ar.l1 = (0.0, 0)
    assert ar.gas_limit() == 702_604


def test_interest_cap_is_one_number_in_limits(b):
    """12-23 11:00：利息の清算の 1 回の上限は limits.yaml の interest_max_usd だけで決まる。ふつうの清算の 1 回の上限は動かない。"""
    got = {}
    for usd in (None, 2, 10):
        lim = {"max_gas_gwei": {"polygon": 500}, "interest_max_gwei": {"polygon": 400000}, **({"interest_max_usd": usd} if usd else {})}
        it, out, _ = _it(b, limits=lim)
        it.ch.balance_quote = lambda: 10 ** 21
        it.try_all([{"user": U, "due_at": 1000}], 1000)
        ev = out[0][1]
        assert ev["gas_cost_cap_usd"] <= (usd or 2) and ev["early_loss_usd"] <= (usd or 2) and it.ch.limits["x_per_tx_usd"] == 2
        got[usd] = out[0][3]
    assert got[None] == got[2] and got[10] > 4 * got[2] and got[10] > 220_000e9      # 12-05〜09 の勝者は 22 万 gwei
    assert b.load_limits()["interest_max_usd"] == 10 and b.load_limits()["x_per_tx_usd"] == 5      # 10：12-23 オーナー許可。これより上げるのはオーナーが金額を確認してから


def test_kill_switch_and_scanner_are_respected(b):
    it, out, _ = _it(b)
    b.KILL.write_text("")
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out and it.s["skipped"] == {"kill_switch": 1}
    b.KILL.unlink()
    it.ch.inflight[U] = None              # 見張りがもう出している
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out


def test_failed_send_gives_the_user_back(b):
    it, _, _ = _it(b)
    it.ch.send = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nonce too low"))
    with pytest.raises(RuntimeError):
        it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert U not in it.ch.inflight and time.time() - it.fired[U] > I.FIRE_GAP_SEC - 11


def test_mixed_position_is_left_alone(b):
    it, out, asked = _it(b)
    it.ch.positions = lambda u: ([(A, 1, 6, 10 ** 8, 1.0)], [(A, 1, 6, 10 ** 8, 1.0), ("0x" + "bb" * 20, 1, 6, 10 ** 8, 1.0)])
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out and not asked


def test_block_after_next_waits_for_the_build_start(b, monkeypatch):
    it, out, _ = _it(b, opens=1001)
    slept, now = [], [998.2]
    monkeypatch.setattr(I.time, "time", lambda: now[0])
    monkeypatch.setattr(I.time, "sleep", lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)))
    it.last, it.stamps = 99, [987, 989, 990, 992, 993, 995, 996]
    it.step([{"user": U, "due_at": 1001}])        # 998 の次は 999（まだ）、その次は 1001（割れる）
    assert len(out) == 1 and out[0][1]["at"] == 1001
    assert now[0] == pytest.approx(1001.0 - 1.5 + 0.0 + 0.3 - I.SIGN_SEC, abs=0.6)


def test_probe_reports_without_sending(b):
    it, out, asked = _it(b)
    it._rows = (time.time(), [{"user": U, "due_at": 5000, "debt_usd": 1000}])
    it.probe()
    assert it.s["probe"][0]["ok"] and it.s["probe"][0]["profit_usd"] == 50.0 and asked == [5000 + 86400] and not out


# ---- 分けて売る ----
def test_best_split_and_path():
    q = [{1: 520, 2: 1000}, {1: 515, 2: 990}, {1: 400}]
    p, ks = F.best_split(q, 4, 500)
    assert ks == [1, 1, 0] and p == 1035 - 1000 * 10005 // 10000
    assert F.best_split(q, 1, 500)[1] == [1, 0, 0]
    assert F.split_path([b"x" * 43, b"y" * 66], [2, 0]) == b"x" * 43
    bps, legs = F.decode(["uint16[]", "bytes[]"], F.split_path([b"x" * 43, b"y" * 66], [1, 3]))
    assert bps == (2500, 7500) and legs == (b"x" * 43, b"y" * 66)


@pytest.mark.parametrize("split", [True, False])
def test_plan_uses_the_split_only_with_the_new_contract(b, split):
    c, d, usdc = "0x" + "c0" * 20, A, "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359"
    ch = NS(n="polygon", s={}, split=split, c=b.CHAINS["polygon"], positions=lambda u: ([(d, 20_000 * 10 ** 6, 6, 10 ** 8, 20_000.0)], [(c, 30_000 * 10 ** 6, 6, 10 ** 8, 30_000.0)]))
    f = F.Follow(ch, b)
    f.quote = lambda part: [o[2] - o[2] ** 2 // (400_000 * 10 ** 6) for o in part]      # どの道も、量が増えるほど滑る
    plan = f.make_plan(U)
    assert plan[0]["fee"].startswith("split:") is split
    if split:
        bps, legs = F.decode(["uint16[]", "bytes[]"], plan[0]["path"])
        assert len(legs) >= 2 and len({p[23:43] if len(p) > 43 else b"" for p in legs}) == len(legs)
        assert plan[0]["amount"] <= 10_000 * 10 ** 6 and plan[0]["est_usd"] > plan[1]["est_usd"] and not plan[1]["fee"].startswith("split")


# ---- 入れ替え ----
def _ar(tmp_path, monkeypatch, new_code=None):
    m = _mod("ar_1223", ROOT / "live" / "auto_release.py")
    m.SWITCH, m.KILL, m.ENV, m.STATE, m.OUT = (tmp_path / x for x in ("S", "K", "env", "st", "out"))
    m.SWITCH.write_text("")
    runs = []
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: runs.append(a[0]))
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    m.markets = lambda: ["polygon"]
    old, new = "0x" + "1" * 40, "0x" + "2" * 40
    m.ENV.write_text(f"KMS_KEY_ID=abc\nCONTRACT_POLYGON={old}\nCONTRACT_BASE=0x{'3' * 40}\n")
    want = json.loads((BOT / m.SPLIT_ART).read_text())["deployedBytecode"]
    codes, sent = {old: "0xaaaa", new: new_code or want}, []

    def deploy(market, key, send):
        if send:
            sent.append(market)
            return 0, f"status 0x1 契約のアドレス: {new}\n"
        return 0, "残高 $1.0000 / ガス 1 / maxFee 1 gwei / 上限の費用 $0.0200\n"
    import functools
    sp = functools.partial(m.split_redeploy, code=lambda c, a: codes[a])
    go = lambda now: m.main(deploy=deploy, morpho=lambda *a: None, split=sp, now=now)  # noqa: E731
    return m, go, sent, runs, old, new


def test_swap_waits_for_rain_then_happens_once(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    assert time.gmtime(m.SPLIT_NOT_BEFORE)[:5] == (2026, 12, 23, 0, 10)
    go(m.SPLIT_NOT_BEFORE - 60)
    assert not sent and f"CONTRACT_POLYGON={old}" in m.ENV.read_text()
    go(m.SPLIT_NOT_BEFORE + 60)
    r = go(m.SPLIT_NOT_BEFORE + 300)
    env = m.ENV.read_text()
    assert sent == ["polygon"] and env.count("\nCONTRACT_POLYGON=") == 1 and f"CONTRACT_POLYGON={new}" in env and old in env
    assert "KMS_KEY_ID=abc" in env and "CONTRACT_BASE=" in env and r["split_polygon"].startswith("latest") and len(runs) == 1


def test_swap_keeps_the_old_contract_when_the_new_code_is_wrong(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch, new_code="0xbbbb")
    for k in (60, 300):
        r = go(m.SPLIT_NOT_BEFORE + k)
    assert sent == ["polygon"] and not runs and f"CONTRACT_POLYGON={old}" in m.ENV.read_text() and "deploy_failed" in r["split_polygon"]


@pytest.mark.parametrize("bad", ["empty", "error"])
def test_unreadable_code_never_deploys_a_second_copy(tmp_path, monkeypatch, bad):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)

    def code(c, a):
        if bad == "error":
            raise RuntimeError("no capacity for lane")
        return "0x"
    rep, today = {"deployed": []}, {"deploys": 0, "spent_est_usd": 0.0}
    try:
        assert not m.split_redeploy(rep, today, {}, deploy=lambda *a: sent.append(a), code=code, now=m.SPLIT_NOT_BEFORE + 60)
    except RuntimeError:
        assert bad == "error"
    assert not sent


def test_relay_error_is_not_read_as_empty_code(tmp_path, monkeypatch):
    import requests
    m = _ar(tmp_path, monkeypatch)[0]
    monkeypatch.setattr(requests, "post", lambda *a, **k: NS(json=lambda: {"error": {"message": "no capacity"}}))
    with pytest.raises(RuntimeError):
        m.code_at("polygon", "0x" + "1" * 40)


def test_mark_stays_when_the_env_cannot_be_written(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    real = m.os.replace

    def rep(a, b):
        if str(b) == str(m.ENV):
            raise PermissionError("read only")
        return real(a, b)
    monkeypatch.setattr(m.os, "replace", rep)
    for k in (60, 300, 600):
        go(m.SPLIT_NOT_BEFORE + k)
    assert sent == ["polygon"] and f"CONTRACT_POLYGON={old}" in m.ENV.read_text()


def test_split_gets_enough_gas_but_the_batch_stays_bounded():
    s, o = {"fee": "split:7000/3000/1500"}, {"fee": "hop:weth:500/500"}
    assert F.gas_cap(s) >= 3_856_571 * 1.3 and F.gas_cap(o) == 3_000_000
    assert len(F.within_gas([(i, o) for i in range(8)])) == 8
    got = F.within_gas([(i, s) for i in range(3)] + [(i, o) for i in range(3, 8)])
    assert [u for u, _ in got] == [0, 1, 2, 3, 4] and sum(F.gas_cap(p) for _, p in got) <= F.GAS_SPEC
