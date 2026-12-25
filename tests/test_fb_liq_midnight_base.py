"""bots/fb_liq_midnight_base のテスト。前半はネットワークなし、後半は anvil に Midnight・Morpho・プールのまねを置いて契約を動かす。"""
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

UNIT = "fb_liq_midnight_base"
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
SRC = (UNITDIR / "unit.py").read_text(encoding="utf-8")
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
MID = u.MARKET_IDS[0]


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    assert check_code(SRC) == ["使えない import: concurrent.futures"]     # 並べて読むため。ほかの 10 本以上の単位と同じ
    assert u.INTERVAL_SEC == 30 and u.WATCH_SEC < u.INTERVAL_SEC and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/base"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: base", "exploration_only: false", *u.EARNERS, u.EVIDENCE_TX):
        assert key in man
    assert all(x in SRC.split('"""')[1] for x in (*u.EARNERS, u.EVIDENCE_TX))
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["base"]
    assert [a.lower() for a in cfg["args_base"]] == [u.MORPHO, u.MIDNIGHT]
    assert ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert ai_live.static_check(SOL, cfg["entry"]) == []
    assert u.USDC in ai_live.CASH["base"]                                  # 利益の通貨は換金の表にある
    assert '"' + UNIT + '"' in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")      # 12-23 paper-judge が契約を確かめて載せた
    assert "import quantdesk" not in SRC and "from bots" not in SRC and "from quantdesk" not in SRC


