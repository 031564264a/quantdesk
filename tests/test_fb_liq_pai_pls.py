"""fb_liq_pai_pls（PulseChain の PAI の清算）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に Maker 型の契約と PulseX のまね（bots/fb_liq_pai_pls/contracts/test/Mocks.sol）を置き、
共有の実行契約そのもの（live/shared/Executor.sol）に、単位が出した依頼をそのまま流す（anvil・solc が無ければ飛ばす。飛ばしたものは確かめたことにしない）。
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = "fb_liq_pai_pls"
E18, RAY, RAD = 10 ** 18, 10 ** 27, 10 ** 45


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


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

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    d = ROOT / "bots" / NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/pls"
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "chain: pls", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：いいえ", "正直な限界") + u.MODELS:
        assert w in src[:6000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["pls"]
    assert not (d / "live" / "Contract.sol").exists()
    assert u.PROFIT in {k.lower() for k in ai_live.CASH["pls"]}
    assert all(int(c["gem"], 16) < int(u.WPLS, 16) for c in u.ILKS.values()) and int(u.WPLS, 16) < int(u.PAI, 16)      # 池の中の並び


def test_winner_receipt_matches_the_formulas(u):
    """相手の受領書（28309050）の額を、単位の式がそのまま出す。"""
    paid, got_pai = 84327296924155465697825646, 566907073107475639518
    wpls0, pai0 = 607712940622879414200423879 - paid, 3528797895755912637291 + got_pai
    assert abs(u.in_for(got_pai, wpls0, pai0) - paid) < 10 ** 9
    sold, out = 378983895672959967483174, 119403492076400707220418896
    gem0, w0 = 151496746355291607725068542 - sold, 47749966468673455633146831667 + out
    assert abs(u.out_of(sold, gem0, w0) - out) < 10 ** 9
    assert u.reward(566907073107475639517164642583799629077928120006, {"tip": 10 * RAD, "chip": 10 ** 16}) == 15669070731074756395171646425837996290779281200


def test_slices_never_leave_dust(u):
    price, chost = RAY // 500, 113 * RAD
    tab, lot = 1000 * RAD, 600_000 * E18
    for fresh in (True, False):
        c = u.slices(tab, lot, price, chost, 18, fresh)
        assert c and all(tab - a * price >= chost or (fresh and a == tab // price) for a in c)
    assert (tab // price in u.slices(tab, lot, price, chost, 18, True)) and (tab // price not in u.slices(tab, lot, price, chost, 18, False))
    assert u.slices(50 * RAD, lot, price, chost, 18, False) == []               # 残りが小さすぎる競売は、値段が動く間は買わない
    assert all(a % 10 ** 10 == 0 for a in u.slices(tab, lot, price, chost, 8, True))      # 8 桁の担保は出入口の桁にそろえる
    small = u.slices(1000 * RAD, 1000 * E18, price, chost, 18, True)
    assert small[-1] == 1000 * E18                                             # 担保が先に尽きる競売は全部買える


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


def test_scan_keeps_place_when_logs_fail(u, monkeypatch):
    st = {"urns": {n: [] for n in u.ILKS}, "fwd": u.SCAN_FROM, "back": u.GAP[1]}
    res = {"fail_kind": {}, "errors": 0}
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(u.RpcError("no capacity")))
    u.scan(st, u.SCAN_FROM + 10, res)
    assert st["fwd"] == u.SCAN_FROM and st["back"] == u.GAP[1] and res["fail_kind"]["rpc_range"] == 2
    log = {"topics": [u.T_FROB, "0x" + u.ilk32("HEX-A").hex(), "0x" + "0" * 24 + A(7)[2:]]}
    monkeypatch.setattr(u, "rpc", lambda *a, **k: [log])
    u.scan(st, u.SCAN_FROM + 10, res)
    assert st["fwd"] == u.SCAN_FROM + 10 and st["back"] == u.GAP[1] - u.CHUNK and st["urns"]["HEX-A"] == [A(7)]


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def arts():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    a = solc_json(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
    a["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    return a


BIG, SMALL, HEXU = A(0xB1), A(0xB2), A(0xB3)


@pytest.fixture
def env(u, arts, monkeypatch):
    """pDAI 0.0015 ドル・HEX 0.0012 ドル。BIG：pDAI 200 万枚で 1,500 PAI（使用率 75%）、SMALL：40 万枚で 200 PAI、HEXU：HEX 150 万枚で 900 PAI（75%）。
    PAI の池では 1 PAI ＝ 150,000 WPLS（0.77 ドル）、担保の池は係の値段どおり。"""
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
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d, ok=True):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(12_000_000), **d}])
        for _ in range(200):
            r = _rpc(url, "eth_getTransactionReceipt", [h])
            if r:
                break
            time.sleep(0.02)
        assert (r["status"] == "0x1") is ok
        return r

    def t(to, sig, *args):
        return tx({"to": to, "data": "0x" + u.cd(sig, *args).hex()})

    def view(to, sig, *args):
        return int(_rpc(url, "eth_call", [{"to": to, "data": "0x" + u.cd(sig, *args).hex()}, "latest"])[:66], 16)

    def put(name, at):
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])

    pips = {"pDAI-A": A(0xC1), "HEX-A": A(0xC2), "eHEX-A": A(0xC3)}
    val = {"pDAI-A": 15 * 10 ** 14, "HEX-A": 12 * 10 ** 14, "eHEX-A": 4 * 10 ** 14}
    f0, r0 = u.FACTORIES[0]
    for n, at in (("Multicall", u.MULTICALL3), ("Vat", u.VAT), ("Dog", u.DOG), ("Spotter", u.SPOT), ("Token", u.PAI), ("Token", u.WPLS), ("PaiJoin", u.PAI_JOIN), ("Pair", u.PAI_PAIR),
                  ("Pip", u.PLS_PIP), ("Factory", f0), ("Factory", u.FACTORIES[1][0]), ("Router", r0)):
        put(n, at)
    t(u.PLS_PIP, "set(uint256)", 5 * 10 ** 12)                                  # 1 WPLS ＝ 0.000005 ドル
    t(u.SPOT, "init(address)", u.VAT)
    t(u.DOG, "init(address,uint256)", u.VAT, 10 ** 6 * RAD)
    t(u.PAI_JOIN, "init(address,address)", u.VAT, u.PAI)
    t(u.WPLS, "mint(address,uint256)", u.PAI_PAIR, 600_000_000 * E18)
    t(u.PAI, "mint(address,uint256)", u.PAI_PAIR, 4_000 * E18)
    t(u.PAI_PAIR, "init(address,address)", u.WPLS, u.PAI)
    t(r0, "init(address)", f0)
    for k, (n, c) in enumerate(u.ILKS.items()):
        i, unit = u.ilk32(n), 10 ** c["dec"]
        pair = A(0xD1 + k)
        for name, at in (("Clip", c["clip"]), ("GemJoin", c["join"]), ("Token", c["gem"]), ("Pip", pips[n]), ("Pair", pair)):
            put(name, at)
        t(pips[n], "set(uint256)", val[n])
        t(u.SPOT, "set(bytes32,address,uint256)", i, pips[n], 15 * RAY // 10)
        t(u.VAT, "setIlk(bytes32,uint256,uint256,uint256)", i, RAY, 0, 100 * RAD)
        t(u.SPOT, "poke(bytes32)", i)
        t(u.DOG, "set(bytes32,address,uint256,uint256)", i, c["clip"], 113 * 10 ** 16, 2_500 * RAD)
        t(c["clip"], "init(bytes32,address,address,address)", i, u.VAT, u.DOG, u.SPOT)
        t(c["clip"], "file(uint256,uint256,uint256,uint256,uint256)", 10 * RAD, 10 ** 16, RAY, 10_800, 113 * RAD)
        t(c["join"], "init(address,address,bytes32,uint256)", u.VAT, c["gem"], i, c["dec"])
        t(c["gem"], "mint(address,uint256)", c["join"], 10 ** 9 * unit)
        t(c["gem"], "mint(address,uint256)", pair, 200_000_000 * unit)
        t(u.WPLS, "mint(address,uint256)", pair, 200_000_000 * val[n] // (5 * 10 ** 12) * E18)
        t(pair, "init(address,address)", c["gem"], u.WPLS)
        t(f0, "set(address,address,address)", c["gem"], u.WPLS, pair)
    for n, who, ink, art in (("pDAI-A", BIG, 2_000_000, 1_500), ("pDAI-A", SMALL, 400_000, 200), ("HEX-A", HEXU, 1_500_000, 900)):
        t(u.VAT, "open(bytes32,address,uint256,uint256)", u.ilk32(n), who, ink * E18, art * E18)
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    u.RUNNER_CTX = {"executors": {"pls": ex}}
    monkeypatch.setattr(u, "RELAY", url)
    monkeypatch.setattr(u, "SEED", {"pDAI-A": (BIG, SMALL), "HEX-A": (HEXU,)})
    monkeypatch.setattr(u, "SCAN_FROM", 10 ** 9)
    monkeypatch.setattr(u, "GAP", (0, 0))

    def bal(tok, who):
        return view(tok, "balanceOf(address)", who)

    def clean():
        """契約に何も残らず、Vat の許可も外れている。Vat の中の PAI の残りは 1 枚の 1 億分の 1 未満。"""
        for tok in (u.PAI, u.WPLS) + tuple(c["gem"] for c in u.ILKS.values()):
            assert bal(tok, ex) == 0
            assert tok == u.WPLS or bal(tok, me) == 0
        for c in u.ILKS.values():
            assert view(u.VAT, "can(address,address)", ex, c["clip"]) == 0
        assert view(u.VAT, "dai(address)", ex) < RAD // 10 ** 8
        for n in u.ILKS:
            assert view(u.VAT, "gem(bytes32,address)", u.ilk32(n), ex) == 0

    yield {"u": u, "url": url, "t": t, "tx": tx, "view": view, "bal": bal, "me": me, "ex": ex, "pips": pips, "val": val, "clean": clean}
    p.terminate()


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, arts):
    now, got = arts["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_healthy_no_intent_but_rehearsal_passes(env):
    """割れていない間：依頼なし・成績に数えない。割れる線だけ仮に動かした予行は通り、額は手元の計算どおり。"""
    u = env["u"]
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and "intents" not in r and r["positive"] == 0 and r["auctions"] == 0, r
    assert r["seen_debt_pct"] == 100.0 and r["nearest"][0]["drop_pct"] == 25.0 and r["n_urns"] == 3
    reh = r["rehearsal"]
    assert reh["result"] == "sim_ok" and reh["urn"] == BIG and reh["profit_pls"] == reh["est_pls"] > 1_000_000 and 300_000 < reh["gas"] < 3_000_000, reh
    assert u.step(st)["rehearsal"]["t"] == reh["t"]                            # 予行は 30 分に 1 回
    env["clean"]()


@need_evm
@pytest.mark.parametrize("ilk,who", [("pDAI-A", BIG), ("HEX-A", HEXU)])
def test_broken_urn_from_step_to_receipt(env, ilk, who):
    """係の値段が 3 割下がる（Vat にはまだ写されていない）→ poke・bark・買い取りを 1 取引で → 見込みどおりの WPLS が owner に届き、何も残らない。18 桁と 8 桁の担保の両方。"""
    u = env["u"]
    st = {}
    u.step(st)
    env["t"](env["pips"][ilk], "set(uint256)", env["val"][ilk] * 7 // 10)
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 1 and r["sim_positive_step"] == 1 and len(r["intents"]) == 1, r
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["kind"] == "bark" and c["profit_pls"] == c["est_pls"] and c["gas_guess"] == 0 and c["net_usd"] > 1
    again = u.step(st)
    assert "intents" not in again and again["sim_positive_step"] == 0 and again["opportunities"] == 0 and again["sim_positive_now"] == 1
    before, art = env["bal"](u.WPLS, env["me"]), env["view"](u.VAT, "ilks(bytes32)", u.ilk32(ilk))
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert (env["bal"](u.WPLS, env["me"]) - before) // E18 == c["profit_pls"]
    assert env["view"](u.VAT, "ilks(bytes32)", u.ilk32(ilk)) < art and env["view"](u.ILKS[ilk]["clip"], "kicks()") == 1
    env["clean"]()
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]}, ok=False)      # 2 回目は番号も借金も違うので取り消し
    env["clean"]()
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}, r


@need_evm
def test_auction_started_by_someone_else(env):
    """他人が始めた競売：少しずつ買う（残りを端数にしない）。3 時間の後は redo でやり直してから買い、報酬も受け取る。"""
    u = env["u"]
    st = {}
    u.step(st)
    n = "pDAI-A"
    env["t"](env["pips"][n], "set(uint256)", env["val"][n] * 7 // 10)
    env["t"](u.SPOT, "poke(bytes32)", u.ilk32(n))
    env["t"](u.DOG, "bark(bytes32,address,address)", u.ilk32(n), BIG, A(0xEE))
    r = u.step(st)
    assert r["auctions"] == 1 and r["race_cum"]["lost_race"] == 1 and r["fail_kind"].get("race_lost") == 1, r
    jobs = {c["kind"] for c in r["candidates"]}
    assert "take" in jobs and any(c.get("result") == "sim_ok" for c in r["candidates"] if c["kind"] == "take"), r
    before = env["bal"](u.WPLS, env["me"])
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](u.WPLS, env["me"]) > before
    for tok in (u.PAI, u.WPLS, u.ILKS[n]["gem"]):
        assert env["bal"](tok, env["ex"]) == 0
    _rpc(env["url"], "evm_increaseTime", [10_900])
    _rpc(env["url"], "evm_mine", [])
    ms, pai, _ = u.read_market(st)
    redo = [j for j in u.jobs_for(n, ms[n], pai) if j["kind"] == "redo"]
    assert len(redo) == 1 and u.simulate(redo[0]) == redo[0]["est"]
    dai0 = env["view"](u.VAT, "dai(address)", env["ex"])
    env["tx"]({"to": env["ex"], "data": "0x" + u.run_data(redo[0], 1, env["ex"]).hex()})
    assert env["view"](u.VAT, "dai(address)", env["ex"]) - dai0 < RAD // 10 ** 8 and env["view"](u.VAT, "can(address,address)", env["ex"], u.ILKS[n]["clip"]) == 0


@need_evm
def test_reverts_when_profit_falls_short(env):
    """依頼を出した後に担保の池が悪くなる → minProfit に届かず全部取り消し（清算も起きない）。値段が戻っていれば bark も断られる。"""
    u = env["u"]
    st = {}
    u.step(st)
    n = "pDAI-A"
    env["t"](env["pips"][n], "set(uint256)", env["val"][n] * 7 // 10)
    data = u.step(st)["intents"][0]["data"]
    before = env["bal"](u.WPLS, env["me"])
    snap = _rpc(env["url"], "evm_snapshot", [])
    env["t"](u.ILKS[n]["gem"], "mint(address,uint256)", A(0xD1), 400_000_000 * E18)
    env["t"](A(0xD1), "sync()")
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    assert env["bal"](u.WPLS, env["me"]) == before and env["view"](u.ILKS[n]["clip"], "kicks()") == 0
    env["clean"]()
    _rpc(env["url"], "evm_revert", [snap])
    env["t"](env["pips"][n], "set(uint256)", env["val"][n])
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    env["clean"]()
