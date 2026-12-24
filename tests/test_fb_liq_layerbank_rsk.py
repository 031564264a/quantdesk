"""bots/fb_liq_layerbank_rsk のテスト。前半はネットワークなし。後半は anvil の本物の番地に偽のトークン・プール・貸し借り（contract/Mocks.sol）を置き、
unit.py に埋め込んだ試算と、デプロイした契約の本当の取引を比べる（利益・返済・取り消し）。"""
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

UNIT = "fb_liq_layerbank_rsk"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
USER = "0x" + "ab" * 20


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


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.NAME == UNIT and u.RELAY == "http://127.0.0.1:8545/paper/rsk" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    assert all(x in man for x in ("name: " + UNIT, "chain: rsk", *u.EARNERS))
    assert not (UNITDIR / "live").exists()                 # 閉じ込めの確認の方法が無いチェーンなので、まだ付けない


class Chain:
    """借金の合計が、決まったブロックで動く偽のチェーン。"""

    def __init__(self, moves):
        self.moves, self.reads = moves, 0                  # {ブロック: (増えるドル, 口座)}

    def totals(self, b):
        self.reads += 1
        return [sum(v for k, (v, _) in self.moves.items() if k <= b), 0.0, 0.0]


def test_hunt_finds_borrowers_without_logs(monkeypatch):
    c = Chain({5_000: (9_000, "0xa"), 77_777: (50_000, "0xb"), 77_779: (3_000, "0xc"), 90_000: (400, "0xsmall"), 200_005: (8_000, "0xnew")})
    monkeypatch.setattr(u, "debt_totals", c.totals)
    monkeypatch.setattr(u, "users_in_block", lambda b: {c.moves[b][1]})
    st = {"users": []}
    u.hunt(st, {}, 200_000)
    assert st["users"] == ["0xa", "0xb", "0xc"] and st["hunt"]["leaves"] == 3 and not st["hunt"]["stack"]       # 400 ドルの動きは見ない
    assert st["hunt"]["next"] == st["hunt"]["floor"] and c.reads < 120                                            # 20 万ブロックを 120 回未満で
    u.hunt(st, {}, 200_010)                                                                                       # 新しい借り手
    assert "0xnew" in st["users"]
    json.dumps(st)


def test_hunt_skips_what_it_cannot_read(monkeypatch):
    def totals(b):
        if b < 195_000:
            raise u.RpcError("missing trie node")
        return [1.0, 0.0, 0.0]
    monkeypatch.setattr(u, "debt_totals", totals)
    st, res = {"users": []}, {}
    for _ in range(4):
        u.hunt(st, res, 200_000)
    assert st["hunt"]["unread"] == 1 and st["hunt"]["next"] == 200_000 - u.HUNT_SPAN and "hunt_error" in res


def test_users_in_block(monkeypatch):
    bor = [k for k, v in u.USER_AT.items() if v == 2][0]
    liq = [k for k, v in u.USER_AT.items() if v == 3][0]
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    logs = {"0x1": [{"address": u.W, "topics": [bor, pad(u.W), pad("0x" + "11" * 20)]}],                       # 別の契約の印は拾わない
            "0x2": [{"address": u.LEND.upper().replace("0X", "0x"), "topics": [bor, pad(u.W), pad(USER)]}],
            "0x3": [{"address": u.LEND, "topics": [liq, pad(u.W), pad(u.W), pad("0x" + "cd" * 20)]}]}
    txs = [{"hash": "0x1", "to": u.W, "input": "0x" + "00" * 8}, {"hash": "0x9", "to": u.W, "input": "0x"}, {"hash": "0x3", "to": u.LEND, "input": "0x" + "00" * 8},
           {"hash": "0x2", "to": u.LEND, "input": "0x" + "00" * 8}, {"hash": "0x8", "to": None, "input": "0x" + "00" * 8}]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: {"transactions": txs} if m == "eth_getBlockByNumber" else {"logs": logs[p[0]]})
    assert u.users_in_block(5) == {USER, "0x" + "cd" * 20}


