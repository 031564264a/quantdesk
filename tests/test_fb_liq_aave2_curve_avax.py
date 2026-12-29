"""bots/fb_liq_aave2_curve_avax のテスト。前半はネットワークなし（骨組みは tests/test_fb_liq_aave2v3_avax.py の写し）。
後半は anvil に偽の Aave v2・Aave v3・Uniswap v3・Curve を置き、契約の利益・返済・最低利益に届かないときの取り消しを確かめる。"""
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

UNIT = "fb_liq_aave2_curve_avax"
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
LENDER = "0x" + "91" * 20      # にせの貸し手のプール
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
    import yaml
    from agents_ds.builder import check_code
    from live.ai_live import CASH, static_check
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and "8545/live" not in src and "8545/paper/avalanche" in src
    m = yaml.safe_load((UNITDIR / "manifest.yaml").read_text(encoding="utf-8"))
    y = yaml.safe_load((UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8"))
    assert m["name"] == UNIT == u.NAME and m["interval_sec"] == u.INTERVAL_SEC and m["guarantor"] == y["guarantor"] == "atomic_revert"
    assert y["entry"] == "liquidate" and y["contract"] == "AaveV2CurveLiquidator" and y["chains"] == ["avalanche"]
    assert ["0x%040x" % a if isinstance(a, int) else a.lower() for a in y["args_avalanche"]] == [u.POOL.lower(), u.AAVE.lower()]
    assert static_check((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "liquidate") == []
    assert set(u.OUTS) <= set(CASH["avalanche"])           # 利益が残る通貨はどれも換金できるお金の表にある


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("down")))
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] >= 1 and r["positive"] == 0


WETH, WBTC, DAI, USDT = u.EVIDENCE_ASSETS[0], "0x50b7545627a5162f82a992c33b87adc75187b218", u.DAI_E, "0xc7198437980c041c805a1edcba50c1ce5db95118"


def test_pick_pair_only_takes_what_curve_can_sell():
    px = {WETH: 1500 * 10 ** 8, WBTC: 47_000 * 10 ** 8, DAI: 10 ** 8, u.WNATIVE: 6 * 10 ** 8}
    p = lambda a, dec, coll, debt: {"asset": a, "dec": dec, "coll": coll, "debt": debt}  # noqa: E731
    pos = [p(u.WNATIVE, 18, 10 ** 24, 10 ** 24), p(WETH, 18, 2 * E18, 0), p(WBTC, 8, 10 ** 7, 0), p(DAI, 18, 0, 1000 * E18)]
    got = u.pick_pair(pos, px, 10 ** 8, 1.0)
    assert (got["coll"], got["debt"], got["amount"]) == (WBTC, DAI, 1000 * E18)      # WAVAX の方が大きくても選ばない
    assert u.pick_pair([pos[0], pos[3]], px, 10 ** 8, 1.0) is None and u.pick_pair(pos[:3], px, 10 ** 8, 1.0) is None


def test_routes_start_with_the_receipt_token(monkeypatch):
    monkeypatch.setattr(u, "direct_pools", lambda a, b, v=None: [(A(7), 3), (A(8), 0)])
    r = u.find_routes(WETH.upper().replace("0X", "0x"), DAI)
    assert [x[1][1] for x in r] == [20, 31, 21, 32, 22] and len(r) <= u.MAX_ROUTES
    assert all(x[0] == [u.TRI, 12, u.AV3CRV] and x[1][0] == u.A3 and x[-1][2] == DAI for x in r)
    assert u.find_routes(u.WNATIVE, DAI) == [] and u.find_routes(WETH, u.WNATIVE) == []


def test_aave_v3_lends_only_dai(monkeypatch):
    rdata = encode(["uint256"] * 8 + ["address"] * 4 + ["uint256"] * 3, [0, 1, 2, 3, 4, 5, 6, 1, A(0xAA), u.ZERO, A(9), A(9), 0, 0, 0])

    def multicall(calls, block="latest"):
        return [(True, rdata if d[:4] == u.S_RDATA else encode(["uint256"], [390_000 * E18] if t == DAI else [0])) for t, d in calls]
    monkeypatch.setattr(u, "multicall", multicall)
    assert u.find_lenders(DAI) == [[u.AAVE, 500, 390_000 * E18]] and u.find_lenders(u.USDC_E) == []


