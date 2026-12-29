"""bots/fb_liq_aave3_celo のテスト（tests/test_fb_liq_aave3_linea.py を写して、この市場の設定に合わせた。契約は linea と同じファイル）。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は anvil に Aave 型のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で試算する（anvil・solc が無ければ飛ばす）。
"""
import hashlib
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

UNIT = "fb_liq_aave3_celo"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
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
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false"):
        assert key in man
    assert u.EVIDENCE_TX in man and u.POOL in man
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.POOL.lower(), u.MORPHO.lower(), u.VAULT.lower(), u.AAVE.lower()]
    assert "payable" not in ai_live.strip_comments(sol)
    # 契約は fb_liq_aave3_linea（12-23 に判定役が確かめて審査済みに載せたもの）と 1 字も違わない（同じ sha）。埋め込んだバイトコードも同じ
    base = ROOT / "bots" / "fb_liq_aave3_linea"
    sha = lambda p: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()  # noqa: E731
    assert sha(UNITDIR / "live" / "Contract.sol") == sha(base / "live" / "Contract.sol")
    assert sha(UNITDIR / "contracts" / "test" / "Mocks.sol") == sha(base / "contracts" / "test" / "Mocks.sol")
    runtime = [ln for ln in (base / "unit.py").read_text(encoding="utf-8").splitlines() if ln.startswith("RUNTIME = ")]
    assert runtime == [ln for ln in src.splitlines() if ln.startswith("RUNTIME = ")] and len(runtime) == 1
    assert "\n期待値：" in src.split('"""')[1] and all(k in src.split('"""')[1] for k in ("うまくいっている印：", "だめな印：", "待っている出来事："))
    assert all(e in man and e in src.split('"""')[1] for e in (*u.EARNERS, u.EVIDENCE_TX))      # まねた相手と証拠は単位の先頭にも書く
    assert u.SRCS == (2,) and u.MORPHO == u.AAVE == u.ZERO and u.STEP_BUDGET_SEC < u.INTERVAL_SEC == 30
    assert ai_live.NATIVE_CG["celo"] == "celo"
    assert {u.WNATIVE, u.USDC, u.USDT, u.WETH} <= set(ai_live.CASH["celo"])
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
    # ステーブルの価格があれば、基準がネイティブ（v2 型）でもドルにできる：USDC = 1/30 ETH
    base, native = u.base_and_native({usdc: E18 // 30, wn: E18}, E18)
    assert base == pytest.approx(30.0, rel=1e-6) and native == pytest.approx(30.0, rel=1e-6)
    assert u.base_and_native({}, 10 ** 8) == (1.0, 0.0)                   # ネイティブの価格なし → 数えない
    assert u.base_and_native({wn: 10 ** 5}, 10 ** 8) == (1.0, 0.0)        # 0.001 ドルは下限より下 → 数えない
    assert u.base_and_native({wn: 45 * 10 ** 5}, 10 ** 8) == (1.0, 0.045)  # CELO の値段（約 0.045 ドル）は数える


def test_pick_pair():
    px = {A(1): 10 ** 8, A(2): 3000 * 10 ** 8, A(3): 0}
    pos = [{"asset": A(1), "dec": 6, "coll": 0, "debt": 90 * 10 ** 6},
           {"asset": A(2), "dec": 18, "coll": E18 // 20, "debt": E18 // 1000},
           {"asset": A(3), "dec": 18, "coll": 10 ** 30, "debt": 0}]          # 価格なしの資産は選ばない
    p = u.pick_pair(pos, px, 10 ** 8, 1.0)
    assert (p["coll"], p["debt"], p["amount"], p["debt_dec"]) == (A(2), A(1), 90 * 10 ** 6, 6)
    assert p["debt_usd"] == pytest.approx(90) and p["coll_usd"] == pytest.approx(150)
    assert u.pick_pair([pos[0]], px, 10 ** 8, 1.0) is None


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
    b, liqs = u.parse_logs([_borrow_log(10, A(0xB0B)), _borrow_log(12, A(0xB0C), u.T_BORROW_V2), _liq_log(20, A(0xB0B), u.EARNERS[0]),
                            _repay_log(14, A(0xB0D)), _repay_log(15, A(0xB0E), u.T_REPAY_V3)])
    # 返済した人（Repay の topics[2]）も借り手として覚える。返済を肩代わりした人（topics[3]）は覚えない
    assert b == {A(0xB0B): 20, A(0xB0C): 12, A(0xB0D): 14, A(0xB0E): 15}
    assert liqs == [{"block": 20, "tx": "0x77", "liquidator": u.EARNERS[0], "user": A(0xB0B), "coll": A(0xC0), "debt": A(0xD0), "amount": 5}]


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
            bal = {self.tok[self.debt][1]: 90 * 10 ** 6, self.tok[self.coll][0]: E18 // 20}.get(to, 0)
            return encode(["uint256"], [bal if who == self.user else 0])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)      # 0.01 gwei
        if method == "eth_getTransactionByHash":
            return {"from": A(0x51)}      # 清算したのはほかの人
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.POOL and "topics" not in f      # topics では絞らない
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            if self.max_range and hi - lo >= self.max_range:
                raise u.RpcError({"code": -32602, "message": "query exceeds max block range"})
            self.log_ranges.append((lo, hi))
            base = [_borrow_log(self.head - 500, self.user)]
            return [lg for lg in base + self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.dry_override()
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
    assert (src, coll, debt, user, amount, minp) == (u.SRCS[0], ch.coll, ch.debt, ch.user, 4_500_000, 0)      # 最初は 5 分で道を比べる
    assert hops == ((POOL0, 0, ch.debt),)
    assert len(ch.sim_calls) == len(u.SIZES)   # 5 分で道を比べ、ほかの大きさを試して最大の利益（全額）を選び、その 3/4 も試した
    # 本番の依頼：同じ関数・同じ中身で、minProfit は試算の利益の半分
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == u.CHAIN and it[0]["data"][:10] == "0x" + u.S_LIQUIDATE.hex()
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                  bytes.fromhex(it[0]["data"][10:]))
    assert args[:5] == (u.SRCS[0], ch.coll, ch.debt, ch.user, 90 * 10 ** 6) and args[6] == 1_250_000
    assert "to" not in it[0]
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    assert r["hot"] == 0 and r["accounts_known"] == 1 and r["with_debt"] == 1 and r["debt_total_usd"] == 90
    # 2 回目：同じ借り手の同じ機会は数え直さず、依頼も出し直さない
    ch.head += 300
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    assert "intents" not in r2 and r2["hot"] == 1
    # 他人が清算した（こちらが試算でプラスを見た後のブロック）→ 先に試算できた（sim_first）が、取られたので lost_race
    ch.head += 300
    ch.logs_extra = [_liq_log(ch.head - 10, ch.user, u.EARNERS[0])]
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
    assert r["revert_detail"] == {"SwapShort": 8}       # 5 分 → 1/160 → ほかの 6 つの大きさ
    assert r["candidates"][0]["result"] == "sim_revert_swap"
    r2 = u.step(st)       # だめだった借り手は次の回まで飛ばす（売り場の値段が戻るとすぐ利益が出るので、長くは飛ばさない）
    assert u.SKIP_FAIL_SEC < u.INTERVAL_SEC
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

    def fake_multicall(calls, block="latest"):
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
            elif to == u.CL_FACTORY:
                assert data[:4] == u.S_CLPOOL
            elif to == u.SYNC_FACTORY:
                assert data[:4] == u.S_SYNCPOOL
            else:
                assert to == fac and data[:4] == u.S_V3POOL
                if decode(["uint24"], data[68:])[0] == 2500:        # 相手のプールから読んだ手数料の段でだけ見つかる
                    hit = {frozenset((coll, debt)): A(0x9001), frozenset((coll, mid)): A(0x9002)}.get(pair)
            out.append((True, encode(["address"], [hit or u.ZERO])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    monkeypatch.setattr(u, "V3_FACTORIES", ())
    routes = u.find_routes(coll, debt, venues)
    # 直のプール 2 つ（相手が使ったペア＋工場から見つけたプール。借入の資産の残高が多い順）＋中継の通貨 経由の 2 段（2 段目は v2 型）
    assert routes == [[[A(0x9044), 3, debt]], [[A(0x9001), 0, debt]], [[A(0x9002), 0, mid], [A(0x9003), 3, debt]]]
    assert u.find_routes(coll, coll, venues) == [[]]


def test_sync_pool_depth_comes_from_reserves(monkeypatch):
    """SyncSwap の通貨は共通の Vault にあり、プールの残高は 0。getReserves() の、受け取る側の量で並べる。"""
    monkeypatch.setattr(u, "USDC", A(0x06EF))          # 並べ方の確かめ用に、USDC < 担保 の順の仮の番地にする（Celo の本物は USDC > CELO）
    monkeypatch.setattr(u, "WNATIVE", A(0x5300))
    sync, cl = u.EVIDENCE_V2_POOLS[0], A(0x9001)

    def fake_multicall(calls, block="latest"):
        out = []
        for to, data in calls:
            if data[:4] == u.S_BALANCE:
                assert to != sync and decode(["address"], data[4:])[0] != sync
                out.append((True, encode(["uint256"], [4_000 * 10 ** 6 if to == u.USDC else 2 * E18])))
            elif data[:4] == u.S_RESERVES2:
                out.append((True, encode(["uint256", "uint256"], [130_000 * 10 ** 6, E18])))      # token0 = USDC
            else:
                hit = sync if to == u.SYNC_FACTORY else cl if to == u.CL_FACTORY and decode(["int24"], data[68:])[0] == 50 else u.ZERO
                out.append((True, encode(["address"], [hit])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    monkeypatch.setattr(u, "CL_FACTORY", A(0xC1FAC))      # この市場では使わない工場。並べ方の確かめのために仮に置く
    monkeypatch.setattr(u, "CL_TICKS", (50,))
    assert u.USDC < u.WNATIVE and u.direct_pools(u.WNATIVE, u.USDC) == [(sync, 4), (cl, 0)]
    assert u.direct_pools(u.USDC, u.WNATIVE) == [(cl, 0), (sync, 4)]


def test_only_risky_accounts_are_read_every_time(monkeypatch):
    """借り手が多いので、割れそうな人だけ毎回・残りは順に読む。"""
    reads = []
    who = {A(1): (100.0, 1.02), A(2): (100.0, 1.5), A(3): (1.0, 1.01), A(4): None, A(5): (500.0, 0.99), A(6): (100.0, 1.4)}
    monkeypatch.setattr(u, "read_accounts", lambda st, bs: (reads.append(list(bs)), {b: who[b] for b in bs})[1])
    monkeypatch.setattr(u, "SWEEP_CHUNKS", 1)
    monkeypatch.setattr(u, "MC_CHUNK", 2)
    st, res = {"borrowers": {b: 1 for b in who}, "unit": 10 ** 8}, {"fail_kind": {}, "errors": 0}
    for _ in range(3):
        u.unhealthy(st, res)
    assert reads[0] == [A(1), A(2)] and set(st["acct"]) == set(who)
    bad = u.unhealthy(st, res)
    assert set(reads[3][:2]) == {A(5), A(1)} and A(3) not in reads[3][:2]        # 毎回読むのは割れそうで借金が 50 ドル以上の人（HF の低い順）
    assert bad == [(A(5), 500.0, int(0.99 * 1e18))] and res["nearest"][0]["user"] == A(1)
    st["borrowers"].pop(A(5))
    assert u.unhealthy(st, res) == [] and A(5) not in st["acct"]


def test_second_collateral_is_tried(monkeypatch):
    seen = []
    monkeypatch.setattr(u, "simulate", lambda st, user, pair, *a: (seen.append(pair["coll"]), {"profit": 5} if pair["coll"] == A(3) else None)[1])
    pos = [{"asset": A(1), "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": A(2), "dec": 6, "coll": 2 * 10 ** 9, "debt": 0},
           {"asset": A(3), "dec": 6, "coll": 10 ** 9, "debt": 0}]
    pair, best = u.best_of({"unit": 10 ** 8}, A(9), pos, {A(i): 10 ** 8 for i in (1, 2, 3)}, 1.0, 0, 0, [])
    assert seen == [A(2), A(3)] and pair["coll"] == A(3) and best == {"profit": 5}
    for first, want in ((4, A(3)), (6, A(2))):                      # どちらも利益が出るなら大きい方
        monkeypatch.setattr(u, "simulate", lambda st, user, pair, *a, f=first: {"profit": 5 if pair["coll"] == A(3) else f})
        assert u.best_of({"unit": 10 ** 8}, A(9), pos, {A(i): 10 ** 8 for i in (1, 2, 3)}, 1.0, 0, 0, [])[0]["coll"] == want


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
        aave = d("MockPool")          # 別の Aave v3 の Pool の役（フラッシュローンを貸すだけ）
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [debt, 10 ** 8, a_debt, v_debt])
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [coll, 2000 * 10 ** 8, a_coll, v_coll])
        # 担保 1 個 = 2000 借入（桁の差を入れると 2000e6 / 1e18）
        cl = d("MockCLPool", ["address", "address", "uint256"], [coll, debt, 2000 * 10 ** 6])
        pair = d("MockPair", ["address", "address"], [coll, debt])
        mint = lambda tok, to, amt: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for to in (pool, morpho, vault, cl, aave):
            mint(debt, to, 10 ** 12)
        mint(coll, pool, 10 ** 24)
        sv = d("MockSyncVault")
        sync = d("MockSyncPool", ["address", "address", "address"], [sv, coll, debt])
        for tok, amt in ((coll, 1000 * E18), (debt, 2_000_000 * 10 ** 6)):
            mint(tok, sv, amt)
            t(sv, "deposit(address,address)", ["address", "address"], [tok, sync])
        t(sync, "sync()")
        mint(coll, pair, 1000 * E18)
        mint(debt, pair, 2_000_000 * 10 ** 6)
        t(pair, "sync()")
        alice, carol = A(0xA11CE), A(0xCA401)
        for who in (alice, carol):                 # 借入 900（6 桁）
            mint(v_debt, who, 900 * 10 ** 6)
            mint(a_coll, who, E18 // 2)
        t(pool, "setUnhealthy(address,bool)", ["address", "bool"], [alice, True])
        yield {"url": url, "arts": arts, "debt": debt.lower(), "coll": coll.lower(), "pool": pool, "morpho": morpho, "vault": vault,
               "cl": cl, "pair": pair, "sync": sync, "sv": sv, "aave": aave, "alice": alice, "carol": carol}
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
    # SyncSwap 型（0.1%、Vault に預けてから）：x*y=k の式と 1 単位まで同じ
    x = (495 * E18 // 1000) * 999 // 1000
    want = 2_000_000 * 10 ** 6 * x // (1000 * E18 + x) - 900 * 10 ** 6
    assert _sim(env, 1, env["alice"], 900 * 10 ** 6, [[env["sync"], 4, env["debt"]]]) == want > 88 * 10 ** 6
    # 2 段目に使っても、前の段の受取額だけを渡す（担保 → 借入 → 担保 → 借入）
    assert _sim(env, 2, env["alice"], 900 * 10 ** 6, [[env["cl"], 0, env["debt"]], [env["sync"], 4, env["coll"]], [env["cl"], 0, env["debt"]]]) > 85 * 10 ** 6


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
def test_real_deploy_and_send_through_sync(env):
    """契約を本当に置いて送る：利益は owner に届き、契約にも SyncSwap の Vault にも残りものが無い。2 回目に割れていない人は取り消し。"""
    url, me = env["url"], _rpc(env["url"], "eth_accounts", [])[1]
    ref = solc_json(UNITDIR / "live" / "Contract.sol")["AaveForkLiquidator"]["bin"]
    data = "0x" + ref + encode(["address"] * 5, [me, env["pool"], u.ZERO, u.ZERO, u.ZERO]).hex()
    bot = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "data": data, "gas": hex(5_000_000)}]))["contractAddress"]
    bal = lambda tok, who: int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + u.addr_word(who)).hex()}, "latest"]), 16)  # noqa: E731
    snap, before = _rpc(url, "evm_snapshot", []), bal(env["debt"], me)

    def send(user, need, route):
        d = "0x" + u.liq_data(2, env["coll"], env["debt"], user, 900 * 10 ** 6, route, need).hex()
        return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "to": bot, "data": d, "gas": hex(3_000_000)}]))["status"]
    try:
        way = [[env["sync"], 4, env["debt"]]]
        assert send(env["carol"], 1, way) == "0x0" and send(env["alice"], 95 * 10 ** 6, way) == "0x0" and bal(env["debt"], me) == before
        assert send(env["alice"], 80 * 10 ** 6, way) == "0x1"
        assert bal(env["debt"], me) - before > 80 * 10 ** 6
        assert bal(env["debt"], bot) == bal(env["coll"], bot) == 0
    finally:
        _rpc(url, "evm_revert", [snap])