def test_step_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("Connection refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["sim_positive_step"] == 0
    json.dumps(r)


def test_market_is_parsed_like_the_real_answer():
    # 12-23 に toMarket(0x9593c3a6…) が返した中身（値はそのまま）
    raw = encode([u.MARKET_ABI], [(8453, u.MIDNIGHT, u.USDC, [(u.USDC, 1, 2, A(1)), ("0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf",
                 0xbef55718ad60000, 0x429d069189e0000, "0x663becd10dae6c4a3dcd89f1d76c1174199639b9")], 0x6b2e84f0, 0xb2d05e00, u.ZERO, u.ZERO)])
    m = u.parse_market(raw)
    assert m["maturity"] == 1798210800 and time.gmtime(m["maturity"])[:5] == (2026, 12, 25, 15, 0)
    assert m["loan"] == u.USDC and m["colls"][1].startswith("0xcbb7c000")


def test_groups_are_by_debt_and_collateral():
    users = {A(i): "0xc" for i in range(1, 15)}
    users[A(99)] = "0xother"
    debts = {A(i): i for i in range(1, 15)}
    debts.update({A(99): 10 ** 9, A(3): 0})
    g = u.groups(debts, users, "0xc")
    assert g[0] == [A(14)] and g[1] == [A(14), A(13), A(12)] and len(g[2]) == 10 and len(g[3]) == 13
    assert g[4][0] == A(11) and all(A(99) not in x and A(3) not in x for x in g)
    assert u.groups({}, users, "0xc") == []


def test_scan_collects_borrowers_and_takes(monkeypatch):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    sup = {"topics": [u.T_SUPPLY, MID, t(A(0xCB)), t(A(7))], "data": "0x", "blockNumber": "0x64", "transactionHash": "0x1"}
    liq = {"topics": [u.T_LIQ, MID, t(A(0xCB)), t(A(7))], "blockNumber": "0x65", "transactionHash": "0x2",
           "data": "0x" + encode(["address"] + ["uint256"] * 3, [u.EARNERS[0], 5, 17_318_827_613, 1]).hex()}
    asked = []

    def logs(ids, topic, lo, hi):
        asked.append((lo, hi))
        return [sup, liq] if lo <= 100 <= hi else []
    monkeypatch.setattr(u, "get_logs", logs)
    st, res = {"markets": {MID: {}}, "fwd": 90, "back": 90, "back_floor": 50}, new_res()
    fresh = u.scan(st, 120, res)
    assert st["users"][MID] == {A(7): A(0xCB)} and st["fwd"] == 121 and st["back"] == 50 and asked == [(90, 120), (50, 89)]
    assert fresh == [{"block": 101, "tx": "0x2", "by": u.EARNERS[0], "user": A(7), "repaid": 17318.827613}]


def test_wide_log_range_is_halved_and_read_in_the_same_run(monkeypatch):
    """12-24：中継が 2,000 ブロックより広い読み取りを断っても、同じ回のうちに狭い幅で追いつく（前は同じ幅で断られ続けた）。"""
    got = []

    def logs(ids, topic, lo, hi):
        if hi - lo + 1 > 2000:
            raise u.RpcError({"code": -32005, "message": "log range 10000 needs more than 40 chunks of 50; ask for a smaller range"})
        got.append((lo, hi))
        return []
    monkeypatch.setattr(u, "get_logs", logs)
    st, res = {"markets": {MID: {}}, "fwd": 1, "back": 1, "back_floor": 1}, new_res()
    u.scan(st, 9_000, res, back=False)
    assert st["fwd"] == 9_001 and res["errors"] == 0
    assert got[0][0] == 1 and got[-1][1] == 9_000 and all(b[0] == a[1] + 1 for a, b in zip(got, got[1:]))   # 抜けが無い
    st, res = {"markets": {MID: {}}, "fwd": 101, "back": 50_000, "back_floor": 1}, new_res()
    for _ in range(3):
        u.scan(st, 100, res)
    assert res["errors"] == 3 and st["chunk"] == 1250                      # 古い側は 1 回に 1 段ずつ縮める
    u.scan(st, 100, res)
    assert res["errors"] == 3 and st["back"] == 50_000 - 8 * 1250 and st["chunk"] == 2500


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"MidnightLiquidator": solc_json(UNITDIR / "live" / "Contract.sol")["MidnightLiquidator"]})
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def send(self, tx):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "gas": hex(12_000_000), **tx}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def d(self, name, types=(), args=()):
        r = self.send({"data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()})
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def t(self, to, sig, *args):
        types = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
        assert self.send({"to": to, "data": "0x" + (u.sel(sig) + encode(types, list(args))).hex()})["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + encode(["address"], [who])).hex()}, "latest"]), 16)


BONUS = 40                     # 0.4%
BIG, MIDDLE, SMALL = A(0xB16), A(0xB17), A(0xB18)
DEBTS = {BIG: 17_000 * 10 ** 6, MIDDLE: 5_000 * 10 ** 6, SMALL: 300 * 10 ** 6}

LEFT_CAP = DEBTS[BIG] * (10_000 + BONUS) // 10_000 // 400 - 1


@pytest.fixture(scope="module")
def anvil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--chain-id", "8453"])
    try:
        for _ in range(100):
            try:
                _rpc(f"http://127.0.0.1:{port}", "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = Env(f"http://127.0.0.1:{port}")
        e.usdc, e.btc, e.morpho = e.d("Token"), e.d("Token"), e.d("MockMorpho")
        now = int(_rpc(e.url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        ty = ["address", "address", "uint256", "uint256"]
        e.mid = e.d("MockMidnight", ty, [e.usdc, e.btc, now - 100, BONUS])
        e.early = e.d("MockMidnight", ty, [e.usdc, e.btc, now + 10 ** 6, BONUS])
        e.pool = e.d("MockPool", ["address", "address", "uint256"], [e.usdc, e.btc, 10 ** 18])
        e.short_pool = e.d("MockPool", ["address", "address", "uint256"], [e.usdc, e.btc, LEFT_CAP])      # 担保を 1 単位だけ売り残す
        for tok, to, n in ((e.usdc, e.morpho, 10 ** 12), (e.usdc, e.pool, 10 ** 12), (e.usdc, e.short_pool, 10 ** 12), (e.btc, e.mid, 10 ** 10), (e.btc, e.early, 10 ** 10)):
            e.t(tok, "mint(address,uint256)", to, n)
        for who, n in DEBTS.items():
            e.t(e.mid, "set(address,uint256)", who, n)
            e.t(e.early, "set(address,uint256)", who, n)
        yield e
    finally:
        p.terminate()
        p.wait(10)


@pytest.fixture
def env(anvil, monkeypatch):
    snap = _rpc(anvil.url, "evm_snapshot", [])
    for k, v in {"RELAY": anvil.url, "MIDNIGHT": anvil.mid, "MORPHO": anvil.morpho, "USDC": anvil.usdc}.items():
        monkeypatch.setattr(u, k, v)
    yield anvil
    _rpc(anvil.url, "evm_revert", [snap])


def sim(env, users, borrow, min_profit=0, frm=None):
    data = u.liq_data(MID, 1, users, borrow, [[env.pool, env.usdc]], min_profit)
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override(), gas=u.SIM_GAS))[0]


def gain(*debts):
    x = sum(d * (10_000 + BONUS) // 10_000 // 400 for d in debts)
    return (x - x * 5 // 10_000) * 400 - sum(debts)


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["MidnightLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_exact_profit_for_many_users(env):
    everyone = sum(DEBTS.values())
    assert sim(env, [BIG], DEBTS[BIG]) == gain(DEBTS[BIG]) > 0
    assert sim(env, list(DEBTS), everyone) == gain(*DEBTS.values())
    # もう誰かに取られた人・借金の無い人は飛ばして、残りの人の分だけ取る
    assert sim(env, [BIG, A(0xDEAD), SMALL], everyone) == gain(DEBTS[BIG], DEBTS[SMALL])
    # 借りた額が足りなければ、最後の人は残りの分だけ返す
    assert sim(env, [BIG], 4_000 * 10 ** 6) == gain(4_000 * 10 ** 6) > 0
    assert sim(env, [MIDDLE, BIG], 6_000 * 10 ** 6) == gain(DEBTS[MIDDLE], 1_000 * 10 ** 6)


@need_evm
def test_evm_reverts(env, monkeypatch):
    def kind(fn):
        with pytest.raises(u.RpcError) as e:
            fn()
        return u.classify_revert(e.value)[1], e.value.data[:10]
    ok = gain(DEBTS[BIG])
    assert sim(env, [BIG], DEBTS[BIG], ok) == ok
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG], ok + 1))[0] == "NotEnoughProfit"
    assert kind(lambda: sim(env, [A(0xDEAD)], 10 ** 6))[0] == "NothingLiquidated"
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG], frm=A(0xBAD)))[1] == "0x" + u.sel("NotOwner()").hex()
    for sig, types, args in (("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]),
                             ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 1, b""])):
        for frm in (env.morpho, env.pool, u.DRY_OWNER):
            got = kind(lambda: u.call(u.DRY_ADDR, u.sel(sig) + encode(types, args), frm=frm, override=u.dry_override()))
            assert got[1] == "0x" + u.sel("BadCallback()").hex()
    monkeypatch.setattr(u, "MIDNIGHT", env.early)                          # 期限の前は誰も清算できない
    assert kind(lambda: sim(env, [BIG], DEBTS[BIG]))[0] == "NothingLiquidated"


