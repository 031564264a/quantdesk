"""bots/fb_liq_euler_hyperevm_f9bb のテスト（fb_liq_euler_arb_0a1e のテストの写し。契約とまねは同じもの）。

前半はネットワークなし（rpc を手元のにせの答えに差し替える）。後半は手元の EVM（py-evm。無ければ飛ばす）に、
貸し手・プール・Euler（EVC と vault）のまね（contracts/test/Mocks.sol を solc 0.8.24 で作った Mocks.json）を置き、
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

UNIT = "fb_liq_euler_hyperevm_f9bb"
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
E6, E18 = 10 ** 6, 10 ** 18
PX6 = 10 ** 30            # 6 桁のステーブル 1 最小単位の値打ち（×1e18）
FEE_BPS = 4               # Curve のまねの手数料
DISC_BPS = 100            # 清算の割引 1%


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
    # まねた相手（清算人の契約・vault・関数・証拠の取引）は単位の先頭のコメント・manifest・ノートに書いてある
    note = "".join(p.read_text() for p in (ROOT / "notes" / "fb").glob("*" + UNIT + ".md"))
    for text in (src[:2600], man, note):
        for must in (u.EARNER, u.VAULT, u.EVIDENCE_TX, u.EVIDENCE_POOLS[0], u.EVIDENCE_POOLS[1], "0x88118e0f"):
            assert must in text
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "flashloan_revert" and cfg["entry"] == "flashLiquidate" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MORPHO.lower(), u.EVC.lower()]
    assert "payable" not in sol          # ETH を受け取らない
    # Opus が確かめるまで、関門は paper のプラスを待つ（確かめ済みの表には載せない）
    # 12-19 22:50 オーナー指示「未知数の bot も本番にデプロイして」：Opus が契約を確かめて ai_reviewed.json に載せた（前は関門まかせで載せていなかった）
    assert UNIT in json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    ok, probs, _ = ai_live.gate(UNIT, {})
    assert ok and probs == []          # 12-19：確認済みの一覧に載せたので、paper のプラスを待たずに関門を通る


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(*a, **k):
        raise requests.exceptions.ConnectionError("Connection refused")
    monkeypatch.setattr(u.SESSION, "post", boom)
    monkeypatch.setattr(u.requests, "post", boom)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r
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
    usdc = u.STABLES[0]
    assert u.token_usd(usdc, 63.0) == 1.0 and u.token_usd(usdc.upper().replace("0X", "0x"), 63.0) == 1.0
    assert u.token_usd(u.WETH, 63.0) == 63.0 and u.token_usd(A(0x99), 63.0) == 0.0     # 知らない通貨は数えない
    # 相手の証拠の取引と同じ数字：USDC 7.060951 が残り、ガス 1,015,053 × 83 gwei（相手の単価を下限にした値）× HYPE 63.21 ドル。L1 の分は無い
    assert u.L1_FEE_USD == 0.0 and u.GAS_FLOOR_WEI == 83 * 10 ** 9 and u.SIM_GAS >= 2_000_000
    p, cost, net = u.net_usd(7_060_951, 6, 1.0, 1_015_053, u.GAS_FLOOR_WEI, 63.21)
    assert p == pytest.approx(7.060951) and cost == pytest.approx(5.32546, abs=1e-4) and net == pytest.approx(1.73549, abs=1e-4)
    # ふだんの単価（0.1 gwei）で数えると、ガス代はほぼ 0 に見える（だから下限を置く）
    assert u.net_usd(7_060_951, 6, 1.0, 1_015_053, 10 ** 8, 63.21)[1] == pytest.approx(0.006416, abs=1e-5)
    p, cost, net = u.net_usd(10 ** 17, 18, 63.0, 1_000_000, 10 ** 9, 63.0)
    assert p == pytest.approx(6.3) and net == pytest.approx(6.237)
    # minProfit：利益の半分とガス代の 1.5 倍の大きい方。試算の利益は超えない。0 にはしない
    assert u.min_profit_for(1_000_000, 0.028, 1.0, 6) == 500_000
    assert u.min_profit_for(50_000, 0.028, 1.0, 6) == 42_000
    assert u.min_profit_for(30_000, 0.028, 1.0, 6) == 30_000
    assert u.min_profit_for(0, 0.028, 1.0, 6) == 1 and u.min_profit_for(10, 0.028, 0.0, 6) == 5
    # 契約を仮のアドレスに置く：owner・morpho・evc が slot 0〜2
    ov = u.dry_override()[u.DRY_ADDR]
    assert ov["code"] == u.RUNTIME and len(u.RUNTIME) > 4000
    assert [ov["stateDiff"]["0x%064x" % i] for i in range(3)] == [T(u.DRY_OWNER), T(u.MORPHO), T(u.EVC)]


def test_liq_data_is_the_contract_abi():
    route = [[A(0xC1), 5, u.STABLES[0]]]
    d = u.liq_data(u.VAULT, A(0xC0), A(0x71), 125, route, 7)
    assert d[:4] == u.S_LIQUIDATE == u.sel("flashLiquidate(address,address,address,uint256,(address,uint8,address)[],uint256)")
    dv, cv, who, repay, hops, minp = decode(["address", "address", "address", "uint256", u.HOP, "uint256"], d[4:])
    assert (dv, cv, who, repay, minp) == (u.VAULT, A(0xC0), A(0x71), 125, 7) and hops == ((A(0xC1), 5, u.STABLES[0]),)


def log(addr, topics, data, blk=10, tx="0xaa"):
    return {"address": addr, "topics": topics, "data": "0x" + data.hex(), "blockNumber": hex(blk), "transactionHash": tx}


def test_parse_logs_and_absorb(monkeypatch):
    acct, vault2, other = A(0x71), A(0xD2), A(0xBAD)
    logs = [
        log(u.EVC, [u.T_CONTROLLER, T(acct), T(u.VAULT)], encode(["bool"], [True]), 10),
        log(A(0xE7C), [u.T_CONTROLLER, T(A(0x72)), T(u.VAULT)], encode(["bool"], [True]), 11),     # 別の EVC は読まない
        log(vault2, [u.T_LIQUIDATE, T(u.EARNER), T(A(0x73))], encode(["address", "uint256", "uint256"], [A(0xC0), 5, 6]), 12, "0xbb"),
        log(other, [u.T_LIQUIDATE, T(u.EARNER), T(A(0x74))], encode(["address", "uint256", "uint256"], [A(0xC0), 5, 6]), 13),
        log(u.EVC, [u.T_CONTROLLER, T(A(0x75)), T(u.VAULT)], b"", 14),                                 # 形が違う
    ]
    moves, liqs = u.parse_logs(logs)
    assert moves == [(acct, u.VAULT, True, 10)]
    assert [(lq["vault"], lq["user"], lq["liquidator"], lq["coll"], lq["repay"], lq["yield"], lq["tx"]) for lq in liqs] == [
        (vault2, A(0x73), u.EARNER, A(0xC0), 5, 6, "0xbb"), (other, A(0x74), u.EARNER, A(0xC0), 5, 6, "0xaa")]
    # Liquidate は「この EVC の vault」が出したものだけ残す（EVC() と asset() を読んで確かめる）
    def fake_mc(calls):
        out = []
        for to, data in calls:
            if data == u.S_EVC:
                out.append((True, encode(["address"], [u.EVC if to == vault2 else A(0xE7C)])))
            elif data == u.S_ASSET:
                out.append((True, encode(["address"], [u.STABLES[0]])))
            else:
                out.append((True, encode(["uint8"], [6])))
        return out
    monkeypatch.setattr(u, "multicall", fake_mc)
    state = {}
    kept = u.absorb(state, moves, liqs, 1000, True)
    assert [k["vault"] for k in kept] == [vault2] and state["active"] == {vault2: 1}
    assert state["accounts"] == {acct: [u.VAULT, 10], A(0x73): [vault2, 12]}
    assert state["vaults"][vault2] == {"ok": True, "asset": u.STABLES[0], "dec": 6, "t": 1000} and state["vaults"][other]["ok"] is False
    # controller を外した口座は消す。さかのぼりで見つけた古い動きで、新しい状態を上書きしない
    u.absorb(state, [(acct, A(0xD9), True, 5)], [], 1000, False)
    assert state["accounts"][acct] == [u.VAULT, 10]
    u.absorb(state, [(acct, u.VAULT, False, 20)], [], 1000, True)
    assert acct not in state["accounts"]


def test_classify_revert_and_rpc_kind():
    def err(sig, types=(), args=()):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()})
    assert u.classify_revert(err("SwapShort(uint256,uint256)", ["uint256", "uint256"], [1, 2])) == ("sim_revert_swap", "SwapShort")
    assert u.classify_revert(err("NotEnoughProfit(uint256,uint256)", ["uint256", "uint256"], [0, 0])) == ("sim_negative", "NotEnoughProfit")
    assert u.classify_revert(err("BadRoute()")) == ("sim_revert_route", "BadRoute")
    assert u.classify_revert(err("NoYield()")) == ("sim_revert_protocol", "NoYield")
    assert u.classify_revert(err("Error(string)", ["string"], ["E_ExcessiveRepayAmount"])) == ("sim_revert_protocol", "req:E_ExcessiveRepayAmount")
    assert u.classify_revert(err("E_LiquidationCoolOff()")) == ("sim_revert_protocol", "0x" + u.sel("E_LiquidationCoolOff()").hex())
    assert u.classify_revert(u.RpcError({"message": "execution reverted"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(requests.exceptions.ConnectionError("Connection reset")) == ("rpc_denied", "rpc")
    assert u.rpc_kind(RuntimeError("query exceeds max block range")) == "rpc_range"
    assert u.rpc_kind(RuntimeError("block not found")) == "rpc_lag"


def test_find_routes(monkeypatch):
    usdt, usdc, arb, cpool = A(0x7E7), u.STABLES[0], A(0xA4B), A(0xC5)
    curve = {cpool: [usdc, usdt]}
    pools = {(usdt, usdc, 100): A(0x301), (arb, u.WETH, 500): A(0x302), (u.WETH, usdc, 500): A(0x303), (arb, usdc, 3000): A(0x304),
             (arb, usdc, 500): A(0x305)}
    depth = {A(0x304): 5, A(0x305): 9}

    def fake_mc(calls):
        out = []
        for to, data in calls:
            if data[:4] == u.S_V3POOL:
                a, b, fee = decode(["address", "address", "uint24"], data[4:])
                out.append((True, encode(["address"], [pools.get((a, b, fee)) or pools.get((b, a, fee)) or u.ZERO])))
            elif data[:4] == u.S_PAIR:
                out.append((True, encode(["address"], [u.ZERO])))
            else:
                out.append((True, encode(["uint256"], [depth.get(decode(["address"], data[4:])[0], 1)])))
        return out
    monkeypatch.setattr(u, "multicall", fake_mc)
    # 工場が 1 つも確かめられていない間は、プールを探さない（知らない取引所を当てにしない）
    assert u.V3_FACTORIES == () and u.V2_FACTORIES == () and u.find_routes(arb, usdc, {}) == []
    monkeypatch.setattr(u, "VENUE", {"factories": [A(0xFAC)], "fees": []})
    # Curve 型のプールを渡せば（種類 5）先、次に v3
    r = u.find_routes(usdt, usdc, curve)
    assert r[0] == [[cpool, 5, usdc]] and r[1] == [[A(0x301), 0, usdc]]
    assert u.find_routes(usdc, usdc, curve) == [[]]                      # 同じ資産なら替えない
    # 深いプールから。2 段は中継の通貨 経由
    r = u.find_routes(arb, usdc, curve)
    assert r[0] == [[A(0x305), 0, usdc]] and r[1] == [[A(0x304), 0, usdc]]
    assert [[A(0x302), 0, u.WETH], [A(0x303), 0, usdc]] in r
    assert u.find_routes(A(0x999), usdc, curve) == []


def test_load_venues_trusts_only_pools_the_factory_confirms(monkeypatch):
    """相手のプールの factory()・fee() を読み、工場の getPool が同じプールを返すときだけ、その工場と手数料を使う。"""
    p_bad, p_ok = u.EVIDENCE_POOLS[0], u.EVIDENCE_POOLS[1]
    lst, usdc, fac_ok, fac_bad = A(0x157), u.STABLES[0], A(0xFAC1), A(0xFAC2)
    info = {p_ok: (fac_ok, u.WETH, usdc, 2500), p_bad: (fac_bad, lst, u.WETH, 100)}
    asked = []

    def fake_mc(calls):
        out = []
        for to, data in calls:
            asked.append((to, data[:4]))
            if to in info and data[:4] in (u.S_FACTORY, u.S_TOKEN0, u.S_TOKEN1):
                out.append((True, encode(["address"], [info[to][(u.S_FACTORY, u.S_TOKEN0, u.S_TOKEN1).index(data[:4])]])))
            elif to in info and data[:4] == u.S_FEE:
                out.append((True, encode(["uint24"], [info[to][3]])))
            elif data[:4] == u.S_V3POOL:      # fac_ok は同じプールを返す。fac_bad は別のアドレス（形が違う取引所）
                out.append((True, encode(["address"], [p_ok if to == fac_ok else A(0xBAD)])))
            else:
                out.append((False, b""))
        return out
    monkeypatch.setattr(u, "multicall", fake_mc)
    monkeypatch.setattr(u, "VENUE", {"factories": [], "fees": []})
    state = {}
    assert u.load_venues(state, 1000) == [p_ok]
    assert u.VENUE == {"factories": [fac_ok], "fees": [2500]} and state["venues"]["pools"] == [p_ok]
    qs = u.pool_queries(u.WETH, usdc)
    assert {q[0] for q in qs} == {fac_ok} and len(qs) == len(u.V3_FEES) + 1 and all(q[2] == 0 for q in qs)
    # 覚えている間は読み直さない。別の処理（VENUE が空）でも state から戻す
    n = len(asked)
    monkeypatch.setattr(u, "VENUE", {"factories": [], "fees": []})
    assert u.load_venues(state, 2000) == [p_ok] and len(asked) == n and u.VENUE["factories"] == [fac_ok]
    # 何も読めなければ覚えない（次の回に読み直す）
    monkeypatch.setattr(u, "multicall", lambda calls: [(False, b"") for _ in calls])
    monkeypatch.setattr(u, "VENUE", {"factories": [], "fees": []})
    s2 = {}
    assert u.load_venues(s2, 1000) == [] and "venues" not in s2 and u.VENUE == {"factories": [], "fees": []}


def test_sim_call_has_gas_cap_and_gas_price_floor(monkeypatch):
    """試算の eth_call にはガス上限を付ける（無いと中継に断られる）。"""
    seen = []

    def fake_rpc(method, params, timeout=20):
        seen.append(params[0])
        return "0x" + encode(["uint256"], [7]).hex()
    monkeypatch.setattr(u, "rpc", fake_rpc)
    monkeypatch.setattr(u, "routes_for", lambda state, coll, debt, now: [[]])
    monkeypatch.setattr(u, "SIZES", ((1, 1),))
    pick = {"coll_vault": A(0xC0), "repay": 1000, "yield": 1, "debt": u.STABLES[0], "coll": u.STABLES[0], "dec": 6}
    best = u.simulate({}, A(0xB0), u.VAULT, pick, 0, u.time.time() + 10, [])
    assert best["profit"] == 7 and seen[0]["gas"] == hex(u.SIM_GAS) and seen[0]["from"] == u.DRY_OWNER and seen[0]["to"] == u.DRY_ADDR


def test_log_range_is_halved_when_refused(monkeypatch):
    seen = []

    def fake_logs(frm, to):
        seen.append(to - frm + 1)
        raise u.RpcError({"message": "query exceeds max block range 5000"})
    monkeypatch.setattr(u, "get_logs", fake_logs)
    state, res = {}, {"errors": 0, "fail_kind": {}}
    assert u.scan(state, 1_000_000, res, 0) == []
    assert state["chunk"] == u.LOG_CHUNK // 2 and res["fail_kind"] == {"rpc_range": 2} and seen == [u.LOG_CHUNK, u.LOG_CHUNK]
    # まねた相手の vault は、ログが読めなくても最初から入っている（借り手はログで集める）
    assert state["active"] == {u.VAULT: 0} and state["accounts"] == {} and u.SEED_USERS == ()
    u.scan(state, 1_000_000, res, 0)
    assert seen[-1] == u.LOG_CHUNK // 2


def test_wrong_evc_is_reported(monkeypatch):
    """vault が EVC() に別のアドレスを返す（前提が外れている）→ 試算せず、理由を出す。"""
    def fake_rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(500)
        if method == "eth_call":
            calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[1]
            return "0x" + encode(["(bool,bytes)[]"], [[(True, encode(["address"], [A(0xE7C)])) for _ in calls]]).hex()
        raise AssertionError(method)
    monkeypatch.setattr(u, "rpc", fake_rpc)
    r = u.step({})
    assert r["shape_verdict"].startswith("vault が読めない") and r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1
    assert r["opportunities"] == 0 and "intents" not in r


# ---------- 手元の EVM：埋め込んだバイトコードそのものを動かす ----------

@need_solc
def test_embedded_bytecode_matches_source():
    """unit.py に埋め込んだ実行後バイトコードが、live/Contract.sol を今コンパイルしたものと同じ（末尾のメタデータは除く）。"""
    now = solc_json(UNITDIR / "live" / "Contract.sol")["EulerFlashLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]
    mocks = json.loads((UNITDIR / "contracts" / "test" / "Mocks.json").read_text())
    for name, v in solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol").items():
        if v["bin"]:
            assert mocks[name][:-106] == v["bin"][:-106], name


class Evm:
    """py-evm の状態 1 つの上で、取引・eth_call（state override つき）・ログを答える小さなチェーン。"""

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
        self.head, self.logs, self.gas_price = 100, [], 10 ** 7
        self.arts = json.loads((UNITDIR / "contracts" / "test" / "Mocks.json").read_text())

    def _apply(self, frm, to, data, gas=8_000_000):
        t = self.vm.create_unsigned_transaction(nonce=self.state.get_nonce(frm), gas_price=10 ** 10, gas=gas, to=to, value=0, data=data)
        return self.state.apply_transaction(self.spoof(t, from_=frm))

    def deploy(self, name, types=(), args=()):
        c = self._apply(self.admin, b"", bytes.fromhex(self.arts[name]) + encode(list(types), list(args)))
        assert not c.is_error
        return "0x" + c.msg.storage_address.hex()

    def send(self, to, sig, types=(), args=(), frm=None):
        """取引を 1 つ実行して確定する（1 取引 = 1 ブロック）。→ 取引の番号"""
        frm_b = bytes.fromhex((frm or A(0xAD313))[2:])
        if frm:
            self.state.set_balance(frm_b, 10 ** 24)
        c = self._apply(frm_b, bytes.fromhex(to[2:]), u.sel(sig) + encode(list(types), list(args)))
        assert not c.is_error, c.output.hex()
        self.head += 1
        h = "0x" + u.kec(b"tx%d" % self.head).hex()
        self.logs += [{"address": "0x" + a.hex(), "blockNumber": hex(self.head), "transactionHash": h, "logIndex": hex(i),
                       "topics": ["0x%064x" % t for t in ts], "data": "0x" + d.hex()} for i, (a, ts, d) in enumerate(c.get_log_entries())]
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
            return hex(self.gas_price)
        if method == "eth_getLogs":
            f = params[0]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert "address" not in f                 # アドレスは絞らずに読む
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi and lg["topics"] and lg["topics"][0] in f["topics"][0]]
        if method == "eth_call":
            return "0x" + self._call(params[0], params[2] if len(params) > 2 else None).output.hex()
        if method == "eth_estimateGas":
            return hex(self._call(params[0], params[2] if len(params) > 2 else None).get_gas_used())
        raise AssertionError(method)

    def view(self, to, sig, types=(), args=(), out=("uint256",)):
        r = self._call({"to": to, "data": "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()}, None).output
        return decode(list(out), r)[0]

    def bal(self, token, who):
        return self.view(token, "balanceOf(address)", ["address"], [who])


V1, V2, V3, V4 = A(0x71), A(0x72), A(0x73), A(0x74)


@pytest.fixture
def env(monkeypatch):
    pytest.importorskip("eth")
    ev = Evm()
    usdc, usdt, weth = ev.deploy("Token", ["uint8"], [6]), ev.deploy("Token", ["uint8"], [6]), ev.deploy("Token", ["uint8"], [18])
    morpho, mc, evc = ev.deploy("MockMorpho"), ev.deploy("MockMulticall"), ev.deploy("MockEVC")
    vault = lambda asset, px, disc=0: ev.deploy("MockEVault", ["address", "address", "uint256", "uint256"], [asset, evc, px, disc])  # noqa: E731
    dv = vault(usdc, PX6, DISC_BPS)                       # 借入 vault（USDC）。まねた相手の vault の役
    cv = vault(usdt, PX6)                                 # 担保 vault（USDT）
    cw = vault(weth, 3000 * E18)                          # 担保 vault（WETH、1 個 3000 ドル）
    send = lambda to, sig, types=(), args=(): ev.send(to, sig, types, args)  # noqa: E731
    mint = lambda tok, to, amt: send(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
    send(dv, "setLtv(address,uint256)", ["address", "uint256"], [cv, 9500])
    send(dv, "setLtv(address,uint256)", ["address", "uint256"], [cw, 8000])

    def account(who, coll_vault, shares, debt, debt_vault=dv):
        send(evc, "setAccount(address,address,address[])", ["address", "address", "address[]"], [who, debt_vault, [coll_vault]])
        send(coll_vault, "setShares(address,uint256)", ["address", "uint256"], [who, shares])
        send(debt_vault, "setDebt(address,uint256)", ["address", "uint256"], [who, debt])
    curve = ev.deploy("MockCurvePool", ["address", "address", "uint256"], [usdc, usdt, FEE_BPS])
    cl = lambda a, b, rate: ev.deploy("MockCLPool", ["address", "address", "uint256", "uint8"], [a, b, rate, 0])  # noqa: E731
    v3 = cl(usdt, usdc, 9990 * 10 ** 14)                  # 1 USDT = 0.999 USDC
    wu = cl(weth, usdc, 3000 * E6)                        # 1 WETH = 3000 USDC（18 桁 → 6 桁）
    wt = cl(weth, usdt, 3000 * E6)
    pair = ev.deploy("MockPair", ["address", "address"], [usdt, usdc])
    for p in (curve, v3, wu, wt, cv, morpho):
        for tok, amt in ((usdc, 10 ** 15), (usdt, 10 ** 15)):
            mint(tok, p, amt)
    for p in (wu, wt, cw, morpho):
        mint(weth, p, 10 ** 24)
    mint(usdt, pair, 10 ** 13)
    mint(usdc, pair, 10 ** 13)                            # v2 型：1:1、0.3% の手数料
    send(pair, "sync()")
    monkeypatch.setattr(u, "rpc", ev.rpc)
    for k, v in (("MORPHO", morpho), ("MULTICALL3", mc), ("EVC", evc), ("VAULT", dv), ("WETH", weth), ("STABLES", (usdc, usdt)),
                 ("MIDS", (weth, usdc, usdt)), ("CURVE_POOLS", (curve,)), ("SEED_USERS", ()), ("EARNER", A(0xEA4)),
                 ("V3_FACTORIES", ()), ("V2_FACTORIES", ()), ("EVIDENCE_POOLS", ()), ("VENUE", {"factories": [], "fees": []}),
                 # 数字は写し元（fb_liq_euler_arb_0a1e）のテストと同じ条件で確かめる
                 ("GAS_FLOOR_WEI", 0), ("L1_FEE_USD", 0.01), ("LOG_CHUNK", 10000), ("MIN_CHUNK", 500), ("FWD_START", 20000)):
        monkeypatch.setattr(u, k, v)
    monkeypatch.setattr(u, "eth_price", lambda state, now: 3000.0)
    return {"ev": ev, "usdc": usdc, "usdt": usdt, "weth": weth, "morpho": morpho, "evc": evc, "dv": dv, "cv": cv, "cw": cw,
            "curve": curve, "v3": v3, "wu": wu, "wt": wt, "pair": pair, "account": account, "vault": vault, "send": send, "mint": mint}


def max_liq(e, who, coll_vault):
    return decode(["uint256", "uint256"], u.call(e["dv"], u.S_CHECK + encode(["address", "address", "address"], [u.DRY_ADDR, who, coll_vault])))


def sim(data, frm=None):
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override()))[0]


def revert_of(data, frm=None):
    with pytest.raises(u.RpcError) as ex:
        sim(data, frm)
    return u.classify_revert(ex.value)


def test_evm_exact_profit_like_the_earner(env):
    """相手と同じ形：USDC を借りる → 清算 → 担保の USDT を引き出す → Curve で USDC に → 返す。利益は USDC の増分そのもの。"""
    e = env
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)            # 担保 1000 × 0.95 = 950 < 借金 960 → 清算できる
    repay, yld = max_liq(e, V1, e["cv"])
    assert repay == 960 * E6 and yld == 1000 * E6 * (960 * E18) // (1000 * E18 * 10000 // (10000 + DISC_BPS))
    route = [[e["curve"], 5, e["usdc"]]]
    profit = sim(u.liq_data(e["dv"], e["cv"], V1, repay, route))
    assert profit == yld * (10000 - FEE_BPS) // 10000 - repay and profit > 9 * E6
    # 半分だけ引き受ける → 担保も半分
    half = sim(u.liq_data(e["dv"], e["cv"], V1, repay // 2, route))
    assert half == (yld * (repay // 2) // repay) * (10000 - FEE_BPS) // 10000 - repay // 2
    # ほかの売り場：集中流動性（0.999）・v2 型のペア・2 段（USDT → WETH → USDC）
    assert sim(u.liq_data(e["dv"], e["cv"], V1, repay, [[e["v3"], 0, e["usdc"]]])) == yld * 999 // 1000 - repay
    assert 0 < sim(u.liq_data(e["dv"], e["cv"], V1, repay, [[e["pair"], 3, e["usdc"]]])) < yld - repay
    two = sim(u.liq_data(e["dv"], e["cv"], V1, repay, [[e["wt"], 0, e["weth"]], [e["wu"], 0, e["usdc"]]]))
    assert yld - repay - 2 <= two <= yld - repay
    # minProfit ちょうどは通り、1 でも足りなければ取り消す
    assert sim(u.liq_data(e["dv"], e["cv"], V1, repay, route, profit)) == profit
    assert revert_of(u.liq_data(e["dv"], e["cv"], V1, repay, route, profit + 1)) == ("sim_negative", "NotEnoughProfit")


def test_evm_nothing_is_left_behind(env):
    """本当に実行して確かめる：利益は全部 owner へ、契約には通貨も持分も借金も残らず、controller も外れている。"""
    e, ev = env, env["ev"]
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)
    repay, yld = max_liq(e, V1, e["cv"])
    ov = u.dry_override()[u.DRY_ADDR]
    addr = bytes.fromhex(u.DRY_ADDR[2:])
    ev.state.set_code(addr, bytes.fromhex(ov["code"][2:]))
    for k, v in ov["stateDiff"].items():
        ev.state.set_storage(addr, int(k, 16), int(v, 16))
    data = u.liq_data(e["dv"], e["cv"], V1, repay, [[e["curve"], 5, e["usdc"]]], 1)
    owner = bytes.fromhex(u.DRY_OWNER[2:])
    ev.state.set_balance(owner, 10 ** 24)
    c = ev._apply(owner, addr, data)
    assert not c.is_error, c.output.hex()
    profit = yld * (10000 - FEE_BPS) // 10000 - repay
    assert ev.bal(e["usdc"], u.DRY_OWNER) == profit
    for tok in (e["usdc"], e["usdt"], e["cv"], e["dv"]):
        assert ev.bal(tok, u.DRY_ADDR) == 0
    assert ev.view(e["dv"], "debtOf(address)", ["address"], [u.DRY_ADDR]) == 0
    assert ev.view(e["evc"], "controllerOf(address)", ["address"], [u.DRY_ADDR], ["address"]) == u.ZERO
    assert ev.bal(e["usdc"], e["morpho"]) == 10 ** 15                              # 借りた分はちょうど返っている
    assert ev.view(e["dv"], "debtOf(address)", ["address"], [V1]) == 0 and ev.bal(e["cv"], V1) == 1000 * E6 - yld
    for tok in (e["usdc"], e["usdt"]):                                             # 承認も残していない
        for sp in (e["dv"], e["morpho"], e["curve"]):
            assert ev.view(tok, "allowance(address,address)", ["address", "address"], [u.DRY_ADDR, sp]) == 0
    # 清算の記録（Liquidated）が出ている
    assert any(a.hex() == u.DRY_ADDR[2:] and ts[0] == int.from_bytes(u.kec(b"Liquidated(address,address,address,uint256)"), "big")
               for a, ts, _ in c.get_log_entries())


def test_evm_weth_collateral_and_same_asset(env):
    e = env
    # 担保 WETH 1 個（3000 ドル × 0.8 = 2400）・借金 2500 USDC → 清算できる。WETH → USDC（1 個 3000）で売る
    e["account"](V2, e["cw"], E18, 2500 * E6)
    repay, yld = max_liq(e, V2, e["cw"])
    assert repay == 2500 * E6 and yld == E18 * (2500 * E18) // (3000 * E18 * 10000 // (10000 + DISC_BPS))
    assert sim(u.liq_data(e["dv"], e["cw"], V2, repay, [[e["wu"], 0, e["usdc"]]])) == yld * 3000 * E6 // E18 - repay
    # 担保と借金が同じ資産（USDC を担保に USDC を借りる vault）：替えずに返す。ルートは空でなければならない
    cu = e["vault"](e["usdc"], PX6)
    e["send"](e["dv"], "setLtv(address,uint256)", ["address", "uint256"], [cu, 9000])
    e["mint"](e["usdc"], cu, 10 ** 12)
    e["account"](V3, cu, 1000 * E6, 950 * E6)
    repay, yld = max_liq(e, V3, cu)
    assert sim(u.liq_data(e["dv"], cu, V3, repay, [])) == yld - repay > 0
    assert revert_of(u.liq_data(e["dv"], cu, V3, repay, [[e["curve"], 5, e["usdt"]]])) == ("sim_revert_route", "BadRoute")
    assert revert_of(u.liq_data(e["dv"], e["cv"], V1, 1, [])) == ("sim_revert_route", "BadRoute")


def test_evm_reverts_are_classified(env):
    """損をする形・通らない形は、どれも取り消しになる（失うのはガス代だけ）。"""
    e, send = env, env["send"]
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)
    e["account"](V2, e["cv"], 1000 * E6, 900 * E6)            # 健全（950 ≥ 900）
    repay, yld = max_liq(e, V1, e["cv"])
    route = [[e["curve"], 5, e["usdc"]]]
    good = u.liq_data(e["dv"], e["cv"], V1, repay, route)
    assert sim(good) > 0
    # owner 以外は呼べない
    assert revert_of(good, frm=A(0xBAD))[1] == "0x" + u.sel("NotOwner()").hex()
    # 健全な借り手・取りすぎ → プロトコルが断る
    assert revert_of(u.liq_data(e["dv"], e["cv"], V2, 100 * E6, route)) == ("sim_revert_protocol", "req:E_ExcessiveRepayAmount")
    assert revert_of(u.liq_data(e["dv"], e["cv"], V1, repay + 1, route)) == ("sim_revert_protocol", "req:E_ExcessiveRepayAmount")
    # 何も引き受けない（repay 0）→ 担保が来ない
    assert revert_of(u.liq_data(e["dv"], e["cv"], V1, 0, route)) == ("sim_revert_protocol", "NoYield")
    # 売り場が悪くて返済に足りない（1 USDT = 0.95 USDC の集中流動性プール）
    bad = e["ev"].deploy("MockCLPool", ["address", "address", "uint256", "uint8"], [e["usdt"], e["usdc"], 95 * 10 ** 16, 0])
    e["mint"](e["usdc"], bad, 10 ** 13)
    assert revert_of(u.liq_data(e["dv"], e["cv"], V1, repay, [[bad, 0, e["usdc"]]])) == ("sim_revert_swap", "SwapShort")
    # Curve のプールに担保の通貨が無い・知らない種類・最後が借りた通貨でない → ルートの誤り
    assert revert_of(u.liq_data(e["dv"], e["cw"], V1, repay, route))[0] in ("sim_revert_route", "sim_revert_protocol")
    assert revert_of(u.liq_data(e["dv"], e["cv"], V1, repay, [[e["curve"], 9, e["usdc"]]])) == ("sim_revert_route", "BadRoute")
    assert revert_of(u.liq_data(e["dv"], e["cv"], V1, repay, [[e["wt"], 0, e["weth"]]])) == ("sim_revert_route", "BadRoute")
    # 担保 vault に現金が無い（全部貸し出されている）→ 引き出せないので取り消し（持分を持ち続けない）
    cash = e["ev"].bal(e["usdt"], e["cv"])
    send(e["usdt"], "burn(address,uint256)", ["address", "uint256"], [e["cv"], cash - 100 * E6])
    assert revert_of(good) == ("sim_revert_protocol", "req:E_InsufficientCash")
    e["mint"](e["usdt"], e["cv"], cash)
    # 清算の待ち時間（cool-off）中
    send(e["dv"], "setCoolOff(bool)", ["bool"], [True])
    assert revert_of(good) == ("sim_revert_protocol", "req:E_LiquidationCoolOff")
    send(e["dv"], "setCoolOff(bool)", ["bool"], [False])
    # 割引が売り場の手数料より小さい → 利益が出ないので取り消し
    thin = e["vault"](e["usdc"], PX6, 2)                       # 割引 0.02% < Curve の手数料 0.04%
    send(thin, "setLtv(address,uint256)", ["address", "uint256"], [e["cv"], 9500])
    e["account"](V4, e["cv"], 1000 * E6, 960 * E6, thin)
    r4 = decode(["uint256", "uint256"], u.call(thin, u.S_CHECK + encode(["address", "address", "address"], [u.DRY_ADDR, V4, e["cv"]])))[0]
    assert revert_of(u.liq_data(thin, e["cv"], V4, r4, route)) == ("sim_revert_swap", "SwapShort")
    # Morpho でない相手からのコールバック・清算の外からのプールのコールバックは受け付けない
    cb = u.sel("onMorphoFlashLoan(uint256,bytes)") + encode(["uint256", "bytes"], [1, b""])
    assert revert_of(cb)[1] == "0x" + u.sel("BadCallback()").hex()
    cb = u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 0, b""])
    assert revert_of(cb, frm=e["v3"])[1] == "0x" + u.sel("BadCallback()").hex()


def test_evm_step_finds_simulates_and_counts_once(env, monkeypatch):
    monkeypatch.setattr(u, "EVIDENCE_POOLS", (env["curve"],))   # 準備で空にしているので、道に入ったかを見るプールを渡す
    e, ev = env, env["ev"]
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)
    e["account"](V2, e["cv"], 1000 * E6, 900 * E6)            # 健全
    state = {}
    r = u.step(state)
    json.dumps(r)
    assert r["errors"] == 0 and r.get("last_error") is None, r
    assert r["shape_verdict"] == "ok：借入の資産 " + e["usdc"]
    assert r["accounts"] == 2 and r["watched_accounts"] == 2 and r["unhealthy_accounts"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and r["sim_positive_now"] == 1 and r["fail_kind"] == {}
    repay, yld = max_liq(e, V1, e["cv"])
    profit = yld * (10000 - FEE_BPS) // 10000 - repay
    c = r["candidates"][0]
    assert (c["user"], c["vault"], c["coll_vault"], c["result"], c["kinds"], c["gas_src"]) == (V1, e["dv"], e["cv"], "sim_ok", [5], "estimate")
    assert c["profit"] == str(profit) and c["repay"] == str(repay) and c["profit_usd"] == pytest.approx(profit / 1e6)
    assert c["gas_usd"] == pytest.approx(c["gas"] * 10 ** 7 / 1e18 * 3000 + u.L1_FEE_USD, abs=1e-6)
    assert r["est_net_usd"] == pytest.approx(c["net_usd"]) and c["net_usd"] == pytest.approx(c["profit_usd"] - c["gas_usd"], abs=2e-6)
    assert r["evidence_pools_found"] == [e["curve"]]
    # 本番の依頼：本番と同じ calldata。minProfit は試算の利益の半分。そのまま通る
    (intent,) = r["intents"]
    assert intent["chain"] == "hyperevm" and set(intent) == {"chain", "why", "data"}
    data = bytes.fromhex(intent["data"][2:])
    assert data == u.liq_data(e["dv"], e["cv"], V1, repay, [[e["curve"], 5, e["usdc"]]], profit // 2)
    assert sim(data) == profit
    # 同じ機会は 2 回数えない（依頼は出し続ける）
    r2 = u.step(state)
    assert r2["sim_positive_step"] == 0 and r2["positive"] == 0 and r2["sim_positive_now"] == 1 and len(r2["intents"]) == 1
    assert r2["open_episodes"] == 1 and r2["est_net_usd"] == 0.0
    # 他人（まねた相手）が後のブロックで清算した → こちらが先に見つけていた（won_race）
    e["send"](e["dv"], "setDebt(address,uint256)", ["address", "uint256"], [V1, 0])
    for _ in range(u.LOG_LAG):                                 # にせのチェーンは先頭を LOG_LAG だけ先に答えるので、その分ブロックを進める
        e["mint"](e["usdc"], A(0x1), 1)
    tx = e["send"](e["dv"], "emitLiquidate(address,address,address,uint256,uint256)", ["address", "address", "address", "uint256", "uint256"],
                   [u.EARNER, V1, e["cv"], repay, yld])
    r3 = u.step(state)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["race_cum"]["won_race"] == 1
    assert r3["won_examples"][0]["their_tx"] == tx and r3["earner_seen"] == 1 and r3["top_liquidators"] == [(u.EARNER, 1)]
    assert r3["unhealthy_accounts"] == 0 and r3["open_episodes"] == 0 and r3["fail_kind"] == {"no_opportunity": 1}
    assert "intents" not in r3 and r3["active_vaults"] == [(e["dv"], 1)]


def test_evm_gas_makes_it_negative_and_lost_race(env, monkeypatch):
    e, ev = env, env["ev"]
    monkeypatch.setattr(u, "RETRY_DEBT_USD", 10 ** 6)          # 小さい借り手としての動き（休む）。大きい借り手は下の test_evm_big_borrower_is_retried
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)
    ev.gas_price = 10 ** 13                                   # ガスが高い：利益 9 ドルより高くつく
    state = {}
    r = u.step(state)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["fail_kind"] == {"sim_negative": 1} and "intents" not in r
    assert r["candidates"][0]["result"] == "sim_ok" and r["candidates"][0]["net_usd"] < 0 and r["est_net_usd"] == 0.0
    # しばらくは同じ借り手を試算し直さない
    r2 = u.step(state)
    assert r2["skipped_accounts"] == 1 and r2["opportunities"] == 0 and r2["fail_kind"] == {"no_opportunity": 1}
    # 知っていた借り手を他人が清算した（こちらはプラスを見ていなかった）→ lost_race
    e["send"](e["dv"], "emitLiquidate(address,address,address,uint256,uint256)", ["address", "address", "address", "uint256", "uint256"],
              [A(0x0E), V1, e["cv"], 1, 1])
    # 知らなかった借り手の清算 → unknown（その借り手は名簿に入る）
    e["send"](e["dv"], "emitLiquidate(address,address,address,uint256,uint256)", ["address", "address", "address", "uint256", "uint256"],
              [A(0x0E), A(0x99), e["cv"], 1, 1])
    r3 = u.step(state)
    assert r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r3["fail_kind"]["race_lost"] == 1 and r3["accounts"] == 2


def test_evm_only_vaults_with_liquidations_are_watched(env):
    """清算が起きた vault（＝稼いでいる相手がいる市場）の借り手だけを見る。別の EVC の「vault」が出した Liquidate は信じない。"""
    e, ev = env, env["ev"]
    dv2 = e["vault"](e["usdc"], PX6, DISC_BPS)                # 同じ EVC の別の借入 vault（まだ清算なし）
    e["send"](dv2, "setLtv(address,uint256)", ["address", "uint256"], [e["cv"], 9500])
    e["account"](V2, e["cv"], 1000 * E6, 960 * E6, dv2)
    evil_evc = ev.deploy("MockEVC")
    evil = ev.deploy("MockEVault", ["address", "address", "uint256", "uint256"], [e["usdc"], evil_evc, PX6, 0])
    e["send"](evil, "emitLiquidate(address,address,address,uint256,uint256)", ["address", "address", "address", "uint256", "uint256"],
              [A(0x0E), V3, e["cv"], 1, 1])
    state = {}
    r = u.step(state)
    assert r["accounts"] == 1 and r["watched_accounts"] == 0 and r["unhealthy_accounts"] == 0 and r["opportunities"] == 0
    assert r["active_vaults"] == [(e["dv"], 0)] and r["top_controllers"] == [(dv2, 1)] and r["race"]["unknown"] == 0
    # dv2 で清算が起きた → dv2 の借り手も見る → 試算まで進む
    e["send"](dv2, "emitLiquidate(address,address,address,uint256,uint256)", ["address", "address", "address", "uint256", "uint256"],
              [A(0x0E), A(0x98), e["cv"], 1, 1])
    r2 = u.step(state)
    assert dict(r2["active_vaults"]) == {e["dv"]: 0, dv2: 1} and r2["watched_accounts"] == 2 and r2["unhealthy_accounts"] == 1
    assert r2["sim_positive_step"] == 1 and r2["candidates"][0]["vault"] == dv2 and r2["race"]["unknown"] == 1


def test_evm_unknown_debt_currency_is_not_counted(env):
    """借りる通貨が USDC・USDT・WETH でない vault は、利益をドルに直せないので試算しない（オラクルの評価額で数えない）。"""
    e, ev = env, env["ev"]
    odd = ev.deploy("Token", ["uint8"], [18])
    dvo = e["vault"](odd, E18, DISC_BPS)
    e["send"](dvo, "setLtv(address,uint256)", ["address", "uint256"], [e["cv"], 9500])
    e["account"](V1, e["cv"], 1000 * E6, 960 * E18, dvo)
    e["send"](dvo, "emitLiquidate(address,address,address,uint256,uint256)", ["address", "address", "address", "uint256", "uint256"],
              [A(0x0E), A(0x98), e["cv"], 1, 1])
    r = u.step({})
    assert r["unhealthy_accounts"] == 1 and r["opportunities"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and "intents" not in r


def test_evm_dust_and_no_collateral(env):
    e = env
    e["account"](V1, e["cv"], 400_000, 390_000)                # 借金 0.39 ドル：塵
    e["account"](V2, e["cw"], 0, 100 * E6)                     # 担保の持分が 0：清算しても何も来ない
    r = u.step({})
    assert r["unhealthy_accounts"] == 2 and r["opportunities"] == 0 and r["sim_positive_step"] == 0
    assert r["fail_kind"] == {"dust_skipped": 1, "sim_revert_protocol": 1} and r["revert_detail"] == {"not_liquidatable": 1}


# ---------- 12-24：借金のある vault を工場の一覧から見つける ----------

def test_evm_big_borrower_is_retried_every_run_but_bad_debt_rests(env):
    """割引は少しずつ増えるので、大きい借り手は赤字でも次の回にまた試す。焦げ付き（健全度 0.9 未満）は休む。"""
    e, ev = env, env["ev"]
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)
    ev.gas_price = 10 ** 13
    state = {}
    assert u.step(state)["fail_kind"] == {"sim_negative": 1}
    ev.gas_price = 10 ** 7                                    # ガスが下がった：次の回ですぐ黒字になる
    r = u.step(state)
    assert r["skipped_accounts"] == 0 and r["sim_positive_step"] == 1 and len(r["intents"]) == 1
    ev.gas_price = 10 ** 13
    e["account"](V2, e["cv"], 1000 * E6, 1200 * E6)           # 950 / 1200 = 0.79：焦げ付き
    u.step(state)
    assert state["skip"][V2] - state["skip"][V1] == pytest.approx(u.SKIP_FAIL_SEC)      # V1 は休まない（次の回にはもう切れている）


def test_evm_big_borrower_is_retried_after_one_refusal(env, monkeypatch):
    """割れた直後に金庫が 1 回断っても（状態を見た直後の休みなど）、大きい借り手は 30 分休まず、次の回に取る。"""
    e = env
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)
    state, real = {}, u.pick_collateral
    monkeypatch.setattr(u, "pick_collateral", lambda *a, **k: (None, "E_LiquidationCoolOff"))
    r = u.step(state)
    assert r["fail_kind"] == {"sim_revert_protocol": 1} and "intents" not in r
    monkeypatch.setattr(u, "pick_collateral", real)
    r = u.step(state)
    assert r["skipped_accounts"] == 0 and r["sim_positive_step"] == 1 and len(r["intents"]) == 1


def test_evm_usdt0_profit_is_not_counted_or_sent(env, monkeypatch):
    """利益が USDT0 で残る清算は、試算が通っても黒字に数えず、依頼も出さない（送る係の「換金できるお金」に無い）。"""
    e = env
    monkeypatch.setattr(u, "USDT0", e["usdc"])                # にせの借りる通貨を USDT0 とみなす
    e["account"](V1, e["cv"], 1000 * E6, 960 * E6)
    r = u.step({})
    assert r["candidates"][0]["net_usd"] > 0 and r["fail_kind"] == {"not_cash": 1}
    assert r["positive"] == 0 and r["est_net_usd"] == 0.0 and "intents" not in r


VU, VT, VA = A(0xE1), A(0xE2), A(0xE3)


def factory_mc(rows, seen=None):
    """rows = {vault: (借金, 1 秒の利率 ×1e27, 資産, 桁)} を答える工場のまね。"""
    def mc(calls):
        out = []
        for to, data in calls:
            data = bytes(data)
            if seen is not None:
                seen.append(data[:4])
            if to == u.FACTORY and data == u.S_LISTLEN:
                out.append((True, encode(["uint256"], [len(rows)])))
            elif to == u.FACTORY and data[:4] == u.S_LIST:
                a, b = decode(["uint256", "uint256"], data[4:])
                out.append((True, encode(["address[]"], [list(rows)[a:b]])))
            elif to in rows:
                bor, rate, asset, dec = rows[to]
                out.append((True, {u.S_BORROWS: encode(["uint256"], [bor]), u.S_RATE: encode(["uint256"], [rate]),
                                   u.S_ASSET: encode(["address"], [asset]), u.S_DECIMALS: encode(["uint8"], [dec])}[data]))
            else:
                out.append((False, b""))
        return out
    return mc


def test_debt_vaults_finds_what_the_liquidation_log_misses(monkeypatch):
    rate = 75991640394858961                                   # 12-24 に読んだ形の値（1 秒あたり × 1e27）
    rows = {VU: (120_740_390_317, rate, u.STABLES[0], 6), VT: (46_333_000_000, rate, u.USDT0, 6),
            VA: (50 * E6, 1, u.STABLES[0], 6), A(0xE4): (10 ** 24, 1, A(0x99), 18)}      # 50 ドル・値段を知らない通貨は見ない
    seen = []
    monkeypatch.setattr(u, "multicall", factory_mc(rows, seen))
    monkeypatch.setattr(u, "eth_price", lambda state, now: 67.0)
    state, res = {}, {"errors": 0, "fail_kind": {}}
    v = u.debt_vaults(state, res, 10_000)
    assert set(v) == {VU, VT} and v[VU]["debt_usd"] == 120740.39 and v[VU]["rate"] == pytest.approx(rate / 1e27)
    assert state["active"] == {VU: 0, VT: 0} and res["errors"] == 0
    n = len(seen)
    assert u.debt_vaults(state, res, 10_000 + u.VAULTS_TTL - 1) == v and len(seen) == n       # 30 分は読み直さない
    # 読めない時は前の一覧のまま見張り、5 分後にもう一度
    monkeypatch.setattr(u, "multicall", lambda calls: [(False, b"") for _ in calls])
    assert u.debt_vaults(state, res, 20_000) == v and state["debt_vaults"]["t"] == 20_000 - u.VAULTS_TTL + 300

    def boom(calls):
        raise requests.exceptions.ConnectionError("Connection refused")
    monkeypatch.setattr(u, "multicall", boom)
    assert u.debt_vaults(state, res, 30_000) == v and res["errors"] == 1


def test_deep_scan_walks_back_to_the_floor_and_rests_when_refused(monkeypatch):
    asked = []
    old = log(VU, [u.T_BORROW, T(A(0x71))], encode(["uint256"], [5]), 1500)

    def fake_rpc(method, params, timeout=20):
        q = params[0]
        assert method == "eth_getLogs" and q["topics"] == [u.T_BORROW] and q["address"] == [VU]
        a, b = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        asked.append((a, b))
        return [old] if a <= 1500 <= b else []
    monkeypatch.setattr(u, "rpc", fake_rpc)
    monkeypatch.setattr(u, "DEEP_FLOOR", 1000)
    monkeypatch.setattr(u, "DEEP_CHUNK", 400)
    monkeypatch.setattr(u, "SEED_BORROWERS", {A(0x72): VU})
    monkeypatch.setattr(u, "DEEP_CHUNKS", 2)
    state, res = {}, {"errors": 0, "fail_kind": {}}
    u.deep_scan(state, 2000 + u.LOG_LAG, {VU: {}}, res, 0)
    assert asked == [(1601, 2000), (1201, 1600)] and state["accounts"] == {A(0x72): [VU, 0], A(0x71): [VU, 1500]}
    u.deep_scan(state, 9000, {VU: {}}, res, 60)
    assert asked[2:] == [(1000, 1200)] and state["deep"]["jobs"] == []        # 底まで読んだら終わり。先頭からは読み直さない
    u.deep_scan(state, 9000, {VU: {}}, res, 120)
    assert len(asked) == 3
    # 断られたら：広すぎれば幅を半分に、それ以外は 10 分休む。どちらもエラーに数えない
    s2, errs = {}, [u.RpcError({"message": "query exceeds max block range"}), u.RpcError({"message": "upstream unavailable"})]

    def refuse(*a, **k):
        asked.append("x")
        raise errs.pop(0)
    monkeypatch.setattr(u, "DEEP_CHUNK", 5000)
    monkeypatch.setattr(u, "rpc", refuse)
    u.deep_scan(s2, 9000, {VU: {}}, res, 0)
    assert s2["deep"]["chunk"] == 2500 and s2["deep"]["rest"] == 0
    u.deep_scan(s2, 9000, {VU: {}}, res, 60)
    assert s2["deep"]["rest"] == 60 + u.DEEP_REST_SEC and res["errors"] == 0 and res["fail_kind"] == {"deep_refused": 2}
    n = len(asked)
    u.deep_scan(s2, 9000, {VU: {}}, res, 120)
    assert len(asked) == n


def test_nearest_days_come_from_interest_only():
    rate = 2.398 / 31557600                                    # 年 239.8%（1 日 0.6565%）
    state = {"near": [(A(1), VU, 1000 * E18, 1.10), (A(2), VT, 50 * E18, 1.01), (A(3), VA, 5 * E18, 1.005)]}
    rows = u.nearest(state, {VU: {"rate": rate}, VT: {"rate": rate}})
    assert [r["user"] for r in rows] == [A(2), A(1), A(3)] and rows[2]["days"] is None
    assert rows[0]["days"] == pytest.approx(1.52, abs=0.01) and rows[1]["days"] == pytest.approx(14.52, abs=0.01)
    assert rows[1]["debt_usd"] == 1000.0
