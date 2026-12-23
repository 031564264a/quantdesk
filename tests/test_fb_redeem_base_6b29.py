"""bots/fb_redeem_base_6b29 のテスト。

前半はネットワークなし（rpc を手元のにせの答えに差し替える）。後半は手元の EVM（py-evm。無ければ飛ばす）に、
貸し手・プール・TroveManager・まねる相手のまね（contracts/test/Mocks.sol を solc 0.8.24 で作った Mocks.json）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で動かす。ソースとの一致は solc があるときだけ確かめる。
"""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_redeem_base_6b29"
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


u = load()
SOLC = tool("solc")
need_solc = pytest.mark.skipif(not SOLC, reason="solc が無い")
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18
SENDER = "0x%040x" % 0x5E4D       # 送り主は台帳に無いので、にせの送り主で試す
PRICE = 3000 * E18
CFG = {"mcr": str(11 * 10 ** 17), "gas_comp": str(200 * E18), "min_net": str(1800 * E18)}


def A(n):
    return "0x%040x" % n


def T(a):
    return "0x" + a[2:].lower().rjust(64, "0")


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
    # まねた相手（契約・イベント・関数）は単位の先頭のコメント・manifest・ノートに書いてある
    note = "".join(p.read_text() for p in (ROOT / "notes" / "fb").glob("*" + UNIT + ".md"))
    for text in (src[:1500], man, note):
        assert u.TROVE_MANAGER in text and "Redemption(uint256,uint256,uint256,uint256)" in text and "redeemCollateral" in text
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "flashloan_revert" and cfg["entry"] == "redeem" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_REDEEM.hex()
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MORPHO.lower(), u.WETH.lower()]
    # ETH を受ける口は空の receive だけ（受け取った ETH は同じ取引の中で包む）
    assert "receive() external payable {}" in sol
    # Opus が確かめるまで、関門は paper のプラスを待つ（確かめ済みの表には載せない）
    # 12-19 22:50 オーナー指示で ai_reviewed.json に載せた（Opus が契約を確かめた）
    assert UNIT in json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    ok, probs, _ = ai_live.gate(UNIT, {})
    assert ok and probs == []          # 12-19：確認済みの一覧に載せたので、paper のプラスを待たずに関門を通る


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


def test_rpc_retries_once_on_connection_reset(monkeypatch):
    class Resp:
        def json(self):
            return {"result": "0x10"}
    calls = []

    def first(*a, **k):
        calls.append("session")
        raise requests.exceptions.ConnectionError("Connection reset by peer")

    def second(url, **k):
        calls.append("fresh")
        assert url == u.RELAY and k["headers"] == {"X-QD-Caller": UNIT}
        return Resp()
    monkeypatch.setattr(u.SESSION, "post", first)
    monkeypatch.setattr(u.requests, "post", second)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_blockNumber", []) == "0x10" and calls == ["session", "fresh"]


