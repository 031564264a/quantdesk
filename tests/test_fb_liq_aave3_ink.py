"""fb_liq_aave3_ink（Ink の Aave v3 の清算。共有の実行契約＋Uniswap v4 の売り）のテスト。

前半はネットワークなし。後半は anvil に、共有の実行契約そのもの（live/shared/Executor.sol）と、**Ink の本物の Uniswap v4 の PoolManager・Universal Router の
バイトコード**（bots/fb_liq_aave3_ink/contracts/test/ink_v4_code.json）を同じ番地に置き、単位が作る calldata を流す（anvil・solc が無ければ飛ばす）。
"""
import importlib.util
import json
import math
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
UNIT = ROOT / "bots" / "fb_liq_aave3_ink"
E18 = 10 ** 18


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location("fb_liq_aave3_ink_unit", UNIT / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for f in (name, name + ".exe"):
            if (d / f).exists():
                return str(d / f)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNIT / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert UNIT.name == u.NAME and u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/ink"
    man = (UNIT / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + u.NAME, "type:", "earner_evidence:", "chain: ink", "exploration_only: false", "guarantor: atomic_revert", "waiting_for:"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "まねた相手"):
        assert w in src[:4000]
    cfg = ai_live.load_yaml_flat(UNIT / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["ink"]
    assert not (UNIT / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.CASH_OUT in ai_live.CASH["ink"]          # 利益は、送る係が換金できるお金と認める通貨で受け取る


def test_addresses_are_wellformed(u):
    src = (UNIT / "unit.py").read_text(encoding="utf-8")
    cfg = src[src.index("RELAY = "):src.index("# 共有の実行契約 live/shared/Executor.sol の実行後")]
    got = re.findall(r'"(0x[0-9a-fA-F]{20,})"', cfg)
    assert len(got) > 100 and all(len(a) == 42 and (a == a.lower() or a == u.MULTICALL3) for a in got)
    assert len(set(u.SEED_USERS)) == len(u.SEED_USERS)


def pair(debt, coll, total=None, bonus=0.05):
    return {"coll": A(1), "debt": A(2), "amount": int(debt * 10 ** 6), "debt_usd": debt, "coll_usd": coll, "total_debt_usd": total or debt, "bonus": bonus}


def test_amounts_follow_the_v33_rules(u):
    # 小口は全額だけ（一部を残すと 1,000 ドル未満が残って断られる）。次のブロックの利息の分だけ多めに渡す
    assert u.amounts(pair(416, 499), 0.99) == [416 * 10 ** 6 + 41600 + 1]
    # 大口は、借金の合計の半分まで。残りが 1,000 ドル以上になる額だけ
    got = u.amounts(pair(1_273_008, 2_205_266, 1_943_600), 0.987)
    usd = [round(a / 10 ** 6) for a in got]
    assert usd[0] == 971_800 and usd == sorted(usd, reverse=True) and 10_000 in usd
    got = u.amounts(pair(2_500, 3_000), 0.99)
    assert round(got[0] / 10 ** 6) == 1_250 and all(2_500 - a / 10 ** 6 >= 999.99 for a in got)
    assert u.amounts(pair(2_500, 3_000), 0.94)[0] > 2_500 * 10 ** 6          # 0.95 を割れば全額
    # 担保が先に尽きる：プールが切り詰める額の少し上で止める（借りすぎると手数料の無駄）
    assert 1000 * 10 ** 6 / 1.05 < u.amounts(pair(5_000, 1_000), 0.99)[0] < 1000 * 10 ** 6


def test_v4_sell_encoding(u):
    path = [[u.WETH, u.V4_FEE, u.V4_TICK, u.V4_HOOK], [u.USDT0, u.V4_FEE, u.V4_TICK, u.V4_HOOK]]
    d = u.v4_sell(u.KBTC, path, A(7))
    assert d[:4].hex() == "24856bc3"
    cmds, inputs = decode(["bytes", "bytes[]"], d[4:])
    assert cmds == b"\x10" and len(inputs) == 1
    acts, ps = decode(["bytes", "bytes[]"], inputs[0])
    assert acts == b"\x0b\x07\x0e"                                               # SETTLE → SWAP_EXACT_IN → TAKE
    assert decode(["address", "uint256", "bool"], ps[0]) == (u.KBTC, 2 ** 255, False)      # Router の残高を全部・Router が払う
    (cin, keys, amt, _min), = decode(["(address,(address,uint24,int24,address,bytes)[],uint128,uint128)"], ps[1])
    assert cin == u.KBTC and amt == 0 and [k[0] for k in keys] == [u.WETH, u.USDT0] and all(k[1:4] == (0x800000, 1, u.V4_HOOK) for k in keys)
    assert decode(["address", "address", "uint256"], ps[2]) == (u.USDT0, A(7), 0)


def test_routes_join_v4_hops(u, monkeypatch):
    calls = []

    def fake(cs):
        calls.append(len(cs))
        if len(calls) % 2:                       # getPool：USDT0 が入る組だけ、tickSpacing 1 のプールがある
            return [(True, encode(["address"], [A(0x900 + i) if i % 8 == 0 else u.ZERO])) for i in range(len(cs))]
        return [(True, encode(["uint256"], [i])) for i in range(len(cs))]        # 残高 0 のプールは外れる
    monkeypatch.setattr(u, "multicall", fake)
    rs = u.find_routes(u.KBTC, u.USDT0)
    assert rs[0] == [[u.V4_ROUTER, 7, u.USDT0, [[u.USDT0, u.V4_FEE, u.V4_TICK, u.V4_HOOK]]]] and len(rs) <= u.MAX_ROUTES
    merged = [r for r in rs if len(r) == 1 and r[0][1] == 7 and len(r[0][3]) == 2]
    assert {r[0][3][0][0] for r in merged} == {u.USDC, u.WETH} and all(r[0][3][1][0] == u.USDT0 for r in merged)
    assert u.find_routes(u.WETH, u.WETH) == [[]]
    json.dumps(rs)


def test_classify_nested_reverts(u):
    err = lambda raw: u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + raw.hex()})  # noqa: E731
    step = lambda i, raw: u.E_STEP + encode(["uint256", "bytes"], [i, raw])  # noqa: E731
    assert u.classify_revert(err(u.E_NOPROFIT + encode(["uint256", "uint256"], [77, u.BIG]))) == ("profit", 77)
    assert u.classify_revert(err(step(0, step(1, b"\x12\x34\x56\x78")))) == ("sim_revert_protocol", "0.1:0x12345678")
    assert u.classify_revert(err(step(0, step(1, u.E_DUST)))) == ("sim_revert_protocol", "MustNotLeaveDust")
    assert u.classify_revert(err(step(0, step(4, b""))))[0] == "sim_revert_swap" and u.classify_revert(err(step(2, b"")))[0] == "sim_revert_swap"
    assert u.classify_revert(err(step(0, u.E_ERROR + encode(["string"], ["ERC20: transfer amount exceeds balance"]))))[0] == "sim_negative"      # 売った額が返す額に足りない
    assert u.classify_revert(TimeoutError("timed out")) == ("rpc_denied", "rpc")


def test_unread_people_stay_and_small_debts_leave(u, monkeypatch):
    unit = 10 ** 8
    st = {"unit": unit, "borrowers": {A(1): 5, A(2): 6, A(3): 7, A(4): 8}, "acct": {A(4): [500 * unit, int(0.9 * E18), 1]}}
    monkeypatch.setattr(u, "read_accounts", lambda bs: {A(1): None, A(2): (900 * unit, int(0.99 * E18)), A(3): (unit, E18 // 2)})
    res = {}
    bad = u.unhealthy(st, res, 9)
    assert [b for b, _, _ in bad] == [A(2)]                       # この回に読めた人だけ。A(4) は読めていないので答えない
    assert set(st["borrowers"]) == {A(2), A(4)} and res["_read"] == {A(1), A(2), A(3)} and res["accounts_unread"] == 1 and res["dropped"] == 2
    monkeypatch.setattr(u, "MAX_BORROWERS", 3)
    st["borrowers"].update({A(10 + i): i for i in range(5)})
    monkeypatch.setattr(u, "read_accounts", lambda bs: {})
    u.unhealthy(st, res, 10)
    assert {A(2), A(4)} <= set(st["borrowers"]) and len(st["borrowers"]) == 3 and res["overflow"] == 4      # 借金のある人は外さない


def liq(user, block, tx="0xaa"):
    return {"block": block, "tx": tx, "liquidator": A(9), "user": user, "coll": A(1), "debt": A(2), "amount": 1}


def test_race_kinds(u, monkeypatch):
    who = {"0xwon": (u.OUR_SENDER, A(5)), "0xauc": (A(6), u.AUCTION), "0xlost": (A(6), A(5)), "0xerr": (None, None)}
    monkeypatch.setattr(u, "tx_of", lambda h: who[h])
    st = {"episodes": {A(1): {"block": 10, "net_usd": 3.0}, A(2): {"block": 10, "net_usd": 4.0}}, "under": {A(1): [9, 0], A(2): [9, 0], A(3): [20, 0]}}
    res = {"fail_kind": {}, "errors": 0}
    r = u.judge_races(st, [liq(A(1), 12, "0xwon"), liq(A(2), 12, "0xauc"), liq(A(3), 12, "0xlost"), liq(A(4), 12, "0xerr")], {A(1), A(2), A(3)}, res)
    assert r == {"won_race": 1, "auction": 1, "lost_race": 1, "unknown": 1, "detected_first": 2, "sim_first": 2, "unread_tx": 1}
    assert not st["episodes"] and st["race_cum"]["won_race"] == 1


def test_one_ask_per_minute_and_no_one_starves(u):
    st, eps = {}, {A(1): {}, A(2): {}}
    assert u.ask_ok(st, eps, A(1), 1000) and not u.ask_ok(st, eps, A(2), 1030)
    assert not u.ask_ok(st, eps, A(1), 1065) and u.ask_ok(st, eps, A(2), 1065) and u.ask_ok(st, eps, A(1), 1130)


def test_step_counts_once_and_waits_for_the_executor(u, monkeypatch):
    unit, head = 10 ** 8, [100]
    hop = [[u.V4_ROUTER, 7, u.USDT0, [[u.USDT0, u.V4_FEE, u.V4_TICK, u.V4_HOOK]]]]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(head[0]) if m == "eth_blockNumber" else hex(10 ** 6))
    monkeypatch.setattr(u, "load_market", lambda st, now: st.update({"unit": unit, "reserves": {u.WETH: {"bonus": 0.075, "dec": 18}}}))
    monkeypatch.setattr(u, "read_prices", lambda st: {u.WETH: 1500 * unit, u.USDT0: unit, u.USDC: unit})
    monkeypatch.setattr(u, "scan", lambda st, h, res: [])
    monkeypatch.setattr(u, "debt_cover", lambda *a: {})
    monkeypatch.setattr(u, "read_accounts", lambda bs: {b: (416 * unit, int(0.99 * E18)) for b in bs})
    monkeypatch.setattr(u, "positions_of", lambda st, b: [{"asset": u.WETH, "dec": 18, "coll": E18 // 3, "debt": 0}, {"asset": u.USDT0, "dec": 6, "coll": 0, "debt": 416 * 10 ** 6}])
    got = {"route": hop, "exit": hop, "amount": 416 * 10 ** 6, "profit": E18 // 50, "p_usd": 30.0, "gas": 10 ** 6, "gas_src": "estimate", "cost": 0.01, "net": 29.99}
    monkeypatch.setattr(u, "simulate", lambda *a: got)
    st = {"borrowers": {A(1): 1}}
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == 1 and r["wait_executor"] == 1 and "intents" not in r and r["est_net_usd"] == pytest.approx(29.99 - 30 * u.BID_SHARE)
    head[0] += 1
    assert u.step(st)["sim_positive_step"] == 0                      # 同じ機会は 1 回だけ
    u.RUNNER_CTX = {"executors": {"ink": A(0xE0)}}
    head[0] += 1
    r = u.step(st)
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    steps, paid, floor, _sweep = decode([u.STEP + "[]", "address", "uint256", "address[]"], data[4:])
    assert data[:4] == u.S_RUN and paid == u.WETH and floor == E18 // 100 and steps[0][0] == u.POOL
    assert A(0xE0)[2:] in data.hex() and u.DRY_ADDR[2:] not in data.hex()      # 受け取り先は本物の共有の契約
    head[0] += 1
    got.update({"gas_src": "fallback", "gas": 0})                    # ガスが見積もれない：数えず、依頼も出さない
    st["episodes"].clear()
    st["ask_t"] = 0
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and "intents" not in r and r["candidates"][0]["result"] == "gas_unknown"


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "RELAY", "http://127.0.0.1:9/paper/ink")
    r = u.step({})
    assert r["errors"] == 1 and "intents" not in r and u.PIN["block"] == "latest"


# ---------- anvil（Ink の本物の v4 のバイトコード） ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / "fb_liq_aave3_metis" / "contracts" / "test" / "Mocks.sol")
    arts.update(solc_json(UNIT / "contracts" / "test" / "Seeder.sol"))
    arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    for a, code in json.loads((UNIT / "contracts" / "test" / "ink_v4_code.json").read_text(encoding="utf-8")).items():
        if a.startswith("0x"):
            _rpc(url, "anvil_setCode", [a, code])
    yield url, arts
    p.terminate()


MANAGER = "0x360e68faccca8ca495c1b759fd9eee466db9fb32"


@pytest.fixture
def env(chain, u, monkeypatch):
    """担保 C（値段 2）・借金 D（値段 1）・現金 K（値段 1000）・中継 M（値段 1）。v4 のプールは本物の PoolManager に作る（手数料 0.3%）。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(9_000_000), **d}])
        for _ in range(200):
            r = _rpc(url, "eth_getTransactionReceipt", [h])
            if r:
                assert r["status"] == "0x1"
                return r
            time.sleep(0.05)
        raise TimeoutError

    def d(name, types=(), args=()):
        return tx({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(to, sig, *args):
        return tx({"to": to, "data": "0x" + u.fn(sig, *args).hex()})

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.fn("balanceOf(address)", who).hex()}, "latest"]), 16)

    C, D, K, M = d("Token", ["bool"], [False]), d("Token", ["bool"], [True]), d("Token", ["bool"], [False]), d("Token", ["bool"], [False])
    P = {C: 2, D: 1, K: 1000, M: 1}
    pool, seeder = d("MockAave"), d("Seeder", ["address"], [MANAGER])
    for who in (pool, seeder):
        for tok in P:
            t(tok, "mint(address,uint256)", who, 10 ** 10 * E18)
    for tok, p in P.items():
        t(pool, "set(address,uint256)", tok, p)
    who = A(0xB0B)
    t(pool, "borrower(address,uint256,bool)", who, 10_000 * E18, True)
    for k, v in (("RELAY", url), ("POOL", pool), ("CASH_OUT", K), ("V4_HOOK", u.ZERO), ("V4_FEE", 3000), ("V4_TICK", 60)):
        monkeypatch.setattr(u, k, v)

    def v4(a, b, liq_=10 ** 26, lo=-887220, hi=887220):
        x, y = sorted((a, b), key=lambda z: int(z, 16))
        t(seeder, "seed(address,address,uint160,int256,int24,int24)", x, y, math.isqrt(P[x] * 2 ** 192 // P[y]), liq_, lo, hi)

    def v3(a, b, cap=0):
        p = d("MockV3", ["address", "uint256", "address", "uint256", "uint256", "bool"], [a, P[a], b, P[b], cap, False])
        for tok in (a, b):
            t(tok, "mint(address,uint256)", p, 10 ** 10 * E18)
        return p

    def hop(*path):
        return [u.V4_ROUTER, 7, path[-1], [[x, 3000, 60, u.ZERO] for x in path]]

    def sim(route, exit_, rv):
        now = time.time()
        st = {"routes": {C + "|" + D: {"t": now, "r": route}, D + "|" + K: {"t": now, "r": exit_}}}
        pr = {"coll": C, "debt": D, "amount": 10_000 * E18, "debt_usd": 10_000.0, "coll_usd": 12_000.0, "total_debt_usd": 10_000.0, "bonus": 0.05}
        return u.simulate(st, who, pr, 0.99, now, now + 60, rv, {"usd": lambda v: v / E18 * 1000, "gas_price": 10 ** 9, "native_usd": 1000.0})

    def check(route, exit_):
        """試算の利益 ＝ 本当に置いた契約で run した時に owner が受け取る額。契約にも Router にも PoolManager の貸し借りにも何も残らない。"""
        rv = []
        best = sim(route, exit_, rv)
        assert best, rv
        assert best["gas_src"] == "estimate" and best["net"] > 0
        ex = d("SharedExecutor", ["address"], [me])
        data = lambda m: "0x" + u.run_data(C, D, who, best["amount"], best["route"], best["exit"], m, ex).hex()  # noqa: E731
        with pytest.raises(RuntimeError):          # 最低利益に 1 足りない → 全部取り消し
            _rpc(url, "eth_call", [{"from": me, "to": ex, "data": data(best["profit"] + 1)}, "latest"])
        with pytest.raises(RuntimeError):          # owner 以外は呼べない
            _rpc(url, "eth_call", [{"from": A(0x1234), "to": ex, "data": data(1)}, "latest"])
        before = bal(K, me)
        tx({"to": ex, "data": data(best["profit"])})
        assert bal(K, me) - before == best["profit"] > 0
        assert all(bal(x, y) == 0 for x in P for y in (ex, u.V4_ROUTER))
        return best

    return {"u": u, "v4": v4, "v3": v3, "hop": hop, "sim": sim, "check": check, "C": C, "D": D, "K": K, "M": M, "url": url, "t": t, "pool": pool, "who": who}


def near(got, want):
    assert abs(got - want) < want // 100, (got / E18, want / E18)


@need_evm
def test_embedded_runtime_is_the_shared_executor(chain, u):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_sells_on_real_v4_and_exits_to_cash(env):
    e = env
    e["v4"](e["C"], e["D"])
    e["v4"](e["D"], e["K"])
    best = e["check"]([[e["hop"](e["D"])]], [[e["hop"](e["K"])]])
    # 5,000 を返す：5,000 × (1.05 × 0.997 − 1) − フラッシュの手数料 2.5、現金は 1 枚 = 1000
    near(best["profit"], int((5000 * (1.05 * 0.997 - 1) - 2.5) * 0.997 * E18) // 1000)
    assert best["amount"] == 5000 * E18


@need_evm
def test_two_v4_pools_in_one_sale_and_mixed_route(env):
    e = env
    e["v4"](e["C"], e["M"])
    e["v4"](e["M"], e["D"])
    e["v4"](e["D"], e["K"])
    a, b = e["v3"](e["M"], e["D"]), [[e["hop"](e["K"])]]
    two, mixed = [e["hop"](e["M"], e["D"])], [e["hop"](e["M"]), [a, 0, e["D"], None]]
    best = e["check"]([two, mixed], b)
    assert best["route"] == mixed                 # 手数料の安い方（0.05% の集中流動性）を選ぶ
    near(best["profit"], int((5000 * (1.05 * 0.997 * 0.9995 - 1) - 2.5) * 0.997 * E18) // 1000)
    e["t"](e["pool"], "borrower(address,uint256,bool)", e["who"], 10_000 * E18, True)      # 上の清算で減った借金を戻す
    best = e["check"]([two], b)
    near(best["profit"], int((5000 * (1.05 * 0.997 ** 2 - 1) - 2.5) * 0.997 * E18) // 1000)


@need_evm
def test_thin_v4_pool_never_leaves_tokens_behind(env):
    """売り切れない v4 のプール：払い込みが余るので PoolManager が取り消す。小さい額なら通る。"""
    e, rv = env, []
    e["v4"](e["C"], e["D"], 10 ** 21, *((lambda t: (t - 600, t + 600))(round(math.log(2 if int(e["C"], 16) < int(e["D"], 16) else 0.5, 1.0001) / 60) * 60)))
    e["v4"](e["D"], e["K"])
    best = e["sim"]([[e["hop"](e["D"])]], [[e["hop"](e["K"])]], rv)
    assert rv and all(k in ("sim_revert_swap", "sim_negative") for k, _ in rv) and any(k == "sim_revert_swap" for k, _ in rv)
    assert best is None or best["amount"] < 1000 * E18


@need_evm
def test_healthy_borrower_and_leftover_are_refused(env):
    e, rv = env, []
    out = e["v3"](e["D"], e["K"])
    sell = e["v3"](e["C"], e["D"], cap=2_620 * E18)          # 5,000 の返済で担保 2,625 枚を受け取るが、2,620 枚しか買わない → 5 枚残る
    u = e["u"]
    u.LADDER, u.REFINE = (), ()
    assert e["sim"]([[[sell, 0, e["D"], None]]], [[[out, 0, e["K"], None]]], rv) is None and ("sim_revert_swap", "leftover_collateral") in rv
    e["t"](e["pool"], "borrower(address,uint256,bool)", e["who"], 10_000 * E18, False)
    rv.clear()
    assert e["sim"]([[[sell, 0, e["D"], None]]], [[[out, 0, e["K"], None]]], rv) is None and set(rv) == {("sim_revert_protocol", "0.1:45")}