@need_evm
def test_evm_simulate_and_gas(env, monkeypatch):
    _point(monkeypatch, env)
    st = {"routes": {env["coll"] + "|" + env["debt"]: {"t": time.time(), "r": [[[env["cl"], 0, env["debt"]]]]}}}
    pair = {"coll": env["coll"], "debt": env["debt"], "amount": 900 * 10 ** 6, "debt_dec": 6}
    reverts = []
    best = u.simulate(st, env["alice"], pair, time.time(), time.time() + 30, reverts)
    assert best["src"] == u.SRCS[0] == 2 and best["profit"] == 90 * 10 ** 6 - 450_000 and best["amount"] == 900 * 10 ** 6 and reverts == []
    gas, src = u.gas_of(best["data"])
    assert src == "estimate" and 100_000 < gas < 800_000


# ---------- この市場だけのテスト：相手が換金に使ったプールから工場と通貨を読み、同じプールで試算する ----------

class VenueChain(FakeChain):
    """担保 XCOLL・借入 USDC の借り手。相手のプールのうち、集中流動性の 0 番（XCOLL と USDC）と v2 型の 0 番（XCOLL と WETH）だけが読める。"""
    XCOLL = A(0xC011 << 140)

    def __init__(self, readable=True):
        super().__init__()
        self.coll = self.XCOLL
        self.tok = {self.debt: (A(0xA1), A(0xB1), 6, 10 ** 8), self.coll: (A(0xA2), A(0xB2), 8, 42000 * 10 ** 8),
                    u.WNATIVE.lower(): (A(0xA3), A(0xB3), 18, 30 * 10 ** 8)}
        self.fac, self.fac2 = A(0xFAC70), A(0xFAC72)
        self.readable = readable
        self.venue_reads = 0

    def one(self, to, data):
        s, to = data[:4], to.lower()
        if to in (u.EVIDENCE_POOLS[0], u.EVIDENCE_V2_POOLS[0]) and self.readable:
            self.venue_reads += 1
            v2 = to == u.EVIDENCE_V2_POOLS[0]
            if s == u.S_FACTORY:
                return encode(["address"], [self.fac2 if v2 else self.fac])
            if s == u.S_TOKEN0:
                return encode(["address"], [self.coll])
            if s == u.S_TOKEN1:
                return encode(["address"], [u.WNATIVE if v2 else self.debt])
            if s == u.S_FEE and not v2:           # v2 型のペアに fee() は無い
                return encode(["uint256"], [2500])
        if to in (u.SYNC_FACTORY, u.CL_FACTORY, *u.V3_FACTORIES) or (to == self.fac and s == u.S_V3POOL) or (to == self.fac2 and s == u.S_PAIR):
            return encode(["address"], [u.ZERO])
        if s == u.S_BALANCE:
            who = decode(["address"], data[4:])[0].lower()
            bal = {self.tok[self.debt][1]: 90 * 10 ** 6, self.tok[self.coll][0]: 5_000_000}.get(to, 0)   # 担保 0.05（2100 ドル）
            return encode(["uint256"], [bal if who == self.user else 0])
        return super().one(to, data)


