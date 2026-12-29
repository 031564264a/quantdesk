"""bots/fb_liq_aavefork_mantle_d9a4 のテスト（tests/test_fb_liq_lendle_mantle.py を写して、別のプール・別の相手と「焦げつきを試算しない」に合わせた）。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は anvil に Aave 型のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で試算する（anvil・solc が無ければ飛ばす）。
"""
import importlib.util
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_aavefork_mantle_d9a4"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_other(name):
    """別の単位の unit.py を読む（埋め込みのバイトコードを見比べるだけ）。"""
    spec = importlib.util.spec_from_file_location(name + "_unit_ref", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
POOL0 = "0x" + "90" * 20       # にせの換金プール
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false"):
        assert key in man
    assert u.EARNER in man and u.EVIDENCE_TX in man and u.POOL in man
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.POOL.lower(), u.MORPHO.lower(), u.VAULT.lower(), u.AAVE.lower()]
    assert "payable" not in ai_live.strip_comments(sol)
    # 契約は fb_liq_aave2_avax の live/Contract.sol（src 3 つき）と 1 文字も違わない写し（読み比べるだけ。import はしない）
    assert sol == (ROOT / "bots" / "fb_liq_aave2_avax" / "live" / "Contract.sol").read_text()
    assert u.RUNTIME == load_other("fb_liq_aave2_avax").RUNTIME                # 埋め込みも、既にある写しと同じもの
    assert u.EARNER in u.EARNERS and u.EARNER in src and u.EVIDENCE_TX in src      # まねた相手と証拠は単位の先頭にも書く
    assert u.EARNER_SENDER in man and u.EARNER_CONTRACT in man and u.EARNER_CONTRACT in src and u.AAVE in man
    assert all(e in man and e in src for e in u.EARNERS) and u.EARNERS == (u.EARNER,)
    assert all(p in src for p in u.ALL_EVIDENCE_POOLS) and len(set(u.ALL_EVIDENCE_POOLS)) == 12
    # 相手と同じ：隣の Aave v3 型のプールのフラッシュだけ。Morpho・Balancer は置かない（Mantle にあるか確かめられない）
    assert u.SRCS == (3,) and u.MORPHO == u.ZERO and u.VAULT == u.ZERO and u.STEP_BUDGET_SEC < u.INTERVAL_SEC == 60
    assert u.AAVE.lower() != u.POOL.lower() and u.AAVE.lower() == load_other("fb_liq_aave_mantle").POOL.lower()   # 貸し手は隣の単位が読めているプール
    assert set(u.dry_override()[u.DRY_ADDR]["stateDiff"]) == {"0x" + i.to_bytes(32, "big").hex() for i in (0, 1, 2, 3, 7)}
    assert u.GAS_FALLBACK == 0 and u.L1_FEE_USD == 0.0          # ガスは見積もりだけを使い、見積もれない回は数えない
    assert len(u.SEED_USERS) == 1 and u.SEED_USERS[0] in man and u.EVIDENCE_ASSETS == (u.COLL_EVIDENCE, u.DEBT_EVIDENCE)
    assert u.COLL_EVIDENCE in man and u.DEBT_EVIDENCE in man and u.MIDS[0] == u.DEBT_EVIDENCE
    assert u.EVIDENCE_POOLS[0] == "0x0d9e39d357337edde4a9bc12178da40256e2f533" and u.EVIDENCE_POOLS[0] in man   # 先頭が相手の証拠のプール
    # 残りのプールは、同じチェーンの単位がサーバーで読めているもの（読み比べるだけ）
    assert set(u.EVIDENCE_POOLS[1:]) <= set(load_other("fb_liq_lendle_mantle").EVIDENCE_POOLS)
    assert u.MIN_DEBT_USD <= 0.3 and u.MAX_SCREEN > u.MAX_CANDIDATES          # 相手の例（返済 約 0.3 ドル）を塵として捨てない
    assert u.EVIDENCE_V2_POOLS == () and all(x == x.lower() for x in u.ALL_EVIDENCE_POOLS + u.SEED_USERS + u.EARNERS)
    assert u.DRY_ADDR not in (load_other("fb_liq_aave_mantle").DRY_ADDR, load_other("fb_liq_lendle_mantle").DRY_ADDR)
    assert u.POOL.lower() not in (load_other("fb_liq_aave_mantle").POOL.lower(), load_other("fb_liq_lendle_mantle").POOL.lower())
    # 12-19 22:50 オーナー指示「未知数の bot も本番にデプロイして」：Opus が契約を確かめて ai_reviewed.json に載せた（前は関門まかせで載せていなかった）
    assert UNIT in json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1
    assert r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_money_math():
    # 2.5 USDC（6 桁、価格 1 ドル・8 桁の基準）
    assert u.value_usd(2_500_000, 6, 10 ** 8, 10 ** 8, 1.0) == pytest.approx(2.5)
    # 基準がネイティブ（v2 型：価格は wei、ETH 3000 ドル）
    assert u.value_usd(3 * 10 ** 6, 6, E18 // 3000, E18, 3000.0) == pytest.approx(3.0, rel=1e-9)
    cost, net = u.net_usd(2.5, 500_000, 10 ** 7, 3000.0)
    assert cost == pytest.approx(0.015 + u.L1_FEE_USD) and net == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD)