@need_evm
def test_evm_unsold_collateral_reverts_even_when_it_would_pay(env):
    """売れた分だけで返済も利益も足りていても、担保が残るなら全体を取り消す。"""
    x = LEFT_CAP
    assert (x - x * 5 // 10_000) * 400 - DEBTS[BIG] > 0                    # 残した分を除いても黒字の場面
    data = u.liq_data(MID, 1, [BIG], DEBTS[BIG], [[env.short_pool, env.usdc]])
    with pytest.raises(u.RpcError) as e:
        u.call(u.DRY_ADDR, data, frm=u.DRY_OWNER, override=u.dry_override(), gas=u.SIM_GAS)
    assert u.classify_revert(e.value)[1] == "SwapShort"
    assert decode(["uint256", "uint256"], bytes.fromhex(e.value.data[10:])) == (x, x + 1)
    c = env.d("MidnightLiquidator", ["address"] * 3, [env.admin, env.morpho, env.mid])
    assert env.send({"to": c, "data": "0x" + data.hex()})["status"] == "0x0" and env.bal(env.btc, c) == 0 and env.bal(env.usdc, env.admin) == 0


@need_evm
def test_evm_deployed_contract_pays_owner_and_keeps_nothing(env):
    c = env.d("MidnightLiquidator", ["address"] * 3, [env.admin, env.morpho, env.mid])
    lent, total, want = env.bal(env.usdc, env.morpho), sum(DEBTS.values()), gain(*DEBTS.values())
    mk = lambda m: "0x" + u.liq_data(MID, 1, list(DEBTS), total, [[env.pool, env.usdc]], m).hex()  # noqa: E731
    assert env.send({"to": c, "data": mk(want + 1)})["status"] == "0x0" and env.bal(env.usdc, env.admin) == 0
    assert env.send({"from": env.other, "to": c, "data": mk(1)})["status"] == "0x0"
    assert env.send({"to": c, "data": mk(want)})["status"] == "0x1"
    assert env.bal(env.usdc, env.admin) == want and env.bal(env.usdc, env.morpho) == lent
    assert env.bal(env.usdc, c) == 0 and env.bal(env.btc, c) == 0


def test_partial_amounts_and_bad_pools_are_skipped_after_one_try(monkeypatch):
    """売り場ごとに：最初の小さい額が届かなければ 1 回で飛ばす。届けば、利益が減るまで一部の額を大きくする。"""
    debts, users = {A(1): 60_000 * 10 ** 6, A(2): 1_000 * 10 ** 6}, {A(1): "0xc", A(2): "0xc"}
    asked = []

    def fake(to, data, **k):
        _m, _i, us, borrow, route, _p = decode(u.LIQ_TYPES, data[4:])
        asked.append((route[0][0], us, borrow))
        x = borrow / 1e6
        got = x * 0.004 - x * x / 10_000_000                               # いちばん残るのは 20,000
        if route[0][0] == A(9) or got < 0:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "00" * 64})
        return encode(["uint256"], [int(got * 1e6)])
    monkeypatch.setattr(u, "call", fake)
    good, why = u.try_pools_slow(MID, {"pools": {"1": [A(9), A(8)]}}, 1, debts, users, "0xc")
    assert [a for a in asked if a[0] == A(9)] == [(A(9), (A(1),), u.PROBE)]
    best = max(good, key=lambda g: g["profit"])
    assert best["borrow"] == 20_000 * 10 ** 6 and best["users"] == [A(1)] and best["route"] == [[A(8), u.USDC]]
    assert max(b for p, _u, b in asked if p == A(8) and b % 10 ** 6 == 0) == 50_000 * 10 ** 6      # 減ったので 100,000 は試さない
    assert u.prefix(debts, [A(1), A(2)], 60_500 * 10 ** 6) == [A(1), A(2)] and u.try_pools_slow(MID, {"pools": {"1": [A(8)]}}, 1, {}, users, "0xc") == ([], [])