def test_paid_back_borrowers_are_dropped_and_scan_waits(monkeypatch):
    monkeypatch.setattr(u, "PRUNE_OVER", 3)
    monkeypatch.setattr(u, "read_accounts", lambda st, bs: {b: ((100.0, 1.5) if b == A(1) else None) for b in bs})
    st = {"borrowers": {A(i): 1 for i in range(1, 6)}, "unit": 10 ** 8}
    assert u.unhealthy(st, {"fail_kind": {}, "errors": 0}) == [] and set(st["borrowers"]) == {A(1)} == set(st["acct"])
    # まだ読んでいない人がたまっている間は、古い側へさかのぼらない
    asked = []
    monkeypatch.setattr(u, "get_logs", lambda a, b: asked.append((a, b)) or [])
    monkeypatch.setattr(u, "UNREAD_MAX", 0)
    u.scan({"borrowers": {A(1): 1}}, 10 ** 6, {"fail_kind": {}, "errors": 0})
    fwd = len(asked)
    assert all(b >= 10 ** 6 - u.LOG_LAG - u.FWD_START for _, b in asked)
    monkeypatch.setattr(u, "UNREAD_MAX", 1)
    u.scan({"borrowers": {A(1): 1}}, 10 ** 6, {"fail_kind": {}, "errors": 0})
    assert len(asked) == 2 * fwd + u.BACK_CHUNKS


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
        self.debt, self.coll = u.USDC_E, u.EVIDENCE_ASSETS[0]          # USDC.e・WETH.e
        self.tok = {self.debt: (A(0xA1), A(0xB1), 6, 10 ** 8), self.coll: (A(0xA2), A(0xB2), 18, 3000 * 10 ** 8)}   # aToken, vDebt, 桁, 価格
        self.user = A(0xB0B)
        self.liquidatable = True
        self.sim = sim
        self.profit = 2_500_000   # 2.5 USDC
        self.sim_calls, self.logs_extra, self.methods, self.log_ranges = [], [], [], []
        self.max_range = None
        self.bad_market = False
        self.sender = A(0xE0A)   # 清算の取引を送った人（12-27：送信者を読めなければ unknown になったので、ここで答える）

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
                return encode(["uint256"], [self.tok[a][3] if a in self.tok else (3000 * 10 ** 8 if a == u.WNATIVE else 0)])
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
                assert tx["from"] == u.DRY_OWNER and ov["code"] == u.RUNTIME and len(ov["stateDiff"]) == 3
                assert data[:4] == u.S_LIQUIDATE
                args = decode(["address", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], data[4:])
                self.sim_calls.append(args)
                if self.sim == "swapshort":
                    raise u.RpcError({"code": 3, "message": "execution reverted",
                                      "data": "0x" + (u.sel("SwapShort(uint256,uint256)") + encode(["uint256", "uint256"], [1, 2])).hex()})
                return "0x" + encode(["uint256"], [self.profit * args[4] // (90 * 10 ** 6)]).hex()
            return "0x" + self.one(to, data).hex()
        if method == "eth_getTransactionByHash":
            return {"from": self.sender}
        raise AssertionError(method)


def _state_with_route(ch):
    return {"routes": {ch.coll + "|" + ch.debt: {"t": time.time(), "r": [[[POOL0, 0, ch.debt]]]}}, "lenders": {ch.debt: {"t": time.time(), "r": [[LENDER, 500, 10 ** 12]]}}}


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
    assert (src, coll, debt, user, amount, minp) == (LENDER, ch.coll, ch.debt, ch.user, 18 * 10 ** 6, 0)      # 最初は 2 割で道を比べる
    assert hops == ((POOL0, 0, ch.debt),)
    assert len(ch.sim_calls) == len(u.SIZES) - 1   # 2 割で道を比べ、上限・半分を試して、最大の利益（全額）を選んだ
    # 本番の依頼：同じ関数・同じ中身で、minProfit は試算の利益の半分
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == u.CHAIN and it[0]["data"][:10] == "0x" + u.S_LIQUIDATE.hex()
    args = decode(["address", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                  bytes.fromhex(it[0]["data"][10:]))
    assert args[:5] == (LENDER, ch.coll, ch.debt, ch.user, 90 * 10 ** 6) and args[6] == 1_250_000
    assert "to" not in it[0]
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    assert r["hot"] == 0 and r["accounts_known"] == 1 and r["with_debt"] == 1 and r["debt_total_usd"] == 90
    # 2 回目：同じ借り手の同じ機会は数え直さず、依頼も出し直さない
    ch.head += 300
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    assert "intents" not in r2 and r2["hot"] == 1
    st["asked"][ch.user] -= u.INTENT_REPEAT_SEC          # 60 秒たっても残っていれば、数え直さずに依頼だけ出し直す（前の依頼が送られなかったときのため）
    ch.head += 1
    r2 = u.step(st)
    assert len(r2["intents"]) == 1 and r2["sim_positive_step"] == 0
    # 他人が清算した（こちらが試算でプラスを見た後のブロック）→ 先に試算できた（sim_first）が、取られたので lost_race
    ch.head += 300
    ch.logs_extra = [_liq_log(ch.head - 10, ch.user, u.EARNERS[0])]
    ch.liquidatable = False
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0, "sim_first": 1} and r3["earner_seen"] == 1
    assert r3["race_examples"][0]["their_tx"] == "0x77" and r3["open_episodes"] == 0
    assert r3["fail_kind"] == {"race_lost": 1, "no_opportunity": 1} and r3["sim_positive_step"] == 0 and "intents" not in r3


def test_user_curve_cannot_handle_is_left_to_the_other_unit(monkeypatch):
    ch = FakeChain()
    ch.tok[u.WNATIVE] = ch.tok.pop(ch.coll)          # 担保が WAVAX だけの人
    ch.coll = u.WNATIVE
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"no_route": 1} and r["opportunities"] == 0 and not ch.sim_calls


def test_failed_big_debt_is_retried_soon(monkeypatch):
    ch = FakeChain(sim="swapshort")
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["fail_kind"] == {"sim_revert_swap": 1} and st["skip"][ch.user] - time.time() > 200          # 90 ドルの借金は 300 秒待つ
    monkeypatch.setattr(u, "FRESH_DEBT_USD", 50.0)
    st = _state_with_route(ch)
    u.step(st)
    assert st["skip"][ch.user] - time.time() < 10


# ---------- anvil ----------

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
    """WETH 1 個 = 2,000 ドル、Curve では 2,200 ドル分で売れる。DAI（6 桁）は Aave v2 に残高が無い（返済で入った分しか出せない）。"""
    arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(UNITDIR / "live" / "Contract.sol")}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    try:
        admin = _rpc(url, "eth_accounts", [])[0]

        def d(name, types=(), args=()):
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex(), "gas": hex(6_000_000)}]))
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, types=(), args=()):
            data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
            return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "to": to, "data": data, "gas": hex(5_000_000)}]))

        k = {n: d("Token", ["uint8"], [dec]) for n, dec in (("dai", 6), ("usdc", 6), ("usdt", 6), ("lp", 18), ("weth", 18), ("a_dai", 6), ("a_usdc", 6), ("a_usdt", 6),
                                                          ("v_dai", 6), ("v_usdc", 6), ("a_weth", 18), ("v_weth", 18), ("a_wbtc", 8))}
        pool, v3 = d("MockPool"), d("MockPool")
        for a, px in (("dai", 10 ** 8), ("usdc", 10 ** 8), ("weth", 2000 * 10 ** 8)):
            t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [k[a], px, k["a_" + a], k["v_" + a]])
        tri = d("MockTri", ["address"] * 3 + ["uint256"] * 2, [k["lp"], k["a_wbtc"], k["a_weth"], 50_000 * 10 ** 28, 2000 * E18])
        a3 = d("MockA3", ["address", "address[3]", "address[3]"], [k["lp"], [k["dai"], k["usdc"], k["usdt"]], [k["a_dai"], k["a_usdc"], k["a_usdt"]]])
        cl, cl2 = (d("MockCLPool", ["address", "address", "uint256"], [k["usdc"], k["dai"], E18]) for _ in range(2))
        mint = lambda tok, to, amt: t(k[tok], "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for tok, to in (("dai", v3), ("dai", cl), ("usdc", cl), ("dai", cl2), ("usdc", cl2), ("usdc", k["a_usdc"])):
            mint(tok, to, 10 ** 13)
        mint("lp", tri, 10 ** 26)
        alice, carol = A(0xA11CE), A(0xCA401)
        for who in (alice, carol):
            mint("v_dai", who, 9000 * 10 ** 6)
            mint("v_usdc", who, 9000 * 10 ** 6)
            mint("a_weth", who, 50 * E18)
        t(pool, "setUnhealthy(address,bool)", ["address", "bool"], [alice, True])
        live = d("AaveV2CurveLiquidator", ["address"] * 3, [admin, pool, v3])
        yield {**k, "url": url, "admin": admin, "send": t, "pool": pool, "v3": v3, "tri": tri, "a3": a3, "cl": cl, "cl2": cl2, "alice": alice, "carol": carol, "live": live}
    finally:
        p.terminate()


def _point(mp, env):
    for k, v in (("RELAY", env["url"]), ("POOL", env["pool"]), ("AAVE", env["v3"])):
        mp.setattr(u, k, v)


def _route(env, debt, kind, out):
    r = [(env["tri"], 12, env["lp"]), (env["a3"], kind, env[out])]
    return r + ([(env["cl"], 0, env[debt])] if out != debt else [])


def _sim(env, lender, debt, amt, route, who="alice"):
    return decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(env[lender], env["weth"], env[debt], env[who], amt, route), frm=u.DRY_OWNER, override=u.dry_override()))[0]