def test_base_and_native():
    wn, usdc = u.WNATIVE.lower(), u.STABLES[0].lower()
    # ステーブルの価格がオラクルに無いときは、目盛りが 8 桁（Aave v3 型の既定＝ドル）のときだけ基準通貨が分かる
    assert u.base_and_native({wn: 30 * 10 ** 8}, 10 ** 8) == (1.0, 30.0)
    assert u.base_and_native({wn: E18}, E18) == (0.0, 0.0)                # 目盛りが違う → 数えない（price_unreliable）
    # ステーブルの価格があれば、基準がネイティブ（v2 型）でもドルにできる：USDC = 1/30 MNT
    base, native = u.base_and_native({usdc: E18 // 30, wn: E18}, E18)
    assert base == pytest.approx(30.0, rel=1e-6) and native == pytest.approx(30.0, rel=1e-6)
    assert u.base_and_native({}, 10 ** 8) == (1.0, 0.0)                   # ネイティブの価格なし → 数えない
    assert u.base_and_native({wn: 10 ** 7}, 10 ** 8) == (1.0, 0.1)        # MNT は 1 ドルより安いことがある（0.1 ドルは数える）
    assert u.base_and_native({wn: 10 ** 5}, 10 ** 8) == (1.0, 0.0)        # 0.001 ドルは下限より下 → 数えない


def test_pick_pair():
    px = {A(1): 10 ** 8, A(2): 3000 * 10 ** 8, A(3): 0}
    pos = [{"asset": A(1), "dec": 6, "coll": 0, "debt": 90 * 10 ** 6},
           {"asset": A(2), "dec": 18, "coll": E18 // 20, "debt": E18 // 1000},
           {"asset": A(3), "dec": 18, "coll": 10 ** 30, "debt": 0}]          # 価格なしの資産は選ばない
    p = u.pick_pair(pos, px, 10 ** 8, 1.0)
    assert (p["coll"], p["debt"], p["amount"], p["debt_dec"]) == (A(2), A(1), 90 * 10 ** 6, 6)
    assert p["debt_usd"] == pytest.approx(90) and p["coll_usd"] == pytest.approx(150)
    assert u.pick_pair([pos[0]], px, 10 ** 8, 1.0) is None
    # 焦げつき（担保 30 ドル < 借入 90 ドル）：返済する量は担保で払える分（30 ドル分）まで
    pos[1]["coll"] = E18 // 100
    p = u.pick_pair(pos, px, 10 ** 8, 1.0)
    assert p["amount"] == 30 * 10 ** 6 and p["debt_usd"] == pytest.approx(90) and p["coll_usd"] == pytest.approx(30)


def test_reserve_tokens_v2_and_v3_layout():
    a, s, v = A(0xA70 << 140), A(0x57B << 140), A(0x7A2 << 140)
    v3 = encode(["uint256"] * 8 + ["address"] * 4 + ["uint256"] * 3, [0, 1, 2, 3, 4, 5, 6, 3, a, s, v, A(9), 0, 0, 0])
    v2 = encode(["uint256"] * 7 + ["address"] * 4 + ["uint256"], [0, 1, 2, 3, 4, 5, 6, a, s, v, A(9), 3])
    assert u.reserve_tokens(v3) == (a, s, v) and u.reserve_tokens(v2) == (a, s, v)
    assert u.reserve_tokens(b"\x00" * 64) is None


def test_classify_revert_and_rpc_kind():
    def err(sig, args=b""):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(sig) + args).hex()})
    assert u.classify_revert(err("SwapShort(uint256,uint256)", encode(["uint256", "uint256"], [1, 2]))) == ("sim_revert_swap", "SwapShort")
    assert u.classify_revert(err("BadRoute()")) == ("sim_revert_route", "BadRoute")
    assert u.classify_revert(err("NotEnoughProfit(uint256,uint256)"))[0] == "sim_negative"
    assert u.classify_revert(u.RpcError({"code": 3, "message": "execution reverted: 45"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(requests.ConnectionError("Connection aborted")) == ("rpc_denied", "rpc")
    assert u.rpc_kind(u.RpcError({"message": "query exceeds max block range 5000"})) == "rpc_range"
    assert u.rpc_kind(u.RpcError({"message": "rate limit exceeded"})) == "rpc_denied"


def _liq_log(blk, user, liquidator, tx="0x77", coll=A(0xC0), debt=A(0xD0)):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"address": u.POOL, "blockNumber": hex(blk), "transactionHash": tx, "topics": [u.T_LIQ, t(coll), t(debt), t(user)],
            "data": "0x" + encode(["uint256", "uint256", "address", "bool"], [5, 6, liquidator, False]).hex()}


def _borrow_log(blk, user, topic=None):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"address": u.POOL, "blockNumber": hex(blk), "topics": [topic or u.T_BORROW_V3, t(A(0xD0)), t(user), t(A(0))],
            "data": "0x" + encode(["address", "uint256", "uint8", "uint256"], [user, 1, 2, 3]).hex()}


def _repay_log(blk, user, topic=None):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"address": u.POOL, "blockNumber": hex(blk), "topics": [topic or u.T_REPAY_V2, t(A(0xD0)), t(user), t(A(0x4E))],
            "data": "0x" + encode(["uint256"], [7]).hex()}


def test_parse_logs():
    b, liqs = u.parse_logs([_borrow_log(10, A(0xB0B)), _borrow_log(12, A(0xB0C), u.T_BORROW_V2), _liq_log(20, A(0xB0B), u.EARNER),
                            _repay_log(14, A(0xB0D)), _repay_log(15, A(0xB0E), u.T_REPAY_V3)])
    # 返済した人（Repay の topics[2]）も借り手として覚える。返済を肩代わりした人（topics[3]）は覚えない
    assert b == {A(0xB0B): 20, A(0xB0C): 12, A(0xB0D): 14, A(0xB0E): 15}
    assert liqs == [{"block": 20, "tx": "0x77", "liquidator": u.EARNER, "user": A(0xB0B), "coll": A(0xC0), "debt": A(0xD0), "amount": 5}]