@need_evm
def test_look_finds_the_best_group_and_asks_once(env, monkeypatch):
    real = u.call
    monkeypatch.setattr(u, "call", lambda to, data, **k: encode(["int256"], [1500 * 10 ** 8]) if to == u.ETH_FEED else real(to, data, **k))
    monkeypatch.setattr(u, "read_debts", lambda mid, us: {x: DEBTS.get(x, 0) for x in us})
    m = {"loan": env.usdc, "colls": [env.usdc, env.btc], "maturity": 1000, "pools": {"1": [env.pool]}}
    st, res = {"users": {MID: {x: env.btc for x in (*DEBTS, A(0xDEAD))}}}, new_res()
    row = u.look(st, MID, m, 1084, res)
    assert row["after_sec"] == 84 and row["left_users"] == 3 and row["n"] == 3 and row["gas_src"] == "estimate"
    assert row["best_usd"] == pytest.approx(gain(*DEBTS.values()) / 1e6, abs=1e-3)
    assert res["sim_positive_step"] == 1 and res["est_net_usd"] == pytest.approx(row["net_usd"], abs=1e-3) and len(res["intents"]) == 1
    args = decode(u.LIQ_TYPES, bytes.fromhex(res["intents"][0]["data"][10:]))
    assert args[2] == (BIG, MIDDLE, SMALL) and args[5] >= gain(*DEBTS.values()) // 2
    assert st["alive"][A(0xDEAD)] == 0
    res2 = new_res()
    u.look(st, MID, m, 1086, res2)                                         # すぐ後は同じ依頼を出し直さず、数え直しもしない
    assert "intents" not in res2 and res2["sim_positive_step"] == 0
    res3 = new_res()
    u.look(st, MID, m, 1084 + u.RESEND_SEC, res3)
    assert len(res3["intents"]) == 1 and res3["sim_positive_step"] == 0 and res3["est_net_usd"] == 0.0
    monkeypatch.setattr(u, "read_debts", lambda mid, us: {x: DEBTS.get(x, 0) - (1000 if x == BIG else 0) for x in us})
    res4 = new_res()
    u.look(st, MID, m, 1085 + u.RESEND_SEC, res4)                          # 借金が減っていれば（一部が返された後）、待たずに次を出す。数え直しはしない
    assert len(res4["intents"]) == 1 and res4["sim_positive_step"] == 0 and res4["est_net_usd"] == 0.0


