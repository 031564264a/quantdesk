"""bots/fb_arb_moc_rsk のテスト。前半はネットワークなし。後半は anvil の本物の番地に偽のトークン・プール・Money on Chain（contract/Mocks.sol）を置き、
unit.py に埋め込んだ試算と、デプロイした契約の本当の取引を比べる（利益・返済・取り消し）。"""
import importlib.util
import json
import math
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import encode

UNIT = "fb_arb_moc_rsk"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
W, DOC = "0x542fda317318ebf1d3deaf76e0b632741a7e677d", "0xe700691da7b9851f2f35f8b8182c69c53ccad9db"


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--evm-version", "london", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def sq(price):
    return int(math.sqrt(price) * 2 ** 96)


def flat_sq():
    """差の無い市場。ROUTES の順に、WRBTC と途中・途中と DOC のプール。"""
    return [x for r in u.ROUTES.values() for x in ((sq(48000e-12), sq(1e12)) if r[2] == u.USDT0 else (sq(1000), sq(48)))]


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.NAME == UNIT and u.RELAY == "http://127.0.0.1:8545/paper/rsk" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    assert all(x in man for x in ("name: " + UNIT, "chain: rsk", *u.EARNERS))
    assert not (UNITDIR / "live").exists()                 # 閉じ込めの確認の方法が無いチェーンなので、まだ付けない


def test_edges():
    s = {"price": 48000 * E18, "doc": 0, "sq": flat_sq()}
    e = u.edges(s)
    assert all(v == pytest.approx(0.997 ** 2 * 0.9985 - 1, abs=1e-6) for v in e.values()) and len(e) == 2 * len(u.ROUTES) == 10
    s["sq"][1] = sq(0.95e12)                                 # DOC が 1.05 ドル：作って売る側だけがプラス
    e = u.edges(s)
    assert e[(False, "usdt0")] == pytest.approx(1 / 0.95 * 0.997 ** 2 * 0.9985 - 1, abs=1e-6) and e[(True, "usdt0")] < 0


def test_disjoint_routes_are_summed():
    """同じプールを使う道は大きい方だけ、別のプールの道は両方。組み合わせで合計が大きい方を選ぶ。"""
    f = lambda n, net: {"way": (False, n), "net": net, "gross": net, "gas": 1, "amount": 1}  # noqa: E731
    pick = lambda *x: [y["way"][1] for y in u.disjoint_best(list(x))]  # noqa: E731
    assert pick(f("usdt0", 640), f("us", 623), f("su", 468), f("ss", 463)) == ["usdt0", "ss"]
    assert pick(f("usdt0", 640), f("us", 623), f("su", 500), f("ss", 463)) == ["us", "su"]
    assert pick(f("usdt0", 5), f("moc", 9)) == ["moc", "usdt0"] and pick(f("us", 3), f("ss", 4)) == ["ss"]


def test_back_restarts_when_routes_change(monkeypatch):
    monkeypatch.setattr(u, "read_block", lambda b: {"price": 48000 * E18, "doc": 0, "sq": flat_sq()})
    st = {"back": {"next": 10, "floor": 5, "read": 277, "wins": [], "win_blocks": 0}}
    u.look_back(st, {"fail_kind": {}}, 1001)
    assert st["back"]["read"] == u.BACK_N and st["back"]["routes"] == 5
    u.look_back(st, {"fail_kind": {}}, 1002)
    assert st["back"]["read"] == 2 * u.BACK_N                # 同じ道の間は続きから