class FakeChain:
    """rpc の差し替え：プール・オラクル・トークン・Multicall・試算の契約を、手元の辞書で答える。"""

    def __init__(self, sim="profit"):
        self.head = 100_000
        self.pool, self.prov, self.oracle = u.POOL.lower(), A(0x9409), A(0x0AC1E)
        self.debt, self.coll = u.STABLES[0].lower(), u.WNATIVE.lower()
        self.tok = {self.debt: (A(0xA1), A(0xB1), 6, 10 ** 8), self.coll: (A(0xA2), A(0xB2), 18, 3000 * 10 ** 8)}   # aToken, vDebt, 桁, 価格
        self.user = A(0xB0B)
        self.liquidatable = True
        self.sim = sim
        self.profit = 2_500_000   # 2.5 USDC
        self.sim_calls, self.logs_extra, self.methods, self.log_ranges = [], [], [], []
        self.max_range = None
        self.bad_market = False
        self.no_gas = False
        self.coll_amt = E18 // 20

    def one(self, to, data):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == self.pool:
            if s == u.S_RESERVES and not self.bad_market:
                return encode(["address[]"], [list(self.tok)])
            if s == u.S_PROVIDER_V3:
                return encode(["address"], [self.prov])
            if s == u.S_RDATA:
                a, v = self.tok[decode(["address"], arg)[0].lower()][:2]
                return encode(["uint256"] * 8 + ["address"] * 4 + ["uint256"] * 3, [0, 1, 2, 3, 4, 5, 6, 1, a, u.ZERO, v, A(9), 0, 0, 0])
            if s == u.S_ACCOUNT:
                who = decode(["address"], arg)[0].lower()
                hf = 9 * E18 // 10 if (who == self.user and self.liquidatable) else 2 * E18
                return encode(["uint256"] * 6, [150 * 10 ** 8, 90 * 10 ** 8 if who == self.user else 0, 0, 8000, 7500, hf])
        if to == self.prov and s == u.S_ORACLE:
            return encode(["address"], [self.oracle])
        if to == self.oracle:
            if s == u.S_UNIT:
                return encode(["uint256"], [10 ** 8])
            if s == u.S_PRICE:
                a = decode(["address"], arg)[0].lower()
                return encode(["uint256"], [self.tok[a][3] if a in self.tok else 0])
        if to in self.tok and s == u.S_DECIMALS:
            return encode(["uint256"], [self.tok[to][2]])
        if s == u.S_BALANCE:
            who = decode(["address"], arg)[0].lower()
            bal = {self.tok[self.debt][1]: 90 * 10 ** 6, self.tok[self.coll][0]: self.coll_amt}.get(to, 0)
            return encode(["uint256"], [bal if who == self.user else 0])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)      # 0.01 gwei
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.POOL and f["topics"] == [u.LOG_TOPICS] and u.T_LIQ in u.LOG_TOPICS
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            if self.max_range and hi - lo >= self.max_range:
                raise u.RpcError({"code": -32602, "message": "query exceeds max block range"})
            self.log_ranges.append((lo, hi))
            base = [_borrow_log(self.head - 500, self.user)]
            return [lg for lg in base + self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.dry_override()
            if self.no_gas:
                raise u.RpcError({"code": -32000, "message": "method not supported"})
            return hex(500_000)
        if method == "eth_call":
            tx = params[0]
            to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
            if to == u.MULTICALL3.lower():
                assert data[:4] == u.S_TRY
                _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
                out = []
                for t, d in calls:
                    try:
                        out.append((True, self.one(t, d)))
                    except u.RpcError:
                        out.append((False, b""))
                return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
            if to == u.DRY_ADDR.lower():
                # 本番で送るのと同じ取引：仮の owner から、契約のコードを state override で置いて呼ぶ
                ov = params[2][u.DRY_ADDR]
                assert tx["from"] == u.DRY_OWNER and ov["code"] == u.RUNTIME and len(ov["stateDiff"]) == 5
                assert data[:4] == u.S_LIQUIDATE
                args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], data[4:])
                self.sim_calls.append(args)
                if self.sim == "swapshort":
                    raise u.RpcError({"code": 3, "message": "execution reverted",
                                      "data": "0x" + (u.sel("SwapShort(uint256,uint256)") + encode(["uint256", "uint256"], [1, 2])).hex()})
                return "0x" + encode(["uint256"], [self.profit * args[4] // (90 * 10 ** 6)]).hex()
            return "0x" + self.one(to, data).hex()
        if method == "eth_getTransactionByHash":      # 清算の取引の送信者（ほかの人）
            return {"from": "0x" + "99" * 20}
        raise AssertionError(method)


def _state_with_route(ch):
    return {"routes": {ch.coll + "|" + ch.debt: {"t": time.time(), "r": [[[POOL0, 0, ch.debt]]]}}}


def test_step_counts_verified_profit_once_and_emits_intent(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["reserves"] == 2 and r["unhealthy_accounts"] == 1 and r["borrowers"] == 1 + len(u.SEED_USERS)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    # 利益 2.5 ドル − ガス（500,000 × 0.01 gwei × 3000 ドル ＝ 0.015）− L1 の分
    assert r["est_net_usd"] == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD, abs=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["gas_src"] == "estimate" and c["debt_usd"] == pytest.approx(90) and c["hf"] == 0.9
    assert r["evidence_assets_listed"] == [a for a in u.EVIDENCE_ASSETS if a in ch.tok] and r["unit_src"] == "oracle"
    assert r["evidence_pools_found"] == [] and r["venue_factories"] == []
    # 試算した取引の中身：最初の貸し手・担保・借入・借り手・返済額（借入の全部）・ルート
    src, coll, debt, user, amount, hops, minp = ch.sim_calls[0]
    assert (src, coll, debt, user, amount, minp) == (u.SRCS[0], ch.coll, ch.debt, ch.user, 90 * 10 ** 6, 0)
    assert hops == ((POOL0, 0, ch.debt),)
    assert len(ch.sim_calls) == len(u.SIZES)       # 大きさを変えて試し、最大の利益（全額）を選んだ
    # 本番の依頼：同じ関数・同じ中身で、minProfit は試算の利益の半分
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == u.CHAIN and it[0]["data"][:10] == "0x" + u.S_LIQUIDATE.hex()
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                  bytes.fromhex(it[0]["data"][10:]))
    assert args[:5] == (u.SRCS[0], ch.coll, ch.debt, ch.user, 90 * 10 ** 6) and args[6] == 1_250_000
    assert "to" not in it[0]
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない（依頼は出し続ける）
    ch.head += 300
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    assert len(r2["intents"]) == 1
    # 他人が清算した（こちらが試算でプラスを見た後のブロック）→ 先に試算できた（sim_first）が、取られたので lost_race
    ch.head += 300
    ch.logs_extra = [_liq_log(ch.head - 10, ch.user, u.EARNER)]
    ch.liquidatable = False
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0, "sim_first": 1} and r3["earner_seen"] == 1
    assert r3["race_examples"][0]["their_tx"] == "0x77" and r3["open_episodes"] == 0
    assert r3["fail_kind"] == {"race_lost": 1, "no_opportunity": 1} and r3["sim_positive_step"] == 0 and "intents" not in r3


def test_step_reports_revert_reason_and_lost_race(monkeypatch):
    ch = FakeChain(sim="swapshort")
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0 and "intents" not in r
    assert r["opportunities"] == 1 and r["fail_kind"] == {"sim_revert_swap": 1}
    assert r["revert_detail"] == {"SwapShort": len(u.SRCS) * len(u.SIZES)}       # 貸し手を全部試した
    assert r["candidates"][0]["result"] == "sim_revert_swap"
    r2 = u.step(st)       # だめだった借り手はしばらく飛ばす
    assert r2["skipped_accounts"] == 1 and r2["opportunities"] == 0 and r2["fail_kind"] == {"no_opportunity": 1}
    # 試算でプラスを見ないまま他人が清算 → lost_race（理由コード race_lost）。知らなかった借り手 → unknown
    ch.head += 100
    ch.logs_extra = [_liq_log(ch.head - 5, ch.user, A(0x51)), _liq_log(ch.head - 4, A(0xFEED), A(0x51))]
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1, "sim_first": 0} and r3["fail_kind"].get("race_lost") == 1


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.profit = 10_000      # 0.01 ドル：ガス（0.015 ドル）の後はマイナス
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step(_state_with_route(ch))
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0 and "intents" not in r