def test_watch_window(monkeypatch):
    """期限の前は待つだけ。期限の後は 1 回の中でくり返し見て、依頼が出たらすぐ終える。"""
    clock = [10_000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x64")
    backs = []
    monkeypatch.setattr(u, "scan", lambda st, h, r, back=True: backs.append(back) or [])
    looks = []

    def look(st, i, m, now, res):
        looks.append(now)
        if len(looks) == 4:
            res["intents"] = [1]
        return {"net_usd": -1.0}
    monkeypatch.setattr(u, "look", look)
    base = {"markets_t": 10_000.0, "markets_v": u.MARKETS_V, "users": {}, "fwd": 1, "back": 1, "back_floor": 1, "debts_t": 10_000.0}
    st = {**base, "markets": {MID: {"maturity": 10_000 - u.WATCH_FROM + 5, "pools": {}, "colls": []}}}
    r = u.step(st)
    assert r["errors"] == 0 and looks[0] >= 10_005 and len(looks) == 4 and r["watch_n"] == 4 and "no_opportunity" not in r["fail_kind"]
    looks.clear()
    st = {**base, "markets": {MID: {"maturity": 20_000, "pools": {}, "colls": []}}}
    r = u.step(st)
    assert looks == [] and r["fail_kind"] == {"no_opportunity": 1} and r["next"][0]["maturity"] == 20_000
    assert backs == [False, True]                                          # 12-23：期限の前後だけ、古いログを読まない
    asked = []
    monkeypatch.undo()
    monkeypatch.setattr(u, "get_logs", lambda ids, topic, lo, hi: asked.append((lo, hi)) or [])
    st = {"markets": {MID: {}}, "fwd": 90, "back": 90, "back_floor": 50}
    u.scan(st, 120, new_res(), back=False)
    assert asked == [(90, 120)] and st["back"] == 90


@need_evm
def test_batched_try_equals_one_by_one(env, monkeypatch):
    """12-23：まとめて試した値は 1 つずつの値と同じで、いちばん良い案は前からの探し方に負けない。まとめて試せなければ 1 つずつに落ちる。"""
    arts = solc_json(ROOT / "bots" / "fb_liq_morpho_flr" / "contracts" / "test" / "Mocks.sol")["Multicall"]
    h = _rpc(env.url, "eth_sendTransaction", [{"from": _rpc(env.url, "eth_accounts", [])[0], "data": "0x" + arts["bin"], "gas": hex(3_000_000)}])
    rec = None
    while not rec:
        rec = _rpc(env.url, "eth_getTransactionReceipt", [h])
    addr, users = rec["contractAddress"], {x: env.btc for x in DEBTS}
    m = {"pools": {"1": [env.pool]}}
    slow, _ = u.try_pools_slow(MID, m, 1, DEBTS, users, env.btc)
    fell, why = u.try_pools(MID, m, 1, DEBTS, users, env.btc)              # ここには Multicall3 が無い
    assert fell == slow and why[-1][0] == "batch_failed"
    monkeypatch.setattr(u, "MULTICALL3", addr)
    calls, real = [], u.call
    monkeypatch.setattr(u, "call", lambda *a, **k: calls.append(1) or real(*a, **k))
    fast, why = u.try_pools(MID, m, 1, DEBTS, users, env.btc)
    assert len(calls) == 1 and not any(k == "batch_failed" for k, _ in why)
    key = lambda g: (tuple(g["users"]), g["borrow"])  # noqa: E731
    one = {key(g): g["profit"] for g in slow}
    assert one and all({key(g): g["profit"] for g in fast}.get(k) == v for k, v in one.items())
    assert max(g["profit"] for g in fast) >= max(one.values())
    parts = u.batches([("p", ["u"] * n, 1) for n in (30, 30, 30, 30, 30, 30, 30, 1)])
    assert sum(map(len, parts)) == 8 and all(sum(1.4 * (500_000 + 120_000 * len(j[1])) for j in p) <= u.BATCH_GAS + 10 for p in parts)


def test_batch_out_of_gas_is_split_in_halves_not_one_by_one(monkeypatch):
    """12-23：提供元がまとめた試算を out of gas で断ったら、半分に分ける。順番は変えない。ガスと関係ない失敗は、そのまま上げる。"""
    jobs, asked = [(k, ["a"], k, []) if False else (k, ["a"], k) for k in range(20)], []

    def fake(js):
        asked.append(len(js))
        if len(js) > 6:
            raise RuntimeError("out of gas: gas required exceeds allowance")
        return [j[0] for j in js]
    monkeypatch.setattr(u, "sim_batch", lambda m, i, js: fake(js))
    assert u.sim_split("m", 0, jobs) == list(range(20)) and len(asked) == 7
    assert u.job_gas(jobs[0]) * len(jobs) <= u.BATCH_GAS
    asked.clear()
    monkeypatch.setattr(u, "sim_batch", lambda m, i, js: 1 / 0)
    try:
        u.sim_split("m", 0, jobs)
        raise AssertionError("上がらない")
    except ZeroDivisionError:
        pass


def test_watch_starts_right_after_maturity():
    """12-23：黒字になる時は値段のずれで決まる。60 秒待つと、期限の直後に開いた分を逃す。"""
    assert u.WATCH_FROM == 1


def test_pools_are_ranked_by_what_is_left_after_the_sale(monkeypatch):
    """新しい工場のプールも候補に入り、残高ではなく、売って残る額の順に並ぶ（値は 12-23 15:05 に読んだ形に近いもの）。"""
    coll, q96 = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf", 2 ** 96
    assert "0x9cb220581b91b0c83223012fe69688b92ad07a76" in u.CL_FACTORIES
    sp = int((1 / 470.8) ** 0.5 * q96)                                     # USDC が token0。1 cbBTC（8 桁）＝ 47,080 USDC（6 桁）
    pools = {A(1): (500, 10 ** 13, 2_000_000), A(2): (270, 10 ** 13, 1_000_000), A(3): (3000, 10 ** 13, 9_000_000), A(4): (100, 10 ** 8, 50_000), A(5): (270, 10 ** 13, 0)}

    def mc(calls, block="latest"):
        out = []
        for to, data in calls:
            f = data[:4]
            if f in (u.S_V3POOL, u.S_CLPOOL):
                n = int.from_bytes(data[-32:], "big")
                p = {(u.UNI_FACTORY, 3000): A(3), (u.UNI_FACTORY, 100): A(4), (u.CL_FACTORIES[1], 50): A(2), (u.CL_FACTORIES[1], 100): A(5)}.get((to, n), u.ZERO)
                out.append((True, encode(["address"], [p])))
            elif f == u.S_BALANCE:
                p = "0x" + data[-20:].hex()
                fee, liq, usd = pools[A(1) if p == u.EVIDENCE_POOL else p]
                out.append((True, encode(["uint256"], [usd * 10 ** 6 if to == u.USDC else 10 ** 9])))
            else:
                fee, liq, usd = pools[A(1) if to == u.EVIDENCE_POOL else to]
                out.append((True, encode(["uint256"], [{u.S_SLOT0: sp, u.S_LIQUIDITY: liq, u.S_FEE: fee}[f]])))
        return out
    monkeypatch.setattr(u, "multicall", mc)
    assert u.find_pools(coll) == [A(2), u.EVIDENCE_POOL, A(3), A(4)]       # A(4) は手数料は安いが浅い。A(5) は USDC が無い
    one = lambda v: (True, encode(["uint256"], [v]))  # noqa: E731
    assert u.sale_share(coll, one(sp), one(10 ** 13), one(270)) == pytest.approx(1 - 270e-6, abs=2e-4)
    assert u.sale_share(coll, (False, b""), one(1), one(1)) == 0.0


def test_batches_run_side_by_side_and_keep_order(monkeypatch):
    seen = []
    monkeypatch.setattr(u, "BATCH_GAS", 1)                                 # 1 つずつ別のまとまりにする
    monkeypatch.setattr(u, "sim_split", lambda mid, i, part: (time.sleep(0.2 if not seen else 0), seen.append(part[0]), [int(part[0][2])])[2])
    debts = {A(1): 60_000 * 10 ** 6}
    good, _ = u.try_pools(MID, {"pools": {"0": [A(8), A(9)]}}, 0, debts, {A(1): "0xc"}, "0xc")
    assert len(good) > 4 and all(g["profit"] == g["borrow"] for g in good)


def test_markets_are_not_reread_around_maturity(monkeypatch):
    asked = []
    monkeypatch.setattr(u, "call", lambda *a, **k: asked.append(1) or (_ for _ in ()).throw(RuntimeError("x")))
    now = 10 ** 9
    for after, reads in ((-u.HOT_BEFORE, 0), (5, 0), (u.WATCH_TO, 0), (u.WATCH_TO + 1, 1), (-u.HOT_BEFORE - 1, 1)):
        asked.clear()
        try:
            u.load_markets({"markets": {MID: {"maturity": now - after}}, "markets_t": now - u.MARKETS_TTL - 1, "markets_v": u.MARKETS_V}, now)
        except RuntimeError:
            pass
        assert len(asked) == reads, after


def test_markets_are_reread_when_the_pool_search_changes(monkeypatch):
    """売り場の探し方を変えたら（番号が違えば）、6 時間を待たずに読み直す。期限の前後は読み直さない。"""
    asked = []
    monkeypatch.setattr(u, "call", lambda *a, **k: asked.append(1) or (_ for _ in ()).throw(RuntimeError("x")))
    now = 10 ** 9
    for ver, to_maturity, reads in ((u.MARKETS_V, 10 ** 5, 0), (None, 10 ** 5, 1), (None, 0, 0)):
        asked.clear()
        try:
            u.load_markets({"markets": {MID: {"maturity": now + to_maturity}}, "markets_t": now, "markets_v": ver}, now)
        except RuntimeError:
            pass
        assert len(asked) == reads, (ver, to_maturity)


@need_evm
def test_spares_keep_the_request_alive_when_the_big_one_is_taken_first(env, monkeypatch):
    """12-25：依頼を出してから送るまでに大口を取られても、同じ依頼が次の人で成り立つ。誰も取っていなければ利益は同じ。"""
    real = u.call
    monkeypatch.setattr(u, "call", lambda to, data, **k: encode(["int256"], [1500 * 10 ** 8]) if to == u.ETH_FEED else real(to, data, **k))
    monkeypatch.setattr(u, "read_debts", lambda mid, us: {x: DEBTS.get(x, 0) for x in us})
    monkeypatch.setattr(u, "BATCHES", (1,))                                # 大きい 1 人だけの組が選ばれる場面にする
    monkeypatch.setattr(u, "SMALL_BATCHES", ())
    monkeypatch.setattr(u, "PARTS", ())
    m = {"loan": env.usdc, "colls": [env.usdc, env.btc], "maturity": 1000, "pools": {"1": [env.pool]}}
    st, res = {"users": {MID: {x: env.btc for x in (*DEBTS, A(0xDEAD))}}}, new_res()
    u.look(st, MID, m, 1120, res)
    mid, i, line, borrow, route, _floor = decode(u.LIQ_TYPES, bytes.fromhex(res["intents"][0]["data"][10:]))
    assert line[0] == BIG and set(line) == set(DEBTS)                      # 借金の無い人（0xDEAD）は入れない

    def run(who):
        data = u.S_LIQUIDATE + encode(u.LIQ_TYPES, [mid, i, who, borrow, route, 1])
        return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=u.DRY_OWNER, override=u.dry_override(), gas=u.SIM_GAS))[0]
    assert run([BIG]) - run(line) in (0, 1) and run(line) > 0              # 借金 + 1 単位を借りる組では、余りの 1 単位（0.000001 USDC）が予備の返済に回る
    env.t(env.mid, "set(address,uint256)", BIG, 0)                         # 先に取られた
    with pytest.raises(u.RpcError) as e:
        run([BIG])
    assert u.classify_revert(e.value)[1] == "NothingLiquidated"
    assert run(line) > 0


