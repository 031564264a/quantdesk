"""bots/fb_liq_aave4_split_avax（担保を分けて売る版）のテスト。前半はネットワークなし。後半は anvil に偽の Spoke・貸し手・量で値段が下がる池 3 種と、
本物の共有の実行契約（live/shared/Executor.sol）を置き、分けた方が多く残ること・最低利益に届かなければ全部取り消すこと・何も残らないことを確かめる。"""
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

UNIT = "fb_liq_aave4_split_avax"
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
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and "8545/live" not in src and "8545/paper/avalanche" in src
    m = yaml.safe_load((UNITDIR / "manifest.yaml").read_text(encoding="utf-8"))
    assert m["name"] == UNIT == u.NAME and m["interval_sec"] == u.INTERVAL_SEC and m["enabled"] is u.ENABLED
    if not u.ENABLED:                    # 止めて置いてある間は、本番の設定も置かない
        assert not (UNITDIR / "live").exists()


def test_the_watching_part_is_the_same_as_the_live_unit():
    begin, end = "# ===== 共通の直し 2026-12-25 ここから", "# ===== 共通の直し 2026-12-25 ここまで ====="
    a, b = ((ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8") for n in (UNIT, "fb_liq_aave4_avax"))
    assert a[a.index(begin):a.index(end)] == b[b.index(begin):b.index(end)]


def test_best_mix_splits_only_when_it_pays():
    deep, thin = [i * 100 - i * i * 0.4 for i in range(u.GRID + 1)], [i * 100 - i * i * 0.8 for i in range(u.GRID + 1)]
    one, two = u.best_mix([("deep", deep, 0), ("thin", thin, 0)], 1), u.best_mix([("deep", deep, 0), ("thin", thin, 0)], 2)
    assert one[100][1] == [("deep", 1.0)] and two[100][0] > one[100][0]
    share = dict(two[100][1])
    assert share["deep"] == pytest.approx(2 / 3, abs=0.02) and sum(share.values()) == pytest.approx(1)      # 下がり方が 2 倍なら量は半分
    assert u.best_mix([("deep", deep, 0), ("thin", thin, 10 ** 6)], 2)[100][1] == [("deep", 1.0)]            # 1 か所ふやす費用に見合わなければ分けない
    assert u.best_mix([("a", [0] * 101, 0)], 2)[100][1] == []


def test_curve_ignores_amounts_a_pool_cannot_take():
    outs = [100, 200, 300] + [0] * (len(u.POINTS) - 3)
    c = u.curve(outs)
    assert len(c) == u.GRID + 1 and c[0] == 0 and c[15] == 300 and c[40] == c[100] == 0


def test_step_survives_when_rpc_is_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("down")))
    r = u.step({})
    assert r["errors"] >= 1 and r["positive"] == 0


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


ALICE, BIG = A(0xA11CE), A(0xB16)


@pytest.fixture()
def env(monkeypatch):
    arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(ROOT / "live" / "shared" / "Executor.sol")}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--gas-limit", "100000000"])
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
            for _ in range(100):
                r = _rpc(url, "eth_getTransactionReceipt", [h])
                if r:
                    return r
                time.sleep(0.05)
            raise TimeoutError

        def d(name, types=(), args=()):
            r = send(None, "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex())
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        t = lambda to, sig, *a, frm=admin: send(to, "0x" + u.seq(sig, *a).hex(), frm)  # noqa: E731
        debt, coll, mid = d("Token"), d("Token"), d("Token")
        spoke, lender = d("MockSpoke"), d("MockLender")
        t(spoke, "add(address,uint256,uint256)", coll, 18, 2000 * 10 ** 8)
        t(spoke, "add(address,uint256,uint256)", debt, 6, 10 ** 8)
        t(spoke, "add(address,uint256,uint256)", mid, 18, 5 * 10 ** 8)
        t(debt, "mint(address,uint256)", lender, 10 ** 13)
        t(coll, "mint(address,uint256)", spoke, 10 ** 24)
        two = ["address", "address"]
        pools, unit = [], {coll: E18 // 2000, debt: 10 ** 6, mid: E18 // 5}      # 1 ドル分の量
        for name, kind, a, b, usd in (("CurvePool", "v3", coll, debt, 200_000), ("LBPool", "lb", coll, debt, 100_000),      # 直の売り場 2 つ
                                      ("CurvePool", "v3", coll, mid, 300_000), ("V2Pool", "v2", mid, debt, 150_000), ("LBPool", "lb", mid, debt, 200_000)):      # 途中の通貨を通る道
            x = d(name, two, [a, b])
            for tok in (a, b):
                t(tok, "mint(address,uint256)", x, usd * unit[tok])
            if kind != "v3":
                t(x, "sync()")
            pools.append((x, kind, a, b))
        for who, usd in ((ALICE, 900), (BIG, 60_000)):
            t(spoke, "set(address,uint256,uint256,uint256,uint256,bool)", who, 0, usd * E18 // 1500, 1, usd * 10 ** 6, True)
        ex = d("SharedExecutor", ["address"], [admin])
        for k, v in {"RELAY": url, "SPOKE": spoke, "LENDER": lender, "MULTICALL3": d("MockMulticall"), "WNATIVE": coll, "MIDS": (mid,), "POOLS": tuple(pools),
                     "SEED_HEX": ALICE[2:] + " " + BIG[2:]}.items():
            monkeypatch.setattr(u, k, v)
        monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"avalanche": ex}}, raising=False)
        yield {"url": url, "debt": debt, "coll": coll, "mid": mid, "spoke": spoke, "lender": lender, "admin": admin, "other": other, "ex": ex, "send": send, "t": t, "deploy": d}
    finally:
        p.terminate()


