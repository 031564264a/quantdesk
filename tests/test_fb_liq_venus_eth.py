"""fb_liq_venus_eth（Ethereum の Venus Core の清算）のテスト。

前半はネットワークなし。後半は anvil に Venus 型のまね（contracts/test/Mocks.sol。写し元 fb_liq_venus_zksync と同じ）を置き、unit.py に埋め込んだ
実行後バイトコードを state override で試算し、契約を本当に置いて送り、単位の step() を丸ごと動かす（anvil・solc が無ければ飛ばす）。
契約は共有の実行契約（live/shared/Executor.sol）。売り道は Uniswap v3 型のプールだけ、借りる先は uniswapV3FlashCallback の側。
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

UNIT = "fb_liq_venus_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
EXEC_SOL = ROOT / "live" / "shared" / "Executor.sol"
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
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18
RATE = 2 * 10 ** 17            # 1 vToken = 0.2 個の原資産
P_DEBT, P_COLL = 10 ** 30, 2000 * E18   # 6 桁の 1 ドル、18 桁の 2,000 ドル


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def parts(data):
    """依頼の data → (借入の vToken, 担保の vToken, 最低利益, プール, 売りのプールの一覧)。"""
    steps, _tok, need, _sweep = decode([u.STEP + "[]", "address", "uint256", "address[]"], bytes.fromhex(data[10:]))
    inner = decode(["address", "uint256", "uint256", "bytes"], steps[0][4][4:])[3]
    st = decode(["uint256", "uint256", u.STEP + "[]"], inner)[2]
    return st[1][0], st[2][0], need, steps[0][0], [s[0] for s in st[3:]]


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT and u.CHAIN == "ethereum"
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "/live/" not in src
    for w in ("private_key", "secret", "mnemonic"):
        assert w not in src.lower()
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false", "expectation:"):
        assert key in man
    head = src.split('"""')[1]
    assert all(e in man and e in head for e in (u.EARNERS[0], u.EARNERS[1], u.EVIDENCE_TX, u.EVIDENCE_TX2, u.COMPTROLLER))
    for line in ("期待値：", "うまくいっている印：", "だめな印：", "待っている出来事："):      # earner.md の 0c
        assert line in head
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
    assert not (UNITDIR / "live" / "Contract.sol").exists()                    # 自分の契約は置かない
    assert ai_live.selector_of(EXEC_SOL.read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.STEP_BUDGET_SEC < u.INTERVAL_SEC == 30 and u.POLL_UNTIL_SEC < u.STEP_BUDGET_SEC
    assert ai_live.NATIVE_CG["ethereum"] == "ethereum"
    cash = {k.lower() for k in ai_live.CASH["ethereum"]}
    assert set(u.FLASH_POOLS) == {u.USDC, u.USDT, u.DAI, u.WNATIVE} <= cash          # 利益が残る通貨（＝借入の資産）は、どれも換金できるお金
    assert u.WBTC not in u.FLASH_POOLS                                         # 換金できるお金の表に無い借入は置かない
    assert ai_live.PRIVATE[UNIT] == "ethereum"                                 # 先に取られてもガス代を払わない口だけに出す
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src


def test_steps_are_flash_then_liquidate_redeem_sell(monkeypatch):
    """手順の中身：借りる額はプールの token0・1 の正しい側、受け取り先は渡した番地、残りうるものは全部 sweep に入り、利益の通貨は sweep に無い。"""
    me, user = A(0xABC), A(7)
    for debt, coll in ((u.USDT, u.WBTC), (u.USDC, u.WNATIVE), (u.WNATIVE, u.USDC), (u.DAI, u.DAI)):
        route = u.routes_for({}, coll, debt, 0.0)[-1]
        fp = next(f for f in u.FLASH_POOLS[debt] if f not in {h[0] for h in route})
        data = u.run_data(fp, A(1), A(2), debt, coll, user, 777, route, 55, me)
        assert data[:4] == u.S_RUN
        steps, token, need, sweep = decode([u.STEP + "[]", "address", "uint256", "address[]"], data[4:])
        assert (token, need) == (debt, 55) and debt not in sweep and set(sweep) == ({coll} | {h[2] for h in route}) - {debt}
        assert len(steps) == 1 and steps[0][0] == steps[0][1] == fp and steps[0][4][:4] == u.S_FLASH
        to, a0, a1, inner = decode(["address", "uint256", "uint256", "bytes"], steps[0][4][4:])
        pair = next(k for k, ps in u.V3_POOLS.items() if fp in ps)
        first = min(pair, key=lambda a: int(a, 16)) == debt
        assert to == me and (a0, a1) == ((777, 0) if first else (0, 777))
        b0, b1, st = decode(["uint256", "uint256", u.STEP + "[]"], inner)
        assert (b0, b1) == (a0, a1) and len(st) == 3 + len(route)
        assert st[0][0] == debt and decode(["address", "uint256"], st[0][4][4:]) == (A(1), 777)
        assert st[1][0] == A(1) and decode(["address", "uint256", "address"], st[1][4][4:]) == (user, 777, A(2))
        assert (st[2][0], st[2][2], st[2][3]) == (A(2), A(2), 4)
        tok = coll
        for s, h in zip(st[3:], route):
            assert s[0] == s[1] == h[0] and (s[2], s[3]) == (tok, 68)           # 持っている分の全部を売る
            got = decode(["address", "bool", "int256", "uint160", "bytes"], s[4][4:])
            assert got[0] == me and got[1] == (int(tok, 16) < int(h[2], 16)) and got[4] == b""
            tok = h[2]
        assert tok == debt and all(s[1] == u.ZERO for s in st[:3])              # 呼び返しを許すのはプールだけ


def test_no_intent_until_the_shared_contract_is_known(monkeypatch):
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {}}, raising=False)
    assert u.executor() is None
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"ethereum": "0x" + "AB" * 20}}, raising=False)
    assert u.executor() == "0x" + "ab" * 20