def test_wrong_pool_is_reported(monkeypatch):
    ch = FakeChain()
    ch.bad_market = True
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0


def test_log_range_is_halved_when_refused(monkeypatch):
    ch = FakeChain()
    ch.max_range = u.LOG_CHUNK // 2 + 1
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["fail_kind"].get("rpc_range") == 2 and st["chunk"] == u.LOG_CHUNK // 2 and ch.log_ranges == []
    r2 = u.step(st)
    assert "rpc_range" not in r2["fail_kind"] and ch.log_ranges and r2["scan"]["chunk"] == u.LOG_CHUNK // 2
    assert all(hi - lo < u.LOG_CHUNK // 2 for lo, hi in ch.log_ranges)


def test_find_routes(monkeypatch):
    coll, debt, mid = A(0xC0), A(0xD0), u.MIDS[0].lower()
    fac, fac2 = A(0xFAC), A(0xFAC2)
    venues = {"factories": [fac], "factories_v2": [fac2], "fees": [500, 2500],
              "pools": {u.pair_key(coll, debt): [[A(0x9044), 3]]}}       # 相手が使ったのは v2 型のペア（種類 3）

    def fake_multicall(calls):
        out = []
        for to, data in calls:
            if data[:4] == u.S_BALANCE:
                out.append((True, encode(["uint256"], [int(decode(["address"], data[4:])[0][-2:], 16)])))
                continue
            pair = frozenset(x.lower() for x in decode(["address", "address"], data[4:68]))
            hit = None
            if to == fac2:
                assert data[:4] == u.S_PAIR
                hit = {frozenset((mid, debt)): A(0x9003)}.get(pair)      # v2 型の工場からは、中継の通貨 → 借入 のペアだけ見つかる
            else:
                assert to == fac and data[:4] == u.S_V3POOL
                if decode(["uint24"], data[68:])[0] == 2500:        # 相手のプールから読んだ手数料の段でだけ見つかる
                    hit = {frozenset((coll, debt)): A(0x9001), frozenset((coll, mid)): A(0x9002)}.get(pair)
            out.append((True, encode(["address"], [hit or u.ZERO])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    routes = u.find_routes(coll, debt, venues)
    # 直のプール 2 つ（相手が使ったペア＋工場から見つけたプール。借入の資産の残高が多い順）＋中継の通貨 経由の 2 段（2 段目は v2 型）
    assert routes == [[[A(0x9044), 3, debt]], [[A(0x9001), 0, debt]], [[A(0x9002), 0, mid], [A(0x9003), 3, debt]]]
    assert u.find_routes(coll, coll, venues) == [[]]
    # 工場もプールも分からなければ、何も探さずルート無し

    def never(calls):
        raise AssertionError("読まないはず")
    monkeypatch.setattr(u, "multicall", never)
    assert u.find_routes(coll, debt, {"factories": [], "factories_v2": [], "fees": [500], "pools": {}}) == []


# ---------- anvil：埋め込んだバイトコードそのものを試算する ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(100):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def env():
    arts = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    try:
        admin = _rpc(url, "eth_accounts", [])[0]

        def d(name, types=(), args=()):
            code = "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "data": code, "gas": hex(6_000_000)}]))
            assert r["status"] == "0x1"
            return r["contractAddress"]

        def t(to, sig, types=(), args=()):
            data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "to": to, "data": data, "gas": hex(2_000_000)}]))
            assert r["status"] == "0x1"

        debt, coll = d("Token", ["uint8"], [6]), d("Token", ["uint8"], [18])
        a_debt, v_debt, a_coll, v_coll = (d("Token", ["uint8"], [n]) for n in (6, 6, 18, 18))
        pool, morpho, vault = d("MockPool"), d("MockMorpho"), d("MockVault")
        aave = d("MockPool")          # 隣の Aave v3 型のプールの役（フラッシュローンを貸すだけ）
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [debt, 10 ** 8, a_debt, v_debt])
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [coll, 2000 * 10 ** 8, a_coll, v_coll])
        # 担保 1 個 = 2000 借入（桁の差を入れると 2000e6 / 1e18）
        cl = d("MockCLPool", ["address", "address", "uint256"], [coll, debt, 2000 * 10 ** 6])
        pair = d("MockPair", ["address", "address"], [coll, debt])
        mint = lambda tok, to, amt: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for to in (pool, morpho, vault, cl, aave):
            mint(debt, to, 10 ** 12)
        mint(coll, pool, 10 ** 24)
        mint(coll, pair, 1000 * E18)
        mint(debt, pair, 2_000_000 * 10 ** 6)
        t(pair, "sync()")
        alice, carol = A(0xA11CE), A(0xCA401)
        for who in (alice, carol):                 # 借入 900（6 桁）
            mint(v_debt, who, 900 * 10 ** 6)
            mint(a_coll, who, E18 // 2)
        t(pool, "setUnhealthy(address,bool)", ["address", "bool"], [alice, True])
        yield {"url": url, "arts": arts, "debt": debt.lower(), "coll": coll.lower(), "pool": pool, "morpho": morpho, "vault": vault,
               "cl": cl, "pair": pair, "aave": aave, "alice": alice, "carol": carol}
    finally:
        p.terminate()


def _point(monkeypatch, env):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "POOL", env["pool"])
    monkeypatch.setattr(u, "MORPHO", env["morpho"])
    monkeypatch.setattr(u, "VAULT", env["vault"])
    monkeypatch.setattr(u, "AAVE", env["aave"])