def test_spares_are_the_next_biggest_with_the_same_collateral():
    debts = {A(1): 9, A(2): 8, A(3): 0, A(4): 7, A(5): 6, **{A(100 + n): 1 for n in range(40)}}
    users = {x: "0xc" for x in debts}
    users[A(4)] = "0xother"
    got = u.with_spares({"users": [A(1)]}, debts, users, "0xc")
    assert got[:3] == [A(1), A(2), A(5)] and len(got) == 1 + u.SPARES and A(3) not in got and A(4) not in got
    assert u.with_spares({"users": [A(1), A(2)]}, {A(1): 9, A(2): 8}, users, "0xc") == [A(1), A(2)]


def test_gas_guess_counts_only_the_picked_borrowers(monkeypatch):
    """見積もれないときのガスは、選んだ人数で数える（予備の分まで清算の費用で数えると、小さい機会を赤字と読む）。"""
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(u.RpcError("no estimate")))
    best = {"mid": MID, "index": 0, "users": [A(1)], "borrow": 1, "route": [[A(9), A(8)]]}
    one = u.gas_usd(best, 1500.0, 10 ** 9)
    assert one[2] == "fallback" and u.gas_usd({**best, "users": [A(n) for n in range(1, 9)], "n": 1}, 1500.0, 10 ** 9) == one