def test_config_addresses_are_well_formed_and_consistent():
    toks = (u.WNATIVE, u.USDC, u.USDT, u.WBTC, u.DAI)
    pools = [p for ps in u.V3_POOLS.values() for p in ps]
    for a in (u.COMPTROLLER, u.MULTICALL3) + toks + tuple(pools) + u.EARNERS + u.SEEDS:
        assert len(a) == 42 and a == a.lower() and int(a, 16) > 0
    assert len(set(pools)) == len(pools) and len(set(u.SEEDS)) == len(u.SEEDS) == 10
    for (a, b), ps in u.V3_POOLS.items():
        assert a in toks and b in toks and a != b and ps and (b, a) not in u.V3_POOLS
    for tok, fps in u.FLASH_POOLS.items():                                    # 借りる先は、その通貨を持つ確かめ済みのプールだけ
        for fp in fps:
            assert any(fp in ps and tok in pair for pair, ps in u.V3_POOLS.items())
    assert u.DRY_ADDR != u.DRY_OWNER and 100 <= u.MIN_CHUNK < u.LOG_CHUNK <= 100_000


def test_routes_are_v3_only_and_every_route_leaves_a_flash_pool_free():
    r = u.routes_for({}, u.WBTC, u.USDC, 0.0)
    assert r[0] == [[u.V3_POOLS[(u.WBTC, u.USDC)][0], 0, u.USDC]]            # 直の道が先頭
    assert [[u.V3_POOLS[(u.WBTC, u.WNATIVE)][0], 0, u.WNATIVE], [u.V3_POOLS[(u.WNATIVE, u.USDC)][0], 0, u.USDC]] in r
    r = u.routes_for({}, u.WBTC, u.USDT, 0.0)                                 # 相手の 2 件目と同じ道：WBTC → USDC（0.05%）→ USDT（0.01%）
    assert [[u.V3_POOLS[(u.WBTC, u.USDC)][0], 0, u.USDC], [u.V3_POOLS[(u.USDC, u.USDT)][0], 0, u.USDT]] in r
    assert u.routes_for({}, u.USDC, u.USDC, 0.0) == [[]]
    assert u.routes_for({}, "0x70d95587d40a2caf56bd97485ab3eec10bee6336", u.USDC, 0.0) == []     # GM トークンは売る道なし
    assert u.routes_for({}, u.DAI, u.USDT, 0.0) and u.routes_for({}, u.USDC, u.WNATIVE, 0.0)
    for coll in (u.WBTC, u.WNATIVE, u.USDC, u.USDT, u.DAI):
        for debt in u.FLASH_POOLS:
            routes = u.routes_for({}, coll, debt, 0.0)
            assert routes and len(routes) <= u.MAX_ROUTES
            for route in routes:
                assert all(k == 0 for _, k, _ in route) and route[-1][2] == debt if route else coll == debt
                used = {h[0] for h in route}
                assert any(fp not in used for fp in u.FLASH_POOLS[debt])     # 売る道と重ならない借りる先が必ず 1 つ残る