def _sim(env, src, user, amount, route):
    data = u.liq_data(src, env["coll"], env["debt"], user, amount, route)
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=u.DRY_OWNER, override=u.dry_override()))[0]


@need_evm
def test_embedded_bytecode_matches_source():
    """unit.py に埋め込んだ実行後バイトコードが、live/Contract.sol を今コンパイルしたものと同じ（末尾のメタデータは除く）。"""
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AaveForkLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_exact_profit_for_each_lender(env, monkeypatch):
    _point(monkeypatch, env)
    route = [[env["cl"], 0, env["debt"]]]
    # 返済 900 → 担保 900 × 1.1 ÷ 2000 ＝ 0.495 個 → 990 に換金。Morpho・Balancer は手数料なし → 利益 90
    assert _sim(env, 0, env["alice"], 900 * 10 ** 6, route) == 90 * 10 ** 6
    assert _sim(env, 1, env["alice"], 900 * 10 ** 6, route) == 90 * 10 ** 6
    # プール自身のフラッシュローンは 0.05% の手数料 → 90 − 0.45
    assert _sim(env, 2, env["alice"], 900 * 10 ** 6, route) == 90 * 10 ** 6 - 450_000
    # 借入より多く借りても、プールが切り詰めて残りはそのまま返る
    assert _sim(env, 0, env["alice"], 5000 * 10 ** 6, route) == 90 * 10 ** 6
    # Uniswap v2 型のペア（0.3%・価格の動きあり）でも返せて、利益は少し減る
    got = _sim(env, 1, env["alice"], 900 * 10 ** 6, [[env["pair"], 3, env["debt"]]])
    assert 85 * 10 ** 6 < got < 90 * 10 ** 6


@need_evm
def test_evm_other_aave_pool_flash(env, monkeypatch):
    """相手と同じ src 3：隣の Aave v3 型のプールから借りて、清算するプールに返済し、借りた分＋手数料を貸した側に返す。"""
    _point(monkeypatch, env)
    route = [[env["cl"], 0, env["debt"]]]
    assert u.AAVE == env["aave"] and env["aave"] != env["pool"]
    assert _sim(env, 3, env["alice"], 900 * 10 ** 6, route) == 90 * 10 ** 6 - 450_000      # 0.05% の手数料
    # aave を置かない（0）なら src 3 は BadSource で取り消し
    monkeypatch.setattr(u, "AAVE", u.ZERO)
    with pytest.raises(u.RpcError) as e:
        _sim(env, 3, env["alice"], 900 * 10 ** 6, route)
    assert u.classify_revert(e.value) == ("sim_revert_protocol", "BadSource")
    monkeypatch.setattr(u, "AAVE", env["aave"])
    # 清算の外から呼び戻し（executeOperation）を呼んでも、何も払わずに取り消す（貸し手のアドレスから呼んでも、清算の実行中でなければ同じ）
    cb = u.sel("executeOperation(address,uint256,uint256,address,bytes)") + encode(
        ["address", "uint256", "uint256", "address", "bytes"], [env["debt"], 10 ** 6, 0, u.DRY_ADDR, b""])
    for frm in (env["aave"], env["pool"], u.DRY_OWNER, A(0xBAD)):
        with pytest.raises(u.RpcError) as e:
            u.call(u.DRY_ADDR, cb, frm=frm, override=u.dry_override())
        assert e.value.data[:10] == "0x" + u.sel("BadCallback()").hex()


