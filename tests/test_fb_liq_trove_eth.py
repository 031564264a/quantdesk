"""bots/fb_liq_trove_eth のテスト（ネットワークなし。rpc を手元のにせものに差し替える）。

確かめること：試算する取引が相手と同じ（TroveManager.batchLiquidateTroves を仮の送り主から直接。override なし）、
受け取りは Multicall3 経由の WETH の残高の差で測る、清算できる id の特定、同じ Trove は 1 回だけ数える、won_race / lost_race。
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_trove_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18
COMP = 375 * 10 ** 14 + 5 * 10 ** 16        # 0.0375 WETH ＋ 担保 10 WETH の 0.5%


def A(n):
    return "0x%040x" % n


# ---------- 決まり ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and u.STEP_BUDGET_SEC < u.INTERVAL_SEC
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "capital: ガスだけ", "guarantor: none"):
        assert key in man
    assert u.EVIDENCE_TX in man and u.TROVE_MANAGER in man and all(e in man for e in u.EARNERS)
    head = src.split('"""', 2)[1]
    assert u.EARNER in head and u.EVIDENCE_TX in head
    # フラッシュローンで包む形ではないので本番用の契約は付けない。依頼（intents）も出さない。state override も使わない
    body = src.split('"""', 2)[2]
    assert not (UNITDIR / "live").exists() and "intents" not in body and "stateDiff" not in body
    assert all(len(a) == 42 and a == a.lower() for a in u.EARNERS + (u.TROVE_MANAGER, u.WETH))


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


# ---------- 計算 ----------

def test_math_and_calldata():
    got, cost, net = u.net_usd(COMP, 500_000, 2 * 10 ** 9, 2000.0)       # 0.0875 WETH ＝ 175 ドル、ガス 0.001 ETH ＝ 2 ドル
    assert got == pytest.approx(175) and cost == pytest.approx(2) and net == pytest.approx(173)
    assert u.chunks(list(range(5)), 2) == [[0, 1], [2, 3], [4]] and u.chunks([], 3) == []
    d = u.batch_data([7, 2 ** 200])
    assert d[:4] == u.S_BATCH and decode(["uint256[]"], d[4:])[0] == (7, 2 ** 200)
    assert u.RULE_ETH_COMP == int(0.0375 * E18)


# ---------- にせのチェーン ----------