def test_venues_come_from_the_earners_pools(monkeypatch):
    ch = VenueChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    v = st["venues"]
    assert v["factories"] == [ch.fac] and v["factories_v2"] == [ch.fac2] and 2500 in v["fees"]
    assert v["pools"] == {u.pair_key(ch.coll, ch.debt): [[u.EVIDENCE_POOLS[0], 0]],
                          u.pair_key(ch.coll, u.WNATIVE): [[u.EVIDENCE_V2_POOLS[0], 4]]}
    assert r["venue_factories"] == [ch.fac, ch.fac2] and r["evidence_pools_found"] == [u.EVIDENCE_POOLS[0]]
    # 試算した取引：最初の貸し手で借りて、相手と同じプールで担保を借入の資産に替える 1 段
    src, coll, debt, user, amount, hops, minp = ch.sim_calls[0]
    assert (src, coll, debt, user, amount) == (u.SRCS[0], ch.coll, ch.debt, ch.user, 4_500_000)
    assert hops == ((u.EVIDENCE_POOLS[0], 0, ch.debt),)
    # 利益 2.5 ドル − ガス（500,000 × 0.01 gwei × 30 ドル ＝ 0.00015）。L1 の分は無い
    assert r["sim_positive_step"] == 1 and r["est_net_usd"] == pytest.approx(2.5 - 0.00015 - u.L1_FEE_USD, abs=1e-6) and r["native_usd"] == 30.0
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                  bytes.fromhex(r["intents"][0]["data"][10:]))
    assert args[5] == ((u.EVIDENCE_POOLS[0], 0, ch.debt),) and args[6] == 1_250_000 and r["intents"][0]["chain"] == u.CHAIN
    json.dumps(r), json.dumps(st)
    # 工場とプールは覚えていて、次の回は読み直さない
    n = ch.venue_reads
    st["routes"] = {}
    u.step(st)
    assert ch.venue_reads == n
    assert all(s in st["borrowers"] for s in u.SEED_USERS)


