"""bots/fb_liq_hyperlend_alg_hyperevm のテスト（元の単位のテストに、Algebra 型の売り場・見積もり・重なりの防ぎの分を加えた）（tests/test_fb_liq_aavefork_arb_ee40.py を写して、この市場の設定に合わせた）。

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

UNIT = "fb_liq_hyperlend_alg_hyperevm"
OLD = "fb_liq_hyperlend_hyperevm"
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
    """別の単位の unit.py を読む（見比べるだけ）。"""
    spec = importlib.util.spec_from_file_location(name + "_unit_ref", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()


@pytest.fixture(autouse=True)
def _alone(monkeypatch):
    """元の単位から写したテストは、全部の機会を受け持つ設定（ONLY_BETTER = False）で動かす。重なりの防ぎは下で別に確かめる。
    12-23 07:00：この設定は、元の単位が止まっている間だけ（両方が動くと同じ借り手に 2 本送る）。"""
    assert u.ONLY_BETTER is not (ROOT / "bots" / OLD / "DISABLED").exists()
    monkeypatch.setattr(u, "ONLY_BETTER", False)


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
    # 12-23 06:00 判定役（作った役とは別）が契約を確かめて載せた。契約が変わると sha256 が合わず、デプロイの前に止まる
    assert UNIT in ai_live.jload(ROOT / "live" / "ai_reviewed.json", {}) and not ai_live.changed_after_review(UNIT, sol)
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.POOL.lower(), u.MORPHO.lower(), u.VAULT.lower()]
    assert "payable" not in ai_live.strip_comments(sol)
    # 契約は元の単位の live/Contract.sol に呼び戻しを 1 つ足しただけ。その関数を除けば 1 文字も違わない（読み比べるだけ。import はしない）
    body = lambda n: sol.split("function " + n + "(")[1].split("\n    }")[0]  # noqa: E731
    assert body("algebraSwapCallback") == body("uniswapV3SwapCallback") and "msg.sender != curPool" in body("algebraSwapCallback")
    i = sol.index("    /// Algebra 型のプールのコールバック")
    assert sol[:i] + sol[sol.index("\n    }\n", i) + 8:] == (ROOT / "bots" / OLD / "live" / "Contract.sol").read_text()
    # 呼び元の確かめを外すと、機械の関門は止める
    bad = sol.replace("if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();", "")
    assert any("algebraSwapCallback" in x for x in ai_live.static_check(bad, cfg["entry"]))
    old = load_other(OLD)
    assert u.POOL == old.POOL and len({u.DRY_ADDR, u.QUOTE_ADDR, old.DRY_ADDR}) == 3
    assert u.EARNER in u.EARNERS and u.EARNER in src and u.EVIDENCE_TX in src      # まねた相手と証拠は単位の先頭にも書く
    assert u.EARNER_CONTRACT in man and u.MORPHO in man and all(p in src for p in u.EVIDENCE_POOLS)
    assert u.VAULT == u.ZERO and 1 not in u.SRCS and u.STABLES == () and u.L1_FEE_USD == 0.0     # Balancer・ステーブルは確かめられないので置かない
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
    wn = u.WNATIVE.lower()
    # ステーブルを置いていないので、基準通貨はオラクルの目盛りが 8 桁（Aave v3 型の既定＝ドル）のときだけ分かる
    assert u.base_and_native({wn: 30 * 10 ** 8}, 10 ** 8) == (1.0, 30.0)
    assert u.base_and_native({wn: E18}, E18) == (0.0, 0.0)                # 目盛りが違う → 数えない（price_unreliable）
    assert u.base_and_native({}, 10 ** 8) == (1.0, 0.0)                   # ネイティブの価格なし → 数えない
    assert u.base_and_native({wn: 10 ** 7}, 10 ** 8) == (1.0, 0.0)        # 0.1 ドルは下限より下 → 数えない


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
    assert u.rpc_kind(u.RpcError({"code": -32000, "message": "execution aborted (timeout = 5s)"})) == "rpc_range"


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
        self.debt, self.coll = u.EVIDENCE_DEBT, u.WNATIVE.lower()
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
                assert tx["from"] == u.DRY_OWNER and ov["code"] == u.RUNTIME and len(ov["stateDiff"]) == 4
                assert data[:4] == u.S_LIQUIDATE and int(tx["gas"], 16) == u.SIM_GAS and u.SIM_GAS * 1.2 < 3_000_000     # 小さいブロックに入る大きさ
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
    assert r["evidence_assets_listed"] == [u.EVIDENCE_DEBT]       # にせチェーンの資産は相手の例の借入と WHYPE だけ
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
    fac = A(0xFAC)
    venues = {"factories": [fac], "fees": [500, 2500], "pools": {u.pair_key(coll, debt): [A(0x9044)]}}

    def fake_multicall(calls):
        out = []
        for to, data in calls:
            if data[:4] == u.S_BALANCE:
                out.append((True, encode(["uint256"], [int(decode(["address"], data[4:])[0][-2:], 16)])))
                continue
            assert to == fac and data[:4] == u.S_V3POOL
            pair = frozenset(x.lower() for x in decode(["address", "address"], data[4:68]))
            hit = None
            if decode(["uint24"], data[68:])[0] == 2500:        # 相手のプールから読んだ手数料の段でだけ見つかる
                hit = {frozenset((coll, debt)): A(0x9001), frozenset((coll, mid)): A(0x9002), frozenset((mid, debt)): A(0x9003)}.get(pair)
            out.append((True, encode(["address"], [hit or u.ZERO])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    routes = u.find_routes(coll, debt, venues)
    # 直のプール 2 つ（相手が使ったプール＋工場から見つけたプール。借入の資産の残高が多い順）＋中継の通貨 経由の 2 段
    assert routes == [[[A(0x9044), 0, debt]], [[A(0x9001), 0, debt]], [[A(0x9002), 0, mid], [A(0x9003), 0, debt]]]
    assert u.find_routes(coll, coll, venues) == [[]]
    # 工場もプールも分からなければ、何も探さずルート無し

    def never(calls):
        raise AssertionError("読まないはず")
    monkeypatch.setattr(u, "multicall", never)
    assert u.find_routes(coll, debt, {"factories": [], "fees": [500], "pools": {}}) == []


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
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [debt, 10 ** 8, a_debt, v_debt])
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [coll, 2000 * 10 ** 8, a_coll, v_coll])
        # 担保 1 個 = 2000 借入（桁の差を入れると 2000e6 / 1e18）
        cl = d("MockCLPool", ["address", "address", "uint256"], [coll, debt, 2000 * 10 ** 6])
        pair = d("MockPair", ["address", "address"], [coll, debt])
        mint = lambda tok, to, amt: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for to in (pool, morpho, vault, cl):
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
               "cl": cl, "pair": pair, "alice": alice, "carol": carol}
    finally:
        p.terminate()


def _point(monkeypatch, env):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "POOL", env["pool"])
    monkeypatch.setattr(u, "MORPHO", env["morpho"])
    monkeypatch.setattr(u, "VAULT", env["vault"])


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
    pair = {"coll": env["coll"], "debt": env["debt"], "amount": 900 * 10 ** 6, "debt_dec": 6, "debt_usd": 900.0, "coll_usd": 1000.0,
            "coll_amount": E18 // 2}
    reverts = []
    best = u.simulate(st, env["alice"], pair, time.time(), time.time() + 30, reverts)
    assert best["src"] == 0 and best["profit"] == 90 * 10 ** 6 and best["amount"] == 900 * 10 ** 6 and reverts == []
    gas, src = u.gas_of(best["data"])
    assert src == "estimate" and 100_000 < gas < 800_000


# ---------- この市場だけのテスト：相手が換金に使ったプールから工場と通貨を読み、同じプールで試算する ----------

class VenueChain(FakeChain):
    """相手の例と同じ組（担保 EVIDENCE_COLL・借入 EVIDENCE_DEBT）。相手のプール 0 番だけが読める。"""

    def __init__(self, readable=True):
        super().__init__()
        self.coll = u.EVIDENCE_COLL
        self.tok = {self.debt: (A(0xA1), A(0xB1), 6, 10 ** 8), self.coll: (A(0xA2), A(0xB2), 8, 42000 * 10 ** 8),
                    u.WNATIVE.lower(): (A(0xA3), A(0xB3), 18, 30 * 10 ** 8)}
        self.fac = A(0xFAC70)
        self.readable = readable
        self.venue_reads = 0

    def one(self, to, data):
        s, to = data[:4], to.lower()
        if to == u.EVIDENCE_POOLS[0] and self.readable:
            self.venue_reads += 1
            if s == u.S_FACTORY:
                return encode(["address"], [self.fac])
            if s == u.S_TOKEN0:
                return encode(["address"], [self.coll])
            if s == u.S_TOKEN1:
                return encode(["address"], [self.debt])
            if s == u.S_FEE:
                return encode(["uint256"], [2500])
        if to == self.fac and s == u.S_V3POOL:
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
    assert v["factories"] == [ch.fac] and 2500 in v["fees"] and v["pools"] == {u.pair_key(ch.coll, ch.debt): [u.EVIDENCE_POOLS[0]]}
    assert r["venue_factories"] == [ch.fac] and r["evidence_pools_found"] == [u.EVIDENCE_POOLS[0]]
    assert set(r["evidence_assets_listed"]) == {u.EVIDENCE_COLL, u.EVIDENCE_DEBT}
    # 試算した取引：Morpho で借りて（src 0）、相手と同じプールで担保を借入の資産に替える 1 段
    src, coll, debt, user, amount, hops, minp = ch.sim_calls[0]
    assert (src, coll, debt, user, amount) == (0, ch.coll, ch.debt, ch.user, 90 * 10 ** 6)
    assert hops == ((u.EVIDENCE_POOLS[0], 0, ch.debt),)
    # 利益 2.5 ドル − ガス（500,000 × 0.01 gwei × 30 ドル ＝ 0.00015）。L1 の分は無い
    assert r["sim_positive_step"] == 1 and r["est_net_usd"] == pytest.approx(2.5 - 0.00015, abs=1e-6) and r["native_usd"] == 30.0
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                  bytes.fromhex(r["intents"][0]["data"][10:]))
    assert args[5] == ((u.EVIDENCE_POOLS[0], 0, ch.debt),) and args[6] == 1_250_000 and r["intents"][0]["chain"] == "hyperevm"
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


# ---------- 12-23：Algebra 型の売り場・見積もり・元の単位との重なり ----------

@pytest.fixture(scope="module")
def alg_pools(env, tmp_path_factory):
    """呼び戻しの名前が algebraSwapCallback のプール（担保 1 = 2000 と、少し悪い 1 = 1990）。"""
    src = tmp_path_factory.mktemp("alg") / "M.sol"
    mock = (UNITDIR / "contracts" / "test" / "Mocks.sol").read_text(encoding="utf-8")
    assert mock.count("ICLCb(msg.sender).uniswapV3SwapCallback") == 2
    src.write_text(mock.replace("uniswapV3SwapCallback", "algebraSwapCallback"), encoding="utf-8")
    art = solc_json(src)["MockCLPool"]["bin"]
    admin = _rpc(env["url"], "eth_accounts", [])[0]

    def tx(to, data):
        q = {"from": admin, "data": "0x" + data, "gas": hex(6_000_000)}
        r = _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{**q, "to": to} if to else q]))
        assert r["status"] == "0x1"
        return r["contractAddress"]
    out = []
    for rate in (2000, 1990):
        p = tx(None, art + encode(["address", "address", "uint256"], [env["coll"], env["debt"], rate * 10 ** 6]).hex()).lower()
        tx(env["debt"], (u.sel("mint(address,uint256)") + encode(["address", "uint256"], [p, 10 ** 12])).hex())
        out.append(p)
    return out


@need_evm
def test_quoter_bytecode_matches_source():
    now = solc_json(UNITDIR / "contracts" / "Quoter.sol")["Quoter"]["bin-runtime"]
    assert len(now) > 1000 and u.QUOTER[2:-106] == now[:-106]


@need_evm
def test_evm_sells_in_algebra_pools(env, alg_pools, monkeypatch):
    """Algebra 型のプールで清算 → 換金 → 返済まで通る。元の単位の契約では取り消し。外から呼び戻しを直に呼ぶと断る。minProfit に届かなければ取り消し。"""
    _point(monkeypatch, env)
    route = [[alg_pools[0], 0, env["debt"]]]
    assert _sim(env, 0, env["alice"], 900 * 10 ** 6, route) == 90 * 10 ** 6
    assert _sim(env, 2, env["alice"], 900 * 10 ** 6, route) == 90 * 10 ** 6 - 450_000
    with pytest.raises(u.RpcError) as e:
        u.call(u.DRY_ADDR, u.liq_data(0, env["coll"], env["debt"], env["alice"], 900 * 10 ** 6, route, 90 * 10 ** 6 + 1), frm=u.DRY_OWNER, override=u.dry_override())
    assert u.classify_revert(e.value) == ("sim_negative", "NotEnoughProfit")
    with pytest.raises(u.RpcError) as e:
        u.call(u.DRY_ADDR, u.sel("algebraSwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 0, b""]),
               frm=A(0xBAD), override=u.dry_override())
    assert e.value.data[:10] == "0x" + u.sel("BadCallback()").hex()
    monkeypatch.setattr(u, "RUNTIME", load_other(OLD).RUNTIME)
    with pytest.raises(u.RpcError):
        _sim(env, 0, env["alice"], 900 * 10 ** 6, route)


@need_evm
def test_evm_quote_and_simulate_compare_with_the_old_contract(env, alg_pools, monkeypatch):
    """見積もりは Uniswap 型・Algebra 型の両方で正しい額を返し、プールの無い番地は 0。試算は、元の契約で使える道との差が分かる形で返す。"""
    _point(monkeypatch, env)
    good, poor = alg_pools
    uni = [[env["cl"], 0, env["debt"]]]
    asks = [(uni, env["coll"], E18), ([[good, 0, env["debt"]]], env["coll"], E18), ([[poor, 0, env["debt"]]], env["coll"], E18 // 2),
            ([[A(0xDEAD), 0, env["debt"]]], env["coll"], E18)]
    assert u.quote(asks) == [2000 * 10 ** 6, 2000 * 10 ** 6, 995 * 10 ** 6, 0]
    monkeypatch.setattr(u, "QUOTE_CHUNK", 1)
    assert len(u.quote(asks)) == 4
    pair = {"coll": env["coll"], "debt": env["debt"], "amount": 900 * 10 ** 6, "debt_dec": 6, "debt_usd": 900.0, "coll_usd": 1000.0, "coll_amount": E18 // 2}

    def run(*routes):
        st = {"routes": {env["coll"] + "|" + env["debt"]: {"t": time.time(), "r": list(routes)}}, "venues": {"alg": alg_pools}}
        return u.simulate(st, env["alice"], pair, time.time(), time.time() + 30, [])
    b = run([[good, 0, env["debt"]]], [[poor, 0, env["debt"]]])          # 普通の売り場が無い → 差は全部
    assert b["alg"] and b["profit"] == 90 * 10 ** 6 and b["other"] == 0 and b["route"][0][0] == good
    b = run(uni, [[poor, 0, env["debt"]]])                                # 普通の売り場の方が良い → Algebra は選ばない
    assert not b["alg"] and b["profit"] == b["other"] == 90 * 10 ** 6
    b = run(uni, [[good, 0, env["debt"]]])                                # 同じなら元の契約で足りる
    assert not b["alg"]


def test_only_better_leaves_equal_opportunities_to_the_old_unit(monkeypatch):
    """ONLY_BETTER の間は、Algebra の道が MIN_GAIN_USD 以上多く残るときだけ機会に数え、依頼を出す。"""
    for gain, alg, only, sent in ((1.0, True, True, 1), (0.01, True, True, 0), (0.0, False, True, 0), (0.0, False, False, 1)):
        ch = FakeChain()
        monkeypatch.setattr(u, "rpc", ch.rpc)
        monkeypatch.setattr(u, "ONLY_BETTER", only)
        monkeypatch.setattr(u, "simulate", lambda *a: {"src": 0, "route": [[POOL0, 0, ch.debt]], "amount": 90 * 10 ** 6, "profit": 2_500_000,
                                                       "data": b"\x00", "alg": alg, "other": 2_500_000 - int(gain * 10 ** 6)})
        st = _state_with_route(ch)
        r = u.step(st)
        assert (len(r.get("intents", [])), r["sim_positive_step"], r["positive"]) == (sent, sent, sent), (gain, alg, only)
        assert r["left_to_other"] == 1 - sent and r["candidates"][0]["gain_vs_other_usd"] == pytest.approx(gain, abs=1e-5)
        assert (r["est_net_usd"] > 0) == bool(sent) and r["gain_cum_usd"] == pytest.approx(gain if sent else 0, abs=1e-5)
        if not sent:                                     # 任せた借り手は、しばらく調べ直さない
            assert u.step(st)["opportunities"] == 0


class AlgebraChain(VenueChain):
    """証拠の売り場 0 番が Algebra 型（globalState() に答え、工場は poolByPair で引く）。"""

    def one(self, to, data):
        if to.lower() == u.EVIDENCE_POOLS[0] and data[:4] == u.S_GSTATE:
            return encode(["uint256"] * 6, [1, 2, 3, 4, 5, 6])
        if to.lower() == self.fac:
            assert data[:4] == u.S_ALGPOOL            # Algebra の工場に getPool は聞かない
            return encode(["address"], [A(0xA16)])
        return super().one(to, data)


def test_algebra_factory_is_read_by_pair_and_remembered(monkeypatch):
    ch = AlgebraChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["alg_factories"] == [ch.fac] and r["venue_factories"] == [] and r["sim_positive_step"] == 1, r
    assert st["venues"]["alg"] == [u.EVIDENCE_POOLS[0], A(0xA16)] and u.is_alg([[A(0xA16), 0, ch.debt]], st["venues"])
    st["venues"]["t"] = 0                               # 読み直しても、工場から見つけた分を忘れない（忘れると元の契約でも売れる道に数えてしまう）
    u.load_venues(st, time.time())
    assert st["venues"]["alg"] == [u.EVIDENCE_POOLS[0], A(0xA16)]
    json.dumps(st), json.dumps(r)


def test_routes_are_warmed_when_idle(monkeypatch):
    ch = AlgebraChain()
    ch.liquidatable = False
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    key = u.EVIDENCE_COLL + "|" + u.EVIDENCE_DEBT
    assert r["warmed"] == key and r["fail_kind"] == {"no_opportunity": 1} and st["routes"][key]["r"]
    left = {u.step(st)["warmed"] for _ in range(6)}
    assert None in left                                 # 資産の一覧に無い組は飛ばし、終わったら何も読まない


def test_quote_splits_when_out_of_gas(monkeypatch):
    seen = []

    def call(to, data, frm=None, override=None):
        n = len(decode(["((address,address)[],address,uint256)[]"], data[4:])[0])
        seen.append(n)
        assert to == u.QUOTE_ADDR and override == {u.QUOTE_ADDR: {"code": u.QUOTER}}
        if n > 5:
            raise u.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 30000000"})
        return encode(["uint256[]"], [[7] * n])
    monkeypatch.setattr(u, "call", call)
    assert u.quote([([[A(1), 0, A(2)]], A(3), 10)] * 20) == [7] * 20 and seen[:3] == [20, 10, 5]
    assert u.quote([]) == []