def test_pick_pair_skips_gm_collateral_and_unsupported_debt():
    gm = "0x70d95587d40a2caf56bd97485ab3eec10bee6336"
    pos = [{"v": "vgm", "asset": gm, "debt": 0, "price": 1, "debt_usd": 0.0, "coll_usd": 9000.0, "member": True},
           {"v": "vwbtc", "asset": u.WBTC, "debt": 5, "price": 1, "debt_usd": 4000.0, "coll_usd": 3000.0, "member": True},
           {"v": "vusdt", "asset": u.USDT, "debt": 700, "price": 10 ** 30, "debt_usd": 700.0, "coll_usd": 0.0, "member": False}]
    sell = lambda c, d: bool(u.routes_for({}, c, d, 0.0))  # noqa: E731
    p = u.pick_pair(pos, sellable=sell)
    assert (p["v_debt"], p["v_coll"], p["debt_amount"]) == ("vusdt", "vwbtc", 700)     # WBTC の借金は選ばない・GM の担保は選ばない
    assert u.pick_pair(pos[:2], sellable=sell) is None                                  # 借入が WBTC だけなら対象外
    assert u.pick_pair([pos[0], pos[2]], sellable=sell)["v_coll"] == "vgm"              # 道が無ければ前と同じ組（no_route と数えるため）


def test_same_asset_collateral_is_also_tried():
    """借金と同じ通貨の担保がある人は、売らない組も候補にする（ブロック 26,559,993 の勝者の形）。担保に入れていない預けは使わない。"""
    pos = [{"v": "vusdt", "asset": u.USDT, "debt": 100, "price": 10 ** 30, "debt_usd": 100.0, "coll_usd": 24.0, "member": True},
           {"v": "vweth", "asset": u.WNATIVE, "debt": 0, "price": 1, "debt_usd": 0.0, "coll_usd": 100.0, "member": True}]
    p = u.same_asset_pair(pos)
    assert (p["v_debt"], p["v_coll"], p["coll_usd"], p["coll_total_usd"]) == ("vusdt", "vusdt", 24.0, 124.0)
    assert u.pick_pair(pos)["v_coll"] == "vweth" and u.routes_for({}, p["coll"], p["debt"], 0.0) == [[]]
    assert u.same_asset_pair([{**pos[0], "member": False}, pos[1]]) is None and u.same_asset_pair(pos[1:]) is None


@pytest.mark.parametrize("main,other,want", [(None, 5, "same"), (3, 5, "same"), (9, 5, "main"), (9, None, "main")])
def test_the_better_of_the_two_pairs_is_sent(monkeypatch, main, other, want):
    pos = [{"v": A(1), "asset": u.USDT, "debt": 10 ** 9, "price": 10 ** 30, "debt_usd": 1000.0, "coll_usd": 240.0, "member": True},
           {"v": A(2), "asset": u.WNATIVE, "debt": 0, "price": 2000 * E18, "debt_usd": 0.0, "coll_usd": 1000.0, "member": True}]
    monkeypatch.setattr(u, "read_prices", lambda st: {A(2): 2000 * E18})
    monkeypatch.setattr(u, "positions_of", lambda *a: pos)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: hex(10 ** 6))
    monkeypatch.setattr(u, "gas_of", lambda d: (500_000, "estimate"))
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"ethereum": A(0xABC)}}, raising=False)

    def sim(state, user, pair, *a):
        got = other if pair["v_coll"] == A(1) else main
        return got and {"profit": got * 10 ** 6, "amount": 1, "route": [], "flash": u.FLASH_POOLS[u.USDT][0],
                        "args": (u.FLASH_POOLS[u.USDT][0], pair["v_debt"], pair["v_coll"], pair["debt"], pair["coll"], user, 1, [])}
    monkeypatch.setattr(u, "simulate", sim)
    st = {"market": {"v": [A(1), A(2)], "und": {A(1): u.USDT, A(2): u.WNATIVE}}, "borrowers": {A(7): {}}}
    res = {"fail_kind": {}, "errors": 0, "opportunities": 0, "positive": 0, "sim_positive_step": 0, "est_net_usd": 0.0}
    assert u.try_users(st, res, [A(7)], 1, time.time(), time.time() + 9, [], {}) == 1
    v_debt, v_coll, need = parts(res["intents"][0]["data"])[:3]
    assert v_debt == A(1) and v_coll == (A(1) if want == "same" else A(2)) and need > 0