def run_track(rows):
    st, out = {}, {"opportunities": 0, "positive": 0, "est_net_usd": 0.0}
    for b, net, debt, head in rows:
        found = {USER: {"net": net * E18 // 1000, "debt": "usdrif", "amount": 1}} if net else {}
        u.track(st, out, b, {USER: {"debt": debt}}, found, 1000.0, head)
    return st, out


def test_race():
    st, r = run_track([(10, 5, 900, True), (11, 3, 900, True), (12, 0, 400, True)])
    assert st["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["positive"] == 1 and r["est_net_usd"] == 3.0
    st, r = run_track([(10, 5, 900, True), (11, 0, 450, True)])                       # 次のブロックで取られた：成績に入れず、別に数える
    assert st["race_cum"]["lost_race"] == 1 and r["positive"] == 0 and r["est_net_usd"] == 0 and st["contested_usd"] == 5.0
    assert run_track([(10, 5, 900, True), (11, 2, 450, True)])[0]["race_cum"]["lost_race"] == 1      # 一部だけ取られて続いている
    assert run_track([(10, 5, 900, True), (11, 0, 900, True)])[0]["race_cum"]["unknown"] == 1        # 値段が戻った
    assert run_track([(10, 5, 900, False), (11, 0, 450, True)])[0]["race_cum"]["unknown"] == 1       # 最新として見ていない
    assert run_track([(10, 5, 900, True), (14, 5, 900, True)])[0]["race_cum"]["unknown"] == 1        # 間を見ていない


def test_step_when_rpc_is_down(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_error": 1} and r["est_net_usd"] == 0
    json.dumps(r)


def test_step_counts_one_debt_per_user(monkeypatch):
    """同じ人の借金が 2 つとも黒字でも、大きい方 1 つだけを数える。state は JSON にできる。"""
    row = {"coll": 1.0, "debt": 900.0, "hf": 0.99, "w": 1.0, "usdt0": 400.0, "usdrif": 500.0, "doc": 0.0}
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: hex(100))
    loop = dict(row, w=0.0, hf=1.17, usdt0=50_000.0, usdrif=0.0)                       # 担保が WRBTC でない大口は、別に数えて割合から除く
    monkeypatch.setattr(u, "read_users", lambda us, b: {USER: dict(row), "0x" + "ee" * 20: loop})
    monkeypatch.setattr(u, "multi", lambda c, b: [(1000 * 10 ** 8).to_bytes(32, "big")] * len(c))
    monkeypatch.setattr(u, "hunt", lambda *a: None)
    monkeypatch.setattr(u, "evaluate", lambda *a: [{"debt": "usdt0", "amount": 1, "net": E18}, {"debt": "usdrif", "amount": 2, "net": 2 * E18}])
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 1 and r["found"] == [[USER, "usdrif", 2, 2000.0]] and r["positive"] == 0
    assert (r["debt_total_usd"], r["not_wrbtc_usd"], r["coverage_pct"], r["coverage_wrbtc_pct"]) == (100_000, 50_000, 50.9, 1.8)
    json.dumps([st, r])


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--evm-version", "london", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"]))
    return j["result"]


class Env:
    def __init__(self, url):
        self.url = url
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]
        m, c = solc_json(UNITDIR / "contract" / "Mocks.sol"), solc_json(UNITDIR / "contract" / "LbLiq.sol")
        toks = [u.W] + [x for d in u.DEBTS.values() for x in d[:2]]
        self.pools = [*u.SELL, *(p for d in u.DEBTS.values() for p in d[3] if p != u.ZERO)]
        for name, at in (("LToken", toks), ("LPool", self.pools), ("LLend", [u.LEND])):
            for a in at:
                _rpc(url, "anvil_setCode", [a, "0x" + m[name]["bin-runtime"]])
        self.bot = self.send(None, bytes.fromhex(c["LbLiq"]["bin"]) + encode(["address"], [self.admin]))["contractAddress"].lower()

    def send(self, to, data, frm=None):
        tx = {"from": frm or self.admin, "data": "0x" + data.hex(), "gas": hex(5_000_000)}
        h = _rpc(self.url, "eth_sendTransaction", [{**tx, **({"to": to} if to else {})}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def tx(self, to, sig, args):
        assert self.send(to, u.sel(sig) + encode(sig[sig.index("(") + 1:-1].split(","), args))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + u.arg(who)).hex()}, "latest"]), 16)

    def fill(self, tok, who, want):
        self.tx(tok, "burn(address,uint256)", [who, self.bal(tok, who)])
        self.tx(tok, "mint(address,uint256)", [who, want])

    def market(self, healthy=False, usdt0=60_000, owed=10_000):
        """BTC 50,000 ドル、借り手は 3 つの通貨を owed ドルずつ借りている。"""
        self.tx(u.LEND, "init(address,uint256,bool)", [u.W, 50_000, healthy])
        self.fill(u.W, u.LEND, 100 * E18)
        for tok, v, dec, pds in u.DEBTS.values():
            self.tx(u.LEND, "reserve(address,address,uint256)", [tok, v, 10 ** dec])
            self.fill(v, USER, owed * 10 ** dec)
            for p in pds:
                if p != u.ZERO:
                    a, b = sorted((tok, u.USDT0))
                    n, d = (1, 10 ** 12) if b == u.USDT0 else (10 ** 12, 1)
                    self.tx(p, "init(address,address,uint256,uint256)", [a, b, n, d])
                    self.fill(tok, p, 50_000 * 10 ** dec)
        for p in u.SELL:
            self.tx(p, "init(address,address,uint256,uint256)", [u.W, u.USDT0, 50_000 * 10 ** 6, E18])
            self.fill(u.USDT0, p, usdt0 * 10 ** 6)

    def liq(self, job, min_profit, frm=None):
        pw, pd, n, who, x = job
        d = u.sel("liq((address,address,address,address,address,uint256),uint256)") + encode(
            ["(address,address,address,address,address,uint256)", "uint256"], [(pw, pd, *u.DEBTS[n][:2], who, x * 10 ** u.DEBTS[n][2]), min_profit])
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
    now = solc_json(UNITDIR / "contract" / "LbLiq.sol")["Probe"]["bin"]
    marker = "a2646970667358221220"                       # 末尾のメタデータ（ソースの場所で変わる）を除いて比べる
    strip = lambda h: [x[64:] if i else x for i, x in enumerate(h.split(marker))]  # noqa: E731
    assert strip(u.PROBE[2:]) == strip(now)