def test_venues_unreadable_means_no_route(monkeypatch):
    ch = VenueChain(readable=False)      # 相手のプールが読めない（別の型の取引所など）
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert "venues" not in st and r["fail_kind"] == {"sim_revert_route": 1} and r["revert_detail"] == {"no_pool": 1}
    assert r["sim_positive_step"] == 0 and "intents" not in r and r["evidence_pools_found"] == []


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
        if not usd8:      # ネイティブ建て・18 桁（Aave v2 の元の形）：ETH 30 ドル、USDC = 1/30 ETH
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


SEED_REAL = u.SEED_HEX
REAL = {k: getattr(u, k) for k in ("EVIDENCE_V2_POOLS", "SYNC_FACTORY", "V2_FACTORIES", "CL_FACTORY", "CL_TICKS", "V3_FACTORIES", "ALL_EVIDENCE_POOLS")}
SYNC_FAKE, SYNC_FAC_FAKE = A(0x5EC5B1E9), A(0x57AC70)


@pytest.fixture(autouse=True)
def _sync_venue_for_code_path(monkeypatch):
    """Celo の本物の設定には SyncSwap（種類 4）も v2 型の相手のプールも無い。unit.py に残っている種類 4 の道（linea と同じコード）を
    確かめるテストのために、仮のプールと工場を置く。本物の設定は test_real_celo_venue_config が REAL で確かめる。"""
    monkeypatch.setattr(u, "EVIDENCE_V2_POOLS", (SYNC_FAKE,))
    monkeypatch.setattr(u, "ALL_EVIDENCE_POOLS", u.EVIDENCE_POOLS + (SYNC_FAKE,))
    monkeypatch.setattr(u, "SYNC_FACTORY", SYNC_FAC_FAKE)
    monkeypatch.setattr(u, "V2_FACTORIES", ())