def test_money_math_and_log_shapes():
    assert u.max_repay(1000, 10 ** 30, 2000.0) == 500 and u.max_repay(1000, 0, 2000.0) == 0
    assert u.max_repay(10 ** 12, 10 ** 30, 110.0) == int(110.0 / 1.1 * 0.98 * 1e36 / 10 ** 30)
    cost, net = u.net_usd(10.0, 1_775_154, 420_000_000, 1600.0)                         # 証拠の 1 件目：0.000747 ETH ≒ 1.19 ドル
    assert cost == pytest.approx(1.193, abs=0.01) and net == pytest.approx(10.0 - cost)
    assert u.min_profit_floor(1000, 10.0, 1.0) == 500 and u.min_profit_floor(1000, 10.0, 9.0) == 1000
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    lg = {"topics": [u.T_LIQ, t(u.EARNERS[0]), t(u.SEEDS[8]), t("0xada57840b372d4c28623e87fc175de8490792811")], "blockNumber": hex(530248605),
          "transactionHash": u.EVIDENCE_TX, "address": "0x7D8609f8da70fF9027E9bc5229Af4F6727662707", "data": "0x"}
    users, liqs = u.parse_logs([lg, {"topics": [u.T_BORROW, t(u.SEEDS[0])], "blockNumber": "0x1", "data": "0x"}])
    assert users == {u.SEEDS[8], u.SEEDS[0]} and liqs[0]["liquidator"] == u.EARNERS[0] and liqs[0]["block"] == 530248605
    assert liqs[0]["v_debt"] == "0x7d8609f8da70ff9027e9bc5229af4f6727662707" and liqs[0]["v_coll"].startswith("0xada57840")
    wrap = lambda i, d: u.E_STEP + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    cls = lambda d: u.classify_revert(u.RpcError({"message": "execution reverted", "data": "0x" + d.hex()}))  # noqa: E731
    assert cls(wrap(0, wrap(1, bytes.fromhex("095bf333")))) == ("sim_revert_protocol", "InsufficientShortfall")
    assert cls(wrap(0, wrap(3, u.sel("Error(string)"))))[0] == "sim_revert_swap" and cls(wrap(0, wrap(2, b""))) == ("sim_revert_protocol", "redeem:no_data")
    assert cls(wrap(0, u.E_TOKEN + bytes(32))) == ("sim_revert_swap", "RepayShort") and cls(b"") == ("sim_revert_protocol", "no_data")
    assert u.rpc_kind(RuntimeError("query exceeds max block range")) == "rpc_range"