def _bal(tok, who):
    return decode(["uint256"], u.call(tok, u.S_BALANCE + u.addr_word(who)))[0]


@need_evm
def test_embedded_bytecode_matches_source():
    import re
    code = lambda x: re.sub(r"a264697066.*", "", x)          # 末尾の印（ソースの置き場所で変わる）は比べない  # noqa: E731
    ex = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]["bin-runtime"]
    assert len(ex) > 2000 and code(u.RUNTIME[2:].replace(u.DRY_OWNER[2:].lower(), "0" * 40)) == code(ex)          # 違うのは owner の欄だけ
    q = solc_json(UNITDIR / "contracts" / "test" / "Quoter.sol")["Quoter"]["bin-runtime"]
    assert code(u.QUOTER[2:]) == code(q)


def _best(state, user, most, monkeypatch, gas_price=10 ** 9):
    monkeypatch.setattr(u, "MAX_LEGS", most)
    st, rev = state, []
    u.load_market(st, time.time())
    st["prices"] = u.read_prices(st)
    head = hex(int(u.rpc("eth_blockNumber", []), 16))
    debt, hf = u.read_accounts([user], head)[user]
    info, best = u.evaluate(st, user, debt, hf, time.time(), time.time() + 60, rev, head, gas_price, 5.0)
    assert best, (info, rev)
    return best


@need_evm
def test_splitting_beats_one_route_and_the_real_transaction_pays_exactly(env, monkeypatch):
    one, split = _best({}, BIG, 1, monkeypatch), _best({}, BIG, 3, monkeypatch)
    assert split["net"] > one["net"] * 1.2 and len(split["route"]) > len(one["route"])
    assert {x[1] for x in split["route"]} >= {"v3", "lb"}
    last = {}
    for x in split["route"]:
        last[x[3]] = x[7]
    assert all(last.values())                        # どの通貨も、最後の売り場が「残り全部」を売る
    go = lambda need, frm=env["admin"]: env["send"](env["ex"], "0x" + u.run_data(split["pair"], BIG, split["amount"], split["route"], need, env["ex"]).hex(), frm)["status"]  # noqa: E731
    lender0 = _bal(env["debt"], env["lender"])
    assert go(split["profit"] + 1) == "0x0"           # 最低利益に 1 足りない → 全部取り消し
    assert go(1, env["other"]) == "0x0"               # owner 以外
    assert _bal(env["debt"], env["admin"]) == 0 and _bal(env["debt"], env["lender"]) == lender0
    assert go(split["profit"]) == "0x1"
    assert _bal(env["debt"], env["admin"]) == split["profit"]          # 試算と 1 も違わない
    assert _bal(env["debt"], env["lender"]) == lender0 + split["amount"] * 5 // 10000
    for tok in (env["debt"], env["coll"], env["mid"]):
        assert _bal(tok, env["ex"]) == 0
        assert tok == env["debt"] or _bal(tok, env["admin"]) == 0      # 換金できない残りも出ない
    left = decode(["uint256"], u.call(env["debt"], u.seq("allowance(address,address)", env["ex"], env["spoke"])))[0]
    assert left == 0                                  # Spoke への承認も残さない


@need_evm
def test_small_debt_is_repaid_in_full(env, monkeypatch):
    best = _best({}, ALICE, 3, monkeypatch)
    assert best["amount"] == 900 * 10 ** 6 + 900 * 10 ** 3 + 1 and best["profit"] > 85 * 10 ** 6


@need_evm
def test_a_failing_pool_does_not_stop_the_others(env, monkeypatch):
    monkeypatch.setattr(u, "POOLS", ((A(0xDEAD), "v3", env["coll"], env["debt"]), (A(0xDEAE), "lb", env["coll"], env["debt"])) + u.POOLS)
    burner = env["deploy"]("GasBurner")                 # 売値を聞くとガスを使い切る池（浅い Liquidity Book に大きい量を聞いた時と同じ）
    monkeypatch.setattr(u, "POOLS", ((burner, "lb", env["coll"], env["debt"]),) + u.POOLS)
    best = _best({}, BIG, 3, monkeypatch)
    assert best["profit"] > 0 and burner not in {x[0] for x in best["route"]} and not {x[0] for x in best["route"]} & {A(0xDEAD), A(0xDEAE)}


@need_evm
def test_no_pool_means_no_request(env, monkeypatch):
    monkeypatch.setattr(u, "POOLS", ())
    r = u.step({})
    assert "intents" not in r and r["sim_positive_step"] == 0 and r["fail_kind"].get("sim_revert_route")


@need_evm
def test_step_on_chain(env):
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == 1 and len(r["intents"]) == 1, r
    c = r["candidates"][0]
    assert c["user"] == BIG and c["result"] == "sim_ok" and len(c["legs"]) >= 2 and r["executor_known"]
    raw = bytes.fromhex(r["intents"][0]["data"][2:])
    steps, token, minp, _ = decode([u.STEP + "[]", "address", "uint256", "address[]"], raw[4:])
    assert raw[:4].hex() == "9a3adb86" and token == env["debt"] and len(steps) == 1 and steps[0][0] == env["lender"]
    assert minp >= int(c["profit_usd"] * 10 ** 6) // 2
    assert env["send"](env["ex"], r["intents"][0]["data"])["status"] == "0x1"          # 依頼のまま送って通る（手元のチェーン）
    json.dumps(st), json.dumps(r)
