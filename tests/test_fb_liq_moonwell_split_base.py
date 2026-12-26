"""bots/fb_liq_moonwell_split_base のテスト（ネットワークなし）。

試算する取引の形は、サーバーが証拠の取引の 1 つ前のブロックで動かして成功した eth_call
（requests/rpc/fb-20261219-1430-moonwell-split-shape.json の最後の呼び出し）と 1 バイトも違わないことを確かめる。
"""
import time
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_liq_moonwell_split_base"
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location("fb_liq_moonwell_split_base_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """書き忘れた読み取りが、本物の中継へつなぎに行って待たないようにする。"""
    def refuse(*a, **k):
        raise requests.exceptions.ConnectionError("テストでは通信しない")
    monkeypatch.setattr(u.SESSION, "post", refuse)
    monkeypatch.setattr(u.requests, "post", refuse)
    monkeypatch.setattr(u.WATCH_SESSION, "post", refuse)
    monkeypatch.setattr(u, "WATCH_SEC", 0.0)
    monkeypatch.setattr(u, "DRILL_SEC", 1e12)
    u.LATE["job"] = None

MUSDC = "0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22"
MCBBTC = "0xf877acafa28c19b96727966690b2f44d35ad5976"
MWETH = "0x628ff693426583d9a7fb391e54366292f509d457"
BORROWER = "0x21df358f33a331bd6a3db8c6588ee55e6a03acdc"
POOL = "0xd0b53d9277642d899df5c87a3966a349a798f224"
INC = 107 * 10 ** 16
P_USDC = 10 ** 30          # 6 桁の通貨が 1 ドル
P_WETH = 3000 * 10 ** 18


def agg(results):
    return encode(["(bool,bytes)[]"], [results])


def w(n):
    return n.to_bytes(32, "big")


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == ["使えない import: concurrent.futures"]        # 12-26：大口の試算を同時に行う（fb_liq_euler_multi と同じ書き方）
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == "fb_liq_moonwell_split_base"
    assert u.RELAY == "http://127.0.0.1:8545/paper/base"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: fb_liq_moonwell_split_base", "type:", "template:", "earner_evidence:", "chain: base", "exploration_only: false"):
        assert key in man
    assert u.EARNER in man and u.EARNER_CONTRACT in man
    head = src.split('"""')[1]
    for s in (u.EARNER, u.EARNER_CONTRACT, "0x6e4ffa65", "0x73cc1c47", "0xce5a0a41", "split()"):
        assert s in head
    assert list((ROOT / "notes" / "fb").glob("*fb_liq_moonwell_split_base*.md"))


def test_same_call_as_verified_dry_run():
    req = json.loads((ROOT / "requests/rpc/fb-20261219-1430-moonwell-split-shape.json").read_text(encoding="utf-8"))
    tx, _block, override = req["calls"][-1]["params"]
    data = u.liq_data(0, MWETH, MUSDC, BORROWER, 0x29c4ff3d3a2fe, [(POOL, 0, u.WETH)])
    assert "0x" + u.split_data(MUSDC, data).hex() == tx["data"]
    assert tx["to"].lower() == u.MULTICALL3.lower() and tx["from"] == u.DRY_OWNER and int(tx["gas"], 16) == u.SIM_GAS
    mine = u.dry_override()
    assert set(mine) == set(override) == {u.DRY_ADDR}
    assert mine[u.DRY_ADDR]["code"] == override[u.DRY_ADDR]["code"]
    assert {k: v.lower() for k, v in mine[u.DRY_ADDR]["stateDiff"].items()} == override[u.DRY_ADDR]["stateDiff"]
    # 分配口は RPC の答えの mToken() と同じ組
    assert u.SPLITTERS[MUSDC] == "0x5e868c8c6fd597f436fbe60f1ebd5a3a07b3c320"
    assert u.SPLITTERS[MCBBTC] == "0x5994f9a49e9a5203a63dab2d4a7893f7fe9510ec"
    # 12-19 18:55：mWETH・mEURC の分配口（依頼 fb-20261219-1825-moonwell-splitters-eth-eurc で mToken()・split() を呼んだ先と同じ）
    req2 = json.loads((ROOT / "requests/rpc/fb-20261219-1825-moonwell-splitters-eth-eurc.json").read_text(encoding="utf-8"))
    asked = {c["params"][0]["to"].lower() for c in req2["calls"] if c["method"] == "eth_call"}
    assert u.SPLITTERS[MWETH] == "0x1f0221cf50b97e1b503fb4d616ec1d883e04a7d4" and u.SPLITTERS[MWETH] in asked
    assert u.SPLITTERS["0xb682c840b5f4fc58b20769e691a6fa1305a501a2"] == "0xc75cd0991778143089b69d0aa89e8d50763259ef"
    assert u.SPLITTERS["0xb682c840b5f4fc58b20769e691a6fa1305a501a2"] in asked and len(u.SPLITTERS) == 4
    assert all(k == k.lower() and v == v.lower() for k, v in u.SPLITTERS.items())
    assert u.S_SPLIT.hex() == "f7654176"


def test_split_then(monkeypatch):
    seen = {}

    def fake_call(to, data, frm=None, override=None, gas=None):
        seen.update(to=to, frm=frm, gas=gas, override=override)
        return seen["ret"]

    monkeypatch.setattr(u, "call", fake_call)
    seen["ret"] = agg([(True, b""), (True, w(0x2c6f65f6e07c))])
    assert u.split_then(MUSDC, b"\x01", {"x": 1}) == 0x2c6f65f6e07c
    assert seen["to"] == u.MULTICALL3 and seen["frm"] == u.DRY_OWNER and seen["gas"] == u.SIM_GAS and seen["override"] == {"x": 1}
    # 清算の側が取り消し（現金不足）→ 理由が残る
    seen["ret"] = agg([(True, b""), (False, u.sel("RedeemFailed(uint256)") + w(14))])
    try:
        u.split_then(MUSDC, b"\x01", {})
        raise AssertionError("取り消しを見逃した")
    except u.RpcError as e:
        assert u.classify_revert(e) == ("sim_revert_protocol", "RedeemFailed:14")
    # split() の側が失敗
    seen["ret"] = agg([(False, b""), (True, w(5))])
    try:
        u.split_then(MUSDC, b"\x01", {})
        raise AssertionError("split の失敗を見逃した")
    except u.RpcError as e:
        assert u.classify_revert(e) == ("sim_revert_protocol", "SplitFailed")


def test_split_cash(monkeypatch):
    monkeypatch.setattr(u, "SPLITTERS", {m: u.SPLITTERS[m] for m in (MUSDC, MCBBTC)})      # 分配口が 2 つの市場だけのとき
    state = {"markets": {MUSDC: u.USDC.lower(), MCBBTC: "0xcb", MWETH: u.WETH.lower()}}
    # mUSDC は 10,309 → 1,208,356（証拠と同じ大きさ）、mcbBTC は増えない
    ret = agg([(True, w(10309)), (True, b""), (True, w(1208356)), (True, w(54)), (True, b""), (True, w(54))])
    monkeypatch.setattr(u, "call", lambda to, data, frm=None, override=None, gas=None: ret)
    res = {"fail_kind": {}, "errors": 0}
    assert u.split_cash(state, res) == {MUSDC}
    assert state["split_cash"] == {MUSDC: [10309, 1208356], MCBBTC: [54, 54]}
    # split() が失敗した市場は使わない
    ret = agg([(True, w(10309)), (False, b""), (True, w(10309)), (True, w(54)), (True, b""), (True, w(1814))])
    assert u.split_cash(state, res) == {MCBBTC}
    assert res["split_failed"] == [MUSDC[:10]] and MUSDC not in state["split_cash"]
    # 読めなければ空（理由コードが残る）
    def boom(*a, **k):
        raise RuntimeError("Connection reset")
    monkeypatch.setattr(u, "call", boom)
    assert u.split_cash(state, res) == set() and res["fail_kind"].get("rpc_denied") == 1


def positions(cash_after=1208356, cash_now=10309):
    # 借入 WETH 0.0015、担保 mUSDC（裏付け 5 USDC 相当）と mWETH 少し
    return [
        {"m": MWETH, "bal": 10 ** 6, "borrow": 15 * 10 ** 14, "rate": 10 ** 18, "price": P_WETH, "cash": 10 ** 20},
        {"m": MUSDC, "bal": 5_000_000, "borrow": 0, "rate": 10 ** 18, "price": P_USDC, "cash": cash_after, "cash_now": cash_now},
    ]


def test_pick_pair_only_split_markets():
    pair = u.pick_pair(positions(), 5 * 10 ** 17, INC, only={MUSDC})
    assert pair["m_coll"] == MUSDC and pair["m_debt"] == MWETH
    # 取る担保（ボーナス込み）は split() のあとの現金（1.208356 USDC）を超えない
    assert 0 < pair["repay_usd"] * INC / 1e18 <= 1.208356
    assert pair["cash_now"] == 10309 and pair["cash_capped"] is True
    # 分配口の市場が対象に無ければ組は無い
    assert u.pick_pair(positions(), 5 * 10 ** 17, INC, only={MCBBTC}) is None


def patch_step(monkeypatch, pos, split_ms={MUSDC}, profit=48857000000000, sims=None, live_ok=True):
    monkeypatch.setattr(u, "rpc", lambda method, params, timeout=20: {"eth_blockNumber": hex(71761495), "eth_gasPrice": hex(6 * 10 ** 6)}[method])
    monkeypatch.setattr(u, "load_markets", lambda state, now: state.update(
        markets={MUSDC: u.USDC.lower(), MWETH: u.WETH.lower()}, cf=5 * 10 ** 17, inc=INC, oracle="0x" + "0a" * 20))
    monkeypatch.setattr(u, "scan", lambda state, head, res: [])
    monkeypatch.setattr(u, "shortfalls", lambda state: [(BORROWER, 3 * 10 ** 17)])
    monkeypatch.setattr(u, "eth_price", lambda state: 3000.0)
    monkeypatch.setattr(u, "split_cash", lambda state, res: set(split_ms))
    monkeypatch.setattr(u, "positions_of", lambda state, b: pos)

    def fake_sim(state, borrower, pair, now, deadline, reverts):
        if sims is not None:
            sims.append(pair)
        return {"src": 0, "route": [(POOL, 0, u.WETH)], "repay": pair["repay"], "profit": profit, "data": b"\x00"}

    monkeypatch.setattr(u, "simulate", fake_sim)
    monkeypatch.setattr(u, "gas_of", lambda data: (700_000, "estimate"))
    monkeypatch.setattr(u, "live_dry", lambda data: (True, profit) if live_ok else (False, "SplitFailed"))


def test_step_positive_once_and_intent(monkeypatch):
    sims = []
    patch_step(monkeypatch, positions(), sims=sims)
    state = {}
    r = u.step(state)
    assert r["errors"] == 0, r
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    # 利益 0.000048857 WETH × 3000 = 0.1466 ドル、ガス 700k × 0.006 gwei × 3000 = 0.0126 ＋ L1 0.001
    assert abs(r["est_net_usd"] - (0.146571 - 0.0126 - 0.001)) < 1e-4
    # 本番の依頼：live/Contract.sol の liquidateAfterSplit(分配口, src, mDebt, mColl, borrower, repay, route, minProfit)
    (it,) = r["intents"]
    assert it["chain"] == "base" and "純益" in it["why"] and "to" not in it
    raw = bytes.fromhex(it["data"][2:])
    assert raw[:4] == u.S_LAS
    sp, src_, md, mc, bw, repay, route, minp = decode(
        ["address", "uint8", "address", "address", "address", "uint256", u.HOP, "uint256"], raw[4:])
    assert sp.lower() == u.SPLITTERS[MUSDC] and src_ == 0 and md.lower() == MWETH and mc.lower() == MUSDC and bw.lower() == BORROWER
    assert repay == sims[0]["repay"] and [h[0].lower() for h in route] == [POOL.lower()] and minp == r["candidates"][0]["min_profit"]
    assert r["candidates"][0]["intent"] == 1
    # 本番の契約そのものへの eth_call（live_dry）が通り、利益が試算と同じ
    assert r["live_dry"] == {"ok": 1} and r["candidates"][0]["live_dry"] == "ok"
    assert abs(r["candidates"][0]["live_profit_usd"] - r["candidates"][0]["profit_usd"]) < 1e-9
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["m_coll"] == MUSDC
    # 契約に渡すはずの下限はガス代の 1.5 倍以上（利益は超えない）
    assert 48857000000000 >= c["min_profit"] >= int(1.5 * (0.0126 + 0.001) / 3000 * 1e18)
    assert sims[0]["m_coll"] == MUSDC
    # 同じ借り手の同じ機会は数え直さない
    r2 = u.step(state)
    assert r2["sim_positive_step"] == 0 and r2["positive"] == 0 and r2["sim_positive_now"] == 1
    # 同じ借り手・同じ形の依頼は出し直さない（状況が変わるか、10 分たつまで）
    assert "intents" not in r2 and r2["intent_held"] == {"repeat": 1}
    state["intent_sent"][BORROWER][1] -= u.INTENT_REPEAT_SEC + 1
    assert len(u.step(state)["intents"]) == 1


def test_no_intent_when_margin_is_thin_or_debt_is_not_cash(monkeypatch):
    # 利益 0.000014 WETH × 3000 = 0.042 ドル、ガス 200 万 × 0.006 gwei × 3000 = 0.036 ドル（＋L1 0.001）：ガス後は +0.005 ドルだが、
    # 送る係のガス代の勘定（L2 のガス × 1.2 ＝ 0.0432 ドル）に届かない小口
    patch_step(monkeypatch, positions(), profit=14 * 10 ** 12)
    monkeypatch.setattr(u, "gas_of", lambda data: (2_000_000, "estimate"))
    r = u.step({})
    assert r["positive"] == 1 and "intents" not in r and r["intent_held"] == {"margin": 1}
    assert r["candidates"][0]["intent_held"] == "margin"
    # 同じ利益でも、ガスが軽ければ（70 万 ＝ L2 0.0126 ドル）送る係の勘定を超えるので依頼を出す（L1 の見積もりは倍にしない）
    patch_step(monkeypatch, positions(), profit=2 * 10 ** 13)
    r = u.step({})
    assert r["positive"] == 1 and len(r["intents"]) == 1
    # 利益が残る借入の資産が換金できるお金（WETH・USDC）でなければ依頼を出さない
    state = {"markets": {MWETH: "0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42"}}
    pair = {"m_debt": MWETH, "m_coll": MUSDC}
    best = {"src": 0, "route": [(POOL, 0, u.WETH)], "repay": 10 ** 15, "profit": 10 ** 15}
    assert u.intent_for(state, BORROWER, pair, best, 3.0, 0.03, 2.97, 1000.0) == (None, "debt_not_cash")
    state["markets"][MWETH] = u.WETH.lower()
    it, held = u.intent_for(state, BORROWER, pair, best, 3.0, 0.03, 2.97, 1000.0)
    assert held is None and it["data"].startswith("0x" + u.S_LAS.hex())
    # 返済額が変われば（状況が変わった）すぐ出し直す
    assert u.intent_for(state, BORROWER, pair, best, 3.0, 0.03, 2.97, 1001.0) == (None, "repeat")
    assert u.intent_for(state, BORROWER, pair, dict(best, repay=2 * 10 ** 15), 3.0, 0.03, 2.97, 1002.0)[0] is not None


def test_no_intent_when_live_contract_dry_run_fails(monkeypatch):
    patch_step(monkeypatch, positions(), live_ok=False)
    state = {}
    r = u.step(state)
    assert r["positive"] == 1 and "intents" not in r                    # 試算はプラスでも、本番の契約で通らなければ依頼にしない
    assert r["live_dry"] == {"SplitFailed": 1} and r["intent_held"] == {"live_dry": 1}
    assert BORROWER not in state["intent_sent"]                         # 次の回にもう一度確かめる（出し直しの待ちに入れない）


def test_live_dry_is_the_exact_live_transaction(monkeypatch):
    seen = []

    def fake_rpc(method, params, timeout=20):
        seen.append((method, params))
        return "0x" + (48857000000000).to_bytes(32, "big").hex()
    monkeypatch.setattr(u, "rpc", fake_rpc)
    data = u.las_data(u.SPLITTERS[MUSDC], 0, MWETH, MUSDC, BORROWER, 734817000000000, [(POOL, 0, u.WETH)], 123)
    assert u.live_dry(data) == (True, 48857000000000)
    (method, params), = seen
    tx = params[0]
    # 送る係（live/ai_live.py の execute）が送るのと同じ：from＝owner、to＝本番の契約、data＝依頼の calldata。state override は無い
    assert method == "eth_call" and len(params) == 2 and params[1] in ("latest", u.EYE_TAG)
    assert tx["from"] == u.LIVE_OWNER and tx["to"] == u.LIVE_CONTRACT and tx["data"] == "0x" + data.hex() and int(tx["gas"], 16) == u.SIM_GAS
    from live import ai_live
    assert u.LIVE_OWNER.lower() == ai_live.OWNER.lower()
    # コードが無い番地は空が返る → 失敗として扱う
    monkeypatch.setattr(u, "rpc", lambda method, params, timeout=20: "0x")
    assert u.live_dry(data) == (False, "empty_return")
    # 取り消しは理由の名前で返す
    def boom(method, params, timeout=20):
        raise u.RpcError({"message": "execution reverted", "data": "0x" + u.kec(b"SplitFailed()")[:4].hex()})
    monkeypatch.setattr(u, "rpc", boom)
    ok, why = u.live_dry(data)
    assert ok is False and isinstance(why, str) and why


def test_live_contract_passes_gate_and_differs_from_reviewed_only_at_entry():
    from live import ai_live
    d = UNITDIR / "live"
    src = (d / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(d / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidateAfterSplit" and cfg["chains"] == ["base"]
    assert cfg["contract"] == "CForkSplitLiquidator" and "contract CForkSplitLiquidator {" in src
    assert [a.lower() for a in cfg["args_base"]] == [u.MORPHO.lower(), u.AAVE_POOL.lower(), u.WETH.lower()]
    # 機械の関門（静的検査）を通る。送る係が数える関数番号は、単位の依頼の先頭と同じ
    assert ai_live.static_check(src, cfg["entry"]) == []
    assert ai_live.selector_of(src, cfg["entry"]) == "0x" + u.S_LAS.hex()
    # 外から呼べる（view でない）関数は、入口・コールバック 3 つ・rescue だけ
    names = sorted(n for n, _m, _b in ai_live.functions(ai_live.strip_comments(src)))
    assert names == ["executeOperation", "liquidateAfterSplit", "onMorphoFlashLoan", "rescue", "uniswapV3SwapCallback"]
    # split() の関数番号・失敗は取り消し・owner の確認が split() より先
    body = src[src.index("function liquidateAfterSplit("):src.index("function _liquidate(")]
    assert "splitter.call(abi.encodeWithSelector(0x" + u.S_SPLIT.hex() + "))" in body and "if (!ok) revert SplitFailed();" in body
    assert body.index("if (msg.sender != owner) revert NotOwner();") < body.index("splitter.call(")
    assert body.index("splitter.call(") < body.index("_liquidate(src, mDebt, mColl, borrower, repay, route, minProfit)")
    # Opus が確かめた契約（fb_liq_moonwell_base）との違いは入口の所だけ：足した入口を取り除き、名前を戻すと、コメント以外は 1 文字も違わない
    ref = (ROOT / "bots" / "fb_liq_moonwell_base" / "live" / "Contract.sol").read_text(encoding="utf-8")
    norm = lambda t: " ".join(ai_live.strip_comments(t[t.index("interface IERC20"):]).split())  # noqa: E731
    back = norm(src)
    wrapper = back[back.index("function liquidateAfterSplit("):back.index("function _liquidate(")]
    assert wrapper.count("{") == wrapper.count("}") == 1 and wrapper.rstrip().endswith("}")

    def once(t, a, b):
        assert t.count(a) == 1, a
        return t.replace(a, b)
    back = once(back, wrapper, "")
    back = once(back, "function _liquidate(", "function liquidate(")
    back = once(back, ") private returns (uint256 profit) {", ") external returns (uint256 profit) { if (msg.sender != owner) revert NotOwner();")
    back = once(back, "error SplitFailed(); ", "")
    back = once(back, "contract CForkSplitLiquidator {", "contract CForkLiquidator {")
    assert back == norm(ref)


def test_step_negative_after_gas(monkeypatch):
    patch_step(monkeypatch, positions(), profit=4 * 10 ** 12)      # 0.012 ドル < ガス代 0.0136
    r = u.step({})
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and r["fail_kind"].get("sim_negative") == 1


def test_step_leaves_cash_rich_market_to_base(monkeypatch):
    sims = []
    patch_step(monkeypatch, positions(cash_after=10 ** 9, cash_now=10 ** 9 - 1), sims=sims)
    r = u.step({})
    assert r["left_to_base"] == 1 and r["opportunities"] == 0 and sims == []


def test_step_no_split_cash_reads_nothing(monkeypatch):
    patch_step(monkeypatch, positions(), split_ms=set())
    monkeypatch.setattr(u, "positions_of", lambda state, b: (_ for _ in ()).throw(AssertionError("読まないはず")))
    r = u.step({})
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"].get("no_opportunity") == 1


def test_shortfalls_cached(monkeypatch):
    n = []
    monkeypatch.setattr(u, "shortfalls", lambda state: n.append(1) or [(BORROWER, 7)])
    state = {}
    assert u.shortfalls_cached(state, 1000) == [(BORROWER, 7)]
    assert u.shortfalls_cached(state, 1000 + u.SHORT_TTL - 1) == [(BORROWER, 7)] and len(n) == 1
    u.shortfalls_cached(state, 1000 + u.SHORT_TTL)
    assert len(n) == 2


def test_positions_use_cash_after_split(monkeypatch):
    """分配口のある市場は「split() のあとの現金」を取れる上限にし、今の現金は cash_now に残す。ほかの市場はそのまま。"""
    state = {"markets": {MUSDC: u.USDC.lower(), MWETH: u.WETH.lower()}, "oracle": "0x" + "0a" * 20,
             "split_cash": {MUSDC: [10309, 1208356]}}
    monkeypatch.setattr(u, "call", lambda to, data, frm=None, override=None, gas=None: encode(["address[]"], [[MWETH, MUSDC]]))
    snap = lambda bal, borrow: (True, encode(["uint256"] * 4, [0, bal, borrow, 10 ** 18]))  # noqa: E731
    monkeypatch.setattr(u, "multicall", lambda calls: [snap(10 ** 6, 15 * 10 ** 14), snap(5_000_000, 0),
                                                       (True, w(P_WETH)), (True, w(P_USDC)), (True, w(10 ** 20)), (True, w(10309))])
    pos = {p["m"]: p for p in u.positions_of(state, BORROWER)}
    assert pos[MUSDC]["cash"] == 1208356 and pos[MUSDC]["cash_now"] == 10309
    assert pos[MWETH]["cash"] == 10 ** 20 and "cash_now" not in pos[MWETH]
    pair = u.pick_pair(list(pos.values()), 5 * 10 ** 17, INC, only={MUSDC})
    assert pair["m_coll"] == MUSDC and pair["cash_now"] == 10309 and 0.5 < pair["repay_usd"] * INC / 1e18 <= 1.208356


def test_borrower_without_split_collateral_is_skipped_long(monkeypatch):
    only_weth = [{"m": MWETH, "bal": 10 ** 6, "borrow": 15 * 10 ** 14, "rate": 10 ** 18, "price": P_WETH, "cash": 10 ** 20}]
    monkeypatch.setattr(u, "SPLITTERS", {m: u.SPLITTERS[m] for m in (MUSDC, MCBBTC)})      # 担保の市場に分配口が無い場合
    patch_step(monkeypatch, only_weth)
    st = {}
    r = u.step(st)
    assert r["fail_kind"].get("dust_skipped") == 1 and r["opportunities"] == 0
    left = st["skip"][BORROWER] - __import__("time").time()
    assert left > u.SKIP_OTHER_SEC - 5 > u.SKIP_DUST_SEC


def test_scan_seeds_evidence_borrower_and_reads_back(monkeypatch):
    """最初の回から証拠の借り手を見る。ログが読めなくても借り手 0 人にならない。"""
    asked = []

    def fake_logs(markets, frm, to):
        asked.append((frm, to))
        return []

    monkeypatch.setattr(u, "get_logs", fake_logs)
    st = {"markets": {MUSDC: u.USDC.lower()}}
    res = {"fail_kind": {}, "errors": 0}
    assert u.scan(st, 72_000_000, res) == []
    assert BORROWER in st["borrowers"] and u.SEED_BORROWERS[0] == BORROWER
    assert set(u.SEED_BORROWERS) <= set(st["borrowers"]) and all(len(b) == 42 and b == b.lower() for b in u.SEED_BORROWERS)
    # 12-22：もう動いている単位（fwd がある）の一覧にも足し、その回に清算できるかを読み直す。足し終えたら読み直しを早めない
    st2 = {"markets": st["markets"], "fwd": 72_000_000, "back": 0, "back_floor": 0, "borrowers": {BORROWER: 9}, "short_t": 123}
    u.scan(st2, 72_000_000, res)
    assert set(u.SEED_BORROWERS) <= set(st2["borrowers"]) and st2["borrowers"][BORROWER] == 9 and st2["short_t"] == 0
    st2["short_t"] = 456
    u.scan(st2, 72_000_000, res)
    assert st2["short_t"] == 456
    back = [a for a in asked if a[1] < 72_000_000 - u.FWD_START]
    assert len(back) == u.BACK_CHUNKS == 8 and st["back"] == 72_000_000 - u.FWD_START - 8 * u.LOG_CHUNK


def test_log_range_is_halved_when_refused_and_grows_back(monkeypatch):
    """12-19 18:10：成績表 16 回でログの失敗 32 回（invalid_params・logs_range_too_large）・借り手 1 人のまま → 幅を半分にして読み進める。"""
    limit = {"max": 400}
    asked = []

    def fake_logs(markets, frm, to):
        asked.append((frm, to))
        if to - frm + 1 > limit["max"]:
            raise u.RpcError({"code": -32602, "message": "invalid_params", "data": {"reason": "invalid_params"}})
        return []

    monkeypatch.setattr(u, "get_logs", fake_logs)
    st = {"markets": {MUSDC: u.USDC.lower()}}
    head = 72_000_000
    seen = []
    for i in range(3):
        res = {"fail_kind": {}, "errors": 0}
        u.scan(st, head, res)
        seen.append(res["fail_kind"])
    # 1 回目：新しい側 2000 → 1000、古い側 1000 → 500。2 回目：新しい側 500 → 250、古い側は 250 で読める。3 回目：失敗なし
    assert seen == [{"rpc_range": 2}, {"rpc_range": 1}, {}]         # invalid_params は幅のせいとして数える
    assert st["log_chunk"] == 250 and u.LOG_CHUNK == 2000
    assert res["fail_kind"] == {} and st["fwd"] > head - u.FWD_START and st["back"] < head - u.FWD_START
    assert all(hi <= head - u.LOG_LAG for _, hi in asked)           # 先頭の手前まで
    # 断られなくなったら、続けて読めた回数で幅を戻す
    assert st["log_refused"][0] == 500                              # 断られた幅を覚えていて、すぐには戻さない（行ったり来たりしない）
    for _ in range(5):
        res = {"fail_kind": {}, "errors": 0}
        u.scan(st, head, res)
        assert res["fail_kind"] == {} and st["log_chunk"] == 250
    limit["max"] = 10 ** 9
    st["log_refused"][1] -= u.LOG_RETRY_SEC + 1                     # 1 時間たったら試し直す
    st["log_ok"] = u.LOG_GROW_AFTER - 1
    u.scan(st, head, {"fail_kind": {}, "errors": 0})
    assert st["log_chunk"] == 500
    # 下限より小さくはしない。「logs_range_too_large」も同じ扱い
    limit["max"] = 0
    st["log_chunk"] = u.LOG_MIN_CHUNK

    def too_large(markets, frm, to):
        raise u.RpcError({"code": -32602, "message": "logs_range_too_large; see https://example.invalid"})
    monkeypatch.setattr(u, "get_logs", too_large)
    res = {"fail_kind": {}, "errors": 0}
    u.scan(st, head, res)
    assert st["log_chunk"] == u.LOG_MIN_CHUNK and list(res["fail_kind"]) == ["rpc_range"]
    # 接続切れは幅のせいにしない
    def down(markets, frm, to):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "get_logs", down)
    st["log_chunk"] = 1000
    res = {"fail_kind": {}, "errors": 0}
    u.scan(st, head, res)
    assert st["log_chunk"] == 1000 and list(res["fail_kind"]) == ["rpc_denied"]


def test_back_scan_is_cut_when_log_reading_is_slow(monkeypatch):
    asked = []
    monkeypatch.setattr(u, "get_logs", lambda markets, frm, to: asked.append((frm, to)) or [])
    monkeypatch.setattr(u, "SCAN_BUDGET_SEC", -1)
    st = {"markets": {MUSDC: u.USDC.lower()}}
    res = {"fail_kind": {}, "errors": 0}
    u.scan(st, 72_000_000, res)
    assert res["back_cut"] == 1 and st["back"] == 72_000_000 - u.FWD_START          # 古い側は読まない
    assert asked and all(lo >= 72_000_000 - u.FWD_START for lo, _ in asked)         # 新しい側は読む


def test_split_cash_measures_weth_market_too(monkeypatch):
    """12-19 18:55：mWETH の分配口（RPC の答え：現金 324,075,877,146 wei → split() のあと 13,401,258,926,110,340 wei）も測る。"""
    state = {"markets": {MUSDC: u.USDC.lower(), MWETH: u.WETH.lower()}}
    asked = {}

    def fake_call(to, data, frm=None, override=None, gas=None):
        _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
        asked["calls"] = [(t.lower(), bytes(d)) for t, d in calls]
        return agg([(True, w(79681)), (True, b""), (True, w(777057)), (True, w(324075877146)), (True, b""), (True, w(13401258926110340))])
    monkeypatch.setattr(u, "call", fake_call)
    res = {"fail_kind": {}, "errors": 0}
    assert u.split_cash(state, res) == {MUSDC, MWETH}
    assert state["split_cash"][MWETH] == [324075877146, 13401258926110340]
    assert asked["calls"][3:] == [(MWETH, u.S_CASH), (u.SPLITTERS[MWETH], u.S_SPLIT), (MWETH, u.S_CASH)]


def test_slow_run_defers_intent_to_the_head_of_the_next_run(monkeypatch):
    """12-19 23:45：遅い回の依頼は送る係に届く前に 90 秒を超える（last_ok は回の始まり・成績表は 60 秒に 1 回）。
    遅い回は候補を置くだけにし、次の回の頭で本番の契約に確かめ直して出し、その回は読みに行かずに終える。"""
    sims = []
    patch_step(monkeypatch, positions(), sims=sims)
    monkeypatch.setattr(u, "FRESH_SEC", -1)                 # どの回も「遅い回」扱い
    state = {}
    r = u.step(state)
    assert r["errors"] == 0 and r["positive"] == 1 and "intents" not in r and r["intent_held"] == {"next_run": 1}
    assert r["candidates"][0]["intent_held"] == "next_run" and r["live_dry"] == {"ok": 1}
    (p,) = state["pending"]
    assert p["borrower"] == BORROWER and p["repay"] == sims[0]["repay"] and p["gas"] == 700_000 and BORROWER not in state["intent_sent"]
    json.dumps(state)                                       # 置いた候補は state.json に書ける形
    # 次の回：頭で確かめ直して依頼を出す。借り手の読み（scan）には行かない
    monkeypatch.setattr(u, "FRESH_SEC", 10)
    monkeypatch.setattr(u, "scan", lambda state, head, res: (_ for _ in ()).throw(AssertionError("読みに行った")))
    r2 = u.step(state)
    assert r2["errors"] == 0 and r2["fast_path"] == 1 and r2["positive"] == 0 and r2["sim_positive_step"] == 0
    (it,) = r2["intents"]
    sp, src_, md, mc, bw, repay, route, minp = decode(
        ["address", "uint8", "address", "address", "address", "uint256", u.HOP, "uint256"], bytes.fromhex(it["data"][2:])[4:])
    assert bytes.fromhex(it["data"][2:])[:4] == u.S_LAS and sp.lower() == u.SPLITTERS[MUSDC] and bw.lower() == BORROWER
    assert repay == sims[0]["repay"] and [h[0].lower() for h in route] == [POOL.lower()]
    c = r2["candidates"][0]
    assert c["result"] == "fast_recheck" and c["intent"] == 1 and minp == c["min_profit"]
    assert 48857000000000 >= minp >= int(1.5 * (0.0126 + 0.001) / 3000 * 1e18) and "intent_held" not in r2
    assert "pending" not in state and state["intent_sent"][BORROWER][0].endswith("|0|" + u.route_tag(route)) and r2["sec"] < 20
    # その次の（遅い）回：同じ形は出し直さない・置き直さない
    monkeypatch.setattr(u, "FRESH_SEC", -1)
    monkeypatch.setattr(u, "scan", lambda state, head, res: [])
    r3 = u.step(state)
    assert "intents" not in r3 and r3["intent_held"] == {"repeat": 1} and not state.get("pending")


def test_fast_recheck_failure_falls_back_to_the_normal_run(monkeypatch):
    patch_step(monkeypatch, positions())
    monkeypatch.setattr(u, "FRESH_SEC", -1)
    state = {}
    u.step(state)
    assert len(state["pending"]) == 1
    # 確かめ直しが本番の契約で通らない（先に取られた・状況が変わった）→ 依頼は出さず、ふつうの回を続ける
    patch_step(monkeypatch, positions(), live_ok=False)
    r = u.step(state)
    assert "intents" not in r and r["fast_path"] == 1 and r["fast_candidates"][0]["intent_held"] == "live_dry"
    assert r["live_dry"] == {"SplitFailed": 2} and r["intent_held"] == {"live_dry": 2} and "head" in r and not state.get("pending")
    # 古すぎる候補は確かめ直さずに捨てる
    patch_step(monkeypatch, positions())
    monkeypatch.setattr(u, "FRESH_SEC", 10)
    state["pending"] = [{"t": 0, "borrower": BORROWER}]
    r = u.step(state)
    assert "fast_path" not in r and r["errors"] == 0


def test_multicall_splits_on_out_of_gas(monkeypatch):
    """12-20：まとめ読みが中継のガス上限で落ちたら半分に割って読み直す（件数と順番は変わらない）。"""
    seen = []

    def fake_call(to, data, frm=None, override=None, gas=None):
        part = decode(["bool", "(address,bytes)[]"], bytes(data)[4:])[1]
        seen.append(len(part))
        if len(part) > 40:
            raise u.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 10000000"})
        return encode(["(bool,bytes)[]"], [[(True, p[1]) for p in part]])

    monkeypatch.setattr(u, "call", fake_call)
    calls = [("0x" + "11" * 20, i.to_bytes(4, "big")) for i in range(150)]
    out = u.multicall(calls)
    assert [bytes(r[1]) for r in out] == [c[1] for c in calls]
    assert seen == [150, 75, 37, 38, 75, 37, 38]


def test_multicall_other_errors_still_raise(monkeypatch):
    def fake_call(to, data, frm=None, override=None, gas=None):
        raise u.RpcError({"code": -32603, "message": "Internal error"})

    monkeypatch.setattr(u, "call", fake_call)
    try:
        u.multicall([("0x" + "11" * 20, b"\x00\x00\x00\x01")] * 3)
        assert False
    except u.RpcError:
        pass


# ---------- 12-22：先に取られた清算の理由の記録（lost_reasons・lost_examples） ----------

def _lost_after(monkeypatch, state, blk=71761600, borrower=BORROWER, now_head=71761700):
    """次の回で、他人が borrower を清算したログを読んだことにする。"""
    monkeypatch.setattr(u, "rpc", lambda method, params, timeout=20: {"eth_blockNumber": hex(now_head), "eth_gasPrice": hex(6 * 10 ** 6)}[method])
    lq = {"block": blk, "tx": "0x78", "liquidator": "0x" + "51" * 20, "borrower": borrower, "m_debt": MWETH, "m_coll": MUSDC, "repay": 9}
    monkeypatch.setattr(u, "scan", lambda st, head, res: [lq])
    return u.step(state)


def test_lost_reasons_in_split_unit(monkeypatch):
    def run(pos, **kw):
        patch_step(monkeypatch, pos, **kw)
        st = {"borrowers": {BORROWER: 1}}
        u.step(st)
        st["episodes"] = {}                       # プラスを見た記録が無いとき（won にならない）
        r = _lost_after(monkeypatch, st)
        assert r["race"]["lost_race"] == 1 and r["note_error"] is None and len(r["lost_examples"]) == 1
        e = r["lost_examples"][0]
        assert e["look_block"] == 71761495        # 不足の読み直しは SHORT_TTL ごと。読み直していない回のブロックにはしない
        return r["lost_reasons"], e
    reasons, e = run(positions(), profit=10 ** 9)
    assert reasons == {"sim_negative": 1} and e["judged_block"] == 71761495 and e["skipping"] is True and e["repay"] == 9
    assert run(positions(), live_ok=False)[0] == {"sim_positive:held_live_dry": 1}
    assert run(positions(), split_ms=set())[0] == {"no_split_cash": 1}
    assert run([])[0] == {"no_split_coll": 1}


def test_lost_reason_no_shortfall_and_unknown(monkeypatch):
    patch_step(monkeypatch, positions())
    monkeypatch.setattr(u, "shortfalls", lambda state: [])
    st = {"borrowers": {BORROWER: 1}}
    u.step(st)
    assert _lost_after(monkeypatch, st)["lost_reasons"] == {"no_shortfall": 1}
    r = _lost_after(monkeypatch, st, borrower="0x" + "77" * 20)
    assert r["lost_reasons"] == {"no_shortfall": 1, "unknown_borrower": 1} and len(r["lost_examples"]) == 1
    assert st["race_cum"]["lost_race"] == 1 and st["race_cum"]["unknown"] == 1
    for i in range(700):
        u.note_verdict(st, "0x%040x" % i, "dust", i)
    u.note_look(st, set(st["seen"]), [], 800, True, "waiting")
    assert len(st["seen"]) == u.SEEN_MAX


def test_recording_does_not_change_intents(monkeypatch):
    """記録の関数を何もしないものに替えても、依頼・試算の数・飛ばす相手は同じ。"""
    out = []
    for off in (False, True):
        patch_step(monkeypatch, positions())
        if off:
            for f in ("note_verdict", "note_look", "note_lost"):
                monkeypatch.setattr(u, f, lambda *a: None)
        st = {"borrowers": {BORROWER: 1}}
        r = [u.step(st), u.step(st)]
        out.append([(x.get("intents"), x["fail_kind"], x["opportunities"], x["est_net_usd"], x.get("intent_held"), x["skipped_accounts"]) for x in r]
                   + [sorted(st["skip"])])
    assert out[0] == out[1] and out[0][0][0]


def test_thin_line_follows_gas_price_and_is_not_stuck():
    """12-25：送る下限に届かなかった組の線は、ガスの値段に合わせて動く。前は「その時の現金の 1.2 倍」を消さずに覚え、ガスが安くなった後も止めていた。"""
    # ガスが高い時（0.0147 gwei・L2 のガス代 0.0314 ドル）に現金 100 万で利益 0.035 ドル → 届く見込みの現金は 1.2 × 0.0314 / 0.035 × 1.02 倍
    e = u.thin_entry(1_000_000, 0.035, 0.0314 + u.L1_FEE_USD, 14_700_000)
    assert 1_050_000 < e[0] < 1_100_000 and e[1] == 14_700_000
    assert u.thin_need(e, 14_700_000) == e[0]
    assert u.thin_need(e, 6_000_000) < 600_000                 # 0.006 gwei に下がれば、同じ現金で足りる
    # 前の版が残した形（数 1 つ）と空は、線なしとして測り直す
    assert u.thin_need(1_200_000, 6_000_000) == 0 and u.thin_need(0, 6_000_000) == 0
    # 待っている借り手も、いまのガスの値段で見直す
    state = {"inc": 11 * 10 ** 17, "split_cash": {MUSDC: [10_000, 1_000_000]}, "cash_wait": {BORROWER: [MUSDC, e[0], P_USDC, *e[1:]]}}
    skip = {BORROWER: 9e9}
    u.release_cash_wait(state, skip, {}, 14_700_000)
    assert BORROWER in skip
    u.release_cash_wait(state, skip, {}, 6_000_000)
    assert BORROWER not in skip and BORROWER not in state["cash_wait"]


def test_intent_margin_is_above_contract_floor_and_sender_floor():
    # 送る係は、赤字に見えると払う上限を下げて送る。その下限（実際に使う見込みのガス × 基本料金 1.125 倍 ÷ 成功の見込み 0.95）と、契約に渡す下限（ガス代の 1.5 倍。薄いときは試算の利益まで）は、必ずガス代より上
    assert 1.125 / 0.95 < u.INTENT_MARGIN == 1.2
    assert u.min_profit_floor(1_000_000, 0.012 * 1.2, 0.012) == 1_000_000      # 薄いときは試算どおりでなければ取り消し（12-18 P69）
    for r in (1.45, 1.6, 3.0):                                  # 利益がガス代の r 倍：契約の下限は必ずガス代より上で、試算の利益を超えない
        f = u.min_profit_floor(1_000_000, 0.012 * r, 0.012)
        assert f / 1_000_000 * 0.012 * r > 0.012 * 1.35 and f <= 1_000_000
    # 12-25 に確かめた取り逃し 0xe507719d…（相手の受け取り 0.0349 ドル。うちのガス 137 万 × 0.00514 gwei × 1540 ＝ 0.0109 ドル）は依頼になる
    cost = 1_374_431 * 5_140_000 / 1e18 * 1540 + u.L1_FEE_USD
    state = {"markets": {MUSDC: u.USDC.lower()}}
    best = {"src": 0, "route": [(POOL, 0, u.USDC)], "repay": 535_914, "profit": 34_909}
    it, held = u.intent_for(state, BORROWER, {"m_debt": MUSDC, "m_coll": MCBBTC}, best, 0.0349, cost, 0.0349 - cost, 1000.0)
    assert held is None and it
    # 0x08211fae…（受け取り 0.0173 ドル、0.00884 gwei）は出さない（ガス代に負ける）
    cost = 1_374_431 * 8_840_000 / 1e18 * 1540 + u.L1_FEE_USD
    assert u.intent_for({"markets": state["markets"]}, BORROWER, {"m_debt": MUSDC, "m_coll": MCBBTC}, best, 0.0173, cost, 0.0, 1000.0) == (None, "margin")


def test_intent_found_late_leaves_in_the_same_run_and_ends_it(monkeypatch):
    """12-25 17:00（paper-judge）：10 秒を過ぎて見つけたプラスを次の回に回すと、担保の現金が先に取られていた（12-25 の失敗 4 回とも RedeemFailed:14）。
    45 秒までは同じ回で依頼を出し、残りの借り手は試さずに回を終える（依頼は回の終わりに書き出される）。"""
    sims, other = [], "0x" + "77" * 20
    patch_step(monkeypatch, positions(), sims=sims)
    monkeypatch.setattr(u, "shortfalls", lambda state: [(BORROWER, 3 * 10 ** 17), (other, 2 * 10 ** 17)])
    late = {"by": 0}
    real = u.time.time

    class Clock:
        sleep = staticmethod(u.time.sleep)

        @staticmethod
        def time():
            return real() + late["by"]
    monkeypatch.setattr(u, "time", Clock)
    monkeypatch.setattr(u, "split_cash", lambda state, res: late.update(by=15) or {MUSDC})      # 読み取りに 15 秒かかった回
    state = {}
    r = u.step(state)
    assert r["errors"] == 0 and r["sec"] >= 15 and len(r["intents"]) == 1 and "intent_held" not in r
    assert not state.get("pending") and len(sims) == 1 and r["budget_cut"] == 1
    # 45 秒を過ぎたら、今までどおり次の回の頭で確かめ直す
    late["by"] = 0
    monkeypatch.setattr(u, "split_cash", lambda state, res: late.update(by=46) or {MUSDC})
    state = {}
    r = u.step(state)
    assert "intents" not in r and r["intent_held"]["next_run"] >= 1 and state["pending"]


def test_live_dry_reads_latest_even_when_the_run_is_pinned(monkeypatch):
    """12-25 17:55（paper-judge）：回の始めのブロック（74986904）に固定したまま確かめ、32 秒後（74987063）には取られていたのに ok と答えていた。"""
    seen = []
    monkeypatch.setattr(u, "_rpc_send", lambda method, params, timeout=20: seen.append(params[1]) or "0x" + w(5).hex())
    monkeypatch.setitem(u.PIN, "block", "0x4783718")
    assert u.live_dry(b"\x00") == (True, 5)
    assert seen == ["latest"] and u.PIN["block"] == "0x4783718"         # 確かめだけ最新。ほかの読み取りの固定は残る
    u.call(MUSDC, b"\x00")
    assert seen[-1] == "0x4783718"

    def broken(method, params, timeout=20):
        raise u.RpcError({"code": 3, "message": "execution reverted"})
    monkeypatch.setattr(u, "_rpc_send", broken)
    assert u.live_dry(b"\x00")[0] is False and u.PIN["block"] == "0x4783718"


def test_simulate_tries_routes_together(monkeypatch):
    """道 8 本を同時に試し、通ったらいちばん良い道だけ小さい額も比べる（前は 1 本ずつ最大 32 回）。"""
    tried, mode = [], {"fail_full": False, "half_better": False}
    pools = ["0x" + f"{i:040x}" for i in range(1, 9)]

    def then(m_coll, data, override):
        a = decode(["uint8", "address", "address", "address", "uint256", u.HOP, "uint256"], data[4:])
        repay, pool = a[4], int(a[5][0][0], 16)
        tried.append((repay, pool))
        time.sleep(0.05)
        if mode["fail_full"] and repay == 1000:
            raise u.RpcError({"code": 3, "message": "execution reverted"})
        return (5000 if mode["half_better"] and repay == 500 else repay) + pool
    monkeypatch.setattr(u, "split_then", then)
    monkeypatch.setattr(u, "routes_for", lambda *a: [[(p, 0, u.WETH)] for p in pools])
    state = {"markets": {MUSDC: u.USDC, MWETH: u.WETH}}
    pair = {"m_coll": MUSDC, "m_debt": MWETH, "repay": 1000}
    t = time.time()
    best = u.simulate(state, BORROWER, pair, 0, 9e9, [])
    assert best["repay"] == 1000 and best["profit"] == 1008 and best["route"][0][0] == pools[7]
    assert len(tried) == 11 and time.time() - t < 0.5                      # 1 本ずつなら 32 本 × 0.05 = 1.6 秒
    mode["half_better"] = True                                             # 小さい額の方が得なら、そちらを選ぶ
    assert u.simulate(state, BORROWER, pair, 0, 9e9, [])["repay"] == 500
    mode.update(fail_full=True, half_better=False)
    tried.clear()
    rev = []
    assert u.simulate(state, BORROWER, pair, 0, 9e9, rev)["repay"] == 500  # 全額が通らなければ次の額を全部の道で
    assert len(rev) == 8 and len([x for x in tried if x[0] == 500]) == 8
    tried.clear()
    assert u.simulate(state, BORROWER, pair, 0, 0, []) is None and not tried      # 持ち時間が無ければ試さない


# ---------- 12-26：現金が急に増えた時の先回し（big_first）と、大口だけのガス代 ----------
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
USDC_ = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
ROUTE = [(POOL, 0, USDC_)]


def big_state(now=1000, cap=500 * 10 ** 6):
    e = {"t": now, "m_debt": MUSDC, "cap": cap, "price": P_USDC, "colls": {MCBBTC: [10 ** 7, 6 * 10 ** 32]}}      # 0.1 cbBTC ＝ 6,000 ドル
    return {"markets": {MUSDC: USDC_, MCBBTC: CBBTC}, "inc": INC, "cf": 5 * 10 ** 17, "ready": {BORROWER: e},
            "routes": {CBBTC + "|" + USDC_: {"t": now, "r": [ROUTE]}}}


def fake_send(now_cash, after, profit, seen):
    def f(method, params, timeout=20):
        tx, tag = params[0], params[1]
        assert method == "eth_call" and tag in ("latest", u.EYE_TAG)
        if tx["to"] == u.MULTICALL3:
            return "0x" + agg([(True, w(now_cash)), (True, b""), (True, w(after))]).hex()
        seen.append(tx)
        assert tx["to"] == u.LIVE_CONTRACT and tx["from"] == u.LIVE_OWNER
        if profit is None:
            raise u.RpcError({"message": "execution reverted"})
        return "0x" + w(profit).hex()
    return f


def test_big_cash_goes_first_with_one_intent(monkeypatch):
    seen, res, st = [], {"opportunities": 0}, big_state()
    monkeypatch.setattr(u, "rpc_now", fake_send(262881, 262881, 8_120_780, seen))      # 262,881 sats ＝ 約 158 ドル。市場に直接入った現金でも取る
    assert u.big_step(st, res, 1000) is True and "big_error" not in res
    assert len(res["intents"]) == 1 and 1 <= len(seen) <= u.BIG_TRY
    args = decode(["address", "uint8", "address", "address", "address", "uint256", u.HOP, "uint256"], bytes.fromhex(res["intents"][0]["data"][10:]))
    assert args[2:5] == (MUSDC, MCBBTC, BORROWER) and args[7] == int(8_120_780 * u.BIG_KEEP)
    assert 130e6 < args[5] < 158e6 / 1.07                      # 返済は分配後の現金で取れる額まで
    assert st["big_log"][-1]["passed"] == len(seen)


def test_big_first_stays_quiet(monkeypatch):
    for now_cash, after, profit in ((17, 355, 10 ** 6), (17, 262881, None)):      # 現金が小さい・全部取り消し
        res, st = {"opportunities": 0}, big_state()
        monkeypatch.setattr(u, "rpc_now", fake_send(now_cash, after, profit, []))
        assert u.big_step(st, res, 1000) is False and "intents" not in res and "big_error" not in res
    res, st = {"opportunities": 0}, big_state(now=1000 - u.READY_TTL)      # 古い準備は使わない
    monkeypatch.setattr(u, "rpc_now", lambda *a, **k: 1 / 0)
    assert u.big_step(st, res, 1000) is False and st["ready"] == {}
    res = {"opportunities": 0}
    assert u.big_step(big_state(), res, 1000) is False and "ZeroDivisionError" in res["big_error"]      # 失敗してもふつうの回は続く


def test_ready_keeps_only_sellable_debt_and_split_collateral():
    st = {"markets": {MUSDC: USDC_, MCBBTC: CBBTC, "0xaa": "0xbb"}, "cf": 5 * 10 ** 17, "inc": INC}
    pos = [{"m": MUSDC, "bal": 0, "borrow": 100 * 10 ** 6, "rate": 10 ** 18, "price": P_USDC}, {"m": MCBBTC, "bal": 1000, "borrow": 0, "rate": 10 ** 18, "price": 6 * 10 ** 32}]
    u.note_ready(st, BORROWER, pos, 5)
    assert st["ready"][BORROWER]["cap"] == 50 * 10 ** 6 and list(st["ready"][BORROWER]["colls"]) == [MCBBTC]
    u.note_ready(st, BORROWER, [{**pos[0], "m": "0xaa"}, pos[1]], 6)
    assert BORROWER not in st["ready"]                          # 借入が換金できるお金でなければ用意しない
    for i in range(u.READY_MAX + 5):
        u.note_ready(st, f"0x{i:040x}", pos, i)
    assert len(st["ready"]) == u.READY_MAX


def test_big_bid_is_only_for_large_profit_and_always_leaves_a_margin(monkeypatch):
    from live import ai_live as a
    assert a.BIG_BID == {"fb_liq_moonwell_split_base": 0.1}      # 12-26 オーナーが許可した 1 単位だけ。割合は 30 日の実測で決めた
    fee, _ = a.big_bid("fb_liq_moonwell_split_base", "base", {"big_bid_max_gwei": {"base": 5}}, "0x" + u.las_data(u.SPLITTERS[MCBBTC], 0, MUSDC, MCBBTC, BORROWER, 10 ** 8, ROUTE, 9).hex(),
                       "0x" + w(10).hex(), 25.0, 5.0, 1_300_000, 12 * 10 ** 6, 10 ** 6, 1574.0, 10 ** 18)
    assert 1.2 * 10 ** 9 < fee < 1.24 * 10 ** 9                 # 25 ドルの 1 割
    monkeypatch.setattr(a, "best_share", lambda got, top: top)
    monkeypatch.setitem(a.BIG_BID, "fb_liq_moonwell_split_base", 0.8)                # ここから下は、割合を上げても上限と守りが効くこと
    lim = {"big_bid_max_gwei": {"base": 5}}
    unit, gas, g = "fb_liq_moonwell_split_base", 1_300_000, 10 ** 9
    profit = 8_120_780
    data = "0x" + u.las_data(u.SPLITTERS[MCBBTC], 0, MUSDC, MCBBTC, BORROWER, 10 ** 8, ROUTE, int(profit * u.BIG_KEEP)).hex()
    ask = lambda un=unit, ch="base", d=data, got=8.12, room=5.0, bal=10 ** 18, l=lim: a.big_bid(un, ch, l, d, "0x" + w(profit).hex(), got, room, gas, 12 * 10 ** 6, 10 ** 6, 1574.0, bal)  # noqa: E731,E741
    fee, tip = ask()
    assert 2.3 * g < fee < 2.5 * g and 0 < tip < fee and gas * fee / 1e18 * 1574 <= 5.0      # 1 回 5 ドルが先に止める
    fee2, _ = ask(got=2.0)
    assert gas * fee2 / 1e18 * 1574 <= 2.0 * 0.8 + 1e-9
    thin = "0x" + u.las_data(u.SPLITTERS[MCBBTC], 0, MUSDC, MCBBTC, BORROWER, 10 ** 8, ROUTE, profit // 2).hex()
    assert gas * ask(d=thin, got=2.0)[0] / 1e18 * 1574 <= 2.0 * 0.45 + 1e-6      # 契約の下限が低い依頼では、その分しか払わない
    assert gas * ask(bal=10 ** 15)[0] <= 10 ** 15                                  # 残高を超えない
    for r in (ask(un="fb_liq_moonwell_op"), ask(ch="optimism"), ask(got=0.9), ask(room=0.0), ask(l={}), ask(bal=None)):
        assert r is None


def test_watch_returns_the_intent_without_waiting_for_the_slow_part(monkeypatch):
    """重い処理が止まっていても、見張りが見つけたらすぐ返す。state は途中の書きかけにならない。"""
    import time as _t
    now, seen, go = _t.time(), [], {"cash": 17}

    def slow(state):
        state["half"] = 1
        go["cash"] = 262881                                     # 処理の途中で現金が入る
        _t.sleep(1.5)
        return {"opportunities": 0}

    monkeypatch.setattr(u, "_step_run", slow)
    monkeypatch.setattr(u, "rpc_now", lambda m, p, timeout=6: fake_send(go["cash"], go["cash"], 8_120_780, seen)(m, p))
    st = big_state(now=now)
    t = _t.time()
    res = u.step(st)
    assert _t.time() - t < 1.0 and len(res["intents"]) == 1 and "half" not in st and u.LATE["job"] is not None
    assert res["watch"]["n"] >= 1 and st["big_log"][-1]["passed"] >= 1
    json.dumps(st), json.dumps(res)
    res2 = u.step(st)                                            # 直後の回：前の重い処理が終わってから、ふつうの処理を 1 回行う
    assert st.get("half") == 1 and not res2.get("intents") and u.LATE["job"] is None


def test_cash_that_only_reverts_is_not_retried_every_time(monkeypatch):
    def deny(m, p, timeout=6):
        if p[0]["to"] == u.MULTICALL3:
            return "0x" + agg([(True, w(262881)), (True, b""), (True, w(262881))]).hex()
        calls.append(1)
        raise u.RpcError({"message": "execution reverted" if real else "no capacity"})
    monkeypatch.setattr(u, "rpc_now", deny)
    for real in (True, False):                                    # 取り消しなら休む。読めなかっただけなら、次もすぐ試す
        calls, st = [], big_state()
        u.big_find(st, 1000)
        n = len(calls)
        u.big_find(st, 1001)
        assert n >= 1 and len(calls) == (n if real else 2 * n)
    calls, real, st = [], True, big_state()
    u.big_find(st, 1000)
    n = len(calls)
    u.big_find(st, 1000 + u.BIG_DEAD_SEC)
    assert len(calls) == 2 * n


def test_slow_first_read_is_backed_up(monkeypatch):
    """1 本目の答えが遅いときだけ、もう 1 本聞いて先の答えを使う。両方だめなら例外。"""
    import threading
    import time as _t
    calls, free = [], threading.Event()

    def slow_first(m, p, timeout=6):
        calls.append(p[0]["gas"])
        if len(calls) == 1:
            free.wait(5)
            return "0xaa"
        return "0xbb"
    monkeypatch.setattr(u, "rpc_now", slow_first)
    t = _t.time()
    assert u.read_first({"gas": "0x10"}) == "0xbb" and _t.time() - t < 4 and calls == ["0x10", "0xf"]
    free.set()
    calls.append("x")
    monkeypatch.setattr(u, "rpc_now", lambda m, p, timeout=6: calls.append(1) or "0xcc")
    n = len(calls)
    assert u.read_first({"gas": "0x10"}) == "0xcc" and len(calls) == n + 1

    def broken(m, p, timeout=6):
        raise u.RpcError({"message": "x"})
    monkeypatch.setattr(u, "rpc_now", broken)
    with pytest.raises(u.RpcError):
        u.read_first({"gas": "0x10"})


def test_quick_best_does_not_wait_for_the_slow_answers():
    import threading
    import time
    ev = threading.Event()

    def ask(x):
        if x == "slow":
            ev.wait(5)
        return {"good": 100, "poor": 1, "slow": 200, "none": 0}[x]
    t = time.time()
    got = u.quick_best(ask, ["none", "good", "slow"], lambda g, x: g >= 50)
    assert got == [0, 100, None] and time.time() - t < 2             # 良い形が 1 つ：遅い答えを待たない
    threading.Timer(0.3, ev.set).start()
    assert u.quick_best(ask, ["poor", "slow"], lambda g, x: g >= 50) == [1, 200]      # 安い形だけなら全部待つ


def test_practice_input_is_only_a_measurement():
    m, d = next(iter(u.SPLITTERS)), MUSDC
    usdc = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
    tok = next(iter(u.BAL_SLOT)) if m == d else "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
    st = {"inc": 107 * 10 ** 16, "markets": {m: tok, d: usdc}, "routes": {(tok + "|" + usdc): {"r": [[["0x" + "61" * 20, 0, usdc]]]}},
          "ready": {BORROWER: {"t": 1, "m_debt": d, "cap": 10 ** 9, "price": 10 ** 30, "colls": {m: [10 ** 8, 10 ** 33]}}}}
    pr = u.practice_input(st)
    assert m == d or (pr["cash"]["holder"] == m and pr["cash"]["token"] == tok and int(pr["cash"]["amount"]) > 0 and pr["data"].startswith("0x"))
    assert u.practice_input({"ready": {}, "markets": {}}) is None


def _plan_state():
    m = "0xf877acafa28c19b96727966690b2f44d35ad5976"      # 担保 mcbBTC・借り mWETH
    d, t1, t2 = "0x628ff693426583d9a7fb391e54366292f509d457", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf", "0x4200000000000000000000000000000000000006"
    b = "0x" + "ab" * 20
    e = {"t": 10 ** 9, "m_debt": d, "cap": 10 ** 18, "price": 1500 * 10 ** 18, "colls": {m: [10 ** 7, 60000 * 10 ** 28]}}
    return m, b, {"inc": 107 * 10 ** 16, "cf": 5 * 10 ** 17, "markets": {m: t1, d: t2}, "ready": {b: e},
                  "routes": {t1 + "|" + t2: {"r": [[["0x" + "61" * 20, 0, t2]], [["0x" + "62" * 20, 0, t2]]]}}}


def test_plan_ahead_then_no_simulation_when_cash_arrives(monkeypatch):
    """12-26：現金が入る前に「入った場合」を試算しておき、入った瞬間は試算 0 回で依頼の形を返す。2 回目（送る係が断った後）はふつうの試算。"""
    m, b, st = _plan_state()
    monkeypatch.setattr(u, "PLAN", {})
    monkeypatch.setattr(u, "PLAN_USED", {})
    monkeypatch.setattr(u, "PLAN_N", {"t": 0.0, "fast": 0})
    seen = []

    def sim(data, over=None):
        seen.append(over)
        return (5 if b"\x62" * 20 in data else 3) * 10 ** 16
    monkeypatch.setattr(u, "live_now", sim)
    monkeypatch.setattr(u, "rpc_now", lambda me, p, t=6: hex(1_000_000) if me == "eth_estimateGas" else 1 / 0)
    now = 10 ** 9 + 5
    assert u.plan_some(st, now) == 2 and all(o and m in o for o in seen)      # 試算は必ず「現金がある」ことにした状態で
    assert u.plan_some(st, now + 1) == 0 and u.plan_some(st, now + 5) == 0      # 間隔をあける・新しい組は試し直さない
    pl = u.PLAN[(b, m)]
    assert pl["g"] == 5 * 10 ** 16 and pl["route"][0][0] == "0x" + "62" * 20      # いちばん良い道
    amt = pl["rep"] // 2
    tries = [(u.usd(amt, st["ready"][b]["price"]), m, b, amt, [("0x" + "61" * 20, 0, "0x" + "00" * 20)])]
    seen.clear()
    log, best = u.planned(st, tries, now + 10)
    assert log["gas"] == 1_250_000 and log["profit"] == int(best[1] / u.PLAN_HAIR)      # 送る係の署名の下書きに渡す見込み
    assert not seen and log["plan"] and best[2][4] == pl["route"] and best[2][3] == amt
    assert best[1] == int(pl["g"] * (amt / pl["rep"]) * u.PLAN_HAIR)      # 額に比例させ、さらに控えめに
    assert u.planned(st, tries, now + 11) is None                          # 同じ組を続けて出さない
    assert u.planned(st, tries, now + 11 + u.PLAN_RETRY) is not None
    assert u.planned(st, tries, now + u.PLAN_TTL + 1) is None              # 古い
    u.PLAN[(b, m)] = {**pl, "g": -1, "t": now + 200}
    assert u.planned(st, tries, now + 200) is None                         # 通らなかった組


def test_plan_intent_keeps_min_profit_and_retries_soon(monkeypatch):
    m, b, st = _plan_state()
    best = (10.0, 10 ** 16, (100.0, m, b, 10 ** 17, [("0x" + "61" * 20, 0, "0x4200000000000000000000000000000000000006")]), st["ready"][b]["m_debt"])
    for plan, back in ((True, u.BIG_AGAIN_SEC - 0.5), (False, 0)):
        s2, res = dict(st), {}
        assert u.big_take(s2, res, 1000.0, ({"plan": plan, "gas": 1_250_000, "profit": 9} if plan else {}, best))
        assert ("gas" in res["intents"][0]) == plan and res["intents"][0]["ptoken"].startswith("0x")
        assert s2["big_t"] == 1000.0 - back
        data = res["intents"][0]["data"]
        assert f"{int(10 ** 16 * u.BIG_KEEP):064x}" in data                # minProfit 付き（足りなければ取り消し）


def test_cash_over_touches_only_the_market_and_its_token():
    for m, (tok, key) in u.CASH_KEY.items():
        o = u.cash_over(m, 7)
        assert set(o) == {tok, m} and set(o[tok]["stateDiff"]) == {key} and len(o[m]["stateDiff"]) == 1


def test_small_repay_has_no_gap_between_the_two_units():
    """12-26：前は返済 0.25〜0.5 ドルの件を、この単位が base に渡し、base が「塵」として捨てていた。"""
    import re
    base = open(__file__.replace("tests", "bots").replace("test_fb_liq_moonwell_split_base.py", "fb_liq_moonwell_base/unit.py"), encoding="utf-8").read()
    assert float(re.search(r"^MIN_REPAY_USD = ([0-9.]+)", base, re.M).group(1)) == u.MIN_REPAY_USD