def test_first_scan_starts_from_the_seed_borrowers(monkeypatch):
    seen = []
    monkeypatch.setattr(u, "get_logs", lambda vs, frm, to: seen.append((frm, to)) or [])
    st = {"market": {"v": ["0x" + "11" * 20]}}
    u.scan(st, 536_000_000, {"fail_kind": {}, "errors": 0})
    assert set(u.SEEDS) <= set(st["borrowers"]) and st["back_floor"] == 536_000_000 - u.BACK_MAX
    assert all(to - frm <= u.LOG_CHUNK * 2 for frm, to in seen) and len(seen) >= 2
    st["borrowers"][u.SEEDS[0]]["short"] = 5.0                                # 2 回目は名簿を上書きしない
    u.scan(st, 536_000_100, {"fail_kind": {}, "errors": 0})
    assert st["borrowers"][u.SEEDS[0]]["short"] == 5.0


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
            return r["contractAddress"].lower()

        def t(to, sig, types=(), args=()):
            data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "to": to, "data": data, "gas": hex(2_000_000)}]))
            assert r["status"] == "0x1"

        debt, coll, other = d("Token", ["uint8"], [6]), d("Token", ["uint8"], [18]), d("Token", ["uint8"], [6])
        oracle = d("MockOracle")
        comp, comp2 = d("MockComptroller", ["address"], [oracle]), d("MockComptroller", ["address"], [oracle])
        v_debt = d("MockVToken", ["address", "address", "uint256"], [debt, comp, E18])
        v_coll = d("MockVToken", ["address", "address", "uint256"], [coll, comp, RATE])
        v_alien = d("MockVToken", ["address", "address", "uint256"], [coll, comp2, RATE])      # 別の Comptroller の市場
        for v, pr in ((v_debt, P_DEBT), (v_coll, P_COLL)):
            t(comp, "add(address)", ["address"], [v])
            t(oracle, "set(address,uint256)", ["address", "uint256"], [v, pr])
        cake = d("MockFlashPool", ["address", "address", "uint24", "bool"], [debt, other, 100, True])
        uni = d("MockFlashPool", ["address", "address", "uint24", "bool"], [debt, other, 500, False])
        nodebt = d("MockFlashPool", ["address", "address", "uint24", "bool"], [coll, other, 100, True])
        mint = lambda tok, to, amt: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for to in (cake, uni):
            mint(debt, to, 10 ** 12)
        mint(coll, v_coll, 10 ** 24)
        sv = d("MockSyncVault")
        sync = d("MockSyncPool", ["address", "address", "address"], [sv, coll, debt])
        for tok, amt in ((coll, 1000 * E18), (debt, 2_000_000 * 10 ** 6)):
            mint(tok, sv, amt)
            t(sv, "deposit(address,address)", ["address", "address"], [tok, sync])
        t(sync, "sync()")
        cl = d("MockCLPool", ["address", "address", "uint256"], [coll, debt, 2000 * 10 ** 6])
        mint(debt, cl, 10 ** 12)
        factory, mc = d("MockSyncFactory"), d("MockMulticall")
        t(factory, "set(address,address,address)", ["address"] * 3, [coll, debt, sync])
        alice, carol = A(0xA11CE), A(0xCA401)
        for who, borrow, c_under in ((alice, 1800 * 10 ** 6, E18), (carol, 500 * 10 ** 6, 3 * E18 // 10)):
            t(v_debt, "setBorrow(address,uint256)", ["address", "uint256"], [who, borrow])
            t(v_coll, "give(address,uint256)", ["address", "uint256"], [who, c_under * E18 // RATE])
        t(comp, "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [alice, 0, 50 * E18])
        t(comp, "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [carol, 300 * E18, 0])
        for _ in range(3):
            _rpc(url, "evm_mine", [])
        yield {"url": url, "arts": arts, "debt": debt, "other": other, "coll": coll, "comp": comp, "v_debt": v_debt, "v_coll": v_coll, "v_alien": v_alien,
               "cake": cake, "uni": uni, "nodebt": nodebt, "sync": sync, "sv": sv, "cl": cl, "factory": factory, "mc": mc,
               "alice": alice, "carol": carol, "t": t}
    finally:
        p.terminate()


def _point(monkeypatch, env):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "COMPTROLLER", env["comp"])
    monkeypatch.setattr(u, "MULTICALL3", env["mc"])
    monkeypatch.setattr(u, "FLASH_POOLS", {env["debt"]: (env["uni"],)})
    monkeypatch.setattr(u, "V3_POOLS", {(env["coll"], env["debt"]): (env["cl"],), (env["debt"], env["other"]): (env["uni"], env["cake"])})
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"ethereum": _deploy(env, _rpc(env["url"], "eth_accounts", [])[1])}}, raising=False)
    monkeypatch.setattr(u, "WNATIVE", env["coll"])
    monkeypatch.setattr(u, "MIDS", ())
    monkeypatch.setattr(u, "SEEDS", ())
    monkeypatch.setattr(u, "POLL_UNTIL_SEC", 0)


def got_coll(repay):
    """まねの市場で清算者に届く担保（運営の取り分 5/110 を引く）。"""
    vt = repay * P_DEBT * 11 // 10 // P_COLL * E18 // RATE
    return (vt - vt * 5 // 110) * RATE // E18


def expected_profit(repay, fee_ppm):
    """集中流動性のまね（1 個 = 2,000 ちょうど）で売ったときの、ちょうどの利益。"""
    return got_coll(repay) * 2000 * 10 ** 6 // E18 - repay - (repay * fee_ppm + 999_999) // 10 ** 6


def _args(env, flash, user, amount, route):
    return flash, env["v_debt"], env["v_coll"], env["debt"], env["coll"], user, amount, route


def _sim(env, flash, user, amount, route):
    return u.dry_profit(u.run_data(*_args(env, flash, user, amount, route), 2 ** 200))


@need_evm
def test_embedded_bytecode_matches_source():
    """埋め込んだバイトコード＝今の共有の契約（owner の所だけ DRY_OWNER、末尾のメタデータは除く）。"""
    now, got = solc_json(EXEC_SOL)["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_evm_exact_profit_through_v3_pool_and_reverts(env, monkeypatch):
    _point(monkeypatch, env)
    way = [[env["cl"], 0, env["debt"]]]
    want = expected_profit(900 * 10 ** 6, 500)
    assert got_coll(900 * 10 ** 6) == 472_500_000_000_000_000 and want == 44_550_000
    assert _sim(env, env["uni"], env["alice"], 900 * 10 ** 6, way) == want                    # uniswapV3FlashCallback、手数料 0.05%
    assert _sim(env, env["cake"], env["alice"], 900 * 10 ** 6, way) == expected_profit(900 * 10 ** 6, 100)
    assert _sim(env, env["uni"], env["alice"], 450 * 10 ** 6, way) == expected_profit(450 * 10 ** 6, 500)

    def err(user=env["alice"], amount=900 * 10 ** 6, route=way, need=2 ** 200, frm=None):
        with pytest.raises(u.RpcError) as e:
            u.call(u.DRY_ADDR, u.run_data(*_args(env, env["uni"], user, amount, route), need), frm=frm or u.DRY_OWNER, override=u.dry_override())
        return e.value
    assert u.classify_revert(err(need=want + 1)) == ("sim_negative", "NoProfit")               # 最低利益に 1 足りなければ取り消し
    u.call(u.DRY_ADDR, u.run_data(*_args(env, env["uni"], env["alice"], 900 * 10 ** 6, way), want), frm=u.DRY_OWNER, override=u.dry_override())
    assert u.classify_revert(err(user=env["carol"], amount=100 * 10 ** 6)) == ("sim_revert_protocol", "InsufficientShortfall")
    assert u.classify_revert(err(route=[])) == ("sim_revert_swap", "RepayShort")               # 担保を売らなければ返せない
    assert err(frm=A(0xBAD)).data[:10] == "0x" + u.sel("NotOwner()").hex()
    # 清算・引き出しが取り消しではなく番号で失敗を返す市場でも、担保が無いので返せずに全部取り消しになる（判定役の頼み）
    snap = _rpc(env["url"], "evm_snapshot", [])
    try:
        for v in (env["v_debt"], env["v_coll"]):
            env["t"](v, "setFailCode(uint256)", ["uint256"], [3])
            assert u.classify_revert(err(need=1))[0] == "sim_revert_swap"
            env["t"](v, "setFailCode(uint256)", ["uint256"], [0])
        assert _sim(env, env["uni"], env["alice"], 900 * 10 ** 6, way) == want
    finally:
        _rpc(env["url"], "evm_revert", [snap])


@need_evm
def test_real_deploy_and_send(env, monkeypatch):
    """契約を本当に置いて送る：利益は owner に届き、契約に借入の資産・担保・vToken が残らない。割れていない人・最低利益に届かないときは取り消し。"""
    _point(monkeypatch, env)
    url, me = env["url"], _rpc(env["url"], "eth_accounts", [])[1]
    snap = _rpc(url, "evm_snapshot", [])
    try:
        bot, before = _deploy(env, me), _bal(env, env["debt"], me)
        way = [[env["cl"], 0, env["debt"]]]
        want = expected_profit(900 * 10 ** 6, 500)

        def send(user, amount, need):
            d = "0x" + u.run_data(*_args(env, env["uni"], user, amount, way), need, bot).hex()
            return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "to": bot, "data": d, "gas": hex(3_000_000)}]))["status"]
        pool0 = _bal(env, env["debt"], env["uni"])
        assert send(env["carol"], 100 * 10 ** 6, 1) == "0x0" and send(env["alice"], 900 * 10 ** 6, want + 1) == "0x0"
        assert _bal(env, env["debt"], me) == before and _bal(env, env["debt"], env["uni"]) == pool0
        assert send(env["alice"], 900 * 10 ** 6, want) == "0x1"
        assert _bal(env, env["debt"], me) - before == want
        assert _bal(env, env["debt"], env["uni"]) == pool0 + 450_000                    # プールには借りた分＋手数料 0.05% が戻る
        assert _bal(env, env["debt"], bot) == _bal(env, env["coll"], bot) == _bal(env, env["v_coll"], bot) == 0
    finally:
        _rpc(url, "evm_revert", [snap])