@need_evm
def test_evm_reverts_are_classified(env, monkeypatch):
    _point(monkeypatch, env)
    route = [[env["cl"], 0, env["debt"]]]
    with pytest.raises(u.RpcError) as e:          # 健全な借り手 → プールが断る
        _sim(env, 0, env["carol"], 900 * 10 ** 6, route)
    assert u.classify_revert(e.value)[0] == "sim_revert_protocol"
    with pytest.raises(u.RpcError) as e:          # ルートの最後が借入の資産でない
        _sim(env, 0, env["alice"], 900 * 10 ** 6, [[env["cl"], 0, env["coll"]]])
    assert u.classify_revert(e.value) == ("sim_revert_route", "BadRoute")
    data = u.liq_data(0, env["coll"], env["debt"], env["alice"], 900 * 10 ** 6, route, 91 * 10 ** 6)
    with pytest.raises(u.RpcError) as e:          # minProfit に届かない → 取り消し
        u.call(u.DRY_ADDR, data, frm=u.DRY_OWNER, override=u.dry_override())
    assert u.classify_revert(e.value) == ("sim_negative", "NotEnoughProfit")
    with pytest.raises(u.RpcError) as e:          # owner 以外は呼べない
        u.call(u.DRY_ADDR, data, frm=A(0xBAD), override=u.dry_override())
    assert e.value.data[:10] == "0x" + u.sel("NotOwner()").hex()


@need_evm
def test_evm_simulate_and_gas(env, monkeypatch):
    _point(monkeypatch, env)
    st = {"routes": {env["coll"] + "|" + env["debt"]: {"t": time.time(), "r": [[[env["cl"], 0, env["debt"]]]]}}}
    pair = {"coll": env["coll"], "debt": env["debt"], "amount": 900 * 10 ** 6, "debt_dec": 6}
    reverts = []
    best = u.simulate(st, env["alice"], pair, time.time(), time.time() + 30, reverts)
    # 相手と同じ隣の Aave v3 型のプールのフラッシュ（0.05% の手数料）：利益 90 − 0.45
    assert best["src"] == u.SRCS[0] == 3 and best["profit"] == 90 * 10 ** 6 - 450_000 and best["amount"] == 900 * 10 ** 6 and reverts == []
    gas, src = u.gas_of(best["data"])
    assert src == "estimate" and 100_000 < gas < 800_000


# ---------- この市場だけのテスト：相手が換金に使ったプールから工場と通貨を読み、同じプールで試算する ----------

class VenueChain(FakeChain):
    """相手の例と同じ形：担保は相手の例の 18 桁の通貨、借入は相手の例の借入の資産。相手のプール（先頭）だけが読める。"""

    def __init__(self, readable=True):
        super().__init__()
        self.coll, self.debt = u.COLL_EVIDENCE.lower(), u.DEBT_EVIDENCE.lower()
        # 担保 1,650 ドル、借入の資産 1,500 ドル（どちらも 18 桁）、MNT 0.5 ドル
        self.tok = {self.coll: (A(0xA2), A(0xB2), 18, 1650 * 10 ** 8), self.debt: (A(0xA1), A(0xB1), 18, 1500 * 10 ** 8),
                    u.WNATIVE.lower(): (A(0xA3), A(0xB3), 18, 5 * 10 ** 7)}
        self.fac = A(0xFAC70)
        self.readable = readable
        self.venue_reads = 0
        self.debt_bal, self.coll_bal = 90 * 10 ** 6, E18          # 借入はごく小さい額、担保 1 枚

    def one(self, to, data):
        s, to = data[:4], to.lower()
        if to == u.EVIDENCE_POOLS[0] and self.readable:
            self.venue_reads += 1
            if s == u.S_FACTORY:
                return encode(["address"], [self.fac])
            if s == u.S_TOKEN0:
                return encode(["address"], [self.debt])
            if s == u.S_TOKEN1:
                return encode(["address"], [self.coll])
            if s == u.S_FEE:
                return encode(["uint256"], [2500])
        if to == self.fac and s == u.S_V3POOL:
            return encode(["address"], [u.ZERO])
        if s == u.S_BALANCE:
            who = decode(["address"], data[4:])[0].lower()
            bal = {self.tok[self.debt][1]: self.debt_bal, self.tok[self.coll][0]: self.coll_bal}.get(to, 0)
            return encode(["uint256"], [bal if who == self.user else 0])
        return super().one(to, data)


def test_venues_come_from_the_earners_pools(monkeypatch):
    ch = VenueChain()
    ch.debt_bal = E18 // 1000            # 借入 0.001 枚（1.5 ドル）
    ch.profit = 90 * 10 ** 9             # にせの契約の戻り値の元（下の式）
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    v = st["venues"]
    assert v["factories"] == [ch.fac] and v["factories_v2"] == [] and 2500 in v["fees"]
    assert v["pools"] == {u.pair_key(ch.coll, ch.debt): [[u.EVIDENCE_POOLS[0], 0]]}
    assert r["venue_factories"] == [ch.fac] and r["evidence_pools_found"] == [u.EVIDENCE_POOLS[0]]
    assert r["evidence_assets_listed"] == [u.COLL_EVIDENCE, u.DEBT_EVIDENCE]
    # 試算した取引：隣の Aave v3 型のプールから借りて、相手と同じ 1 段（担保 → 借入の資産）で換金する
    src, coll, debt, user, amount, hops, minp = ch.sim_calls[0]
    assert (src, coll, debt, user, amount) == (3, ch.coll, ch.debt, ch.user, E18 // 1000)
    assert hops == ((u.EVIDENCE_POOLS[0], 0, ch.debt),)
    # にせの契約の戻り値：profit × 返済額 ÷ 90e6 ＝ 9e10 × 1e15 ÷ 9e7 ＝ 1e18 ＝ 借入の資産 1 枚（1,500 ドル）。ガスは 500,000 × 0.01 gwei × 0.5 ドル
    assert r["sim_positive_step"] == 1 and r["est_net_usd"] == pytest.approx(1500 - 0.0000025, abs=1e-5) and r["native_usd"] == 0.5
    assert r["candidates"][0]["hops"] == 1 and r["candidates"][0]["src"] == 3 and r["bad_debt_skipped"] == 0
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                  bytes.fromhex(r["intents"][0]["data"][10:]))
    assert args[0] == 3 and args[5] == hops and args[6] == E18 // 2 and r["intents"][0]["chain"] == "mantle"
    json.dumps(r), json.dumps(st)
    # 工場とプールは覚えていて、次の回は読み直さない
    n = ch.venue_reads
    st["routes"] = {}
    u.step(st)
    assert ch.venue_reads == n
    assert all(s in st["borrowers"] for s in u.SEED_USERS)