def _bal(env, tok, who):
    return int(_rpc(env["url"], "eth_call", [{"to": env[tok], "data": "0x" + (u.S_BALANCE + encode(["address"], [who])).hex()}, "latest"]), 16)


# 返済 9,000 → 預かり証 9,000 × 1.1 ÷ 2,000 = 4.95 個 → av3CRV 9,900 → 1.1 ドルずつで 10,890 → 借りた分と手数料 0.05%（4.5）を引いて 1,885.5
AMT, PROFIT = 9000 * 10 ** 6, 1885_500_000


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AaveV2CurveLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_exact_profit_with_both_kinds_of_lender(env, monkeypatch):
    _point(monkeypatch, env)
    assert _sim(env, "cl2", "usdc", AMT, _route(env, "usdc", 21, "usdc")) == PROFIT          # Uniswap v3 の flash
    assert _sim(env, "v3", "dai", AMT, _route(env, "dai", 21, "usdc")) == PROFIT             # Aave v3。USDC.e で引き出して替える
    with pytest.raises(u.RpcError):                                                         # 健全な人は取れない
        _sim(env, "v3", "dai", AMT, _route(env, "dai", 21, "usdc"), "carol")
    with pytest.raises(u.RpcError):                                                         # 借りている先のプールは売り道に使えない
        _sim(env, "cl", "dai", AMT, _route(env, "dai", 21, "usdc"))