def test_real_celo_venue_config(monkeypatch):
    """本物の設定：売り場は Uniswap v3 の工場 1 つと Ubeswap（v2 型）だけ。0 番地の工場には聞かない。"""
    assert REAL["EVIDENCE_V2_POOLS"] == () and REAL["SYNC_FACTORY"] == u.ZERO == REAL["CL_FACTORY"] and REAL["CL_TICKS"] == ()
    assert REAL["V3_FACTORIES"] == ("0xafe208a311b21f13ef87e33a90049fc17a7acdec",) and REAL["V2_FACTORIES"] == ("0x62d5b84be28a183abb507e125b384122d2c25fae",)
    assert REAL["ALL_EVIDENCE_POOLS"] == u.EVIDENCE_POOLS and len(u.EVIDENCE_POOLS) == 4
    for k, v in REAL.items():
        monkeypatch.setattr(u, k, v)
    qs = u.pool_queries(u.WNATIVE, u.USDC)
    assert [(f, d[:4], k) for f, d, k in qs] == [(REAL["V3_FACTORIES"][0], u.S_V3POOL, 0)] * len(u.V3_FEES) + [(REAL["V2_FACTORIES"][0], u.S_PAIR, 3)]
    assert u.WNATIVE == "0x471ece3750da237f93b8e339c536989b8978a438" and u.NATIVE_MIN_USD < 0.045 and u.WETH in u.MIDS + (u.WETH,)
    assert u.POOL.lower() == "0x3e59a31363e2ad014dcbc521c4a0d5757d9f3402" and u.RELAY.endswith("/paper/celo")


