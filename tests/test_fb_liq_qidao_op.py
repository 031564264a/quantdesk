"""bots/fb_liq_qidao_op のテスト（ネットワークなし）。契約は anvil の中の偽の金庫・売り場・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_qidao_op"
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
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MORPHO, u.WETH]
    assert ai_live.static_check(sol, "take") == []
    assert ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert set(u.CASH) <= set(ai_live.CASH[u.CHAIN])            # 利益は送る係が換金できると認める通貨だけ
    assert u.T_LIQ.startswith("0x4d151d3a98b83151d51917640c221f8c8e3c0544")     # 12-23 に受領書で読んだイベントの印
    assert all((not v[2]) or v[2][-1][2] == u.WETH for v in u.VAULTS)


def test_prices_and_floor():
    # 12-23 09:47 の本物のプール：0.663504 USDC で 66.564168 MAI（getAmountOut）。逆に、その MAI を買う額は同じになる
    x = u.pay_for(66564168171408776946, 0x0EB8498E, 0x546BA025A8A28F2322A, 30)
    assert 663504 <= x <= 663510
    assert u.pay_for(10 ** 30, 1, 10 ** 20, 30) is None
    ps = u.plans(10 ** 20, 1547.0, [(0x0EB8498E, 0x546BA025A8A28F2322A), (0x24B93E09B4BD31, 0x569D213C56DCFFDABD)], [30, 30])
    assert [p[0] for p in ps] == sorted(p[0] for p in ps) and {p[1] for p in ps} == {p for p, _ in u.MAI_POOLS}
    assert 0.9 < ps[0][0] / 1e18 * 1547 < 1.2                   # 100 MAI は約 1 ドル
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
    """ETH = 2000 USDC、MAI = 約 1 セント。金庫は WETH（引数 1 つ）、持ち分を 2 回ほどく型・Curve の型・WBTC（v3 で売る）。"""
    e = anvil
    usdc, wbtc, weth, mai, lp = (e.deploy("Token") for _ in range(5))
    inner = e.deploy("Share", ["address"], [weth])
    outer = e.deploy("Share", ["address"], [inner])
    beefy = e.deploy("Share", ["address"], [lp])
    curve = e.deploy("Curve", ["address"], [lp], 50 * E18)
    morpho = e.deploy("Morpho")
    typ = ["address", "address", "uint256", "uint256", "uint160"]
    mid = e.deploy("V3", typ, [weth, usdc, 2000 * 10 ** 6, 5 * 10 ** 26, int((1e12 / 2000) ** 0.5 * 2 ** 96)])
    wp = e.deploy("V3", typ, [wbtc, weth, 30 * 10 ** 28, 10 ** 18 // (3 * 10 ** 11), 1])          # 1 WBTC = 30 ETH
    v2 = ["address", "address"]
    pu, pw = e.deploy("V2", v2, [usdc, mai]), e.deploy("V2", v2, [weth, mai])
    mint = lambda t, a, x: e.tx(t, "mint(address,uint256)", a, x)  # noqa: E731
    mint(usdc, pu, 250 * 10 ** 6)
    mint(mai, pu, 25_000 * E18)
    mint(weth, pw, E18 // 100)
    mint(mai, pw, 1_600 * E18)
    for p in (pu, pw):
        e.tx(p, "sync()")
    for t, a in ((weth, mid), (usdc, mid), (weth, wp), (weth, morpho), (weth, inner), (inner, outer), (lp, beefy)):
        mint(t, a, 10 ** 24)
    v = [e.deploy("QiVault", ["address", "address", "bool"], x) for x in ([mai, weth, False], [mai, outer, True], [mai, beefy, True], [mai, wbtc, False])]
    for a, t in zip(v, (weth, outer, beefy, wbtc)):
        mint(t, a, 10 ** 22)
    vaults = ((v[0], False, ()), (v[1], True, ((1, outer, inner), (2, inner, weth))),
              (v[2], True, ((2, beefy, lp), (3, curve, weth))), (v[3], False, ((0, wp, weth),)))
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "MID_POOL": mid, "VELO_FACTORY": e.deploy("Fees"), "MAI_POOLS": ((pu, usdc), (pw, weth)), "VAULTS": vaults,
                 "MULTICALL3": e.deploy("Multicall"), "WETH": weth, "USDC": usdc, "MAI": mai, "CASH": {weth: 18}, "WATCH_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので、0.001 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 6) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "v": v, "weth": weth, "usdc": usdc, "mai": mai, "toks": (weth, usdc, mai, wbtc, lp, inner, outer, beefy), "morpho": morpho, "mid": mid,
            "bot": e.deploy("QiDaoLiquidator", ["address"] * 3, [e.admin, morpho, weth])}


def opened(m, k, i, cost, ext, less=0):
    m["e"].tx(m["v"][k], "set(uint256,uint256,uint256,uint256,uint256)", i, max(cost * 2, E18), cost, ext, less)


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["QiDaoLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("k,cost,ext,less,want", [
    (0, 26 * E18, 21 * 10 ** 15, 0, 21 * 10 ** 15),                     # WETH
    (0, 5_000 * E18, 4 * E18, 0, 4 * E18),                              # 大口：MAI の売り場が大きく動く
    (0, 26 * E18, 21 * 10 ** 15, 7, 21 * 10 ** 15),                     # 金庫が数 wei 少なく引き取る
    (1, 14 * E18, 10 ** 16, 0, 10 ** 16),                               # 2 回ほどく
    (2, 295 * E18, 25 * 10 ** 16, 0, 25 * 10 ** 16),                    # Curve から ETH で出る
    (3, 50 * E18, 487_000, 0, 487_000 * 30 * 10 ** 10),                 # WBTC を売る
])
def test_unit_finds_and_real_tx_pays_owner(market, k, cost, ext, less, want):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は WETH で owner へ、契約にも owner にも換金できないものは残らない。"""
    m, e = market, market["e"]
    opened(m, k, 5, cost, ext, less)
    opened(m, 0, 9, 0, 0)                                               # 健全な金庫
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1 and r["debtors"] == 2, r
    before = e.bal(m["weth"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    got = e.bal(m["weth"], e.admin) - before
    paid = want - got                                                   # MAI の代金。1 枚 約 0.000005 ETH（大口は値上がりする）
    assert got == r["candidate"]["profit_raw"] and 0 < paid < cost * 7 // 10 ** 6 * (1 if cost < 1000 * E18 else 2)
    assert all(e.bal(t, m["bot"]) == 0 for t in m["toks"])
    assert int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    assert all(e.bal(t, e.admin) == 0 for t in m["toks"][1:])


@need_evm
def test_same_opportunity_is_not_sent_again_until_it_changes(market):
    m = market
    opened(m, 0, 5, 26 * E18, 21 * 10 ** 15)
    st = {}
    a, b = u.step(st), u.step(st)
    assert len(a["intents"]) == 1 and a["positive"] == 1
    assert "intents" not in b and b["positive"] == 0 and b["sim_positive_now"] == 1 and b["errors"] == 0
    st["episodes"][-1]["sent_block"] -= u.RESEND_BLOCKS                 # 時間がたてば出し直す（数えるのは 1 回のまま）
    c = u.step(st)
    assert len(c["intents"]) == 1 and c["positive"] == 0
    opened(m, 0, 5, 26 * E18, 42 * 10 ** 15)                            # 利益が増えたら出し直す
    assert len(u.step(st)["intents"]) == 1
    opened(m, 0, 5, 0, 0)                                               # 取られたら閉じる
    assert u.step(st)["fail_kind"] == {"no_opportunity": 1} and "gone_block" in st["episodes"][-1]


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    opened(m, 0, 5, 26 * E18, 21 * 10 ** 15)
    plan = (2 * 10 ** 14, u.MAI_POOLS[0][0], 30, m["mid"])
    good = u.simulate(0, 5, plan, 2000.0, 10 ** 6)["profit_raw"]
    data = lambda mp, p=plan, i=5: u.take_data(0, i, p, mp)  # noqa: E731
    assert e.why(m["bot"], data(good + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")     # 1 足りなくても取り消し
    assert e.why(m["bot"], data(0), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(0, i=6)) == u.sel("NotLiquidatable()")                      # もう取られた・健全
    assert e.send(m["morpho"], u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""]))["status"] == "0x0"
    assert e.send(m["mid"], u.sel("poke(address)") + encode(["address"], [m["bot"]]))["status"] == "0x0"
    opened(m, 0, 5, 26 * E18, 21 * 10 ** 15, less=E18)                                      # MAI が 1 枚余る → 持ち帰らず取り消し
    assert e.why(m["bot"], data(0)) == u.sel("Leftover(address,uint256)")
    opened(m, 0, 5, 26 * E18, 10 ** 13)                                                     # 担保が MAI の代金より小さい
    assert e.why(m["bot"], data(0)) == u.sel("SwapShort(uint256,uint256)")
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) == {"sim_revert_swap"}


@need_evm
def test_wrong_route_is_refused(market, monkeypatch):
    """担保を WETH まで戻さない道は、通さない。"""
    m = market
    opened(m, 1, 5, 14 * E18, 10 ** 16)
    vs = list(u.VAULTS)
    vs[1] = (vs[1][0], True, vs[1][2][:1])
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
    opened(m, 0, 5, 26 * E18, 21 * 10 ** 15)
    e.tx(m["v"][0], "liquidateVault(uint256)", 5)
    opened(m, 0, 7, 10 ** 15, 10 ** 12)
    e.tx(m["v"][0], "liquidateVault(uint256)", 7)
    e.tx(m["mai"], "mint(address,uint256)", e.admin, 1)
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["replay_cum"] == {"positive": 1, "dust": 1}, r
    assert st["takes"][0]["id"] == 5 and 35 < st["takes"][0]["net_usd"] < 42 and st["takes"][0]["by"] == e.admin.lower()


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
    assert seen.count(len(u.VAULTS) * 2 + len(u.MAI_POOLS)) == 1                             # 最初の読みは 1 回だけ
    st["list_t"] = 0
    old = list(st["ids"])
    assert u.load(st) is False and st["ids"] == old                                          # 読み直しの途中は前の一覧のまま