@need_evm
def test_step_end_to_end_counts_once_then_sim_first(env, monkeypatch):
    """単位を丸ごと動かす：ログから借り手を見つける → 割れた人を試算 → 依頼を 1 回だけ出す → 他人が清算したら sim_first と lost_race。"""
    _point(monkeypatch, env)
    url, me = env["url"], _rpc(env["url"], "eth_accounts", [])[1]
    snap = _rpc(url, "evm_snapshot", [])
    try:
        st = {}
        r = u.step(st)
        assert r["errors"] == 0 and r["borrowers"] == 2 and r["markets"] == 2 and r["unhealthy_accounts"] == 1, r
        assert r["sim_positive_step"] == 1 and r["positive"] == 1 and r["opportunities"] == 1 and len(r["intents"]) == 1
        c = r["candidates"][0]
        want = expected_profit(900 * 10 ** 6, 500)
        assert c["user"] == env["alice"] and c["result"] == "sim_ok" and c["repay"] == str(900 * 10 ** 6) and c["hops"] == 1
        assert c["profit_usd"] == pytest.approx(want / 1e6) and r["est_net_usd"] == pytest.approx(c["profit_usd"] - c["gas_usd"])
        intent = r["intents"][0]
        assert intent["chain"] == "ethereum" and intent["data"][:10] == "0x" + u.S_RUN.hex()
        _vd, _vc, need, flash, sold = parts(intent["data"])
        assert flash == env["uni"] and sold == [env["cl"]] and want // 2 <= need <= want
        r2 = u.step(st)                       # 状況が変わらなければ、数え直さない・依頼も出し直さない
        assert r2["sim_positive_step"] == 0 and "intents" not in r2 and r2["sim_positive_now"] == 1
        bot, before = u.executor(), _bal(env, env["debt"], me)
        assert _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "to": bot, "data": intent["data"], "gas": hex(3_000_000)}]))["status"] == "0x1"
        assert _bal(env, env["debt"], me) - before == want and _bal(env, env["debt"], bot) == _bal(env, env["coll"], bot) == 0
        env["t"](env["comp"], "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [env["alice"], 40 * E18, 0])
        for _ in range(3):
            _rpc(url, "evm_mine", [])
        r3 = u.step(st)
        assert r3["third_party_liqs"] == 1 and r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0, "sim_first": 1}, r3
        assert r3["sim_positive_step"] == 0 and r3["unhealthy_accounts"] == 0
        json.dumps(r3)
    finally:
        _rpc(url, "evm_revert", [snap])