@need_evm
@pytest.mark.parametrize("name", list(u.DEBTS))
def test_probe_equals_real_tx(env, monkeypatch, name):
    """試算の利益と、本当に送った取引で owner に入る額が 1 wei も違わない。契約には何も残らない。"""
    env.market()
    monkeypatch.setattr(u, "RELAY", env.url)
    b = int(_rpc(env.url, "eth_blockNumber", []), 16)
    job = (u.SELL[0], u.DEBTS[name][3][0], name, USER, 4_000)
    (got, gas, why), = u.probe([job], b)
    assert why == "ok" and 0.10 < got / E18 * 50_000 / 4_000 < 0.15 and gas > 100_000
    before = env.bal(u.W, env.admin)
    assert env.liq(job, got + 1)["status"] == "0x0"                       # 下限に 1 wei でも届かなければ取り消し
    assert env.liq(job, got, env.other)["status"] == "0x0"                # owner 以外は呼べない
    assert env.bal(u.W, env.admin) == before
    assert env.liq(job, got)["status"] == "0x1"
    assert env.bal(u.W, env.admin) - before == got
    assert [env.bal(t, env.bot) for t in (u.W, *(d[0] for d in u.DEBTS.values()))] == [0] * 4


@need_evm
def test_evaluate_picks_what_can_be_taken(env, monkeypatch):
    """借金の全部（半分までしか受け付けない）は払いが足りず、半分を少し超える量は借金の通貨が残るので、どちらも取り消し。通る中でいちばん大きい量を選ぶ。健全なら 0 件（番号 45）。プールが空なら 0 件。"""
    monkeypatch.setattr(u, "RELAY", env.url)
    row = {"usdt0": 0.0, "usdrif": 10_000.0, "doc": 0.0}
    head = lambda: int(_rpc(env.url, "eth_blockNumber", []), 16)  # noqa: E731
    env.market()
    res = {"probes": 0, "fail_kind": {}}
    f, = u.evaluate(USER, row, head(), 10 ** 7, res)
    assert f["debt"] == "usdrif" and f["amount"] == 5_000 and f["net"] == f["gross"] - int(f["gas"] * 10 ** 7 * u.GAS_BID) and res["fail_kind"] == {"sim_negative": 2}
    assert u.probe([(u.SELL[0], u.DEBTS["usdrif"][3][0], "usdrif", USER, 5_200)], head())[0][2] == "over_limit"
    env.market(healthy=True)
    res = {"probes": 0, "fail_kind": {}}
    assert u.evaluate(USER, row, head(), 10 ** 7, res) == [] and set(res["fail_kind"]) == {"lend_45"}
    env.market(usdt0=0)
    res = {"probes": 0, "fail_kind": {}}
    assert u.evaluate(USER, row, head(), 10 ** 7, res) == [] and "pool_empty" in res["fail_kind"]


@need_evm
def test_callback_is_closed(env):
    d = u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(
        ["int256", "int256", "bytes"], [1, -1, encode(["uint8", "address", "address", "address", "uint256"], [3, u.SELL[0], u.USDT0, USER, 1])])
    assert env.send(env.bot, d)["status"] == "0x0"
