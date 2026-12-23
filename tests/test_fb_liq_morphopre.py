"""bots/fb_liq_morphopre_base・_eth のテスト（2 つの単位は設定だけが違う）。前半はネットワークなし。後半は anvil に偽の Morpho・早期清算の契約・プールを置き、
本番用の契約と単位の試算をそのまま動かす（anvil・solc が無ければ飛ばす）。"""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
UNITS = ("fb_liq_morphopre_base", "fb_liq_morphopre_eth")


def tool(name):
    for d in (Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_unit", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
W = 10 ** 18
PP = [832603694978499700, 2 * 10 ** 15, 245 * 10 ** 15, 1043800000000000000, 1043800000000000000]      # 本物の契約の値（0xa7272afc ほか）
LLTV = 86 * 10 ** 16


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

@pytest.mark.parametrize("name", UNITS)
def test_gate_and_manifest(name):
    import yaml
    from agents_ds.builder import check_code
    from live.ai_live import CASH, static_check
    u, d = load(name), ROOT / "bots" / name
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and "8545/live" not in src and "8545/paper/" + u.CHAIN in src and "@@" not in src
    m = yaml.safe_load((d / "manifest.yaml").read_text(encoding="utf-8"))
    y = yaml.safe_load((d / "live" / "live.yaml").read_text(encoding="utf-8"))
    assert m["name"] == name == u.NAME and m["chain"] == u.CHAIN and m["interval_sec"] == u.INTERVAL_SEC and m["guarantor"] == y["guarantor"] == "atomic_revert"
    assert y["entry"] == "liquidate" and y["contract"] == "PreLiquidator" and y["chains"] == [u.CHAIN]
    assert y["args_" + u.CHAIN] == [u.MORPHO, u.FACTORY]
    # onPreLiquidate は Morpho の PreLiquidation が必ず呼び返す名前（変えられない）。関門の CALLBACKS に足すのは判定役の仕事なので、足されるまではこの 1 件だけが残る
    assert set(static_check((d / "live" / "Contract.sol").read_text(encoding="utf-8"), "liquidate")) <= {"onPreLiquidate を owner 以外が呼べる"}
    assert {u.WETH, *u.USD6} <= set(CASH[u.CHAIN])                       # 利益の残る通貨は、どれも換金できるお金の表にある
    assert all(len(x) == 42 and x == x.lower() for x in (*u.PRES, *u.EARNERS, *u.MIDS, u.FACTORY, u.ETH_POOL))


def test_two_units_share_the_same_code():
    a, b = ((ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8").split("# ---------- ここから下は")[1] for n in UNITS)
    assert a == b
    c, d = ((ROOT / "bots" / n / "live" / "Contract.sol").read_bytes() for n in UNITS)
    assert c == d


def test_event_matches_the_chain():
    assert load(UNITS[0]).T_PRE == "0xd5b01f148b35d6069b626af105bf8881bc2e30ee1ce3de4630903abab0ba8580"      # 12-05 の本物のログの印


def test_repayable_formula():
    u = load(UNITS[0])
    price, coll = 60_000 * 10 ** 34, 10 ** 8                     # 担保 1 BTC（8 桁）= 60,000 USDC（6 桁）
    f = lambda ltv: u.repayable(PP, 10 ** 12, int(60_000 * 10 ** 6 * ltv), coll, price, LLTV)      # noqa: E731
    assert f(0.8320)[0] == 0 and f(0.8610)[0] == 0               # 手前・ふつうの清算の線まで割れた後は対象でない
    lo, bonus, near = f(0.83261)
    assert 0.002 < lo / 10 ** 12 < 0.0022 and bonus == pytest.approx(0.0438) and near > 1
    assert f(0.86)[0] / 10 ** 12 == pytest.approx(0.245, rel=1e-3)
    assert u.repayable(PP, 0, 0, coll, price, LLTV)[0] == 0 and u.repayable(PP, 5, 5, 0, price, LLTV)[0] == 0


def test_interest_and_min_profit():
    u = load(UNITS[0])
    assert u.with_interest(10 ** 12, 0, 100) == 10 ** 12 and u.with_interest(10 ** 12, 10 ** 9, 31_536_000) == pytest.approx(10 ** 12 * 1.03204, rel=1e-4)
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000 and u.min_profit_for(1, 0) == 1


def test_judge_counts_races():
    u, st, res = load(UNITS[0]), {}, {"fail_kind": {}, "errors": 0}
    p, x, y = u.PRES[0], A(1), A(2)
    st["episodes"] = {p + ":" + x: {"block": 90, "net_usd": 1.5}}
    t = lambda who, blk: {"block": blk, "tx": "0x1", "pre": p, "liquidator": A(9), "user": who, "repaid": 5}      # noqa: E731
    assert u.judge(st, [t(x, 100), t(y, 100), t(A(3), 100)], {p + ":" + x, p + ":" + y}, res) == {"won_race": 1, "lost_race": 1, "unknown": 1}
    assert st["seen_users"][p] == [x, y, A(3)] and st["race_cum"]["won_race"] == 1 and st["liquidators"] == {A(9): 3}


# ---------- anvil ----------

HTTP = requests.Session()      # 接続を使い回す（1 回ごとに開くと、全テストを同時に流したとき PC の一時ポートを使い切る。WinError 10048）


def _rpc(url, m, p):
    j = HTTP.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


ALICE, BOB, CAROL, DEAD = A(0xA11CE), A(0xB0B), A(0xCA401), A(0xDEAD)
MPT = "(address,address,address,address,uint256)"
PPT = "(uint256,uint256,uint256,uint256,uint256,address)"


@pytest.fixture(scope="module")
def chain():
    """偽のチェーン。担保は 8 桁・1 個 60,000（借入の通貨は 6 桁）。1 share = 1 最小単位の借金になるよう、合計を同じ比にする。"""
    u = load(UNITS[0])
    arts = {**solc_json(ROOT / "bots" / UNITS[0] / "contracts" / "test" / "Mocks.sol"), **solc_json(ROOT / "bots" / UNITS[0] / "live" / "Contract.sol")}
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
            h = _rpc(url, "eth_sendTransaction", [{"from": frm, "data": data, "gas": hex(8_000_000), **({"to": to} if to else {})}])
            for _ in range(200):
                r = _rpc(url, "eth_getTransactionReceipt", [h])
                if r:
                    return r
                time.sleep(0.02)
            raise TimeoutError

        def d(name, types=(), args=()):
            r = send(None, "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex())
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, args=(), frm=admin):
            types = sig[sig.index("(") + 1:-1]
            return send(to, "0x" + (u.sel(sig) + encode(types.split(",") if types else [], list(args))).hex(), frm)

        loan, coll, orc, irm, mo, fac, mc = (d(n) for n in ("Token", "Token", "MockOracle", "MockIrm", "MockMorpho", "MockFactory", "MockMulticall"))
        mp = (loan, coll, orc, irm, LLTV)
        pre, rogue = (d("MockPre", ["address", MPT, PPT], [mo, mp, (*PP, orc)]) for _ in range(2))
        good, bad, part = (d("MockCLPool", ["address", "address", "uint256", "uint256"], [coll, loan, r * 10 ** 6, k]) for r, k in ((59_900, 100), (57_000, 100), (60_000, 50)))
        t(fac, "add(address)", [pre])
        t(orc, "set(uint256)", [60_000 * 10 ** 34])
        t(mo, "setMarket(uint128,uint128)", [10 ** 15, 10 ** 21])      # 借金 = shares / 1e6
        for f, x in ((500, good), (3000, bad)):
            t(fac, "setPool(address,address,uint24,address)", [coll, loan, f, x])
        for x in (good, bad, part, mo):
            t(loan, "mint(address,uint256)", [x, 10 ** 15])
        t(coll, "mint(address,uint256)", [mo, 10 ** 12])
        yield {"u": u, "url": url, "arts": arts, "loan": loan, "coll": coll, "orc": orc, "mo": mo, "fac": fac, "mc": mc, "pre": pre, "rogue": rogue, "good": good, "bad": bad,
               "part": part, "admin": admin, "other": other, "send": send, "d": d, "t": t, "id": u.kec(encode([MPT], [mp]))}
    finally:
        p.terminate()


@pytest.fixture()
def env(chain, monkeypatch):
    """毎回、4 人の持ち高を作り直す。ALICE・BOB は 84.5%、CAROL は健全、DEAD は許しが無い。"""
    e, u = chain, chain["u"]
    for k, v in {"RELAY": e["url"], "MORPHO": e["mo"], "FACTORY": e["fac"], "MULTICALL3": e["mc"], "PRES": (e["pre"],), "WETH": A(0x77), "USDC": e["loan"], "USD6": (e["loan"],),
                 "MIDS": (e["loan"],), "WRAP": "", "SLOW": (), "FACTORIES": ((e["fac"], "uint24", (500, 3000)),), "LOOP_SEC": 0}.items():
        monkeypatch.setattr(u, k, v)
    monkeypatch.setattr(u, "native_price", lambda state, now: 1500.0)
    e["t"](e["orc"], "set(uint256)", [60_000 * 10 ** 34])
    for who, ltv, ok in ((ALICE, 0.845, True), (BOB, 0.845, True), (CAROL, 0.80, True), (DEAD, 0.845, False)):
        e["t"](e["mo"], "set(bytes32,address,uint128,uint128,address,bool)", [e["id"], who, int(60_000 * ltv * 10 ** 12), 10 ** 8, e["pre"], ok])
    monkeypatch.setattr(u, "api", lambda q, v: {"marketPositions": {"items": [{"user": {"address": a}} for a in (ALICE, CAROL, DEAD)]}})
    return e


def _bal(e, tok, who):
    return decode(["uint256"], bytes.fromhex(_rpc(e["url"], "eth_call", [{"to": tok, "data": "0x" + (e["u"].S_BALANCE + e["u"].addr_word(who)).hex()}, "latest"])[2:]))[0]


@need_evm
def test_embedded_bytecode_matches_source(chain):
    now = chain["arts"]["PreLiquidator"]["bin-runtime"]
    for n in UNITS:
        assert len(now) > 2000 and load(n).RUNTIME[2:-106] == now[:-106]


@need_evm
def test_contract_as_real_transactions(env):
    e, u = env, env["u"]
    c = e["d"]("PreLiquidator", ["address"] * 3, [e["admin"], e["mo"], e["fac"]])
    route, big = [(e["good"], 0, e["loan"])], 2 ** 255
    go = lambda user, sh, rt, need, pre=e["pre"], frm=e["admin"]: e["send"](c, "0x" + u.run_data(pre, user, sh, rt, need).hex(), frm)["status"]      # noqa: E731
    a0 = _bal(e, e["loan"], e["admin"])
    st = {"markets": {}}
    u.load_markets(st)
    row = u.read_rows(st, [(e["pre"], ALICE)])[0]
    repaid = row["max"] // 10 ** 6
    # 担保は返済の 1.0438 倍を 60,000 で受け取り、59,900 で売る
    want = repaid * (1.0438 * 59_900 / 60_000 - 1)
    assert 4000e6 < repaid < 7000e6
    assert go(ALICE, big, route, int(want * 1.001)) == "0x0"                               # 最低利益に届かない → 取り消し
    assert go(ALICE, big, [(e["bad"], 0, e["loan"])], 0) == "0x0"                           # 安く売る道では返せない
    assert go(ALICE, big, [(e["part"], 0, e["loan"])], 0) == "0x0"                          # 売り残しが出る道は取り消し
    assert go(CAROL, big, route, 0) == "0x0" and go(DEAD, big, route, 0) == "0x0"           # 健全な人・許していない人
    assert go(ALICE, big, route, 0, frm=e["other"]) == "0x0"                                # owner 以外
    assert go(ALICE, big, route, 0, pre=e["rogue"]) == "0x0"                                # 工場が作っていない契約
    assert go(ALICE, big, [], 0) == "0x0" and go(ALICE, big, route * 4, 0) == "0x0" and go(ALICE, 0, route, 0) == "0x0"
    assert _bal(e, e["loan"], e["admin"]) == a0
    assert go(ALICE, big, route, int(want * 0.999)) == "0x1"                                # 上限より大きく頼んでも、その場の上限に切り下げて通る
    got = _bal(e, e["loan"], e["admin"]) - a0
    assert got == pytest.approx(want, rel=1e-4)
    assert _bal(e, e["loan"], c) == 0 and _bal(e, e["coll"], c) == 0                        # 契約に何も残らない
    # 外からの呼び戻しは断る
    assert e["t"](c, "onPreLiquidate(uint256,bytes)", [1, b""])["status"] == "0x0"
    assert e["t"](c, "uniswapV3SwapCallback(int256,int256,bytes)", [1, 0, b""])["status"] == "0x0"
    assert e["t"](e["good"], "poke(address)", [c])["status"] == "0x0"
    e["t"](e["coll"], "mint(address,uint256)", [c, 7])
    assert e["t"](c, "rescue(address,uint256)", [e["coll"], 7], e["other"])["status"] == "0x0" and e["t"](c, "rescue(address,uint256)", [e["coll"], 7])["status"] == "0x1"


@need_evm
def test_off_chain_limit_equals_the_contracts(env):
    e, u = env, env["u"]
    st = {}
    u.load_markets(st)
    for px in (61_000, 60_500, 60_000, 59_000, 58_900):       # 84.5% × 60,000 ÷ 値段：83.1%（健全）〜 86.08%（ふつうの清算の線の先）
        e["t"](e["orc"], "set(uint256)", [px * 10 ** 34])
        row = u.read_rows(st, [(e["pre"], ALICE)])[0]
        data = u.sel("limitOf(address,address)") + encode(["address"] * 2, [e["pre"], ALICE])
        assert u.word_int(u.call(u.DRY_ADDR, data, override=u.override())) == row["max"] and (row["max"] > 0) == (px in (60_500, 60_000, 59_000))


@need_evm
def test_step_finds_one_and_intent_really_works(env):
    e, u, st = env, env["u"], {}
    r = u.step(st)
    json.dumps([r, st])
    assert r["errors"] == 0, r
    assert r["asked"] == 3 and r["watching"] == 2 and r["open_now"] == 1           # 許していない DEAD は見ない。CAROL は健全
    assert r["positive"] == r["sim_positive_step"] == r["sim_positive_now"] == 1 and r["est_net_usd"] > 100
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["user"] == ALICE and c["hops"] == 1
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    pre, user, shares, route, need = decode(["address", "address", "uint256", u.HOP + "[]", "uint256"], data[4:])
    assert data[:4] == u.S_RUN and pre == e["pre"] and user == ALICE and route[0][0] == e["good"] and c["profit_usd"] * 5e5 - 100 <= need < c["profit_usd"] * 1e6
    # 依頼の中身をそのまま送ると、試算どおりの利益が残る
    k = e["d"]("PreLiquidator", ["address"] * 3, [e["admin"], e["mo"], e["fac"]])
    a0 = _bal(e, e["loan"], e["admin"])
    assert e["send"](k, r["intents"][0]["data"])["status"] == "0x1"
    assert (_bal(e, e["loan"], e["admin"]) - a0) / 1e6 == pytest.approx(c["profit_usd"], abs=1e-3)
    st["skip"] = {}
    r2 = u.step(st)                                                                  # 同じ機会は 2 回数えない
    assert r2["errors"] == 0 and r2["positive"] == 0


@need_evm
def test_step_when_unsellable_or_quiet(env, monkeypatch):
    e, u = env, env["u"]
    monkeypatch.setattr(u, "FACTORIES", ((e["fac"], "uint24", (3000,)),))            # 安いプールだけ
    r = u.step({})
    assert r["fail_kind"] == {"sim_revert_swap": 1} and r["positive"] == 0 and "intents" not in r and r["errors"] == 0
    monkeypatch.setattr(u, "FACTORIES", ((e["fac"], "uint24", (100,)),))             # 売り場が無い
    assert u.step({})["fail_kind"] == {"no_route": 1}
    monkeypatch.setattr(u, "api", lambda q, v: (_ for _ in ()).throw(RuntimeError("api: down")))
    r = u.step({"users": {e["pre"]: [CAROL]}})                                       # API が落ちても、前の一覧で見続ける
    assert r["watching"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["positive"] == 0


@need_evm
def test_loop_only_for_people_worth_watching(env, monkeypatch):
    """12-23 17:00：毎回 20 秒くり返していた（ほこりの借金 1 人と、急がない市場のため）。"""
    e, u = env, env["u"]
    monkeypatch.setattr(u, "LOOP_SEC", 0.6)
    monkeypatch.setattr(u, "LOOP_GAP", 0.1)
    put = lambda ltv, coll=10 ** 8: e["t"](e["mo"], "set(bytes32,address,uint128,uint128,address,bool)",      # noqa: E731
                                           [e["id"], ALICE, int(60_000 * ltv * 10 ** 12 * coll / 10 ** 8), coll, e["pre"], True])
    look = lambda: (lambda r: (r["errors"], r["near_n"], r["looks"] > 1))(u.step({}))      # noqa: E731
    put(0.828)
    assert look() == (0, 1, True)                       # 線のすぐ手前の大きい借金：くり返す
    put(0.828, 10 ** 5)
    assert look() == (0, 0, False)                      # 約 50 ドルの借金
    put(0.90)
    assert look() == (0, 0, False)                      # もうふつうの清算の線の先
    put(0.828)
    monkeypatch.setattr(u, "SLOW", (e["pre"],))
    assert look() == (0, 0, False)                      # 急がない市場


def test_users_are_read_in_pages(monkeypatch):
    u, asked = load(UNITS[0]), []

    def api(q, v):
        asked.append(q.split("skip:")[1].split(",")[0])
        n = 1000 if len(asked) == 1 else 3
        return {"marketPositions": {"items": [{"user": {"address": A(len(asked) * 10_000 + i)}} for i in range(n)]}}
    monkeypatch.setattr(u, "api", api)
    monkeypatch.setattr(u, "multicall", lambda calls: [(True, encode(["bool"], [True]))] * len(calls))
    st, res = {"markets": {u.PRES[0]: {"id": "ab"}}}, {"fail_kind": {}, "errors": 0}
    u.refresh_users(st, 1000.0, res)
    assert asked == ["0", "1000"] and st["asked"] == 1003 and len(st["users"][u.PRES[0]]) == 1003 and res["errors"] == 0
    u.refresh_users(st, 1000.0 + u.API_TTL - 1, res)
    assert len(asked) == 2                              # 10 分は聞き直さない


def test_unauthorized_people_are_not_asked_every_time(monkeypatch):
    u, n = load(UNITS[0]), []
    monkeypatch.setattr(u, "api", lambda q, v: {"marketPositions": {"items": [{"user": {"address": A(i)}} for i in range(1, 6)]}})

    def mc(calls):
        n.append(len(calls))
        return [(True, encode(["bool"], [decode(["address"], c[1][4:36])[0] == A(3)])) for c in calls]      # 許しているのは 3 番だけ
    monkeypatch.setattr(u, "multicall", mc)
    st, res, p = {"markets": {u.PRES[0]: {"id": "ab"}}}, {"fail_kind": {}, "errors": 0}, u.PRES[0]
    for t in (0, 601, 1202, 3700):
        u.refresh_users(st, 10_000.0 + t, res)
        assert st["users"][p] == [A(3)]
    assert n == [5, 1, 1, 5] and res["errors"] == 0      # 許していない 4 人は 1 時間に 1 回だけ