@need_evm
def test_split_withdrawal_when_aave_v2_is_empty(env, monkeypatch):
    """Aave v2 の DAI は 0。返済で入った 9,000 までしか DAI では出せない → 全部 DAI で出す道は取り消し、分けて出す道は通る。"""
    _point(monkeypatch, env)
    assert _bal(env, "dai", env["a_dai"]) == 0
    with pytest.raises(u.RpcError):
        _sim(env, "v3", "dai", AMT, _route(env, "dai", 20, "dai"))
    got = _sim(env, "v3", "dai", AMT, _route(env, "dai", 31, "usdc"))
    assert PROFIT - 2 <= got <= PROFIT                                                      # 丸めの分だけ少ない
    with pytest.raises(u.RpcError):                                                         # 残りを出す通貨（USDT）の残高が無い
        _sim(env, "v3", "dai", AMT, [(env["tri"], 12, env["lp"]), (env["a3"], 32, env["usdt"]), (env["cl"], 0, env["dai"])])


@need_evm
def test_deployed_contract_pays_owner_and_reverts_below_min(env, monkeypatch):
    """本物の取引として送る：最低利益に 1 足りなければ取り消し、足りれば利益だけが owner に届き、契約には何も残らない。"""
    _point(monkeypatch, env)
    route = _route(env, "dai", 31, "usdc")
    want = _sim(env, "v3", "dai", AMT, route)
    data = lambda m: "0x" + u.liq_data(env["v3"], env["weth"], env["dai"], env["alice"], AMT, route, m).hex()  # noqa: E731
    send = lambda m, frm=None: _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": frm or env["admin"], "to": env["live"], "gas": hex(5_000_000), "data": data(m)}]))  # noqa: E731
    before = (_bal(env, "dai", env["admin"]), _bal(env, "a_weth", env["alice"]))
    assert send(want + 1)["status"] == "0x0" and (_bal(env, "dai", env["admin"]), _bal(env, "a_weth", env["alice"])) == before
    assert send(0, _rpc(env["url"], "eth_accounts", [])[1])["status"] == "0x0"               # owner 以外は呼べない
    lent = _bal(env, "dai", env["v3"])
    assert send(want)["status"] == "0x1" and _bal(env, "dai", env["admin"]) == before[0] + want
    assert _bal(env, "dai", env["v3"]) == lent + 4_500_000                                   # 借りた分と手数料が返っている
    assert all(_bal(env, t, env["live"]) == 0 for t in ("dai", "usdc", "weth", "a_weth", "lp"))
    for fn, ty, args in (("executeOperation(address,uint256,uint256,address,bytes)", ["address", "uint256", "uint256", "address", "bytes"], [env["dai"], 1, 0, env["live"], b""]),
                         ("uniswapV3FlashCallback(uint256,uint256,bytes)", ["uint256", "uint256", "bytes"], [0, 0, b""]),
                         ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""])):
        assert env["send"](env["live"], fn, ty, args)["status"] == "0x0"                     # コールバックを外から直接呼んでも断る