@need_evm
def test_gm_collateral_is_counted_as_no_route(env, monkeypatch):
    """売る道の無い担保（GM トークンにあたる）は、試算せず no_route と数える。依頼は出さない。"""
    _point(monkeypatch, env)
    monkeypatch.setattr(u, "V3_POOLS", {(env["debt"], env["other"]): (env["uni"],)})
    r = u.step({})
    assert r["errors"] == 0 and r["unhealthy_accounts"] == 1 and r["sim_positive_step"] == 0 and "intents" not in r, r
    assert r["fail_kind"].get("no_route", 0) >= 1


def _deploy(env, me):
    ref = solc_json(EXEC_SOL)["SharedExecutor"]["bin"]
    data = "0x" + ref + encode(["address"], [me]).hex()
    return _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": me, "data": data, "gas": hex(5_000_000)}]))["contractAddress"]


def _bal(env, tok, who):
    return int(_rpc(env["url"], "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + u.addr_word(who)).hex()}, "latest"]), 16)


def test_empty_accounts_are_not_hot_but_stay_in_the_sweep():
    """12-25：余裕も不足も 0 の人（返し終わった口座）は、数秒おきの読み直しに入れない。順番の読み直しには残す。"""
    st = {"borrowers": {"0x" + "a" * 40: {"liq": 0.0, "short": 0, "t": 5}, "0x" + "b" * 40: {"liq": 12.5, "short": 0, "t": 6},
                        "0x" + "c" * 40: {"liq": 0.0, "short": 3.0, "t": 7}, "0x" + "d" * 40: {"liq": None, "short": 0, "t": 0},
                        "0x" + "e" * 40: {"liq": 9000.0, "short": 0, "t": 8}}}
    assert u.hot_users(st) == ["0x" + "c" * 40, "0x" + "b" * 40]          # 不足のある人が先、空の人・遠い人・未読の人は入らない
    assert u.is_empty(st["borrowers"]["0x" + "a" * 40]) and not u.is_empty(st["borrowers"]["0x" + "c" * 40])
    assert not u.is_empty(st["borrowers"]["0x" + "d" * 40])
    assert "0x" + "a" * 40 in u.sweep_users(st)


def test_small_accounts_leave_the_hot_list_for_six_hours(monkeypatch):
    """12-25：余裕は小さいが借金も担保も小口の人は、大きさを 1 度読んだら 6 時間、数秒おきの読み直しから外す。大きい人は残す。"""
    big, tiny, poor = "0x" + "1" * 40, "0x" + "2" * 40, "0x" + "3" * 40
    st = {"borrowers": {big: {"liq": 3.0, "short": 0, "t": 1}, tiny: {"liq": 0.01, "short": 0, "t": 1}, poor: {"liq": 0.02, "short": 0, "t": 1}}}
    pos = {big: [{"debt_usd": 9000.0, "coll_usd": 12000.0, "member": True}], tiny: [{"debt_usd": 1.0, "coll_usd": 500.0, "member": True}],
           poor: [{"debt_usd": 40.0, "coll_usd": 60.0, "member": True}, {"debt_usd": 0.0, "coll_usd": 900.0, "member": False}]}
    monkeypatch.setattr(u, "read_prices", lambda state: {})
    monkeypatch.setattr(u, "positions_of", lambda state, user, prices, block="latest": pos[user])
    res = {"errors": 0}
    assert u.size_hot(st, res, n=10) == 2
    assert u.hot_users(st) == [big]                                   # 借金 1 ドルの人と、担保（使っている分）60 ドルの人は外れる
    assert st["borrowers"][tiny]["small"] > time.time() + 3600 and "small" not in st["borrowers"][big]
    assert u.size_hot(st, res, n=10) == 0                             # 見た人は 6 時間は読み直さない
    st["borrowers"][tiny]["small"] = 1                                # 期限が切れたら戻る
    assert tiny in u.hot_users(st)


def test_nearest_accounts_skip_empty_dust_and_small():
    """12-25：成績表の「近い人」に、空の口座・dust・小口（small の印が生きている人）を出さない。印が切れた人は戻る。"""
    a, b, c, d, e = ("0x" + ch * 40 for ch in "abcde")
    now = 1_000_000.0
    known = {a: {"liq": 0.01, "short": 0, "small": now + 3600}, b: {"liq": 120.0, "short": 0}, c: {"liq": 0.0, "short": 0},
             d: {"liq": 5.0, "short": 0, "dust": now + 3600}, e: {"liq": 0.02, "short": 0, "small": now - 1}}
    assert u.nearest_accounts(known, now=now) == [(0.02, e), (120.0, b)]