def test_independent_reads_go_out_together(monkeypatch):
    """12-25：382 人の借金・ETH の値段・ガス価格を同時に読む（前は 6 往復を順番に待っていた）。答えの並びは変わらない。"""
    import threading
    gate = threading.Barrier(6, timeout=5)                                 # 6 本が同時に飛んでいなければ、ここで止まって落ちる
    people = {A(n + 1): n for n in range(382)}

    def fake_rpc(method, params, timeout=20):
        gate.wait()
        if method == "eth_gasPrice":
            return "0x64"
        if params[0]["to"] == u.ETH_FEED:
            return "0x" + encode(["int256"], [1500 * 10 ** 8]).hex()
        calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[1]
        return "0x" + encode(["(bool,bytes)[]"], [[(True, encode(["uint256"], [people["0x" + d[-20:].hex()]])) for _t, d in calls]]).hex()
    seen = {}
    monkeypatch.setattr(u, "rpc", fake_rpc)
    monkeypatch.setattr(u, "try_pools", lambda mid, m, i, debts, users, coll: (seen.update(debts), ([], []))[1])
    row = u.look({"users": {MID: {a: "0xc" for a in people}}}, MID, {"colls": ["0xc"], "maturity": 1000, "pools": {}}, 1100, new_res())
    assert seen == people and list(seen) == list(people) and row["left_users"] == 381