def run_track(rows):
    st, out = {}, {"opportunities": 0, "positive": 0, "est_net_usd": 0.0}
    for b, net, pool, price, head in rows:
        s = {"price": price * E18, "doc": 1, "sq": [pool]}
        u.track(st, out, b, s, {"way": (True, "usdt0"), "net": net * E18 // 1000} if net else None, head)
    return st, out


def test_race():
    st, r = run_track([(10, 2, 7, 1000, True), (11, 1, 7, 1000, True), (12, 5, 7, 1000, True), (13, 0, 8, 1000, True)])
    assert st["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["positive"] == 1 and r["est_net_usd"] == 1.0
    assert st["episodes"][0]["blocks"] == 3 and st["ep"] is None and r["opportunities"] == 1
    assert run_track([(10, 2, 7, 1000, True), (11, 0, 8, 1000, True)])[0]["race_cum"]["lost_race"] == 1     # 次のブロックでだれかが取った
    assert run_track([(10, 2, 7, 1000, True), (11, 0, 7, 900, True)])[0]["race_cum"]["unknown"] == 1        # 値段だけが動いた
    st, r = run_track([(10, 2, 7, 1000, False), (11, 0, 8, 1000, True)])                                       # 見る前に終わっていた
    assert st["race_cum"]["unknown"] == 1 and r["positive"] == 0
    st, r = run_track([(10, 2, 7, 1000, True), (14, 2, 7, 1000, True)])                                        # 間のブロックを見ていない
    assert st["race_cum"]["unknown"] == 1 and r["positive"] == 0


def test_step_when_rpc_is_down(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_error": 1} and r["est_net_usd"] == 0
    json.dumps(r)


def test_look_back_counts_windows(monkeypatch):
    """過去へさかのぼり、近いブロックの黒字は 1 つの窓にまとめる。自分の成績には入れない。床で止まる。"""
    flat = {"price": 48000 * E18, "doc": 0, "sq": flat_sq()}
    gap = dict(flat, sq=[flat["sq"][0], sq(0.95e12), *flat["sq"][2:]])
    good = {988, 991, 994, 970}
    monkeypatch.setattr(u, "read_block", lambda b: gap if b in good else flat)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: hex(10 ** 7))
    monkeypatch.setattr(u, "evaluate", lambda b, s, g, r: {"way": (False, "usdt0"), "net": (b - 900) * 10 ** 12})
    monkeypatch.setattr(u, "BACK_BLOCKS", 60)
    st, res = {}, {"fail_kind": {}}
    monkeypatch.setattr(u, "BACK_N", 6)
    for _ in range(6):                                      # 6 回に分けても同じ数になる
        u.look_back(st, res, 1001)
    r = u.back_report(st["back"])
    assert r["observed_windows"] == 2 and r["observed_windows_2plus"] == 1 and r["left_blocks"] == 0 and st["back"]["win_blocks"] == 4
    assert st["back"]["read"] == 20 and st["back"]["wins"][0]["first"] == 988 and st["back"]["wins"][0]["last"] == 994
    assert r["top"][0]["usd"] == pytest.approx(94e-6 * 48000, abs=1e-3) and "positive" not in res
    json.dumps(st)


def test_look_back_failure_does_not_stop_the_watch(monkeypatch):
    """古いブロックが読めなくても、今のブロックの見張りは errors 0 で続き、3 回続けば 1 つ先へ進む。"""
    flat = {"price": 48000 * E18, "doc": 0, "sq": flat_sq()}
    head = [5000]

    def read(b):
        if b < 5000:
            raise u.RpcError("missing trie node")
        return flat
    monkeypatch.setattr(u, "read_block", read)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: hex(head[0]))
    st = {}
    for _ in range(3):
        r = u.step(st)
        head[0] += 1
        assert r["errors"] == 0 and "back_error" in r
    assert st["last"] == 5002 and st["back"]["next"] == 4999 - u.BACK_STRIDE and r["back"]["unread"] == 1 and r["back"]["fails"] == 3


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"]))
    return j["result"]


class Env:
    def __init__(self, url):
        self.url = url
        self.arb = solc_json(UNITDIR / "contract" / "MocArb.sol")
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]
        m = solc_json(UNITDIR / "contract" / "Mocks.sol")
        pools = sorted({p for r in u.ROUTES.values() for p in r[:2]})
        for name, at in (("MToken", [W, DOC, u.USDT0, u.MOCT]), ("MPool", pools), ("MMoc", [u.MOC, u.STATE]), ("MMulti", [u.MULTICALL])):
            for a in at:
                _rpc(url, "anvil_setCode", [a, "0x" + m[name]["bin-runtime"]])
        for a in (W, u.MOC):
            _rpc(url, "anvil_setBalance", [a, hex(10 ** 24)])
        self.bot = self.send(None, bytes.fromhex(self.arb["MocArb"]["bin"]) + encode(["address"], [self.admin]))["contractAddress"].lower()

    def send(self, to, data, frm=None):
        tx = {"from": frm or self.admin, "data": "0x" + data.hex(), "gas": hex(5_000_000)}
        h = _rpc(self.url, "eth_sendTransaction", [{**tx, **({"to": to} if to else {})}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def tx(self, to, sig, types, args):
        assert self.send(to, u.sel(sig) + encode(types, args))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def market(self, doc_usd, usdt0=20_000, second=1.0):
        """BTC 48,000 ドル、DOC が doc_usd ドルの市場。DOC を売る側のプールの USDT0 は usdt0 枚。second はもう 1 つの工場の DOC の値段。"""
        for a in (u.MOC, u.STATE):
            self.tx(a, "init(address,uint256)", ["address", "uint256"], [DOC, 48000 * E18])
        prices = {"usdt0": (48000e-12, 1e12 / doc_usd), "moc": (1000, 48), "ss": (48000e-12, 1e12 / second)}
        deep = {W: 5 * E18, DOC: 90_000 * E18, u.USDT0: 36_000 * 10 ** 6, u.MOCT: 5_000 * E18}
        for n in prices:
            pw, pd, mid, _ = u.ROUTES[n]
            for p, a, b, x in ((pw, W, mid, prices[n][0]), (pd, mid, DOC, prices[n][1])):
                self.tx(p, "init(address,address,uint160)", ["address", "address", "uint160"], [a, b, sq(x)])
                for t in (a, b):
                    want = usdt0 * 10 ** 6 if (p, t) == (u.ROUTES["usdt0"][1], u.USDT0) else deep[t]
                    self.tx(t, "burn(address,uint256)", ["address", "uint256"], [p, self.bal(t, p)])
                    self.tx(t, "mint(address,uint256)", ["address", "uint256"], [p, want])

    def take(self, redeem, amount, min_profit, frm=None, name="usdt0"):
        pw, pd, mid, _ = u.ROUTES[name]
        d = u.sel("take(bool,address,address,address,uint256,uint256)") + encode(
            ["bool", "address", "address", "address", "uint256", "uint256"], [redeem, pw, pd, mid, amount, min_profit])
        return self.send(self.bot, d, frm)


@pytest.fixture(scope="module")
def env():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    try:
        for _ in range(100):
            try:
                _rpc(f"http://127.0.0.1:{port}", "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        yield Env(f"http://127.0.0.1:{port}")
    finally:
        p.terminate()


@need_evm
def test_embedded_probe_matches_source():
    now = solc_json(UNITDIR / "contract" / "MocArb.sol")["Probe"]["bin"]
    # 末尾のメタデータ（ソースの場所で変わる）と、中に入れ子になった契約のメタデータを除いて比べる
    marker = "a2646970667358221220"
    strip = lambda h: [x[64:] if i else x for i, x in enumerate(h.split(marker))]  # noqa: E731
    assert strip(u.PROBE[2:]) == strip(now)


@need_evm
@pytest.mark.parametrize("doc_usd,redeem", [(1.05, False), (0.95, True)])
def test_probe_equals_real_tx(env, monkeypatch, doc_usd, redeem):
    """試算の利益と、本当に送った取引で owner に入る額が 1 wei も違わない。契約には何も残らない。"""
    env.market(doc_usd)
    monkeypatch.setattr(u, "RELAY", env.url)
    monkeypatch.setattr(u, "BACK_N", 0)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 1 and r["sim_positive_step"] == 1, r
    assert r["latest"]["way"] == ("redeem-usdt0" if redeem else "mint-usdt0")
    b = st["last"]
    amt = int(r["latest"]["amount"] * 1e18)
    (got, gas, why), = u.probe([(redeem, "usdt0", amt)], b)
    assert why == "ok" and 0.03 < got / amt < 0.05
    before = env.bal(W, env.admin)
    assert env.take(redeem, amt, got + 1)["status"] == "0x0"                       # 下限に 1 wei でも届かなければ取り消し
    assert env.take(redeem, amt, got, env.other)["status"] == "0x0"                # owner 以外は呼べない
    assert env.bal(W, env.admin) == before
    assert env.take(redeem, amt, got)["status"] == "0x1"
    assert env.bal(W, env.admin) - before == got
    assert [env.bal(t, env.bot) for t in (W, DOC, u.USDT0, u.MOCT)] == [0] * 4 and int(_rpc(env.url, "eth_getBalance", [env.bot, "latest"]), 16) == 0


@need_evm
def test_two_disjoint_takes_equal_the_sum(env, monkeypatch):
    """2 つの工場の両方に差があるとき、別々の 2 組を続けて取ると、owner に入る額は試算の合計と 1 wei も違わない。"""
    env.market(1.05, second=1.04)
    monkeypatch.setattr(u, "RELAY", env.url)
    b = int(_rpc(env.url, "eth_blockNumber", []), 16)
    best = u.evaluate(b, u.read_block(b), 0, {"probes": 0, "fail_kind": {}})
    assert len(best["parts"]) == 2 and best["gross"] == sum(x["gross"] for x in best["parts"])
    used = [p for x in best["parts"] for p in u.ROUTES[x["way"][1]][:2]]
    assert len(set(used)) == 4
    before = env.bal(W, env.admin)
    for x in best["parts"]:
        assert env.take(x["way"][0], x["amount"], x["gross"], name=x["way"][1])["status"] == "0x1"
    assert env.bal(W, env.admin) - before == best["gross"]


@need_evm
def test_no_gap_and_empty_pool(env, monkeypatch):
    monkeypatch.setattr(u, "RELAY", env.url)
    monkeypatch.setattr(u, "BACK_N", 0)
    env.market(1.0)
    r = u.step({})
    assert r["probes"] == 0 and r["opportunities"] == 0 and r["errors"] == 0
    env.market(1.05, usdt0=0)                               # 式では黒字、プールの USDT0 が空（12-05 05:49 JST から後と同じ）
    r = u.step({})
    assert r["latest"]["edge_pct"] > 4 and r["opportunities"] == 0 and r["fail_kind"].get("pool_empty", 0) > 0 and r["errors"] == 0, r


@need_evm
def test_callback_is_closed(env):
    d = u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(
        ["int256", "int256", "bytes"], [1, -1, encode(["uint8", "address", "address", "uint256"], [2, u.MOC, W, 1])])
    assert env.send(env.bot, d)["status"] == "0x0"
