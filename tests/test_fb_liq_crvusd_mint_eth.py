"""bots/fb_liq_crvusd_mint_eth のテスト。ネットワークなし（偽の RPC：工場・Controller・AMM・Quoter・Curve・Multicall3 のまね）。"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_crvusd_mint_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
CTRL = ["0x" + "c0" * 19 + "00", "0x" + "c0" * 19 + "01"]
AMMS = ["0x" + "a0" * 19 + "00", "0x" + "a0" * 19 + "01"]
A, B, C, D = ("0x" + x * 20 for x in ("1a", "1b", "1c", "1d"))
TAKER, BUILDER = "0x" + "7a" * 20, "0x" + "b1" * 20
PX = {u.WBTC: (48_000, 8), u.TBTC: (10_000, 18), u.WETH: (1_500, 18)}      # Quoter の売り値（USDC／1 枚）。tBTC は浅い売り場のまね
ORACLE = 50_000 * E18


def w(v):
    return encode(["uint256"], [v])


def a32(a):
    return encode(["address"], [a])


class Chain:
    """市場 0＝WBTC、市場 1＝tBTC。users：{(市場, 人): {debt, health, coll, stable}}（debt・stable は 18 桁）。"""

    def __init__(self):
        self.head, self.calls, self.logs, self.block, self.liq_msg = 100, [], [], None, "Not enough rekt"
        self.sim, self.sims, self.receipt = None, [], None      # sim(借りる額, 道, 下限, 払い) → 残る USDC か、断りの data
        self.colls = [u.WBTC, u.TBTC]
        self.users = {
            (0, A): {"debt": 230_000 * E18, "health": 12 * 10 ** 15, "coll": 2 * 10 ** 8, "stable": 150_000 * E18},
            (0, B): {"debt": 50_000 * E18, "health": 40 * 10 ** 16, "coll": 3 * 10 ** 8, "stable": 0},
            (0, C): {"debt": 50 * E18, "health": -10 ** 15, "coll": 10 ** 5, "stable": 0},                          # 端数の人（見ない）
            (1, D): {"debt": 500_000 * E18, "health": 2 * 10 ** 16, "coll": 6 * E18, "stable": 260_000 * E18},
        }

    def loans(self, mi):
        return [a for (i, a) in self.users if i == mi]

    def one(self, to, data):
        s, arg = bytes(data[:4]), bytes(data[4:])
        if to == u.FACTORY:
            if s == u.S_NCOLL:
                return w(2)
            i = int.from_bytes(arg[:32], "big")
            return a32({u.S_CTRL: CTRL, u.S_AMM: AMMS, u.S_COLL: self.colls}[s][i])
        if to in CTRL:
            mi = CTRL.index(to)
            if s == u.S_NLOANS:
                return w(len(self.loans(mi)))
            if s == u.S_LOANS:
                return a32(self.loans(mi)[int.from_bytes(arg[:32], "big")])
            x = self.users.get((mi, "0x" + arg[12:32].hex()))
            if s == u.S_DEBT:
                return w(x["debt"] if x else 0)
            if x is None:
                return None
            if s == u.S_HEALTH:
                return encode(["int256"], [x["health"]])
            if s == u.S_STATE:
                return encode(["uint256[4]"], [[x["coll"], x["stable"], x["debt"], 10]])
            if s == u.S_TTL:
                return w(max(0, x["debt"] - x["stable"]))
        if to in AMMS and s == u.S_ORACLE:
            return w(ORACLE)
        if to == u.QUOTER and s == u.S_QUOTE:
            path, amt = decode(["bytes", "uint256"], arg)
            px, dec = PX["0x" + path[:20].hex()]
            return w(amt * px * 10 ** 6 // 10 ** dec)
        if to == u.CURVE_USDC and s == u.S_GETDY:
            return w(decode(["int128", "int128", "uint256"], arg)[2] * 10 ** 12)
        return None

    def rpc(self, method, params, timeout=25):
        self.calls.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 8)
        if method == "eth_getLogs":
            assert params[0]["topics"][0] == u.T_LIQUIDATE and params[0]["address"] in CTRL
            return [lg for lg in self.logs if lg["topics"][2] == params[0]["topics"][2]]
        if method == "eth_getBlockByNumber":
            return self.block
        if method == "eth_getTransactionReceipt":
            if self.receipt is None:
                raise u.RpcError({"message": "not found"})
            return self.receipt
        tx = params[0]
        if tx["to"] == u.DRY_ADDR:
            assert tx["from"] == u.DRY_OWNER and list(params[2]) == [u.DRY_ADDR] and params[2][u.DRY_ADDR]["code"] == u.RUNTIME and len(params[2][u.DRY_ADDR]["stateDiff"]) == 7
            if method == "eth_estimateGas":
                return hex(1_000_000)
            assert method == "eth_call" and "gas" in tx and tx["data"].startswith("0x" + u.S_TAKE.hex())
            ctrl, user, flash, un, route, mp, bid = decode(u.TAKE_TYPES, bytes.fromhex(tx["data"][10:]))
            self.sims.append((ctrl, user, flash, mp, bid))
            r = self.sim(flash, [tuple(h) for h in route], mp, bid) if self.sim else "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "0" * 128
            if isinstance(r, str) and len(r) > 2:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": r})
            return r if isinstance(r, str) else "0x" + r.to_bytes(32, "big").hex()
        assert method == "eth_call"
        if tx["to"] in CTRL:
            assert tx["data"].startswith("0x" + u.S_LIQ.hex()) and "gas" in tx
            raise u.RpcError({"code": 3, "message": "execution reverted: " + self.liq_msg})
        assert tx["to"] == u.MULTICALL3 and "gas" in tx
        _, calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(tx["data"][10:]))
        out = []
        for to, data in calls:
            r = self.one(to, data)
            out.append((r is not None, r or b""))
        return "0x" + encode(["(bool,bytes)[]"], [out]).hex()

    def liquidated(self, mi, user, by, block, paid_eth):
        x = self.users[(mi, user)]
        tx = "0x" + "ee" * 32
        self.logs.append({"topics": [u.T_LIQUIDATE, "0x" + "0" * 24 + by[2:], "0x" + "0" * 24 + user[2:]], "blockNumber": hex(block), "transactionHash": tx,
                          "transactionIndex": "0x1", "data": "0x" + encode(["uint256"] * 3, [x["coll"], x["stable"], x["debt"]]).hex()})
        self.block = {"miner": BUILDER, "transactions": [{"hash": "0x" + "01" * 32, "from": A, "to": B, "value": "0x0"}, {"hash": tx, "from": "0x" + "5e" * 20, "to": by, "value": "0x0"},
                                                         {"hash": "0x" + "02" * 32, "from": BUILDER, "to": "0x" + "fe" * 20, "value": hex(paid_eth)}]}
        x.update({"debt": 0, "coll": 0, "stable": 0})


@pytest.fixture
def chain(monkeypatch):
    c = Chain()
    monkeypatch.setattr(u, "rpc", c.rpc)
    return c


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    for word in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：いいえ", "純益は未確認", "26,558,465"):
        assert word in src
    for bad in ("private" + "_key", "secret", "mnemonic"):
        assert bad not in src.lower()
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.FACTORY, u.MODEL, "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    assert (UNITDIR / "live" / "Contract.sol").exists() and "0x" + u.S_TAKE.hex() == "0x5949207c"      # 本番用の契約のテストは tests/test_fb_liq_crvusd_mint_eth_live.py
    assert '"' + UNIT + '"' not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 自分では載せない


def test_selectors_and_topic_match_the_chain():
    """12-25 に Controller のコードとログで確かめた番号。"""
    assert u.S_HEALTH.hex() == "8908ea82" and u.S_LIQ.hex() == "bcbaf487" and u.S_TTL.hex() == "1b25cdaf" and u.S_STATE.hex() == "ec74d0a8"
    assert u.T_LIQUIDATE == "0x642dd4d37ddd32036b9797cec464c0045dd2118c549066ae6b0f88e32240c2d0"
    assert u.v3_path((u.WBTC, 500, u.WETH, 500, u.USDC)).hex() == u.WBTC[2:] + "0001f4" + u.WETH[2:] + "0001f4" + u.USDC[2:]
    assert set(u.ROUTES) == {u.WBTC, u.WETH, u.WSTETH, u.TBTC, u.CBBTC, u.WEETH, u.SFRXETH}


def test_math():
    assert u.quote_profit(96_000 * E18, 150_000 * E18, 230_000 * E18) == 16_000 * E18
    assert u.sell_ratio(96_000 * 10 ** 6, 2 * 10 ** 8, 8, ORACLE) == pytest.approx(0.96)
    assert u.sell_ratio(1, 0, 8, ORACLE) == 0.0
    assert u.word_sint(encode(["int256"], [-5])) == -5 and u.word_sint(encode(["int256"], [7])) == 7
    log = {"liquidator": TAKER, "user": A, "block": 105}
    assert u.judge_kind({"quote_positive_block": 104}, log) == "won_race"
    assert u.judge_kind({"quote_positive_block": 105}, log) == "lost_race" and u.judge_kind({}, log) == "lost_race"
    assert u.judge_kind({"quote_positive_block": 1}, None) == "unknown" and u.judge_kind({}, dict(log, liquidator=A)) == "unknown"


def test_step_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=25):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_quiet_step_reads_roster_once(chain):
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and r["positive"] == 0 and r["opportunities"] == 0
    assert r["markets"] == 2 and r["borrowers"] == 4 and r["watched"] == 3 and r["hot"] == 2 and r["broken_now"] == 0     # 端数の C は見ない。B は health 40% で毎回は読まない
    assert [v["user"] for v in r["lowest"]] == [A, D, B] and r["lowest"][0] == {"market": 0, "user": A, "health_pct": 1.2, "debt": 230000.0}
    assert r["watched_debt"] == 780_000
    first = len(chain.calls)
    r2 = u.step(st)
    assert len(chain.calls) - first == 2 and r2["watched"] == 3                 # 2 回目は 番号 ＋ 見張りの 1 本だけ
    json.dumps(st)
    json.dumps(r2)


def break_a(chain, st):
    u.step(st)
    chain.users[(0, A)]["health"] = -3 * 10 ** 15
    chain.head, chain.liq_msg = 101, "ERC20: transfer amount exceeds balance"


GOT = 15_900 * 10 ** 6
COST = 150_000               # ガス 100 万 × 0.1 gwei × 1,500 ドル ＝ 0.15 ドル


def contract(got=GOT):
    """契約のまね：払う前の利益 got。下限を越えた分の bid を払った残りを返す。下限に届かなければ NotEnoughProfit。"""
    def sim(flash, route, mp, bid):
        if got < mp:
            return "0x" + u.sel("NotEnoughProfit(uint256,uint256)").hex() + "0" * 128
        return got - (got - mp) * bid // 10_000
    return sim


def test_broken_user_is_simulated_with_the_contract_and_asked_once(chain):
    st = {}
    break_a(chain, st)
    chain.sim = contract()
    r = u.step(st)
    c = r["candidates"][0]
    # 2 WBTC × 48,000 ＝ 96,000 USDC → 96,000 crvUSD。＋ AMM の 150,000 − 借金 230,000 ＝ +16,000
    assert c["result"] == "quoted" and c["quote_net_crvusd"] == 16000.0 and c["sell_usdc"] == 96000.0 and c["sell_ratio"] == 0.96
    assert c["pay_crvusd"] == 80000.0 and c["open"] == "open" and c["health_pct"] == -0.3
    assert r["broken_now"] == 1 and r["opportunities"] == 1 and r["quote_positive_now"] == 1 and r["quote_positive_cum"] == 1
    mp = int(COST * 1.5) + 1
    kept = GOT - (GOT - mp) * 9_990 // 10_000                                        # 下限 ＋ 越えた分の 0.1%
    assert u.BID_BPS == 9_990 and kept == u.kept_after_bid(GOT, mp) and kept < 17 * 10 ** 6
    assert c["sim"] == "positive" and c["sim_usdc"] == 15900.0 and c["kept_usdc"] == round(kept / 1e6, 2) and c["gas"] == 1_000_000 and c["gas_usd"] == 0.15
    assert c["flash_usdc"] == 80_241.0 and c["route"] == 0 and c["net_usd"] == round((kept - COST) / 1e6, 2) > 0
    assert r["positive"] == 1 and r["sim_positive_step"] == 1 and r["est_net_usd"] == pytest.approx((kept - COST) / 1e6, abs=1e-3)     # 数えるのは払った後に残る分だけ
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == "ethereum"
    ctrl, user, flash, un, route, m_, bid = decode(u.TAKE_TYPES, bytes.fromhex(it[0]["data"][10:]))
    assert it[0]["data"].startswith("0x5949207c") and (ctrl, user, flash, m_, bid) == (CTRL[0], A, 80_241 * 10 ** 6, mp, 9_990)
    assert un == u.NO_UNWRAP and [tuple(h) for h in route] == u.LIVE[u.WBTC][1][0]
    assert chain.sims[-1] == (CTRL[0], A, 80_241 * 10 ** 6, mp, 9_990)               # 依頼と同じ calldata を最後に試している
    assert st["watch"]["0:" + A]["quote_positive_block"] == 101 and st["watch"]["0:" + A]["broken_block"] == 101
    chain.head = 102
    r = u.step(st)
    assert r["opportunities"] == 0 and r["quote_positive_cum"] == 1 and st["quote_net_crvusd_cum"] == 16000.0         # 同じ人は 1 回だけ数える
    assert r["positive"] == 0 and r["sim_positive_step"] == 1 and "intents" not in r                                 # 同じ機会は出し直さない
    chain.sim = contract(GOT * 2)
    assert len(u.step(st)["intents"]) == 1                                                                          # 利益が 2 割より増えたら出し直す
    chain.liq_msg = "Not enough rekt"
    assert u.liquidate_open(st["markets"][0], A) == "closed"
    r = u.step(st)
    assert "sim" not in r["candidates"][0] and "intents" not in r                                                   # 閉じていれば試算もしない


def test_no_intent_when_the_contract_reverts_or_gas_eats_it(chain):
    st = {}
    break_a(chain, st)
    r = u.step(st)                                                                   # 契約の試算が SwapShort（見積もりはプラスでも）
    assert r["candidates"][0]["sim"] == "sim_revert" and r["positive"] == 0 and r["est_net_usd"] == 0.0 and "intents" not in r
    assert r["fail_kind"]["sim_revert_swap"] == 4 and r["errors"] == 0 and len(chain.sims) == 4      # 道 2 本 × 借りる額 2 案
    chain.sim = contract(200_000)                                                    # 利益 0.2 ドル ＜ ガス代 0.15 の 1.5 倍
    r = u.step(st)
    assert r["candidates"][0]["sim"] == "below_gas" and r["positive"] == 0 and "intents" not in r and r["fail_kind"]["sim_negative"] == 1
    assert u.min_profit_for(224_999, COST) is None and u.min_profit_for(225_000, COST) == 225_001 and u.kept_after_bid(100, None) == 100
    chain.sim = lambda *a: "0x"                                                      # 上書きを知らない提供元の空の答えを「黒字」と読まない
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r and r["errors"] >= 1 and r["candidates"][0]["sim"] == "sim_revert"
    chain.sim = lambda flash, route, mp, bid: GOT if not bid else "0x" + u.sel("BadBid()").hex()      # 払いつきの取引だけ断られる
    r = u.step(st)
    assert r["candidates"][0]["sim"] == "bid_revert" and r["positive"] == 0 and "intents" not in r
    assert u.flash_for(0, 1003) == 10 ** 6 and u.flash_for(80_000 * E18, 1003) == 80_241 * 10 ** 6


def test_shallow_collateral_is_not_an_opportunity(chain):
    st = {}
    u.step(st)
    chain.users[(1, D)]["health"] = -10 ** 15
    r = u.step(st)
    c = r["candidates"][0]
    assert c["result"] == "not_sellable" and c["sell_ratio"] == 0.2 and r["opportunities"] == 0 and r["quote_positive_now"] == 0
    assert r["fail_kind"] == {"sim_revert_swap": 1} and r["errors"] == 0


def test_taken_before_we_saw_it_is_lost_race_with_builder_payment(chain):
    st = {}
    u.step(st)
    chain.liquidated(0, A, TAKER, 103, 14_542_991 * 10 ** 12)
    chain.head = 104
    r = u.step(st)
    g = r["gone"][-1]
    assert g["kind"] == "lost_race" and g["liquidator"] == TAKER and g["block"] == 103 and g["tx_index"] == 1 and g["block_txs"] == 3
    assert g["receipt_unread"] and "taker_unwrapped_eth" not in g
    assert g["builder"] == BUILDER and g["builder_paid_eth"] == 14.542991 and g["sender"] == "0x" + "5e" * 20 and g["debt"] == 230000.0
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["fail_kind"]["race_lost"] == 1 and r["errors"] == 0
    assert "0:" + A not in st["watch"] and "0:" + A not in st["roster"] and r["watched"] == 2
    json.dumps(st)


def test_seen_positive_first_is_won_race_and_self_close_is_unknown(chain):
    st = {}
    u.step(st)
    chain.users[(0, A)]["health"] = -3 * 10 ** 15
    chain.head, chain.liq_msg = 101, "transfer failed"
    u.step(st)
    chain.liquidated(0, A, TAKER, 103, 0)
    wd = lambda src, wad: {"address": u.WETH, "topics": [u.T_WITHDRAWAL, "0x" + "0" * 24 + src[2:]], "data": hex(wad)}  # noqa: E731
    chain.receipt = {"to": TAKER, "logs": [wd(TAKER, 6 * E18), wd(TAKER, 556_474 * 10 ** 12), wd(B, 9 * E18), {"address": u.USDC, "topics": [u.T_WITHDRAWAL, "0x" + "0" * 24 + TAKER[2:]], "data": "0x5"}]}
    chain.block["transactions"][-1]["from"] = B                      # 最後の取引が作り手からでない → 支払い 0
    chain.liquidated(1, D, D, 103, 0)                                # 本人が閉じた
    chain.head = 104
    r = u.step(st)
    kinds = {g["user"]: g for g in st["gone"]}
    assert kinds[A]["taker_unwrapped_eth"] == 6.556474 and kinds[A]["builder_paid_eth"] == 0.0     # 取り手の契約がほどいた分だけを足す
    assert kinds[A]["kind"] == "won_race" and kinds[A]["our_quote_net_crvusd"] == 16000.0 and kinds[A]["quote_positive_block"] == 101
    assert kinds[D]["kind"] == "unknown"
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 1}


def test_repaid_without_log_is_unknown(chain):
    st = {}
    u.step(st)
    chain.users[(0, A)].update({"debt": 0, "coll": 0, "stable": 0})
    r = u.step(st)
    assert r["gone"][-1]["kind"] == "unknown" and "liquidator" not in r["gone"][-1] and r["race_cum"]["unknown"] == 1
