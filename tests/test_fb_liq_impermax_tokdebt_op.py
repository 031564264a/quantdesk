"""bots/fb_liq_impermax_tokdebt_op のテスト（tests/test_fb_liq_impermax_tokdebt_base.py を写し、池・借りる先を Optimism のものに替えた）。

前半はネットワークなし。後半は anvil に LP 担保の貸し借りのまね（contracts/test/Mocks.sol）と、本番用の契約（live/Contract.sol）を置き、
単位が作る calldata を流す。anvil・solc が無い時は飛ばす（飛ばした回は、確かめたことにしない）。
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
from eth_abi import encode

UNIT = "fb_liq_impermax_tokdebt_op"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
CONTRACT = "TarotTokenDebtLiquidator"


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    return load()


def A(n):
    return "0x%040x" % n


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u, monkeypatch):
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.NAME == UNIT and u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", u.EARNER, u.EVIDENCE_TX):
        assert w in src[:4000]
    assert u.EARNER in man and u.EVIDENCE_TX in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == [u.CHAIN] and "shared" not in cfg
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert "payable" not in ai_live.strip_comments(sol)
    # 静的検査：呼び返しの名前 tarotBorrow が送る係の一覧に入るまでは、その 1 件だけが出る。入れば 0 件
    assert set(ai_live.static_check(sol, cfg["entry"])) <= {"tarotBorrow を owner 以外が呼べる"}
    monkeypatch.setattr(ai_live, "CALLBACKS", set(ai_live.CALLBACKS) | {"tarotBorrow"})
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert u.sel("tarotBorrow(address,address,uint256,bytes)").hex() == "6d29e7fc"       # Optimism の貸し出し口 10 個の eth_getCode にある selector
    cash = {k.lower() for k in ai_live.CASH[u.CHAIN]}
    for m in u.MARKETS:          # 利益の通貨は、送る係が換金できるお金と認めるものだけ
        assert m[5 + m[10]] in u.CASH and m[5 + m[10]] in cash and len(m) == 15 and m[12] >= m[13] > E18
    assert not (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8").count('"' + UNIT + '"')   # 作った役は載せない
    assert "from bots" not in src and "import quantdesk" not in src and "/live/" not in src


def test_markets_are_a_copy_of_the_cash_side_unit(u):
    """池の表は今の単位（fb_liq_impermax_op）の写し。読み比べるだけ（import はしない）。"""
    spec = importlib.util.spec_from_file_location("op_unit", ROOT / "bots" / "fb_liq_impermax_op" / "unit.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    assert u.MARKETS == b.MARKETS and u.SEEDS == b.SEEDS


def test_only_the_token_side_and_never_the_same_pool(u):
    assert u.CHAIN == "optimism" and u.CASH_LIKE == ()
    sides = {m[14] + m[0][:6]: u.tok_side(i) for i, m in enumerate(u.MARKETS)}
    assert sides["USDC/VELO0x5541"] == 1 and sides["TAROT/USDC0x8900"] == 0 and sides["USDC/TAROT0xccb5"] == 1 and sides["WETH/OP0xec6e"] == 1
    assert sides["WETH/USDC0xccb6"] is None                                           # 両側が現金（WETH・USDC.e）の池は見ない
    # 借りる先が無い通貨：EXTRA・SONNE・古い TAROT（0x375488f0…。名前は TAROT/USDC）・BLU・OPP
    assert u.no_source() == ["EXTRA/USDC", "SONNE/USDC", "TAROT/USDC", "USDC/BLU", "WETH/OPP"]
    own = {m[1 + s]: i for i, m in enumerate(u.MARKETS) for s in (0, 1)}
    velo, tarot, op = "0x9560e827af36c94d2ac33a39bce1fe78631088db", "0x1f514a61bcde34f94bc39731235690ab9da737f7", "0x4200000000000000000000000000000000000042"
    assert set(u.SOURCES) == {velo, tarot, op}
    for tok, bs in u.SOURCES.items():
        assert len(set(bs)) == len(bs) >= 3 and all(b == b.lower() and len(b) == 42 for b in bs)
        for b in bs:                          # 表にある口は、その通貨の側の口であること
            if b in own:
                m = u.MARKETS[own[b]]
                assert m[5 + (b == m[2])] == tok
    # 借金のある池それぞれに、自分の池でない借りる先が 1 つはある
    full = {t: [(E18 * (9 - n), 10 ** 14, b) for n, b in enumerate(bs)] for t, bs in u.SOURCES.items()}
    for i, m in enumerate(u.MARKETS):
        t = m[6 - m[10]]
        if u.tok_side(i) is None or t not in u.SOURCES:
            assert u.pick_source(i, full) is None
            continue
        got = u.pick_source(i, full)
        assert got and got[2] not in (m[1], m[2])
    i = next(k for k, m in enumerate(u.MARKETS) if m[0].startswith("0x5541"))            # USDC.e/VELO（借金 12,322 VELO）
    assert u.SOURCES[velo][0] == "0xdeaec1c1766de8bc6f0d04a464c5d914d6a2b96c" and u.SOURCES[velo][0] not in own
    # 自分の池の口がいちばん現金を持っていても、選ばない
    srcs = {velo: sorted([(9 * E18, 10 ** 14, u.MARKETS[i][2]), (5 * E18, 10 ** 14, u.SOURCES[velo][0])], reverse=True)}
    assert u.pick_source(i, srcs) == (5 * E18, 10 ** 14, u.SOURCES[velo][0])
    assert u.pick_source(i, {velo: [(9 * E18, 10 ** 14, u.MARKETS[i][2])]}) is None and u.pick_source(i, {}) is None
    # TAROT の池どうしは、互いの口から借りられる（自分の池の口は外れる）
    j = next(k for k, m in enumerate(u.MARKETS) if m[0].startswith("0x8900"))
    k = next(k for k, m in enumerate(u.MARKETS) if m[0].startswith("0xccb5"))
    got = u.pick_source(j, {tarot: [(3 * E18, 10 ** 14, u.MARKETS[j][1]), (2 * E18, 10 ** 14, u.MARKETS[k][2])]})
    assert got == (2 * E18, 10 ** 14, u.MARKETS[k][2])


def test_model_buys_only_the_shortfall(u, monkeypatch):
    mk = (A(1), A(2), A(3), A(4), A(5), A(6), A(7), 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X")
    monkeypatch.setattr(u, "MARKETS", (mk,))
    monkeypatch.setattr(u, "CASH", {A(6): 18})
    monkeypatch.setattr(u, "WETH", A(6))
    k = {"r": (50 * E18, 50_000 * E18), "p": (E18 // 2, E18 // 2000), "vxr": 2 * E18, "ts": 100 * E18, "fee": 30, "xr": 3 * E18 // 2,
         "rate": (0, 0), "acc": (0, 0)}
    g, pay = u.model(0, k, 2_000 * E18, 10 ** 14)
    # LP 2.08 個 → WETH 1.04 ＋ X 1,040。足りない X 約 960 だけを買う（全部を買う形なら 2.0 WETH 以上払う）
    assert 0.95 * E18 < pay < 1.0 * E18 and 0.04 * E18 < g < 0.08 * E18
    assert u.model(0, k, 60_000 * E18, 10 ** 14) == (None, 0)                      # 組より大きい
    acc = (6 * E18, 0, 12_000 * E18)
    top = u.choices(0, k, acc, 0, 10 ** 30, 10 ** 14)[0]
    assert top[0] > 0 and 0 < top[1] <= 12_000 * E18
    assert all(c[1] <= 500 * E18 for c in u.choices(0, k, acc, 0, 500 * E18, 10 ** 14))       # 借りる先の現金より多くは返さない
    row = {"profit_raw": 10 ** 16, "gas_usd": 0.2}
    assert u.min_profit_for(0, row, 2000.0) == 5 * 10 ** 15                              # 半分（ガス代の 1.5 倍＝0.00015 より大きい）
    assert u.min_profit_for(0, {"profit_raw": 10 ** 14, "gas_usd": 0.2}, 2000.0) == 10 ** 14    # 見込みは超えない


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r
    json.dumps(r)


def _look_env(u, monkeypatch, acc, srcs, sim):
    mk = (A(1), A(2), A(3), A(4), A(5), A(6), A(7), 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X")
    k = {"r": (50 * E18, 50_000 * E18), "p": (E18 // 2, E18 // 2000), "vxr": 2 * E18, "ts": 100 * E18, "fee": 30, "xr": 3 * E18 // 2,
         "rate": (0, 0), "acc": (0, 0), "cs": 100 * E18}
    monkeypatch.setattr(u, "MARKETS", (mk,))
    monkeypatch.setattr(u, "CASH", {A(6): 18})
    monkeypatch.setattr(u, "WETH", A(6))
    monkeypatch.setattr(u, "markets", lambda idx, block="latest": ({0: k}, 1000, 2000.0))
    monkeypatch.setattr(u, "accounts", lambda rows, block="latest": [acc for _ in rows])
    monkeypatch.setattr(u, "sources", lambda tokens, block="latest": srcs)
    monkeypatch.setattr(u, "simulate", sim)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 7))


def test_look_emits_one_intent_for_token_debt_and_none_for_cash_debt(u, monkeypatch):
    calls = []

    def sim(i, user, repay, cash_in, src, eth, gas_price, block="latest", at=None):
        calls.append((repay, cash_in, src[2]))
        return {"pool": "WETH/X", "user": user, "side": 1, "repay": repay, "fee": 7, "pay": cash_in, "source": src[2], "profit_raw": 2 * 10 ** 15,
                "profit_usd": 4.0, "gas": 10 ** 6, "gas_usd": 0.02, "net_usd": 3.98}, None
    _look_env(u, monkeypatch, (6 * E18, 0, 12_000 * E18), {A(7): [(10 ** 24, 10 ** 14, A(0x50))]}, sim)
    st, res = {}, {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    low = u.look(st, res, [(0, A(0xB0))], 100, True)
    assert low < 1 and res["opportunities"] == 1 and res["positive"] == 1 and res["est_net_usd"] == 3.98 and len(res["intents"]) == 1
    rep, cin, src = calls[0]
    assert src == A(0x50) and cin > 0
    want = u.liq_data(0, A(0xB0), rep, 7, cin, A(0x50), max(10 ** 15, int(0.02 * 1.5 / 2000.0 * E18) + 1))
    assert res["intents"][0]["data"] == "0x" + want.hex() and res["intents"][0]["chain"] == "optimism"
    assert want[:4] == u.S_LIQUIDATE
    # 同じ機会が続いている間は、数え直さない・すぐには出し直さない
    res2 = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    u.look(st, res2, [(0, A(0xB0))], 101, False)
    assert res2["positive"] == 0 and "intents" not in res2 and res2["sim_positive_now"] == 1
    # 現金の側だけの借金（今の単位の仕事）は、機会に数えない・試算しない
    calls.clear()
    _look_env(u, monkeypatch, (6 * E18, 12 * E18, 0), {A(7): [(10 ** 24, 10 ** 14, A(0x50))]}, sim)
    res3 = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    assert u.look({}, res3, [(0, A(0xB0))], 100, True) == 9
    assert res3["opportunities"] == 0 and "intents" not in res3 and calls == [] and res3["fail_kind"] == {"no_opportunity": 1}


def test_no_source_means_no_simulation(u, monkeypatch):
    def sim(*a, **k):
        raise AssertionError("借りる先が無いのに試算した")
    _look_env(u, monkeypatch, (6 * E18, 0, 12_000 * E18), {}, sim)
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    u.look({}, res, [(0, A(0xB0))], 100, True)
    assert res["fail_kind"] == {"no_route": 1} and "intents" not in res and res["positive"] == 0


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"]))
    return j["result"]


def _receipt(url, h):
    for _ in range(200):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
    arts[CONTRACT] = solc_json(UNITDIR / "live" / "Contract.sol")[CONTRACT]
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
    yield url, arts
    p.terminate()


@pytest.fixture
def env(u, chain, monkeypatch):
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]
    sel = u.sel

    def tx(d):
        r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(8_000_000), **d}]))
        assert r["status"] == "0x1"
        return r

    def d(name, types=(), args=()):
        return tx({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(to, sig, types=(), args=()):
        return tx({"to": to, "data": "0x" + (sel(sig) + encode(list(types), list(args))).hex()})

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + (sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    w, x = d("Token"), d("Token")
    pair = d("MockPair", ["address", "address"], [w, x])
    fac, feed, mc = d("MockFactory"), d("MockFeed"), d("MockMulti")
    vault = d("MockVault", ["address", "uint256"], [pair, 2 * E18])          # 持ち分 1 ＝ LP 2
    coll = d("MockCollateral", ["address", "uint256"], [vault, 3 * E18 // 2])      # 担保 1 ＝ 持ち分 1.5
    b0, b1 = (d("MockBorrowable", ["address", "address", "uint256"], [tok, coll, 0]) for tok in (w, x))
    other = d("MockCollateral", ["address", "uint256"], [vault, E18])
    src = d("MockBorrowable", ["address", "address", "uint256"], [x, other, 0])     # 別の池の、同じ通貨 X の貸し出し口
    mint = lambda tok, to, a: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, a])  # noqa: E731
    mint(x, src, 100_000 * E18)
    t(src, "sync()")
    mint(w, pair, 50 * E18)
    mint(x, pair, 50_000 * E18)
    t(pair, "sync()")
    mint(pair, vault, 40 * E18)
    mint(pair, A(0xDEAD), 60 * E18)
    mint(vault, coll, 20 * E18)
    # LP 1 個 ＝ WETH 1 個分（50×2÷100）。持ち分 1 個 ＝ WETH 2 個分 → WETH 1 個 ＝ 持ち分 0.5、X 1 個 ＝ 0.0005
    t(coll, "set(uint256,uint256,address,address)", ["uint256", "uint256", "address", "address"], [E18 // 2, E18 // 2000, b0, b1])
    mk = (coll, b0, b1, vault, pair, w, x, 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X")
    for k, v in (("RELAY", url), ("MULTICALL3", mc), ("FACTORY", fac), ("FEED", feed), ("WETH", w), ("CASH", {w: 18}), ("MARKETS", (mk,)), ("SOURCES", {x: (b1, src)})):
        monkeypatch.setattr(u, k, v)
    return {"u": u, "url": url, "arts": arts, "d": d, "t": t, "mint": mint, "bal": bal, "me": me, "w": w, "x": x, "coll": coll, "b": (b0, b1),
            "pair": pair, "vault": vault, "src": src}


def borrower(env, n, col, d0, d1):
    who = A(0xB000 + n)
    env["mint"](env["coll"], who, col)
    for b, a in zip(env["b"], (d0, d1)):
        env["t"](b, "setDebt(address,uint256)", ["address", "uint256"], [who, a])
    return who


def _fails(env, tx):
    with pytest.raises(RuntimeError) as e:
        _rpc(env["url"], "eth_call", [{"gas": hex(5_000_000), **tx}, "latest"])
    return str(e.value)


@need_evm
def test_embedded_runtime_is_the_contract(u, chain):
    """埋め込んだバイトコード＝ live/Contract.sol を今コンパイルしたもの（末尾のメタデータは除く）。"""
    now = chain[1][CONTRACT]["bin-runtime"]
    assert len(now) > 4000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_simulated_profit_is_what_the_owner_really_gets(env):
    """試算の儲け（NoProfit の額）＝ 本当に置いた契約で流した時に owner の現金が増える額。契約には何も残らない。最低利益に 1 足りなければ取り消し。"""
    u = env["u"]
    who = borrower(env, 1, 6 * E18, 0, 12_000 * E18)                      # 持ち分 9 個 < 6 × 1.527 ＝ 9.16
    srcs = u.sources([env["x"]])
    assert srcs[env["x"]][0][2] == env["src"] and srcs[env["x"]][0][:2] == (100_000 * E18, 10 ** 14)
    s = u.pick_source(0, srcs)
    assert s[2] == env["src"]                                             # 自分の池の口 b1 は選ばない
    k = {"r": (50 * E18, 50_000 * E18), "p": (E18 // 2, E18 // 2000), "vxr": 2 * E18, "ts": 100 * E18, "fee": 30}
    rep = 2_000 * E18
    g, pay = u.model(0, k, rep, s[1])
    row, why = u.simulate(0, who, rep, pay, s, 1566.0, 10 ** 7)
    assert why is None and row["profit_raw"] > 0 and "gas_guess" not in row and row["gas"] > 150_000
    assert abs(g - row["profit_raw"]) < row["profit_raw"] // 10               # 見込みの式は試算と 1 割以内で合う
    row_all, _ = u.simulate(0, who, rep, 0, s, 1566.0, 10 ** 7)           # 現金を全部使って買い、余りを売り戻す形（相手と同じ）
    assert 0 < row_all["profit_raw"] < row["profit_raw"]                      # 足りない分だけ買う方が残る
    ex = env["d"](CONTRACT, ["address"], [env["me"]])
    before = env["bal"](env["w"], env["me"])
    data = lambda low: "0x" + u.liq_data(0, who, rep, row["fee"], pay, s[2], low).hex()  # noqa: E731
    assert u.E_NOPROFIT.hex() in _fails(env, {"from": env["me"], "to": ex, "data": data(row["profit_raw"] + 1)})
    assert u.E_NOPROFIT.hex() in _fails(env, {"from": env["me"], "to": ex, "data": data(0)})       # 最低利益 0 は受けない
    r = _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": env["me"], "to": ex, "gas": hex(5_000_000), "data": data(row["profit_raw"])}]))
    assert r["status"] == "0x1"
    assert env["bal"](env["w"], env["me"]) - before == row["profit_raw"]
    for tok in (env["w"], env["x"], env["coll"], env["vault"], env["pair"]):
        assert env["bal"](tok, ex) == 0
    assert env["bal"](env["x"], env["src"]) == 100_000 * E18 + row["fee"]     # 借りた先には手数料つきで戻っている


@need_evm
def test_refusals(env):
    """健全な借り手・owner 以外・自分が始めていない呼び返し・現金が足りない買い、はどれも取り消し。"""
    u = env["u"]
    s = u.pick_source(0, u.sources([env["x"]]))
    ok = borrower(env, 7, 8 * E18, 0, 12_000 * E18)                       # 持ち分 12 個 ＞ 9.16
    row, why = u.simulate(0, ok, 2_000 * E18, 0, s, 1566.0, 10 ** 7)
    assert row is None and why.startswith("sim_revert_protocol")
    bad = borrower(env, 8, 6 * E18, 0, 12_000 * E18)
    ex = env["d"](CONTRACT, ["address"], [env["me"]])
    data = "0x" + u.liq_data(0, bad, 2_000 * E18, 2 * E18, 0, s[2], 1).hex()
    _rpc(env["url"], "eth_call", [{"from": env["me"], "to": ex, "data": data, "gas": hex(5_000_000)}, "latest"])      # owner なら通る
    not_owner = u.sel("NotOwner()").hex()
    assert not_owner in _fails(env, {"from": A(0x1234), "to": ex, "data": data})
    assert not_owner in _fails(env, {"from": A(0x1234), "to": ex, "data": "0x" + (u.sel("sweep(address)") + encode(["address"], [env["w"]])).hex()})
    # 呼び返しを直接呼ぶ
    job = (s[2], env["b"][1], env["b"][0], env["coll"], env["vault"], env["pair"], env["x"], env["w"], bad, 2_000 * E18, 2 * E18, 0)
    cb = u.sel("tarotBorrow(address,address,uint256,bytes)") + encode(["address", "address", "uint256", "bytes"], [ex, ex, 2_000 * E18, encode([u.JOB], [job])])
    bad_cb = u.sel("BadCallback()").hex()
    assert bad_cb in _fails(env, {"from": env["me"], "to": ex, "data": "0x" + cb.hex()})
    assert bad_cb in _fails(env, {"from": s[2], "to": ex, "data": "0x" + cb.hex()})             # 貸し出し口からでも、自分が borrow を始めていなければ断る
    # 他人が貸し出し口の borrow を、受け取り手＝この契約 で呼ぶ
    third = u.sel("borrow(address,address,uint256,bytes)") + encode(["address", "address", "uint256", "bytes"], [A(0x1234), ex, 2_000 * E18, encode([u.JOB], [job])])
    assert bad_cb in _fails(env, {"from": A(0x1234), "to": s[2], "data": "0x" + third.hex()})
    # 買う現金が足りない → 借りた先に返せず取り消し（何も動かない）
    short = "0x" + u.liq_data(0, bad, 2_000 * E18, 2 * E18, E18 // 2, s[2], 1).hex()
    assert u.sel("TransferFailed(address)").hex() in _fails(env, {"from": env["me"], "to": ex, "data": short})
    row2, why2 = u.simulate(0, bad, 2_000 * E18, E18 // 2, s, 1566.0, 10 ** 7)
    assert row2 is None and why2 == "sim_revert_protocol"


@need_evm
def test_best_of_falls_back_to_all_cash_and_step_reads_the_mock_chain(env):
    """best_of は本物の試算で案を選ぶ。借りる先の現金より多くは返さない。"""
    u = env["u"]
    who = borrower(env, 9, 6 * E18, 0, 12_000 * E18)
    s = u.pick_source(0, u.sources([env["x"]]))
    k = {"r": (50 * E18, 50_000 * E18), "p": (E18 // 2, E18 // 2000), "vxr": 2 * E18, "ts": 100 * E18, "fee": 30, "xr": 3 * E18 // 2, "rate": (0, 0), "acc": (0, 0)}
    acc = (6 * E18, 0, 12_000 * E18)
    best, why = u.best_of(0, k, who, acc, 0, 1566.0, 10 ** 7, s)
    assert best and best["profit_raw"] > 0 and best["net_usd"] > 0 and best["source"] == env["src"]
    small, _ = u.best_of(0, k, who, acc, 0, 1566.0, 10 ** 7, (300 * E18, s[1], s[2]))
    assert small and small["repay"] <= 300 * E18