def test_money_math():
    cost, net = u.net_usd(2.5, 500_000, 10 ** 7, 3000.0)
    assert cost == pytest.approx(0.015 + u.L1_FEE_USD) and net == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD)
    # minProfit（WETH の量）：利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない
    assert u.min_profit_for(E18 // 1000, 0.03, 3000.0) == E18 // 2000
    assert u.min_profit_for(E18 // 100000, 0.03, 3000.0) == E18 // 100000
    assert u.min_profit_for(2 * 10 ** 13, 0.03, 3000.0) == pytest.approx(15 * 10 ** 12, rel=1e-9)
    assert u.min_profit_for(5, 0.03, 0.0) == 2


def trove(n, debt, coll):
    return {"addr": A(n), "debt": debt * E18, "coll": coll, "icr": coll * PRICE // (debt * E18)}


def test_plan_hints_is_the_liquity_formula():
    tail = [trove(1, 3000, 105 * E18 // 100),        # 担保率 105%：最低ライン（110%）より下 → 償還されない
            trove(2, 2200, E18), trove(3, 10200, 5 * E18), trove(4, 20200, 12 * E18)]
    # 小さい償還：最初の Trove（負債 2000＋補償 200）の一部。残りが最小の負債（1800）を割らない範囲まで
    h = u.plan_hints(tail, PRICE, 62 * E18, CFG)
    assert h["first"] == A(2) and h["amount"] == 62 * E18 and h["full"] == 0 and h["partial"] is True
    assert h["nicr"] == (E18 - 62 * E18 * E18 // PRICE) * 10 ** 20 // ((2200 - 62) * E18)
    assert h["upper"] == h["lower"] == A(3)
    # 200 を超える分は切られる（一部償還は最小の負債を割れない）
    h = u.plan_hints(tail, PRICE, 465 * E18, CFG)
    assert h["amount"] == 200 * E18 and h["full"] == 0 and h["nicr"] == (E18 - 200 * E18 * E18 // PRICE) * 10 ** 20 // (2000 * E18)
    # 最初の Trove を全額（2000）＋次の Trove の一部
    h = u.plan_hints(tail, PRICE, 3098 * E18, CFG)
    assert h["first"] == A(2) and h["amount"] == 3098 * E18 and h["full"] == 1 and h["upper"] == A(4)
    assert h["nicr"] == (5 * E18 - 1098 * E18 * E18 // PRICE) * 10 ** 20 // ((10200 - 1098) * E18)
    # ちょうど全額なら一部償還なし（NICR のヒントは 0）
    h = u.plan_hints(tail, PRICE, 2000 * E18, CFG)
    assert h["amount"] == 2000 * E18 and h["full"] == 1 and h["partial"] is False and h["nicr"] == 0
    # 読めた範囲を超える量は、読めた分まで
    h = u.plan_hints(tail, PRICE, 10 ** 6 * E18, CFG)
    assert h["amount"] == (2000 + 10000 + 20000) * E18 and h["full"] == 3 and h["partial"] is False
    # 最後の Trove の一部：上のヒントは無い（0）
    h = u.plan_hints(tail[:2], PRICE, 100 * E18, CFG)
    assert h["upper"] == u.ZERO and h["partial"] is True
    # 償還できる Trove が無い・価格が無い
    assert u.plan_hints(tail[:1], PRICE, 100 * E18, CFG) is None
    assert u.plan_hints(tail, 0, 100 * E18, CFG) is None and u.plan_hints([], PRICE, 100 * E18, CFG) is None
    # 最小の負債ちょうどの Trove に一部償還はできない
    assert u.plan_hints([trove(2, 2000, E18)], PRICE, 100 * E18, CFG) is None


TM = u.TROVE_MANAGER
STABLE, POOL, POOL2, REDEEMER = A(0x57AB), A(0xB001), A(0xB002), A(0x4EDE)


def red_log(attempted, actual, sent, fee, i=5, addr=None):
    return {"address": addr or TM, "logIndex": hex(i), "topics": [u.T_REDEMPTION],
            "data": "0x" + encode(["uint256"] * 4, [attempted, actual, sent, fee]).hex()}


def burn_log(token, frm, amount, i=4, to=None):
    return {"address": token, "logIndex": hex(i), "topics": [u.T_TRANSFER, T(frm), T(to or u.ZERO)], "data": "0x" + encode(["uint256"], [amount]).hex()}


def v3_log(pool, a0, a1, i):
    return {"address": pool, "logIndex": hex(i), "topics": [u.T_V3, T(A(1)), T(A(2))],
            "data": "0x" + encode(["int256", "int256", "uint160", "uint128", "int24"], [a0, a1, 0, 0, 0]).hex()}


def solidly_log(pool, in0, in1, out0, out1, i):
    return {"address": pool, "logIndex": hex(i), "topics": [u.T_SOLIDLY, T(A(1)), T(A(2))],
            "data": "0x" + encode(["uint256"] * 4, [in0, in1, out0, out1]).hex()}


def swap_log(pool, toks, tin, ain, aout, i, solidly=False):
    zero = tin == toks[0]
    if solidly:
        return solidly_log(pool, ain if zero else 0, 0 if zero else ain, 0 if zero else aout, aout if zero else 0, i)
    return v3_log(pool, ain if zero else -aout, -aout if zero else ain, i)


def receipt(logs, status=1, blk=1000, idx=3):
    return {"status": hex(status), "blockNumber": hex(blk), "transactionIndex": hex(idx), "from": SENDER, "to": REDEEMER,
            "gasUsed": hex(400_000), "effectiveGasPrice": hex(10 ** 7), "logs": logs}


def test_learn_from_receipt():
    toks = {POOL: sorted([u.WETH, STABLE]), POOL2: sorted([u.USDC, STABLE])}
    red = [burn_log(STABLE, REDEEMER, 3100 * E18), red_log(3100 * E18, 3100 * E18, 1033 * 10 ** 15, 5 * 10 ** 15)]
    # 同じ取引で WETH → ステーブルを買って償還：裁定。手取り＝受け取った ETH − 払った WETH（ドルはガス代と比べるためだけ）
    got, why = u.learn(receipt([swap_log(POOL, toks[POOL], u.WETH, E18, 3100 * E18, 1)] + red), toks, 3000.0)
    assert why is None and got["kind"] == "arb" and got["stable"] == STABLE and got["redeemer"] == REDEEMER
    assert got["redemptions"] == 1 and got["eth_out"] == 1028 * 10 ** 15 and got["weth_in"] == E18
    assert got["pools"] == {POOL: [0, u.WETH]} and got["gross_usd"] == pytest.approx(0.028 * 3000)
    # USDC で買った（Solidly 型のプール）：払いは USDC の枚数
    got, _ = u.learn(receipt([swap_log(POOL2, toks[POOL2], u.USDC, 3000 * 10 ** 6, 3100 * E18, 1, solidly=True)] + red), toks, 3000.0)
    assert got["kind"] == "arb" and got["pools"] == {POOL2: [4, u.USDC]} and got["usdc_in"] == 3000 * 10 ** 6
    assert got["gross_usd"] == pytest.approx(1.028 * 3000 - 3000)
    # 償還だけ（手持ちのステーブル）：裁定とは数えない。手取りは分からない
    got, _ = u.learn(receipt(red), toks, 3000.0)
    assert got["kind"] == "redeem_only" and got["gross_usd"] is None and got["pools"] == {} and got["stable"] == STABLE
    # 償還した後にステーブルを売っただけのプールも、プールとしては覚える（裁定とは数えない）
    got, _ = u.learn(receipt(red + [swap_log(POOL, toks[POOL], STABLE, 5 * E18, 10 ** 15, 9)]), toks, 3000.0)
    assert got["kind"] == "redeem_only" and got["pools"] == {POOL: [0, u.WETH]}
    # 1 つの取引に償還が 2 つ
    got, _ = u.learn(receipt(red + [burn_log(STABLE, REDEEMER, 3100 * E18, 7), red_log(1, 3100 * E18, 10 ** 18, 0, 8)]), toks, 3000.0)
    assert got["redemptions"] == 2 and got["eth_out"] == 2028 * 10 ** 15
    # 焼かれたトークンが見つからない（額が合わない）→ ステーブルは分からないまま
    got, _ = u.learn(receipt([burn_log(STABLE, REDEEMER, 1), red[1]]), toks, 3000.0)
    assert got["stable"] is None and got["kind"] == "redeem_only"
    # ほかの契約の Redemption・失敗した取引は数えない
    assert u.learn(receipt([red_log(1, 1, 1, 0, addr=A(0x99))]), toks, 3000.0) == (None, "no_redemption")
    assert u.learn(receipt(red, status=0), toks, 3000.0) == (None, "reverted")
    assert u.swap_pools([swap_log(POOL, toks[POOL], u.WETH, 1, 1, 1)] + red) == [POOL]


def test_build_routes():
    learned = {A(0xC1): [0, u.WETH], A(0xC2): [4, u.USDC], A(0xC3): [0, A(0x77)]}       # 最後のは WETH・USDC との組でない
    found = {A(0xC2): [4, u.USDC], A(0xD1): [3, u.WETH], u.WETH_USDC_POOL: [0, u.WETH], A(0xD2): [9, u.WETH]}
    r = u.build_routes(STABLE, learned, found)
    # 相手が使ったプールが先（新しく見たものほど先）。USDC との組は WETH → USDC → ステーブルの 2 段
    assert r == [[[u.WETH_USDC_POOL, 0, u.USDC], [A(0xC2), 4, STABLE]], [[A(0xC1), 0, STABLE]], [[A(0xD1), 3, STABLE]]]
    many = {A(0xE0 + i): [0, u.WETH] for i in range(20)}
    assert len(u.build_routes(STABLE, None, many)) == u.MAX_ROUTES and u.build_routes(STABLE, None, None) == []


def test_find_pools_asks_the_factories_once_an_hour(monkeypatch):
    asked = []

    def agg(calls, override=None):
        asked.append(calls)
        out = []
        for to, data in calls:
            hit = to == u.FACTORIES[0][1] and data[:4] == u.sel("getPool(address,address,uint24)") \
                and decode(["address", "address", "uint24"], data[4:]) == (STABLE, u.WETH, 3000)
            out.append((True, encode(["address"], [POOL if hit else u.ZERO])) if to != u.FACTORIES[3][1] else (False, b""))
        return out
    monkeypatch.setattr(u, "try_aggregate", agg)
    st = {}
    assert u.find_pools(st, STABLE, 1000) == {POOL: [0, u.WETH]}
    assert len(asked[0]) == 2 * (4 + 4 + 2 + 1 + 5 + 5)
    assert u.find_pools(st, STABLE, 1000 + u.POOLS_TTL - 1) == {POOL: [0, u.WETH]} and len(asked) == 1
    u.find_pools(st, STABLE, 1000 + u.POOLS_TTL + 1)
    assert len(asked) == 2


def test_classify_revert_and_rpc_kind():
    def err(data):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + data.hex()})
    assert u.classify_revert(err(u.sel("RepayShort(uint256,uint256)") + encode(["uint256", "uint256"], [1, 2]))) == ("sim_revert_swap", "RepayShort")
    assert u.classify_revert(err(u.sel("RedeemShort(uint256,uint256)") + encode(["uint256", "uint256"], [1, 2]))) == ("sim_revert_protocol", "RedeemShort")
    assert u.classify_revert(err(u.sel("NotEnoughProfit(uint256,uint256)") + b"\x00" * 64)) == ("sim_negative", "NotEnoughProfit")
    assert u.classify_revert(err(u.sel("BadRoute()"))) == ("sim_revert_route", "BadRoute")
    # プロトコルの require の文はそのまま名前に出す
    msg = u.sel("Error(string)") + encode(["string"], ["TroveManager: Unable to redeem any amount"])
    assert u.classify_revert(err(msg)) == ("sim_revert_protocol", "req:TroveManager: Unable to redeem any amount")
    assert u.classify_revert(u.RpcError({"code": 3, "message": "execution reverted"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(requests.ConnectionError("Connection reset by peer")) == ("rpc_denied", "rpc")
    assert u.rpc_kind(RuntimeError("query exceeds max block range")) == "rpc_range"
    assert u.revert_name("0x") == "revert_no_data" and u.revert_name("0x12345678ff") == "0x12345678"


def test_shape_that_is_not_liquity_is_reported(monkeypatch):
    """TroveManager の関数が 1 つも読めない（Liquity v1 型でない）とき、試算せず、そう言って終わる。"""
    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(1_000_000)
        if method == "eth_getLogs":
            assert params[0]["address"] == u.TROVE_MANAGER and params[0]["topics"] == [u.T_REDEMPTION]
            return []
        if method == "eth_call":
            _, calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))
            assert all(t.lower() == u.TROVE_MANAGER for t, _ in calls)
            return "0x" + encode(["(bool,bytes)[]"], [[(False, b"")] * len(calls)]).hex()
        raise AssertionError(method)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "eth_price", lambda state, now: 3000.0)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["shape_verdict"].startswith("TroveManager の形が読めない：sorted,feed,mcr,stable")
    assert r["fail_kind"] == {"no_opportunity": 1} and r["opportunities"] == 0 and "intents" not in r
    assert r["earner_verdict"] == "まだ分からない" and r["scan"]["fwd"] == 1_000_000 - u.LOG_LAG - u.FWD_START + u.FWD_CHUNKS * u.LOG_CHUNK
    json.dumps(r)
    # 形が読めないあいだは毎回読み直す（覚え込まない）
    assert st["cfg"]["missing"] == ["sorted", "feed", "mcr"]


def test_log_range_is_halved_when_refused(monkeypatch):
    ranges = []

    def rpc(method, params, timeout=20):
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            if hi - lo >= 3000:
                raise u.RpcError({"code": -32602, "message": "query exceeds max block range"})
            ranges.append((lo, hi))
            return [{"transactionHash": "0xaa", "blockNumber": hex(lo)}, {"transactionHash": "0xaa", "blockNumber": hex(lo)}]
        raise AssertionError(method)
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {}, {"errors": 0, "fail_kind": {}}
    for _ in range(3):
        u.scan(st, 1_000_000, res)
    assert st["chunk"] == 2500 and res["fail_kind"] == {"rpc_range": 2} and len(ranges) == u.FWD_CHUNKS
    assert ranges[0][0] == 1_000_000 - u.LOG_LAG - u.FWD_START and st["queue"] == [["0xaa", ranges[0][0]]]      # 同じ取引は 1 回だけ


def test_eth_price_is_cached_and_bounded(monkeypatch):
    got = []

    class R:
        def __init__(self, v):
            self.v = v

        def json(self):
            return {"coins": {"coingecko:ethereum": {"price": self.v}}}
    vals = iter([2500.5, 1.0])

    def get(url, timeout=10):
        got.append(url)
        return R(next(vals))
    monkeypatch.setattr(u.SESSION, "get", get)
    st = {}
    assert u.eth_price(st, 1000) == 2500.5 and u.eth_price(st, 1100) == 2500.5 and len(got) == 1
    assert u.eth_price(st, 1000 + u.PRICE_TTL + 1) == 2500.5 and len(got) == 2      # おかしな値（1 ドル）は使わず前の値
    assert u.eth_price({}, 1000) == 0.0


# ---------- 手元の EVM：埋め込んだバイトコードそのものを動かす ----------

@need_solc
def test_embedded_bytecode_matches_source():
    """unit.py に埋め込んだ実行後バイトコードが、live/Contract.sol を今コンパイルしたものと同じ（末尾のメタデータは除く）。"""
    now = solc_json(UNITDIR / "live" / "Contract.sol")["FlashRedeemArb"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]
    mocks = json.loads((UNITDIR / "contracts" / "test" / "Mocks.json").read_text())
    for name, v in solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol").items():
        if v["bin"]:
            assert mocks[name][:-106] == v["bin"][:-106], name


class Evm:
    """py-evm の状態 1 つの上で、取引・eth_call（state override つき）・ログ・受領書を答える小さなチェーン。"""

    def __init__(self):
        from eth import constants
        from eth.chains.base import MiningChain
        from eth.db.atomic import AtomicDB
        from eth.vm.forks.shanghai import ShanghaiVM
        from eth.vm.spoof import SpoofTransaction
        self.spoof = SpoofTransaction
        self.admin = bytes.fromhex(A(0xAD313)[2:])
        chain = type("C", (MiningChain,), {"vm_configuration": ((0, ShanghaiVM),), "chain_id": 1337})
        gen = {"difficulty": 0, "gas_limit": 30_000_000, "timestamp": 1, "coinbase": constants.ZERO_ADDRESS,
               "extra_data": b"", "nonce": b"\x00" * 8, "mix_hash": constants.ZERO_HASH32}
        self.vm = chain.from_genesis(AtomicDB(), gen, {self.admin: {"balance": 10 ** 30, "nonce": 0, "code": b"", "storage": {}}}).get_vm()
        self.state = self.vm.state
        self.head, self.logs, self.receipts = 100, [], {}
        self.arts = json.loads((UNITDIR / "contracts" / "test" / "Mocks.json").read_text())

    def _apply(self, frm, to, data, gas=8_000_000):
        t = self.vm.create_unsigned_transaction(nonce=self.state.get_nonce(frm), gas_price=10 ** 10, gas=gas, to=to, value=0, data=data)
        return self.state.apply_transaction(self.spoof(t, from_=frm))

    def deploy(self, name, types=(), args=()):
        c = self._apply(self.admin, b"", bytes.fromhex(self.arts[name]) + encode(list(types), list(args)))
        assert not c.is_error
        return "0x" + c.msg.storage_address.hex()

    def give_eth(self, who, wei):
        self.state.set_balance(bytes.fromhex(who[2:]), wei)

    def eth(self, who):
        return self.state.get_balance(bytes.fromhex(who[2:]))

    def send(self, to, sig, types=(), args=(), frm=None):
        """取引を 1 つ実行して確定する（1 取引 = 1 ブロック）。→ 取引の番号"""
        frm_b = bytes.fromhex((frm or A(0xAD313))[2:])
        if frm:
            self.state.set_balance(frm_b, 10 ** 24)
        c = self._apply(frm_b, bytes.fromhex(to[2:]), u.sel(sig) + encode(list(types), list(args)))
        assert not c.is_error, c.output.hex()
        self.head += 1
        h = "0x" + u.kec(b"tx%d" % self.head).hex()
        logs = [{"address": "0x" + a.hex(), "blockNumber": hex(self.head), "transactionHash": h, "logIndex": hex(i),
                 "topics": ["0x%064x" % t for t in ts], "data": "0x" + d.hex()} for i, (a, ts, d) in enumerate(c.get_log_entries())]
        self.logs += logs
        self.receipts[h] = {"status": "0x1", "blockNumber": hex(self.head), "transactionIndex": "0x0", "from": frm or A(0xAD313), "to": to,
                            "gasUsed": hex(c.get_gas_used()), "effectiveGasPrice": hex(10 ** 7), "logs": logs}
        return h

    def _call(self, tx, override):
        snap = self.state.snapshot()
        try:
            for a, o in (override or {}).items():
                ab = bytes.fromhex(a[2:])
                self.state.set_code(ab, bytes.fromhex(o["code"][2:]))
                for k, v in o.get("stateDiff", {}).items():
                    self.state.set_storage(ab, int(k, 16), int(v, 16))
            frm = bytes.fromhex(tx.get("from", A(0xCA11E4))[2:])
            self.state.set_balance(frm, 10 ** 24)
            c = self._apply(frm, bytes.fromhex(tx["to"][2:]), bytes.fromhex(tx["data"][2:]), gas=20_000_000)
            if c.is_error:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + c.output.hex()})
            return c
        finally:
            self.state.revert(snap)

    def rpc(self, method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(self.head + u.LOG_LAG)
        if method == "eth_gasPrice":
            return hex(10 ** 7)
        if method == "eth_getTransactionReceipt":
            return self.receipts.get(params[0])
        if method == "eth_getLogs":
            f = params[0]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            return [lg for lg in self.logs if lg["address"] == f["address"].lower() and lo <= int(lg["blockNumber"], 16) <= hi
                    and all(lg["topics"][i] == t for i, t in enumerate(f["topics"]))]
        if method == "eth_call":
            return "0x" + self._call(params[0], params[2] if len(params) > 2 else None).output.hex()
        if method == "eth_estimateGas":
            return hex(self._call(params[0], params[2] if len(params) > 2 else None).get_gas_used())
        raise AssertionError(method)

    def bal(self, token, who):
        return decode(["uint256"], self._call({"to": token, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, None).output)[0]


TROVES = ((0x71, 3000, 105 * E18 // 100),      # 担保率 105%（償還されない）
          (0x72, 2200, E18),                    # 136%：償還はここから
          (0x73, 10200, 5 * E18),
          (0x74, 20200, 12 * E18))
RATE = 5 * 10 ** 15       # 償還の手数料 0.5%


@pytest.fixture
def env(monkeypatch):
    pytest.importorskip("eth")
    ev = Evm()
    weth, stable, usdc = ev.deploy("MockWETH"), ev.deploy("Token", ["uint8"], [18]), ev.deploy("Token", ["uint8"], [6])
    morpho, mc = ev.deploy("MockMorpho"), ev.deploy("MockMulticall")
    feed = ev.deploy("MockPriceFeed", ["uint256"], [PRICE])
    tm = ev.deploy("MockTroveManager", ["address", "address", "uint256"], [stable, feed, RATE])
    earner = ev.deploy("MockRedeemer")
    cl = lambda a, b, rate, cb=0: ev.deploy("MockCLPool", ["address", "address", "uint256", "uint8"], [a, b, rate, cb])  # noqa: E731
    mint = lambda tok, to, amt: ev.send(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
    for n, debt, coll in TROVES:
        ev.send(tm, "addTrove(address,uint256,uint256)", ["address", "uint256", "uint256"], [A(n), debt * E18, coll])
    ev.give_eth(tm, 1000 * E18)
    # 1 WETH = 3100 ステーブル（ステーブルが 3.2% 安い。償還の手数料 0.5% を引いても得）
    pool = cl(weth, stable, 3100 * E18)
    wu = cl(weth, usdc, 3000 * 10 ** 6, 1)                    # WETH → USDC（Algebra の呼び戻し）
    us = cl(usdc, stable, 1033 * 10 ** 27, 2)                 # 1 USDC = 1.033 ステーブル（Pancake v3 の呼び戻し）
    pair = ev.deploy("MockPair", ["address", "address"], [weth, stable])
    solid = ev.deploy("MockSolidlyPair", ["address", "address", "uint256"], [usdc, stable, 1033 * 10 ** 27])
    for p in (pool, wu, us, solid):
        for tok, amt in ((weth, 10 ** 24), (stable, 10 ** 27), (usdc, 10 ** 15)):
            mint(tok, p, amt)
    ev.send(solid, "sync()")
    mint(weth, pair, 1000 * E18)
    mint(stable, pair, 3_100_000 * E18)                       # v2 型：1 WETH = 3100 ステーブル、0.3% の手数料
    ev.send(pair, "sync()")
    mint(weth, morpho, 10 ** 24)
    mint(weth, earner, 100 * E18)
    monkeypatch.setattr(u, "rpc", ev.rpc)
    for k, v in (("MORPHO", morpho), ("MULTICALL3", mc), ("WETH", weth), ("USDC", usdc), ("TROVE_MANAGER", tm), ("WETH_USDC_POOL", wu),
                 ("FACTORIES", ())):
        monkeypatch.setattr(u, k, v)
    monkeypatch.setattr(u, "eth_price", lambda state, now: 3000.0)
    return {"ev": ev, "weth": weth, "stable": stable, "usdc": usdc, "morpho": morpho, "tm": tm, "feed": feed, "earner": earner,
            "pool": pool, "wu": wu, "us": us, "pair": pair, "solid": solid}


def shape(e):
    return {"sorted": e["tm"], "feed": e["feed"], "stable": e["stable"], **CFG}


def cand(e, amount, route, redeem=None, minp=1):
    """単位と同じ手順（見積もり → ヒント → 本番と同じ calldata）で 1 つ作る。→ (calldata, ヒント, 買えた量)"""
    q, _ = u.quote([route], e["stable"])
    got = q[(0, amount)] if amount in u.SIZES_WEI else None
    if got is None:
        try:
            u.call(u.DRY_ADDR, u.redeem_data(amount, route, u.make_plan(e["stable"])), frm=u.DRY_OWNER, override=u.dry_override())
        except u.RpcError as ex:
            assert ex.data[:10] == u.E_QUOTE
            got = int(ex.data[10:], 16)
    want = redeem if redeem is not None else got * (10000 - u.SWAP_MARGIN_BPS) // 10000
    h = u.plan_hints(u.read_tail(shape(e), PRICE), PRICE, want, CFG)
    return u.redeem_data(amount, route, u.make_plan(e["stable"], h["amount"], h), minp), h, got


def sim(data, frm=None):
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override()))[0]


def eth_for(stable_amounts):
    """償還で受け取る ETH（Trove ごとに切り捨て、手数料 0.5%）。"""
    total = sum(a * E18 // PRICE for a in stable_amounts)
    return total - total * RATE // E18


def test_evm_exact_profit_and_nothing_left(env):
    e = env
    route = [[e["pool"], 0, e["stable"]]]
    # 0.02 WETH → 62 ステーブル → 最初の Trove の一部を償還
    data, h, got = cand(e, 2 * 10 ** 16, route)
    assert got == 62 * E18 and h["amount"] == 62 * E18 * 9995 // 10000 and h["full"] == 0 and h["first"] == A(0x72)
    assert sim(data) == eth_for([h["amount"]]) - 2 * 10 ** 16 > 0
    # 1 WETH → 3100 ステーブル → 最初の Trove を全額（2000）＋次の Trove の一部
    data, h, got = cand(e, E18, route)
    assert got == 3100 * E18 and h["full"] == 1 and h["partial"] and h["upper"] == A(0x74)
    profit = sim(data)
    assert profit == eth_for([2000 * E18, h["amount"] - 2000 * E18]) - E18
    assert profit == pytest.approx(E18 * (3100 * 0.9995 / 3000 * 0.995 - 1), rel=1e-6)       # 約 2.77%
    # 試算は何も残さない（state override の中だけ）
    ev = e["ev"]
    assert ev.bal(e["weth"], u.DRY_ADDR) == 0 and ev.bal(e["weth"], e["morpho"]) == 10 ** 24 and ev.eth(e["tm"]) == 1000 * E18
    assert ev.eth(u.DRY_ADDR) == 0 and ev.bal(e["stable"], u.DRY_ADDR) == 0


def test_evm_other_pool_kinds_and_two_hops(env):
    e = env
    # Uniswap v2 型（0.3%・価格の動きあり）
    data, h, got = cand(e, E18, [[e["pair"], 3, e["stable"]]])
    assert 3080 * E18 < got < 3091 * E18 and sim(data) == eth_for([2000 * E18, h["amount"] - 2000 * E18]) - E18
    # WETH → USDC（Algebra の呼び戻し）→ ステーブル（Pancake v3 の呼び戻し）
    data, h, got = cand(e, E18, [[e["wu"], 0, e["usdc"]], [e["us"], 0, e["stable"]]])
    assert got == pytest.approx(3099 * E18, rel=1e-6) and sim(data) == eth_for([2000 * E18, h["amount"] - 2000 * E18]) - E18
    # WETH → USDC → ステーブル（Solidly 型のペア）
    data, h, got = cand(e, E18, [[e["wu"], 0, e["usdc"]], [e["solid"], 4, e["stable"]]])
    assert got == pytest.approx(3099 * E18, rel=1e-6) and sim(data) > 2 * 10 ** 16


def test_evm_reverts_are_classified(env):
    e = env
    ev = e["ev"]
    route = [[e["pool"], 0, e["stable"]]]
    good, h, got = cand(e, E18, route)
    profit = sim(good)
    # minProfit に届かない → 取り消し
    with pytest.raises(u.RpcError) as ex:
        sim(cand(e, E18, route, minp=profit + 1)[0])
    assert u.classify_revert(ex.value) == ("sim_negative", "NotEnoughProfit")
    # 買えた量より多く償還しようとする → SwapShort
    plan = u.make_plan(e["stable"], got + 1, h)
    with pytest.raises(u.RpcError) as ex:
        sim(u.redeem_data(E18, route, plan))
    assert u.classify_revert(ex.value) == ("sim_revert_swap", "SwapShort")
    # NICR のヒントが違う → 一部償還が取り消され、満額は焼かれない → RedeemShort（買ったステーブルを売れ残さない）
    bad = dict(h, nicr=h["nicr"] + 1)
    with pytest.raises(u.RpcError) as ex:
        sim(u.redeem_data(E18, route, u.make_plan(e["stable"], h["amount"], bad)))
    assert u.classify_revert(ex.value) == ("sim_revert_protocol", "RedeemShort")
    burned, need = decode(["uint256", "uint256"], bytes.fromhex(ex.value.data[10:]))
    assert burned == 2000 * E18 and need == h["amount"]
    # 最初のヒントが違っても、TroveManager が自分で探す（通る）
    assert sim(u.redeem_data(E18, route, u.make_plan(e["stable"], h["amount"], dict(h, first=A(0x74))))) == profit
    # ステーブルが額面より高い（1 WETH = 2950 ステーブル）→ 返すのに足りない → RepayShort
    ev.send(e["pool"], "setRate(address,uint256)", ["address", "uint256"], [e["weth"], 2950 * E18])
    with pytest.raises(u.RpcError) as ex:
        sim(cand(e, E18, route)[0])
    assert u.classify_revert(ex.value) == ("sim_revert_swap", "RepayShort")
    have, need = decode(["uint256", "uint256"], bytes.fromhex(ex.value.data[10:]))
    assert need == E18 and (need - have) / E18 == pytest.approx(1 - 2950 * 0.9995 / 3000 * 0.995, rel=1e-6)
    ev.send(e["pool"], "setRate(address,uint256)", ["address", "uint256"], [e["weth"], 3100 * E18])
    # 手数料が跳ね上がる（5%）→ 返すのに足りない
    ev.send(e["tm"], "setRate(uint256)", ["uint256"], [5 * 10 ** 16])
    with pytest.raises(u.RpcError) as ex:
        sim(good)
    assert u.classify_revert(ex.value) == ("sim_revert_swap", "RepayShort")
    ev.send(e["tm"], "setRate(uint256)", ["uint256"], [RATE])
    # プロトコルの require の文が名前に出る（償還できる Trove が無い：価格が半分になり全部が最低ラインより下）
    ev.send(e["feed"], "setPrice(uint256)", ["uint256"], [PRICE // 2])
    with pytest.raises(u.RpcError) as ex:
        sim(good)
    assert u.classify_revert(ex.value) == ("sim_revert_protocol", "req:TroveManager: Unable to redeem any amount")
    ev.send(e["feed"], "setPrice(uint256)", ["uint256"], [PRICE])
    for bad_route in ([],                                                               # 0 段
                      [[e["wu"], 0, e["usdc"]]],                                        # 最後がステーブルでない
                      [route[0]] * 4,                                                   # 4 段
                      [[e["pool"], 9, e["stable"]]]):                                   # 知らない種類
        with pytest.raises(u.RpcError) as ex:
            sim(u.redeem_data(E18, bad_route, u.make_plan(e["stable"], h["amount"], h)))
        assert u.classify_revert(ex.value) == ("sim_revert_route", "BadRoute")
    with pytest.raises(u.RpcError) as ex:          # owner 以外は呼べない
        sim(good, frm=A(0xBAD))
    assert ex.value.data[:10] == "0x" + u.sel("NotOwner()").hex()
    # 貸し手・プールの呼び戻しを外から直接呼んでも通らない
    for sig, types, args in (("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]),
                             ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""]),
                             ("algebraSwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""]),
                             ("pancakeV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""])):
        with pytest.raises(u.RpcError) as ex:
            u.call(u.DRY_ADDR, u.sel(sig) + encode(types, args), frm=u.DRY_OWNER, override=u.dry_override())
        assert ex.value.data[:10] == "0x" + u.sel("BadCallback()").hex()


def earner_redeems(e, weth_in, buy=True, rate=3100):
    """まねる相手のまねが、手持ちの WETH でステーブルを買って（buy=False なら手持ちのステーブルで）償還する。"""
    ev = e["ev"]
    amount = weth_in * rate
    h = u.plan_hints(u.read_tail(shape(e), PRICE), PRICE, amount, CFG)
    assert h["amount"] == amount
    return ev.send(e["earner"], "go(address,address,address,uint256,address,uint256,address,address,uint256)",
                   ["address", "address", "address", "uint256", "address", "uint256", "address", "address", "uint256"],
                   [e["pool"] if buy else u.ZERO, e["weth"], e["stable"], weth_in, e["tm"], amount, h["first"], h["upper"], h["nicr"]], frm=SENDER)


def test_evm_step_learns_from_redeemer_and_simulates(env, monkeypatch):
    monkeypatch.setattr(u, "STUDY_EVERY_SEC", 0)      # 12-20 から相手の記録は 30 秒に 1 回。ここでは毎回読ませて中身を確かめる
    e = env
    ev = e["ev"]
    tx = earner_redeems(e, 10 ** 16)              # 0.01 WETH → 31 ステーブル → 償還（受領書に Swap・Transfer → 0x0・Redemption が残る）
    assert ev.eth(e["earner"]) == eth_for([31 * E18])
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    json.dumps(r)
    # 相手：償還者・送り主・証拠の取引・手取り（受け取った ETH − 払った WETH − ガス代）
    s = r["earner_stats"]
    assert s["txs"] == 1 and s["redemptions"] == 1 and s["arb"] == 1 and s["redeem_only"] == 0
    assert r["top_senders"] == [(SENDER, 1)] and r["top_redeemers"] == [(e["earner"], 1)] and r["top_called"] == [(e["earner"], 1)]
    assert r["evidence_txs"][0]["tx"] == tx and r["evidence_txs"][0]["kind"] == "arb"
    assert s["earner_net_usd"] == pytest.approx((eth_for([31 * E18]) - 10 ** 16) / E18 * 3000, abs=0.01) and s["earner_net_usd"] > 0
    # 形・ステーブル・プール（相手が使ったもの）
    assert r["shape_verdict"] == "Liquity v1 型" and r["stable"] == e["stable"] and r["routes"] == 1 and r["pools_learned"] == 1
    assert r["shape"]["sorted"] == e["tm"] and r["shape"]["feed"] == e["feed"] and r["shape"]["gas_comp"] == CFG["gas_comp"]
    assert r["feed_price"] == 3000.0 and r["redeem_fee_bps"] == 50.0 and r["stable_px"] == pytest.approx(3000 / 3100, abs=1e-6)
    assert r["tail"][0]["trove"] == A(0x71) and r["tail"][0]["icr_pct"] == 105.0
    # 3 つの大きさ：0.02 は一部償還で通る、0.15 は一部償還の上限（残り 169）で切られて売れ残りが出るのでマイナス、1 は通っていちばん得
    rows = {c["weth"]: c for c in r["candidates"]}
    assert rows[0.02]["result"] == "sim_ok" and rows[0.02]["partial"] and not rows[0.02]["cut"] and "gas" not in rows[0.02]
    assert rows[0.15]["result"] == "RepayShort" and rows[0.15]["cut"] and rows[0.15]["gap_bps"] > 5000
    best = rows[1.0]
    assert best["result"] == "sim_ok" and best["full"] == 1 and best["gas_src"] == "estimate" and 150_000 < best["gas"] < 900_000
    assert int(best["profit_raw"]) == pytest.approx(E18 * (3100 * 0.9995 / 3000 * 0.995 - 1), rel=1e-4)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1 and r["sim_positive_now"] == 1
    assert r["est_net_usd"] == pytest.approx(int(best["profit_raw"]) / E18 * 3000 - best["gas_usd"], abs=1e-5)
    assert r["race"] == {"won_race": 0, "lost_race": 0, "unknown": 1}
    # 依頼の calldata をそのまま（仮の owner から）呼ぶと通り、minProfit は試算の利益の半分
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert data[:4] == u.S_REDEEM and r["intents"][0]["chain"] == "base" and "純益" in r["intents"][0]["why"]
    amount, route, plan, minp = decode(u.REDEEM_TYPES, data[4:])
    assert amount == E18 and minp == int(best["profit_raw"]) // 2 and plan[0] == e["tm"] and plan[1] == e["stable"]
    assert sim(data) == int(best["profit_raw"])
    # 同じ機会が続くあいだは数え直さない（依頼は出し続ける）
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["sim_positive_now"] == 1 and len(r2["intents"]) == 1 and r2["open_episodes"] == 1
    # 相手がまた裁定の償還をした：こちらは先にプラスを見ていた → won_race
    ev.head += 5                 # こちらが見たブロックより後のブロックで
    earner_redeems(e, 10 ** 16)
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["race_cum"]["won_race"] == 1
    assert r3["won_examples"][0]["our_block"] == r["head"] and r3["sim_positive_step"] == 1       # 取られた後もまだプラスなら新しい機会
    # ステーブルが額面に戻る（1 WETH = 3000）→ どの大きさも返すのに足りない。あと何 bps かが出る
    ev.send(e["pool"], "setRate(address,uint256)", ["address", "uint256"], [e["weth"], 3000 * E18])
    r4 = u.step(st)
    assert r4["sim_positive_now"] == 0 and "intents" not in r4 and r4["fail_kind"] == {"sim_revert_swap": 1} and r4["opportunities"] == 0
    assert r4["best_gap_bps"] == pytest.approx((1 - 0.9995 * 0.995) * 10000, abs=0.5)
    assert r4["revert_detail"] == {"RepayShort": 3}
    # 相手が損をして買って償還した（1 WETH = 3000 のまま）→ 競争ではない（unknown）
    ev.head += 5
    earner_redeems(e, 10 ** 16, rate=3000)
    r5 = u.step(st)
    assert r5["race"] == {"won_race": 0, "lost_race": 0, "unknown": 1} and "race_lost" not in r5["fail_kind"]
    # こちらがプラスを見ていないあいだに、相手が手取りプラスの裁定の償還をした → lost_race
    ev.send(e["pool"], "setRate(address,uint256)", ["address", "uint256"], [e["weth"], 3100 * E18])
    ev.head += 5
    earner_redeems(e, 10 ** 16)
    r6 = u.step(st)
    assert r6["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r6["fail_kind"].get("race_lost") == 1
    assert r6["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 2}
    assert r6["earner_stats"]["txs"] == 4 and r6["earner_verdict"] == "裁定あり"


def test_evm_redeem_only_earner_and_factory_pool(env, monkeypatch):
    """相手が手持ちのステーブルで償還しているだけ（裁定でない）とき：そう言い、プールは factory で探す。"""
    e = env
    ev = e["ev"]
    ev.send(e["stable"], "mint(address,uint256)", ["address", "uint256"], [e["earner"], 1000 * E18])
    for _ in range(3):
        earner_redeems(e, 10 ** 16, buy=False)
    # ステーブルは TroveManager が名乗らない場合でも、焼かれたトークンから分かる
    monkeypatch.setattr(u, "GETTERS", dict(u.GETTERS, stable=("noSuchToken()",)))
    monkeypatch.setattr(u, "find_pools", lambda state, stable, now: {e["solid"]: [4, e["usdc"]]})
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["earner_stats"]["redeem_only"] == 3 and r["earner_stats"]["arb"] == 0 and "earner_net_usd" not in r["earner_stats"]
    assert r["earner_verdict"].startswith("償還だけ") and r["race"] == {"won_race": 0, "lost_race": 0, "unknown": 3}
    assert "stable_fn" not in r["shape"] and r["stable"] == e["stable"] and r["pools_learned"] == 0 and r["routes"] == 1
    # WETH → USDC → ステーブル（Solidly 型）の 2 段で試算し、プラス
    assert r["sim_positive_step"] == 1 and [c["hops"] for c in r["candidates"]] == [2, 2, 2]
    assert sim(bytes.fromhex(r["intents"][0]["data"][2:])) > 0
    # ETH の価格が無ければ（ガス代と比べられないので）数えない
    monkeypatch.setattr(u, "eth_price", lambda state, now: 0.0)
    r2 = u.step({})
    assert r2["sim_positive_step"] == 0 and r2["fail_kind"].get("price_unreliable") == 1 and "intents" not in r2


def test_evm_gas_makes_it_negative(env, monkeypatch):
    e = env
    earner_redeems(e, 10 ** 16)
    real = e["ev"].rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 15) if m == "eth_gasPrice" else real(m, p, timeout))   # ガスが異常に高い
    r = u.step({})
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["fail_kind"] == {"sim_negative": 1} and "intents" not in r
    assert [c for c in r["candidates"] if "net_usd" in c][0]["net_usd"] < 0


def test_vault_named_fork_is_read(monkeypatch):
    """12-18 18:00：0x6b2983e7 は名前違いのフォーク（sortedVaults・usdlToken・USDL_GAS_COMPENSATION）。その名前だけが答える契約でも形が読める。
    関数番号は RPC の答え fb-20261218-1648-redeem-base-6b29-shape の eth_getCode にあったもの。"""
    assert u.sel("sortedVaults()").hex() == "7165f24f" and u.sel("usdlToken()").hex() == "8fef276e"
    assert u.sel("USDL_GAS_COMPENSATION()").hex() == "44a4a3af"
    assert u.sel("redeemCollateral(uint256,address,address,address,uint256,uint256,uint256)").hex() == "bcd37526"
    word = lambda v: v.to_bytes(32, "big")  # noqa: E731
    answers = {u.sel("sortedVaults()"): word(0x51), u.sel("priceFeed()"): word(0x52), u.sel("usdlToken()"): word(0x53),
               u.sel("MCR()"): word(11 * 10 ** 17), u.sel("USDL_GAS_COMPENSATION()"): word(200 * E18), u.sel("MIN_NET_DEBT()"): word(1800 * E18)}
    monkeypatch.setattr(u, "try_aggregate", lambda calls: [(d in answers, answers.get(d, b"")) for _, d in calls])
    cfg, missing = u.discover({})
    assert missing == [] and cfg["sorted_fn"] == "sortedVaults()" and cfg["stable_fn"] == "usdlToken()"
    assert cfg["gas_comp_fn"] == "USDL_GAS_COMPENSATION()" and cfg["gas_comp"] == str(200 * E18)
    assert cfg["stable"].endswith("53") and cfg["sorted"].endswith("51") and cfg["min_net"] == str(1800 * E18)


def test_known_pool_of_the_earner_is_a_route():
    """12-19：相手が USDL を買ったプール 0xf0d64b4f（factory 0xade65c38 は表に無い）は、ステーブルが USDL のときだけ候補に入る。"""
    usdl = "0x78e8cf657742e10eac8f64007615aa741fc76414"
    pool = "0xf0d64b4fe5d2619a3adbe2734ad0584fc54bed88"
    assert u.KNOWN_POOLS[usdl][pool] == [0, u.USDC]
    assert u.build_routes(usdl, None, u.KNOWN_POOLS[usdl]) == [[[u.WETH_USDC_POOL, 0, u.USDC], [pool, 0, usdl]]]
    assert u.KNOWN_POOLS.get(STABLE.lower()) is None
    assert u.sel("swap(address,bool,int256,uint160,bytes)").hex() == "128acb08"
    assert u.sel("uniswapV3SwapCallback(int256,int256,bytes)").hex() == "fa461e33"
