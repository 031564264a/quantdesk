"""bots/fb_liq_qidao_avax のテスト（ネットワークなし）。契約は anvil の中の偽の金庫・売り場・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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

ROOT = Path(__file__).resolve().parents[1]
UNIT = "fb_liq_qidao_avax"
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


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
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.VAULTS[0][0], u.EVIDENCE[0]):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "take" and cfg["chains"] == [u.CHAIN]
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.LENDER, u.WETH]
    assert ai_live.static_check(sol, "take") == []
    assert ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert set(u.CASH) <= set(ai_live.CASH[u.CHAIN])            # 利益は送る係が換金できると認める通貨だけ
    assert u.T_LIQ.startswith("0x4d151d3a98b83151d51917640c221f8c8e3c0544")     # 12-23 に受領書で読んだイベントの印
    assert all((not v[2]) or v[2][-1][1] == u.WETH for v in u.VAULTS)


def test_prices_and_floor():
    # 12-05 の本物の取引（0xd1bdf7c1…）：0.766189608761694848 WAVAX で 25.244138194769337813 MAI を買った。取引の後の残りから前の残りを戻す
    out, paid = 25244138194769337813, 766189608761694848
    r_mai, r_avax = 0x20E2BFC6BCC280206D + out, 0x010962B079C47733D1 - paid
    assert paid - 10 ** 6 <= u.pay_for(out, r_avax, r_mai, u.POOL_FEE) <= paid + 10 ** 6
    assert u.pay_for(10 ** 30, 1, 10 ** 20, 30) is None
    ps = u.plans(34 * E18, [(105 * E18, 4374 * E18), (16 * E18, 692 * E18)])
    assert [p[1] for p in ps] == [u.MAI_POOLS[0], u.MAI_POOLS[1]] and 0.7 < ps[0][0] / E18 < 0.9
    assert u.plans(700 * E18, [(105 * E18, 4374 * E18), (16 * E18, 692 * E18)])[-1][1] == u.MAI_POOLS[0]      # 浅い方では足りない
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 10}) == 500
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 400}) == 600      # ガス代の 1.5 倍を下回らない


def test_errors_are_counted_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Max retries exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["QiDaoLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["QiDaoLiquidator"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def receipt(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def deploy(self, name, types=(), args=(), value=0):
        code = "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()
        r = self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": code, "gas": hex(6_000_000), "value": hex(value)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None, value=0):
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(),
                                                                     "gas": hex(3_000_000), "value": hex(value)}]))

    def tx(self, to, sig, *args, value=0):
        types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
        assert self.send(to, u.sel(sig) + encode(types, list(args)), value=value)["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def why(self, to, data, frm=None):
        """取り消しの中身（最初の 4 バイト）。"""
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}, "latest"]}, timeout=10).json()
        return bytes.fromhex(j["error"]["data"][2:10])


@pytest.fixture(scope="module")
def anvil():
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
        yield Env(url)
    finally:
        p.terminate()


@pytest.fixture
def market(anvil, monkeypatch):
    """AVAX = 6 ドル、MAI = 約 0.024 WAVAX。金庫は、Beefy の持ち分（ほどく）と WAVAX。"""
    e = anvil
    weth, mai = e.deploy("Token"), e.deploy("Token")
    moo = e.deploy("Share", ["address"], [weth])
    lender = e.deploy("Vault")
    a, b = e.deploy("V2", ["address"] * 2, [weth, mai] if weth < mai else [mai, weth]), e.deploy("V2", ["address"] * 2, [weth, mai] if weth < mai else [mai, weth])
    mint = lambda t, to, x: e.tx(t, "mint(address,uint256)", to, x)  # noqa: E731
    for p, x, y in ((a, 105 * E18, 4374 * E18), (b, 16 * E18, 692 * E18)):
        mint(weth, p, x)
        mint(mai, p, y)
        e.tx(p, "sync()")
    mint(weth, lender, 10 ** 24)
    mint(weth, moo, 10 ** 24)
    v = [e.deploy("QiVault", ["address", "address", "bool"], x) for x in ([mai, moo, False], [mai, weth, False])]
    mint(moo, v[0], 10 ** 22)
    mint(weth, v[1], 10 ** 22)
    for k, x in {"RELAY": e.url, "LENDER": lender, "FEED": e.deploy("Feed"), "MAI_POOLS": (a, b), "VAULTS": ((v[0], False, ((moo, weth),)), (v[1], False, ())),
                 "MULTICALL3": e.deploy("Multicall"), "WETH": weth, "MAI": mai, "CASH": {weth: 18}, "WATCH_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので、25 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(25 * 10 ** 9) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "v": v, "weth": weth, "mai": mai, "toks": (weth, mai, moo), "lender": lender,
            "bot": e.deploy("QiDaoLiquidator", ["address"] * 3, [e.admin, lender, weth])}


def opened(m, k, i, cost, ext, less=0):
    m["e"].tx(m["v"][k], "set(uint256,uint256,uint256,uint256,uint256)", i, max(cost * 2, E18), cost, ext, less)


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["QiDaoLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("k,cost,ext,less,want", [
    (0, 25 * E18, 5 * E18, 0, 5 * E18),                                 # Beefy の持ち分（証拠の 2298 番に近い大きさ）
    (0, 164 * E18, 33 * E18, 0, 33 * E18),                              # いちばん大きい 2436 番の大きさ
    (0, 25 * E18, 5 * E18, 7, 5 * E18),                                 # 金庫が数 wei 少なく引き取る
    (1, 25 * E18, 5 * E18, 0, 5 * E18),                                 # WAVAX
])
def test_unit_finds_and_real_tx_pays_owner(market, k, cost, ext, less, want):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は WAVAX で owner へ、契約にも owner にも換金できないものは残らない。"""
    m, e = market, market["e"]
    opened(m, k, 5, cost, ext, less)
    opened(m, 0, 9, 0, 0)                                               # 健全な金庫
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1 and r["debtors"] == 2, r
    before = e.bal(m["weth"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    got = e.bal(m["weth"], e.admin) - before
    paid = want - got                                                   # MAI の代金。1 枚 約 0.024 WAVAX（大口は少し値上がりする）
    assert got == r["candidate"]["profit_raw"] and cost * 24 // 1000 < paid < cost * 26 // 1000
    assert all(e.bal(t, m["bot"]) == 0 for t in m["toks"])
    assert int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    assert all(e.bal(t, e.admin) == 0 for t in m["toks"][1:])


@need_evm
def test_same_opportunity_is_not_sent_again_until_it_changes(market):
    m = market
    opened(m, 0, 5, 26 * E18, 5 * E18)
    st = {}
    a, b = u.step(st), u.step(st)
    assert len(a["intents"]) == 1 and a["positive"] == 1
    assert "intents" not in b and b["positive"] == 0 and b["sim_positive_now"] == 1 and b["errors"] == 0
    st["episodes"][-1]["sent_block"] -= u.RESEND_BLOCKS                 # 時間がたてば出し直す（数えるのは 1 回のまま）
    c = u.step(st)
    assert len(c["intents"]) == 1 and c["positive"] == 0
    opened(m, 0, 5, 26 * E18, 9 * E18)                            # 利益が増えたら出し直す
    assert len(u.step(st)["intents"]) == 1
    opened(m, 0, 5, 0, 0)                                               # 取られたら閉じる
    assert u.step(st)["fail_kind"] == {"no_opportunity": 1} and "gone_block" in st["episodes"][-1]


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    opened(m, 0, 5, 26 * E18, 5 * E18)
    plan = (7 * 10 ** 17, u.MAI_POOLS[0])
    good = u.simulate(0, 5, plan, 6.0, 10 ** 9)["profit_raw"]
    data = lambda mp, p=plan, i=5: u.take_data(0, i, p, mp)  # noqa: E731
    assert e.why(m["bot"], data(good + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")     # 1 足りなくても取り消し
    assert e.why(m["bot"], data(0), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(0, i=6)) == u.sel("NotLiquidatable()")                      # もう取られた・健全
    fl = u.sel("flashLoan(address,address[],uint256[],bytes)") + encode(["address", "address[]", "uint256[]", "bytes"], [m["bot"], [m["weth"]], [1], b""])
    assert e.send(m["lender"], fl)["status"] == "0x0"                                       # 他人が始めたフラッシュローン
    e.tx(m["lender"], "setFee(uint256)", 5)                                                 # 手数料が付いても、その分を返して引き合う
    assert 0 < good - u.simulate(0, 5, plan, 6.0, 10 ** 9)["profit_raw"] < 10 ** 15
    e.tx(m["lender"], "setFee(uint256)", 0)
    opened(m, 0, 5, 26 * E18, 5 * E18, less=E18)                                      # MAI が 1 枚余る → 持ち帰らず取り消し
    assert e.why(m["bot"], data(0)) == u.sel("Leftover(address,uint256)")
    opened(m, 0, 5, 26 * E18, 10 ** 17)                                                     # 担保が MAI の代金より小さい
    assert e.why(m["bot"], data(0)) == u.sel("SwapShort(uint256,uint256)")
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) == {"sim_revert_swap"}


@need_evm
def test_wrong_route_is_refused(market, monkeypatch):
    """担保を WAVAX まで戻さない道は、通さない。"""
    m = market
    opened(m, 0, 5, 14 * E18, 3 * E18)
    vs = list(u.VAULTS)
    vs[0] = (vs[0][0], False, ())
    monkeypatch.setattr(u, "VAULTS", tuple(vs))
    r = u.step({})
    assert "intents" not in r and r["fail_kind"] == {"sim_revert_route": 1}


@need_evm
def test_taken_by_others_is_replayed(market):
    """取られた清算：1 つ前のブロックの状態で再現し、見張っていたのに出せなかったら lost_race。塵は数えない。"""
    m, e = market, market["e"]
    e.tx(m["mai"], "mint(address,uint256)", e.admin, 100 * E18)
    e.tx(m["mai"], "approve(address,uint256)", m["v"][0], 100 * E18)
    st = {}
    opened(m, 0, 5, 0, 0)
    u.step(st)
    opened(m, 0, 5, 26 * E18, 5 * E18)
    e.tx(m["v"][0], "liquidateVault(uint256)", 5)
    opened(m, 0, 7, 10 ** 15, 10 ** 14)
    e.tx(m["v"][0], "liquidateVault(uint256)", 7)
    e.tx(m["mai"], "mint(address,uint256)", e.admin, 1)
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["replay_cum"] == {"positive": 1, "dust": 1}, r
    assert st["takes"][0]["id"] == 5 and 25 < st["takes"][0]["net_usd"] < 27 and st["takes"][0]["by"] == e.admin.lower()


# ---------- 12-23 11:00 paper-judge：番号の一覧を小さく分けて読む ----------

def _fake_chain(monkeypatch, n):
    """金庫ごとに n 個の番号。10 番ごとに借金 1 MAI。まとめ読み 1 回ごとの件数を返す。"""
    seen = []
    index = {v[0]: k for k, v in enumerate(u.VAULTS)}

    def multi(calls, block="latest"):
        seen.append(len(calls))
        out = []
        for a, d in calls:
            if d[:4] == u.S_DEBT:
                assert a in index
                out.append(u.word(E18 if u.num(d[4:]) % 10 == 0 else 0))
            else:
                out.append(u.word(n - 1 if d[:4] == u.sel("vaultCount()") else 30))
        return out
    monkeypatch.setattr(u, "multi", multi)
    return seen


def test_list_is_read_in_small_parts(monkeypatch):
    seen = _fake_chain(monkeypatch, 450)
    st = {}
    assert u.load(st) is True and "scan" not in st
    assert max(seen) <= u.CHUNK == 200
    assert st["ids_all"] == 450 * len(u.VAULTS) and len(st["ids"]) == 45 * len(u.VAULTS) and st["debt_mai"] == 45.0 * len(u.VAULTS)
    data = u.S_AGG + encode(["(address,bool,bytes)[]"], [[(u.VAULTS[0][0], True, u.S_DEBT + u.word(1))] * u.CHUNK])
    assert len(data) * 2 < 128_000                 # 要求の大きさ（文字数）。前の 1,000 個は 50 万を超えていた


def test_slow_list_continues_next_time_and_keeps_old_ids(monkeypatch):
    seen = _fake_chain(monkeypatch, 450)
    clock = [1000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock.__setitem__(0, clock[0] + 6) or clock[0])      # 1 回聞くたびに 6 秒たつ
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x64")
    st = {}
    r = u.step(st)
    assert r["listing"] == 1 and r["errors"] == 0 and 0 < r["ids_read"] == st["scan"]["pos"] < 450 * len(u.VAULTS) and "ids" not in st
    json.dumps(st)                                 # 状態は保存できる形
    for _ in range(20):
        if u.load(st):
            break
    assert len(st["ids"]) == 45 * len(u.VAULTS) == len({tuple(x) for x in st["ids"]})      # 抜けも重なりも無い
    assert seen.count(len(u.VAULTS) * 2) == 1                             # 最初の読みは 1 回だけ
    st["list_t"] = 0
    old = list(st["ids"])
    assert u.load(st) is False and st["ids"] == old                                          # 読み直しの途中は前の一覧のまま


def test_vaults_without_collateral_are_not_watched(monkeypatch):
    """12-23：担保がほぼ空の金庫は、割れたままでも清算が成り立たない。見張り続けず、試算もしない。"""
    pct, asked = {1: 2, 2: 163, 3: 54, 4: 55}, []

    def multi(calls, block="latest"):
        out = []
        for _a, d in calls:
            i = u.num(d[4:])
            if d[:4] == u.S_COST:
                asked.append(i)
            out.append(u.word(pct[i] if d[:4] == u.S_PCT else 0))
        return out
    monkeypatch.setattr(u, "multi", multi)
    monkeypatch.setattr(u, "study", lambda *a: None)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x64")
    st = {"ids": [[0, i] for i in pct], "min_pct": [135, 130], "debt_mai": 1.0, "list_t": u.time.time()}
    r = u.step(st)
    assert r["errors"] == 0 and r["dead_n"] == 2 and sorted(asked) == [2, 4] and r["fail_kind"] == {"no_opportunity": 1}
    assert [x[2] for x in r["near"]] == [4, 2]