def test_price_errors_matter_only_when_something_was_found(monkeypatch):
    def fake_rpc(method, params, timeout=20):
        raise u.RpcError("down")
    monkeypatch.setattr(u, "rpc", fake_rpc)
    monkeypatch.setattr(u, "read_debts", lambda mid, us: {x: 5 for x in us})
    m, st = {"colls": ["0xc"], "maturity": 1000, "pools": {}}, {"users": {MID: {A(1): "0xc"}}}
    assert u.look(st, MID, m, 1100, new_res())["best_usd"] is None         # 前と同じく、案が無ければ値段は読めなくてよい
    good = {"profit": 9, "route": [[A(9), u.USDC]], "users": [A(1)], "borrow": 5, "index": 0, "mid": MID}
    monkeypatch.setattr(u, "try_pools", lambda *a: ([good], []))
    with pytest.raises(u.RpcError):                                        # 案があるのに値段が読めなければ、依頼を出さない
        u.look(st, MID, m, 1100, new_res())


def test_looks_are_closer_together_in_the_race_window(monkeypatch):
    clock = [10_000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x64")
    monkeypatch.setattr(u, "scan", lambda *a, **k: [])
    looks = []
    monkeypatch.setattr(u, "look", lambda st, i, m, now, res: looks.append(now) or {"net_usd": None})
    for after, gap in ((100, u.RACE_GAP), (u.RACE_TO + 1, u.WATCH_GAP)):
        looks.clear()
        u.step({"markets_t": clock[0], "markets_v": u.MARKETS_V, "users": {}, "fwd": 1, "back": 1, "back_floor": 1, "debts_t": clock[0],
                "markets": {MID: {"maturity": clock[0] - after, "pools": {}, "colls": []}}})
        assert looks[1] - looks[0] == pytest.approx(gap)