def test_bad_debt_is_not_simulated(monkeypatch):
    """担保がほとんど残っていない借り手（焦げつき）は試算しない。担保が借入より小さいだけなら、返済額を担保の分までに抑えて試算する。"""
    ch = VenueChain()
    ch.debt_bal, ch.coll_bal = E18 // 100, E18 // 10 ** 5       # 借入 15 ドル、担保 0.0165 ドル
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and ch.sim_calls == [], r
    assert r["fail_kind"] == {"dust_skipped": 1} and r["bad_debt_skipped"] == 1 and "intents" not in r
    assert u.step(st)["skipped_accounts"] == 1                  # しばらく飛ばす
    ch2 = VenueChain()
    ch2.debt_bal, ch2.coll_bal = E18 // 100, E18 // 1000         # 借入 15 ドル、担保 1.65 ドル
    monkeypatch.setattr(u, "rpc", ch2.rpc)
    r = u.step({})
    assert r["opportunities"] == 1 and r["bad_debt_skipped"] == 0
    assert ch2.sim_calls[0][4] == pytest.approx(E18 // 100 * 165 // 1500, rel=1e-9)      # 返済額は担保のドル分（1.65 ÷ 15）まで
    assert r["candidates"][0]["debt_usd"] == pytest.approx(15) and r["candidates"][0]["coll_usd"] == pytest.approx(1.65)


def test_screening_moves_past_dust(monkeypatch):
    """塵・焦げつきが先に並んでいても、同じ回のうちに試算できる借り手まで進む（試算は MAX_CANDIDATES 人まで）。"""
    ch = VenueChain()
    dust = [A(0xD000 + i) for i in range(u.MAX_CANDIDATES + 2)]

    def one(to, data, base=ch.one):
        s = data[:4]
        if to.lower() == ch.pool and s == u.S_ACCOUNT:
            who = decode(["address"], data[4:])[0].lower()
            if who in dust:          # 借入の合計は本物の借り手より大きい（先に並ぶ）が、担保は無い
                return encode(["uint256"] * 6, [0, 900 * 10 ** 8, 0, 8000, 7500, E18 // 100])
        if s == u.S_BALANCE:
            who = decode(["address"], data[4:])[0].lower()
            if who in dust:
                return encode(["uint256"], [{ch.tok[ch.debt][1]: E18, ch.tok[ch.coll][0]: 1}.get(to.lower(), 0)])
        return base(to, data)
    ch.one = one
    ch.debt_bal = E18 // 1000
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {"borrowers": {d: 1 for d in dust}}
    r = u.step(st)
    assert r["unhealthy_accounts"] == len(dust) + 1 and r["bad_debt_skipped"] == len(dust)
    assert r["opportunities"] == 1 and {c[3] for c in ch.sim_calls} == {ch.user} and r["fail_kind"] == {"dust_skipped": len(dust)}


def test_unknown_gas_is_not_counted(monkeypatch):
    """ガスが見積もれない回は、試算の利益があってもプラスに数えず、依頼も出さない。"""
    ch = FakeChain()
    ch.no_gas = True
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["positive"] == 0 and r["est_net_usd"] == 0.0
    assert r["fail_kind"] == {"price_unreliable": 1} and "intents" not in r and r["open_episodes"] == 0
    c = r["candidates"][0]
    assert c["result"] == "gas_unknown" and c["profit_usd"] == pytest.approx(2.5) and "net_usd" not in c
    assert u.gas_of(b"\x00")[1] == "fallback"
    r2 = u.step(st)       # しばらく飛ばす
    assert r2["skipped_accounts"] == 1 and r2["opportunities"] == 0


def test_venues_unreadable_means_no_route(monkeypatch):
    ch = VenueChain(readable=False)      # 相手のプールが読めない（別の型の取引所など）
    ch.debt_bal = E18 // 1000
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert "venues" not in st and r["fail_kind"] == {"sim_revert_route": 1} and r["revert_detail"] == {"no_pool": 1}
    assert r["sim_positive_step"] == 0 and "intents" not in r and r["evidence_pools_found"] == []
    assert r["opportunities"] == 1


def test_same_asset_needs_no_route(monkeypatch):
    """相手の例と同じ形：担保と借入が同じ資産なら、プールを 1 つも読まずに空のルートで試算する。"""
    ch = FakeChain()
    ch.coll = ch.debt                    # 担保も借入も同じ資産
    ch.tok = {ch.debt: (A(0xA1), A(0xB1), 6, 10 ** 8), u.WNATIVE.lower(): (A(0xA3), A(0xB3), 18, 30 * 10 ** 8)}

    def one(to, data, base=ch.one):
        if data[:4] == u.S_BALANCE and to.lower() in (A(0xA1), A(0xB1)):
            who = decode(["address"], data[4:])[0].lower()
            return encode(["uint256"], [(100 if to.lower() == A(0xA1) else 90) * 10 ** 6 if who == ch.user else 0])
        assert data[:4] not in (u.S_FACTORY, u.S_TOKEN0, u.S_V3POOL, u.S_PAIR), "同じ資産ならプールは読まない"
        return base(to, data)
    ch.one = one
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == 1 and "venues" not in st, r
    src, coll, debt, user, amount, hops, minp = ch.sim_calls[0]
    assert (src, coll, debt, hops) == (u.SRCS[0], ch.debt, ch.debt, ()) and r["candidates"][0]["hops"] == 0
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                  bytes.fromhex(r["intents"][0]["data"][10:]))
    assert args[1] == args[2] == ch.debt and args[5] == ()


# ---------- オラクルの目盛り：BASE_CURRENCY_UNIT() が無いときは、ステーブルの価格の桁で見分ける ----------

class NoUnitChain(FakeChain):
    def __init__(self, usd8):
        super().__init__()
        self.usd8 = usd8
        self.coll_amt = 5 * E18          # 担保 150 ドル（借入 90 ドルより大きい＝返済額を抑えない）
        if not usd8:      # ネイティブ建て・18 桁（Aave v2 の元の形）：MNT 30 ドル、USDC = 1/30 MNT
            self.tok = {self.debt: (A(0xA1), A(0xB1), 6, E18 // 30), self.coll: (A(0xA2), A(0xB2), 18, E18)}
        else:             # ドル建て・8 桁だが、目盛りを返す関数が無い
            self.tok = {self.debt: (A(0xA1), A(0xB1), 6, 10 ** 8), self.coll: (A(0xA2), A(0xB2), 18, 30 * 10 ** 8)}

    def one(self, to, data):
        if to.lower() == self.oracle and data[:4] == u.S_UNIT:
            raise u.RpcError({"code": 3, "message": "execution reverted"})
        return super().one(to, data)


@pytest.mark.parametrize("usd8", [True, False])
def test_oracle_unit_is_guessed_from_stable_price(monkeypatch, usd8):
    ch = NoUnitChain(usd8)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == 1, r
    assert (r["base_unit"], r["unit_src"]) == ((str(10 ** 8), "guess_usd8") if usd8 else (str(E18), "default"))
    assert r["native_usd"] == pytest.approx(30.0, rel=1e-6)
    c = r["candidates"][0]
    assert c["debt_usd"] == pytest.approx(90, rel=1e-6) and c["profit_usd"] == pytest.approx(2.5, rel=1e-6)


def test_fix_unit_only_touches_the_default():
    st = {"unit": 10 ** 8, "unit_src": "oracle"}
    u.fix_unit(st, {u.STABLES[0].lower(): 10 ** 8})
    assert st == {"unit": 10 ** 8, "unit_src": "oracle"}
    st = {"unit": E18, "unit_src": "default"}
    u.fix_unit(st, {})                                   # 価格が読めない → そのまま（price_unreliable になる）
    assert st["unit"] == E18
    u.fix_unit(st, {u.STABLES[1].lower(): 99_990_000})   # 2 つ目のステーブルでも見分ける
    assert st == {"unit": 10 ** 8, "unit_src": "guess_usd8"}


def test_beyond_head_does_not_shrink_and_chunk_recovers(monkeypatch):
    """先頭を超えた断りでは幅を狭めない。狭まっても、続けて読めれば戻る。さかのぼりは HEAVY_SEC に 1 回・時間の上限つき。"""
    assert u.rpc_kind(Exception("block range extends beyond current head block: requested 5, head 4")) == "rpc_lag"
    assert u.rpc_kind(Exception("exceed maximum block range: 50000")) == "rpc_range"
    clock, asked = [1000.0], []
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "get_logs", lambda a, b: (asked.append((a, b)), [])[1])
    res = {"fail_kind": {}, "errors": 0}
    st = {"fwd": 50_000_000, "back": 49_000_000, "back_floor": 49_000_000, "chunk": 125}
    u.scan(st, 50_000_100, res)                    # 前の版の続き：上限を広げた分だけ、さらに古い側へ
    assert st["back_floor"] == 50_000_100 - u.LOG_LAG - u.BACK_MAX and len(asked) == 1 + u.BACK_CHUNKS
    asked.clear()
    clock[0] += 1
    u.scan(st, 50_000_110, res)
    assert len(asked) == 1 and st["heavy"] is False
    st.update(chunk=125, chunk_ok=0)
    for i in range(u.CHUNK_UP_OK):                 # 新しい側の数ブロックだけでは広げない（広い幅が通る証拠にならない）
        clock[0] += 0.01
        u.scan(st, 50_000_120 + 10 * i, res)
    assert st["chunk"] == 125
    for i in range(u.CHUNK_UP_OK // u.BACK_CHUNKS + 1):
        clock[0] += u.HEAVY_SEC
        u.scan(st, 50_000_600, res)
    assert st["chunk"] == 250


def test_unhealthy_reads_only_hot_between_sweeps(monkeypatch):
    """全員を毎回は読まない。割れそうな人と、まだ読んでいない人は毎回読む。"""
    bs = ["0x" + f"{i:040x}" for i in range(1, 2001)]
    acct = {b: (100 * 10 ** 8, 2 * 10 ** 18) for b in bs}
    acct[bs[7]] = (500 * 10 ** 8, 105 * 10 ** 16)
    read = []
    monkeypatch.setattr(u, "read_accounts", lambda x: (read.append(list(x)), {b: acct[b] for b in x})[1])
    st, res = {"borrowers": {b: 0 for b in bs}, "unit": 10 ** 8, "heavy": True}, {}
    while len(st.get("acct", {})) < len(bs):
        assert u.unhealthy(st, res) == []
    assert res["with_debt"] == 2000 and res["debt_total_usd"] == 200_400 and res["hot"] <= 1
    st["heavy"] = False
    read.clear()
    acct[bs[7]] = (500 * 10 ** 8, 99 * 10 ** 16)
    assert u.unhealthy(st, res) == [(bs[7], 500 * 10 ** 8, 99 * 10 ** 16)]
    assert read == [[bs[7]]]