class FakeChain:
    """TroveManager・WETH・Aave のオラクル・Multicall を手元の値で答える。Trove は 400 個、清算できるのは self.bad の id だけ。"""

    def __init__(self, n=400):
        self.head = 25_000_000
        self.tm, self.weth = u.TROVE_MANAGER, u.WETH
        self.prov, self.oracle = A(0x9801), A(0x0AC1E)
        self.ids = [10 ** 30 + i for i in range(n)]
        self.bad = {}                 # id → 受け取る WETH
        self.status = {}              # 一覧から消えた id → 状態
        self.count_ok = True
        self.batch_error = u.sel("NothingToLiquidate()")
        self.direct_ok = True
        self.price = 2000 * 10 ** 8
        self.gas = 500_000
        self.logs, self.txs = [], {}
        self.direct_calls, self.batches, self.methods = [], [], []

    def batch(self, data):
        ids = decode(["uint256[]"], data[4:])[0]
        got = sum(self.bad.get(i, 0) for i in ids)
        if got == 0:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + self.batch_error.hex()})
        return ids, got

    def one(self, to, data, mc=None):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == self.tm:
            if s == u.S_COUNT and self.count_ok:
                return encode(["uint256"], [len(self.ids)])
            if s == u.S_ID_AT:
                return encode(["uint256"], [self.ids[decode(["uint256"], arg)[0]]])
            if s == u.S_STATUS:
                i = decode(["uint256"], arg)[0]
                if self.status.get(i) == "unreadable":
                    raise u.RpcError({"code": 3, "message": "execution reverted"})
                return encode(["uint256"], [self.status.get(i, 1 if i in self.ids else 0)])
            if s == u.S_BATCH and mc is not None:
                ids, got = self.batch(data)
                self.batches.append(len(ids))
                mc["got"] = mc.get("got", 0) + got
                return b""
        if to == self.weth and s == u.S_BALANCE and mc is not None:
            assert decode(["address"], arg)[0].lower() == u.MULTICALL3.lower()
            return encode(["uint256"], [123 + mc.get("got", 0)])
        if to == u.AAVE_POOL.lower() and s == u.S_PROVIDER:
            return encode(["address"], [self.prov])
        if to == self.prov and s == u.S_ORACLE:
            return encode(["address"], [self.oracle])
        if to == self.oracle and s == u.S_PRICE:
            assert decode(["address"], arg)[0].lower() == self.weth
            return encode(["uint256"], [self.price])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(2 * 10 ** 9)
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.TROVE_MANAGER and "topics" not in f
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_getTransactionByHash":
            return self.txs.get(params[0])
        if method == "eth_estimateGas":
            assert len(params) == 1 and params[0]["to"] == u.TROVE_MANAGER and params[0]["from"] == u.DRY_OWNER
            return hex(self.gas)
        if method == "eth_call":
            assert len(params) == 2             # state override は使わない（元手が要らない取引）
            tx = params[0]
            to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
            if to == u.MULTICALL3.lower():
                _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
                mc, out = {}, []
                for t, d in calls:
                    try:
                        out.append((True, self.one(t, d, mc)))
                    except u.RpcError as e:
                        out.append((False, bytes.fromhex(e.data[2:])))
                return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
            if to == self.tm and data[:4] == u.S_BATCH:
                # 本番で送るのと同じ取引：仮の送り主から TroveManager を直接
                assert tx["from"] == u.DRY_OWNER
                ids, _ = self.batch(data)
                self.direct_calls.append(list(ids))
                if not self.direct_ok:
                    raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0xdeadbeef"})
                return "0x"
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)

    def liquidated_by(self, trove, sender, tx="0x77"):
        """他人が Trove を清算した：一覧から消え、状態が closedByLiquidation になり、TroveManager にログが出る。"""
        self.ids.remove(trove)
        self.bad.pop(trove, None)
        self.status[trove] = u.STATUS_LIQUIDATED
        self.head += 5
        self.logs.append({"address": self.tm, "blockNumber": hex(self.head - 2), "transactionHash": tx, "topics": ["0x01"], "data": "0x"})
        self.txs[tx] = {"from": sender, "blockNumber": hex(self.head - 2),
                        "input": "0x" + u.batch_data([trove]).hex()}