@pytest.fixture(autouse=True)
def _no_seed(monkeypatch):
    """本物の借り手の一覧は、手元のチェーンのテストには入れない（居ない人ばかりになる）。"""
    monkeypatch.setattr(u, "SEED_HEX", "")


def test_seed_borrowers_and_back_budget(monkeypatch):
    """前もって集めた借り手は 1 回だけ入る。全部読めた範囲はさかのぼらない。さかのぼりは HEAVY_BUDGET_SEC で切り上げる。"""
    for a in SEED_REAL.split():
        assert len(a) == 40 and int(a, 16) > 0
    monkeypatch.setattr(u, "SEED_HEX", "ab" * 20)
    known, st = {}, {"back_floor": 100}
    u.apply_seed(st, known)
    assert list(known) == ["0x" + "ab" * 20] and st["back_floor"] == 100      # 範囲が分からなければ、さかのぼりは続ける
    known.clear()
    u.apply_seed(st, known)
    assert known == {}
    monkeypatch.setattr(u, "SEED_FROM", 50)
    monkeypatch.setattr(u, "SEED_TO", 900)
    st = {"back_floor": 100}
    u.apply_seed(st, known)
    assert st["back_floor"] == 900
    clock, asked = [1000.0], []

    def slow(*a):
        asked.append(a[-2:])
        clock[0] += u.HEAVY_BUDGET_SEC + 1
        return []
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "get_logs", slow)
    st, res = {"markets": {}, "fwd": 50_000, "back": 50_000, "back_floor": 0}, {"fail_kind": {}, "errors": 0}
    u.scan(*((st, 50_100, 1000.0, res) if u.scan.__code__.co_argcount == 4 else (st, 50_100, res)))
    assert len(asked) == 2          # 新しい側 1 回と、古い側 1 回だけ
