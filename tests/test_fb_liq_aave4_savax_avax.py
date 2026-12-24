"""bots/fb_liq_aave4_savax_avax のテスト（fb_liq_aave4_avax のテストの写し）。前半はネットワークなし。後半は anvil に偽の Spoke・貸し手・プールを置き、
単位（_step）と契約の利益・返済・最低利益に届かないときの取り消しを、本物の取引で確かめる。"""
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

UNIT = "fb_liq_aave4_savax_avax"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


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
SAVAX, WAVAX = u.EVIDENCE_ASSETS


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
    assert check_code(src) == [] and "8545/live" not in src and "8545/paper/avalanche" in src and "@@" not in src
    m = yaml.safe_load((UNITDIR / "manifest.yaml").read_text(encoding="utf-8"))
    y = yaml.safe_load((UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8"))
    assert m["name"] == UNIT == u.NAME and m["interval_sec"] == u.INTERVAL_SEC and m["guarantor"] == y["guarantor"] == "atomic_revert"
    assert y["entry"] == "liquidate" and y["contract"] == "AaveV4Liquidator" and y["chains"] == ["avalanche"]
    assert ["0x%040x" % a if isinstance(a, int) else a.lower() for a in y["args_avalanche"]] == [u.SPOKE.lower(), u.LENDER.lower()]
    assert static_check((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "liquidate") == []
    assert WAVAX == u.WNATIVE and WAVAX in CASH["avalanche"] and SAVAX not in CASH["avalanche"]          # 利益は換金できる WAVAX で残る
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    assert all(x in man and x in src.split('"""')[1] for x in (*u.EARNERS, u.EVIDENCE_TX, u.SPOKE)) and "まだ見つけていない" in man
    for other in ("bots", "quantdesk"):
        assert "from " + other not in src and "import " + other not in src


def test_contract_is_the_same_as_the_main_spoke_unit():
    a, b = ((ROOT / "bots" / n / "live" / "Contract.sol").read_bytes() for n in (UNIT, "fb_liq_aave4_avax"))
    assert a == b


def test_event_and_entry_match_the_chain():
    # 12-05 の本物の清算の印と、Optimism で直接呼ばれた入口の番号（notes/earners/2026-12-23-avalanche-aave-v4-liquidation）
    assert u.T_LIQ == "0x2a1f12d996f530f89d8038aa293f9fde81cac44b6dfd6225e3358d09b78a4a37"
    assert u.T_BORROW == "0xef18174796a5d2f91d51dc5e907a4d7867bbd6e800f6225168e0453d581d0dcd"
    assert "liquidationCall(uint256 collateralReserveId, uint256 debtReserveId, address user, uint256 debtToCover, bool receiveShares)" in \
        (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8").replace("\n", " ")
    assert u.sel("liquidationCall(uint256,uint256,address,uint256,bool)").hex() == "c2fa746c"


def test_parse_real_logs():
    # 本物のログ（ブロック 103673807、返済 83.02 USDt、取引 0xf22767ae…）。data の 3 つ目が返済の額
    user, liquidator = "0xe863f97da3601781f366711f5bbfe982f0c450da", "0x3dbddadf5d0c933e6827af9a58836dd3338b7205"
    pad = lambda x: "0x" + x[2:].rjust(64, "0")  # noqa: E731
    liq = {"blockNumber": hex(103673807), "transactionHash": "0xf2", "topics": [u.T_LIQ, hex(4), hex(3), pad(user)],
           "data": "0x" + encode(["address", "bool", "uint256", "uint256"], [liquidator, False, 0x4F2D924, 0x4E60EBD]).hex()}
    bor = {"blockNumber": hex(5), "topics": [u.T_BORROW, hex(2), pad(A(7)), pad(A(8))], "data": "0x" + "00" * 64}
    b, liqs = u.parse_logs([bor, liq, {"blockNumber": "0x1", "topics": ["0x99"], "data": "0x"}])
    assert b == {A(8): 5, user: 103673807}                 # 借り手は 4 つ目の topic（呼んだ人は覚えない）
    assert liqs == [{"block": 103673807, "tx": "0xf2", "liquidator": liquidator, "user": user, "coll": 4, "debt": 3, "amount": 83024164}]


def test_account_scales_match_a_real_answer(monkeypatch):
    # 0x3728c933 のブロック 103663361 の本物の答え：担保 約 3.0 ドル、借金 約 2.19 ドル、健全度 0.99999
    raw = b"".join(x.to_bytes(32, "big") for x in (0, 0xA217B21DE090000, 0xDE0B6B3A6124C83, 0xF800AEDBC9988703BA9242,
                                                   0x248FA63A4767443DE0EC705E96B8406D78AFD11C409AB, 1, 1))
    monkeypatch.setattr(u, "multicall", lambda calls, block="latest": [(True, raw)])
    debt, hf = u.read_accounts([A(1)])[A(1)]
    assert debt == pytest.approx(2.19, abs=0.01) and 0.9999 < hf < 1


def _pair(usd, coll_usd=10 ** 9):
    return {"coll": SAVAX, "debt": WAVAX, "coll_id": 0, "debt_id": 1, "amount": int(usd * 10 ** 6), "debt_dec": 6, "debt_usd": usd, "coll_usd": coll_usd}


def test_cap_amount():
    # 大口：健全度を 1.035 に戻す分だけ（借りすぎは手数料の無駄）
    p = u.cap_amount(_pair(100_000), 100_000, 0.99)
    assert p["debt_usd"] == pytest.approx(100_000 * 0.045 / (1.035 - 1.01 * 0.95) * 1.02, rel=1e-6) and p["amount"] == pytest.approx(p["debt_usd"] * 1e6, rel=1e-6)
    # 小さい借金・残りが 1,000 ドル未満になる額は全額（利息の分だけ少し多く）
    assert u.cap_amount(_pair(900), 900, 0.99)["amount"] == 900 * 10 ** 6 + 900 * 10 ** 3 + 1
    # 担保より多くは返せない
    assert u.cap_amount(_pair(100_000, 5000), 100_000, 0.99)["debt_usd"] == 5000


def test_amounts():
    assert u.amounts_of(_pair(900)) == [900 * 10 ** 6]
    xs = u.amounts_of(_pair(100_000))
    assert xs == sorted(xs, reverse=True) and xs[0] == 100_000 * 10 ** 6 and xs[-1] == 1000 * 10 ** 6


def test_routes_are_the_direct_pools_only(monkeypatch):
    monkeypatch.setattr(u, "direct_pools", lambda a, b, v=None: [(A(1), 0), (A(2), 3), (A(3), 3)])
    assert u.find_routes(SAVAX, WAVAX) == [[[A(1), 0, WAVAX]], [[A(2), 3, WAVAX]], [[A(3), 3, WAVAX]]] and u.find_routes(WAVAX, WAVAX) == [[]]


def test_forecast_needs_a_day_and_never_asks():
    """割れる時刻の見込み：1 日測ってから出す。依頼（intents）は出さない。返した・足したら測り直す。"""
    st, res, t0 = {"acct": {A(1): (677_000.0, 1.0150), A(2): (5e5, 1.05), A(3): (1.0, 1.001)}}, {}, 1_000_000
    u.forecast(st, res, t0)
    assert res == {"timed": [], "timed_watch": 1}                     # 1.02 以上の人と塵は見ない
    st["acct"][A(1)] = (677_050.0, 1.01495)
    u.forecast(st, res, t0 + 43_200)
    assert res["timed"] == []
    st["acct"][A(1)] = (677_100.0, 1.0149)
    u.forecast(st, res, t0 + 86_400)
    row = res["timed"][0]
    assert row["user"] == A(1) and row["per_day"] == pytest.approx(1e-4) and row["eta"] == pytest.approx(t0 + 86_400 + 149 * 86_400, abs=100)
    assert "intents" not in res
    st["acct"][A(1)] = (600_000.0, 1.0148)                            # 一部返した → 測り直し
    u.forecast(st, res, t0 + 2 * 86_400)
    assert res["timed"] == [] and res["timed_watch"] == 1


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("down")))
    r = u.step({})
    assert all(k in r for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"))
    assert r["errors"] >= 1 and r["positive"] == 0


def test_scan_stops_at_the_first_block(monkeypatch):
    asked = []
    monkeypatch.setattr(u, "get_logs", lambda a, b: asked.append((a, b)) or [])
    head, st, res = u.FIRST_BLOCK + 3 * u.LOG_CHUNK, {}, {"fail_kind": {}, "errors": 0}
    u.scan(st, head, res)
    assert st["back"] == st["back_floor"] == u.FIRST_BLOCK and min(a for a, _ in asked) == u.FIRST_BLOCK
    assert all(b - a < u.LOG_CHUNK for a, b in asked) and set(st["borrowers"]) == {"0x" + x for x in u.SEED_HEX.split()}
    st = {}
    u.scan(st, 5000, res)          # 手元のチェーンのように短くても壊れない
    assert st["back_floor"] <= st["back"]


def test_running_state_takes_the_raised_floor(monkeypatch):
    """12-24 13:05：下限を 8,900 万から、担保も借金も 0 だと確かめた 9,030 万に上げた。動いている途中の状態でも新しい下限で止まる。"""
    asked = []
    monkeypatch.setattr(u, "get_logs", lambda a, b: asked.append((a, b)) or [])
    head, res = 103_940_000, {"fail_kind": {}, "errors": 0}
    st = {"fwd": head - 100, "back": u.FIRST_BLOCK + 2 * u.LOG_CHUNK, "back_floor": 89_000_000, "chunk": 5000, "borrowers": {}}
    for _ in range(2):
        st["heavy_t"] = 0
        u.scan(st, head, res)
    old_side = [a for a, b in asked if b < head - 100]
    assert old_side == [u.FIRST_BLOCK + u.LOG_CHUNK, u.FIRST_BLOCK] and st["back"] == st["back_floor"] == u.FIRST_BLOCK and res["errors"] == 0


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


ALICE, CAROL, BIG = A(0xA11CE), A(0xCA401), A(0xB16)


@pytest.fixture()
def env(monkeypatch):
    arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(UNITDIR / "live" / "Contract.sol")}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        admin, other = _rpc(url, "eth_accounts", [])[:2]

        def send(to, data, frm=admin):
            return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "data": data, "gas": hex(8_000_000), **({"to": to} if to else {})}]))

        def d(name, types=(), args=()):
            r = send(None, "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex())
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, args=(), frm=admin):
            types = sig[sig.index("(") + 1:-1]
            return send(to, "0x" + (u.sel(sig) + encode(types.split(",") if types else [], list(args))).hex(), frm)

        debt, coll = d("Token"), d("Token")
        spoke, lender = d("MockSpoke"), d("MockLender")
        t(spoke, "add(address,uint256,uint256)", [coll, 18, 13 * 10 ** 8])
        t(spoke, "add(address,uint256,uint256)", [debt, 18, 10 * 10 ** 8])
        cl, bad, alg = (d("MockCLPool", ["address", "address", "uint256", "bool"], [coll, debt, r * 10 ** 14, a]) for r, a in ((12980, False), (12000, False), (12995, True)))
        for tok, to, amt in ((debt, lender, 10 ** 24), (debt, cl, 10 ** 24), (debt, bad, 10 ** 24), (debt, alg, 10 ** 24), (coll, spoke, 10 ** 24)):
            t(tok, "mint(address,uint256)", [to, amt])
        for who, usd, sick in ((ALICE, 900, True), (CAROL, 900, False), (BIG, 100_000, True)):
            t(spoke, "set(address,uint256,uint256,uint256,uint256,bool)", [who, 0, usd * E18 // 12, 1, usd * E18 // 10, sick])
        mc = d("MockMulticall")
        for k, v in {"RELAY": url, "SPOKE": spoke, "LENDER": lender, "MULTICALL3": mc, "WNATIVE": debt}.items():
            monkeypatch.setattr(u, k, v)
        yield {"url": url, "debt": debt, "coll": coll, "spoke": spoke, "lender": lender, "cl": cl, "bad": bad, "alg": alg, "admin": admin, "other": other,
               "send": send, "t": t, "d": d}
    finally:
        p.terminate()


def gain(pay, rate):
    """pay を返して受け取る担保（取り分 1%、率 1.3）を rate / 10,000 で売ったときの、手数料の前の利益。"""
    return (pay * 10 * 101 // (13 * 100)) * rate // 10_000 - pay


def _bal(tok, who):
    return decode(["uint256"], u.call(tok, u.S_BALANCE + u.addr_word(who)))[0]


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AaveV4Liquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_contract_as_real_transactions(env):
    c = env["d"]("AaveV4Liquidator", ["address"] * 3, [env["admin"], env["spoke"], env["lender"]])
    pair = {"coll": env["coll"], "debt": env["debt"], "coll_id": 0, "debt_id": 1}
    route = [[env["cl"], 0, env["debt"]]]
    go = lambda user, amt, rt, need, frm=env["admin"]: env["send"](c, "0x" + u.liq_data(pair, user, amt, rt, need).hex(), frm)["status"]  # noqa: E731
    lender0, loan = _bal(env["debt"], env["lender"]), 100 * E18
    # 90 を返す → 担保 69.92… 個 → 1.298 で売る → 利益 0.76… − 手数料（借りた 100 の 0.05%）。余分に借りた 10 はそのまま返る
    want = gain(90 * E18, 12980) - loan * 5 // 10000
    assert go(ALICE, loan, route, want + 1) == "0x0"                       # 最低利益に 1 足りない → 取り消し
    assert go(ALICE, loan, [[env["bad"], 0, env["debt"]]], 0) == "0x0"      # 安く売る道では返せない → 取り消し
    assert go(CAROL, loan, route, 0) == "0x0"                               # 健全な人
    assert go(ALICE, loan, route, 0, env["other"]) == "0x0"                 # owner 以外
    assert go(ALICE, loan, [], 0) == "0x0" and go(ALICE, loan, route * 4, 0) == "0x0"     # 道が正しくない
    assert _bal(env["debt"], env["admin"]) == 0 and _bal(env["debt"], env["lender"]) == lender0
    assert go(ALICE, loan, route, want) == "0x1"
    assert _bal(env["debt"], env["admin"]) == want and _bal(env["debt"], env["lender"]) == lender0 + loan * 5 // 10000
    assert _bal(env["debt"], c) == 0 and _bal(env["coll"], c) == 0                    # 契約に何も残らない
    # 外からの呼び戻しと、他人が始めたフラッシュローンは断る
    for cb in ("uniswapV3SwapCallback", "algebraSwapCallback"):
        assert env["t"](c, cb + "(int256,int256,bytes)", [1, 0, b""])["status"] == "0x0"
    assert env["t"](c, "executeOperation(address,uint256,uint256,address,bytes)", [env["debt"], 1, 0, c, b""])["status"] == "0x0"
    assert env["t"](env["lender"], "poke(address,address)", [c, env["debt"]])["status"] == "0x0"
    # 取り残しを戻せるのは owner だけ
    env["t"](env["coll"], "mint(address,uint256)", [c, 7])
    assert env["t"](c, "rescue(address,uint256)", [env["coll"], 7], env["other"])["status"] == "0x0"
    assert env["t"](c, "rescue(address,uint256)", [env["coll"], 7])["status"] == "0x1" and _bal(env["coll"], env["admin"]) == 7


def _state(env):
    key = env["coll"] + "|" + env["debt"]
    return {"routes": {key: {"t": time.time(), "r": [[[env["bad"], 0, env["debt"]]], [[env["cl"], 0, env["debt"]]]]}}}


@need_evm
def test_step_on_chain(env, monkeypatch):
    """単位の 1 回を通しで：割れた 2 人を見つけ、まとめて試し、良い道を選び、依頼を出す。"""
    monkeypatch.setattr(u, "SEED_HEX", " ".join(a[2:] for a in (ALICE, CAROL, BIG)))
    st = _state(env)
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["reserves"] == 2 and r["unhealthy_accounts"] == 2 and r["with_debt"] == 3 and r["debt_total_usd"] == 101_800
    # 依頼は 1 回に 1 人分（送る係は 60 秒に 1 本なので、まとめて出しても 2 人目は捨てられる）。次の回は、まだ試していない人から
    r2 = u.step(st)
    assert [x["sim_positive_step"] for x in (r, r2)] == [1, 1] and [len(x["intents"]) for x in (r, r2)] == [1, 1]
    r = {**r2, "intents": r["intents"] + r2["intents"], "candidates": r["candidates"] + r2["candidates"]}
    assert [c["result"] for c in r["candidates"]] == ["sim_ok"] * 2
    big, small = r["candidates"]                       # 借金の大きい順
    assert (big["user"], small["user"]) == (BIG, ALICE) and small["profit_usd"] == pytest.approx((gain(90 * E18, 12980) / E18 - 90.09 * 0.0005) * 10, abs=1e-3)
    need = 100_000 * (1.035 - 0.995) / (1.035 - 1.01 * 0.95) * 1.02
    assert big["debt_usd"] == pytest.approx(need, rel=1e-6) and big["profit_usd"] == pytest.approx(need * (1.01 * 1.298 / 1.3 - 1.0005), rel=1e-4)
    types = ["address", "address", "uint256", "address", "uint256", u.HOP, "uint256"]
    for it, c in zip(r["intents"], r["candidates"]):
        raw = bytes.fromhex(it["data"][2:])
        coll, debt, ids, user, amount, hops, minp = decode(types, raw[4:])
        assert raw[:4] == u.S_LIQUIDATE and (coll, debt, ids, user) == (env["coll"], env["debt"], 1, c["user"])
        assert hops == ((env["cl"], 0, env["debt"]),) and str(amount) == c["amount"]          # 損をする道は選ばない
        assert minp == pytest.approx(c["profit_usd"] / 10 * E18 / 2, rel=1e-4) and "to" not in it
    json.dumps(st), json.dumps(r)
    # 3 回目：同じ機会は数え直さず、依頼も出し直さない。60 秒たっても残っていれば依頼だけ出し直す
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and "intents" not in r and r["sim_positive_now"] == 2
    st["asked"][ALICE][0] -= u.ASK_GAP
    r = u.step(st)
    assert len(r["intents"]) == 1 and r["sim_positive_step"] == 0
    # 他人が清算した → won_race（こちらが先に試算でプラスを見ていた）
    st["episodes"][ALICE]["block"] = 1
    race = u.judge_races(st, [{"block": 9, "tx": "0x1", "liquidator": u.EARNERS[0], "user": ALICE}], {ALICE}, {"fail_kind": {}, "errors": 0})
    assert race == {"won_race": 1, "lost_race": 0, "unknown": 0}


@need_evm
def test_probe_reads_profit_without_changing_state(env):
    st, reverts = _state(env), []
    u.load_market(st, time.time())
    pos = u.positions_of(st, ALICE)
    assert pos == [{"id": 0, "asset": env["coll"], "dec": 18, "coll": 900 * E18 // 12, "debt": 0},
                   {"id": 1, "asset": env["debt"], "dec": 18, "coll": 0, "debt": 90 * E18}]
    pair = u.pairs_of(pos, u.read_prices(st))[0]
    good, bad = [[env["cl"], 0, env["debt"]]], [[env["bad"], 0, env["debt"]]]
    got = u.probe(ALICE, pair, [(good, 90 * E18), (bad, 90 * E18), (good, 90 * E18)], reverts)
    assert [g["profit"] for g in got] == [gain(90 * E18, 12980) - 45 * E18 // 1000] * 2          # 1 件目が取り消されているので、3 件目も同じ額
    assert reverts == [("sim_revert_swap", "SwapShort")]
    # Algebra 型のプール（呼び戻しの名前が違う）でも売れる
    assert u.probe(ALICE, pair, [([[env["alg"], 0, env["debt"]]], 90 * E18)], reverts)[0]["profit"] == gain(90 * E18, 12995) - 45 * E18 // 1000
    assert u.probe(CAROL, pair, [(good, 90 * E18)], reverts) == [] and reverts[-1] == ("sim_revert_protocol", "HealthFactorNotBelowThreshold")


def test_probe_stops_at_the_deadline(monkeypatch):
    """毎回ガス切れで半分に割れ続けても、持ち時間を過ぎたら止まる。"""
    now, calls = [100.0], []

    def slow(*a, **k):
        calls.append(1)
        now[0] += 1
        raise u.RpcError({"message": "out of gas"})
    monkeypatch.setattr(u, "call", slow)
    monkeypatch.setattr(u.time, "time", lambda: now[0])
    rt, rev = [[A(1), 0, WAVAX]], []
    assert u.probe(A(2), _pair(900), [(rt, 1)] * 32, rev, deadline=105.0) == [] and len(calls) == 6
    assert ("budget_cut", "budget_cut") in rev
    calls.clear()
    u.probe(A(2), _pair(900), [(rt, 1)] * 32, rev)
    assert len(calls) == 60                       # 持ち時間が無いと、割り切るまで続く（前の動き）