def test_quiet_day_is_no_opportunity(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["troves"] == 400 == r["trove_count_onchain"] and r["chunks"] == 3 == r["probed_chunks"] and r["liquidatable_now"] == 0
    assert r["fail_kind"] == {"no_opportunity": 1} and r["probe_reverts"] == {"NothingToLiquidate": 3} and r["candidates"] == []
    assert ch.direct_calls == [] and "eth_gasPrice" not in ch.methods and "eth_estimateGas" not in ch.methods
    json.dumps(r), json.dumps(st)
    # 2 回目：ログが無ければ一覧は読み直さない（試しの 3 回と残高だけ）
    n = len(ch.methods)
    ch.head += 5
    u.step(st)
    assert ch.methods[n:].count("eth_call") == 3


def test_finds_troves_and_counts_once_then_won_race(monkeypatch):
    ch = FakeChain()
    t1, t2 = ch.ids[7], ch.ids[333]
    ch.bad = {t1: COMP, t2: 375 * 10 ** 14}
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["liquidatable_now"] == 2 and r["opportunities"] == 2 and r["sim_positive_step"] == 1 and r["positive"] == 1
    # 本番と同じ取引：見つけた 2 つの id だけを渡す
    assert ch.direct_calls == [[t1, t2]]
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["troves"] == [str(t1), str(t2)] and c["each_weth"] == [0.0875, 0.0375]
    assert c["received_weth"] == pytest.approx(0.125) and c["rule_min_weth"] == pytest.approx(0.075) and c["gas_src"] == "estimate"
    assert c["calldata"] == {"to": u.TROVE_MANAGER, "selector": "0x" + u.S_BATCH.hex(), "bytes": 4 + 32 * 4}
    # 0.125 WETH × 2000 ＝ 250 ドル − ガス（500,000 × 2 gwei × 2000 ＝ 2 ドル）
    assert r["est_net_usd"] == pytest.approx(248) and r["eth_usd"] == 2000 and r["open_episodes"] == 2
    assert "intents" not in r and not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ Trove は数え直さない
    ch.head += 5
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 2 and r2["opportunities"] == 0
    assert len(ch.direct_calls) == 1
    # まねた相手が t1 を清算した（こちらがプラスを見た後）→ won_race。t2 は価格が戻って清算できなくなった → 機会が閉じるだけ
    ch.liquidated_by(t1, u.EARNER)
    ch.bad = {}
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["open_episodes"] == 0
    w = r3["won_examples"][0]
    assert w["trove"] == str(t1) and w["their_tx"] == "0x77" and w["liquidator"] == u.EARNER and w["their_block"] > w["our_block"]
    assert r3["troves"] == 399 and r3["tm_txs_seen"] == 1 and r3["fail_kind"] == {"no_opportunity": 1}
    assert r3["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}


def test_lost_race_and_unknown_and_closed_by_owner(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    u.step(st)
    a, b, c = ch.ids[1], ch.ids[2], ch.ids[3]
    ch.liquidated_by(a, A(0x51), "0x88")           # こちらが見る前に清算された → lost_race
    ch.ids.remove(b)
    ch.status[b] = 2                                # 借り手が自分で閉じた → 数えない
    ch.ids.remove(c)
    ch.status[c] = "unreadable"                     # 状態が読めない → unknown
    r = u.step(st)
    assert r["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r["fail_kind"].get("race_lost") == 1
    assert r["lost_examples"] == [{"trove": str(a), "their_block": ch.head - 2, "their_tx": "0x88", "liquidator": A(0x51)}]
    assert r["top_liquidators"] == [(A(0x51), 1)] and r["earner_seen"] == 0 and r["troves"] == 397


def test_direct_revert_and_negative_and_no_price(monkeypatch):
    ch = FakeChain()
    ch.bad = {ch.ids[0]: COMP}
    ch.direct_ok = False
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["fail_kind"] == {"sim_revert_protocol": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0
    assert r["candidates"][0]["result"] == "sim_revert_protocol" and r["probe_reverts"].get("direct:0xdeadbeef") == 1
    ch.head += 5
    r2 = u.step(st)                                  # だめだった Trove はしばらく飛ばす
    assert r2["opportunities"] == 0 and len(ch.direct_calls) == 1 and r2["liquidatable_now"] == 1

    ch = FakeChain()
    ch.bad = {ch.ids[0]: COMP}
    ch.gas = 60_000_000                              # ガス 0.12 ETH ＝ 240 ドル > 175 ドル
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"sim_negative": 1} and r["sim_positive_step"] == 0 and r["candidates"][0]["net_usd"] == pytest.approx(-65)

    ch = FakeChain()
    ch.bad = {ch.ids[0]: COMP}
    ch.price = 5                                     # ありえない価格 → 数えない
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"price_unreliable": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0


def test_wrong_abi_shows_up(monkeypatch):
    ch = FakeChain()
    ch.count_ok = False                              # getTroveIdsCount が無い → 止まる
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0
    ch = FakeChain()
    ch.batch_error = bytes.fromhex("12345678")       # 試しの呼び出しが別の理由でリバート → 隠さず出す
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["probe_reverts"] == {"0x12345678": 3} and r["fail_kind"] == {"sim_revert_protocol": 1, "no_opportunity": 1}
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0


def test_budget_rotates_through_chunks(monkeypatch):
    ch = FakeChain(n=600)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    u.step(st)
    assert st["cursor"] == 0
    clock = iter([0.0] * 3 + [100.0] * 50)           # 始まりの 1 回 ＋ 試し 2 回のあとで時間切れ（4 組のうち 2 組）
    monkeypatch.setattr(u.time, "time", lambda: next(clock))
    r = u.step(st)
    assert r["budget_cut"] == 1 and r["probed_chunks"] == 2 and st["cursor"] == 2
