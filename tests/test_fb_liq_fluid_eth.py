"""bots/fb_liq_fluid_eth のテスト（ネットワークなし）。共有の実行契約そのもの（live/shared/Executor.sol）を anvil に置き、偽の金庫・プール・通貨で本当に送る（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_fluid_eth"
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
EXECUTOR = ROOT / "live" / "shared" / "Executor.sol"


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
    # 同時読み取り（ThreadPoolExecutor）は DeepSeek の作り手の許可リストに無い。ほかの検査は全部通ること
    assert [x for x in check_code(src) if x != "使えない import: concurrent.futures"] == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.FACTORY, u.EVIDENCE[0]):
        assert key in man
    assert not (UNITDIR / "live" / "Contract.sol").exists()       # 自分の契約は置かない
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
    assert ai_live.selector_of(EXECUTOR.read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    for w in ("期待値：", "うまくいっている印：", "だめな印：", "待っている出来事：", "一度きり："):
        assert w in u.__doc__
    assert set(u.CASH) <= set(ai_live.CASH[u.CHAIN])            # 利益は送る係が換金できると認める通貨だけ


def test_answer_and_paths():
    assert u.answer(u.RESULT + encode(["uint256", "uint256"], [7, 9])) == (7, 9)
    assert u.answer(b"") is None and u.answer(u.PANIC + bytes(64)) is None
    lo, hi = lambda a, b: min(a, b), lambda a, b: max(a, b)  # noqa: E731
    key = lambda n, f, a, b: f"{n}-{f}-{lo(a, b)}-{hi(a, b)}"  # noqa: E731
    pools = {key("uni", 500, u.WBTC, u.USDC): "0x01", key("uni", 500, u.WBTC, u.WETH): "0x03", key("uni", 3000, u.WETH, u.USDC): "0x04"}
    ps = u.paths(u.WBTC, u.USDC, pools)
    assert ps == [(("uni", 500, u.USDC),), (("uni", 500, u.WETH), ("uni", 3000, u.USDC))]     # プールのある道だけ
    assert u.hops(u.WBTC, ps[1], pools) == [("0x03", u.WBTC, u.WETH), ("0x04", u.WETH, u.USDC)]
    assert u.packed(u.WETH, (("uni", 500, u.USDC),)).hex() == u.WETH[2:] + "0001f4" + u.USDC[2:]


def test_debt_size_filter():
    row = lambda tok, dec: ["0xv", u.NATIVE, tok, 18, dec]  # noqa: E731
    assert u.debt_usd(row(u.USDC, 6), 3400, 1500) == pytest.approx(0.0034)     # 12-23：0.0034 USDC を 5 ドルと数えていた
    assert u.debt_usd(row(u.WBTC, 8), 10 ** 6, 1500) == pytest.approx(450)
    assert u.debt_usd(row(u.NATIVE, 18), E18 // 100, 1500) == pytest.approx(15)


def test_price_is_inverted_because_usdc_is_token0(monkeypatch):
    # 12-24 の本物の slot0 と同じ向き：1 USDC（6 桁）あたりの WETH（18 桁）
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x" + encode(["uint160"], [int((1e12 / 1525) ** 0.5 * 2 ** 96)]).hex())
    assert u.eth_price() == pytest.approx(1525)


def step_failed(i, inner):
    """共有の契約の StepFailed(i, 中の理由) を、ノードの答えと同じ形で。"""
    inner = bytes.fromhex(inner[2:]) if isinstance(inner, str) else inner
    return "0x" + (u.E_STEP + encode(["uint256", "bytes"], [i, inner])).hex()


def test_reason_is_read_from_inside_the_steps():
    err = lambda d: u.RpcError({"code": 3, "message": "execution reverted", "data": d})  # noqa: E731
    assert u.why_of(err("0x" + (u.E_NOPROFIT + encode(["uint256", "uint256"], [7, 2 ** 200])).hex())) == ("profit", 7)
    assert u.why_of(err(step_failed(0, step_failed(1, u.PANIC)))) == ("sim_revert_protocol", "0.1:" + u.PANIC.hex())
    assert u.why_of(err(step_failed(0, b"\x08\xc3\x79\xa0"))) == ("sim_revert_swap", "0:08c379a0")       # 売った額が借りた額に足りない
    assert u.why_of(RuntimeError("Max retries exceeded")) == ("rpc_denied", "")


def test_min_profit_covers_gas():
    row = lambda raw, usd, gas: {"profit_raw": raw, "profit_usd": usd, "gas_usd": gas}  # noqa: E731
    assert u.min_profit_for(row(1000, 10.0, 1.0)) == 500 and u.min_profit_for(row(1000, 10.0, 5.0)) == 750
    assert u.min_profit_for(row(1000, 10.0, 9.0)) == 1000 and u.min_profit_for(row(0, 0.0, 9.0)) == 1


def test_executor_comes_from_runner(monkeypatch):
    assert u.executor() is None
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"ethereum": "0x" + "AB" * 20}}, raising=False)
    assert u.executor() == "0x" + "ab" * 20


def test_buy_side_uses_the_forward_quote(monkeypatch):
    """逆向きの見積もりで出した額を、買う向きでもう一度聞いて道を選ぶ。多く届くなら渡す額を減らし、少ししか届かないなら届く額だけ返す。"""
    def quote(pools, a, b, amounts, block="latest"):
        return [(1000, "back")] * 3 if a == "D" else [(2000, "A"), (500, "B"), None]
    monkeypatch.setattr(u, "quote_best", quote)
    assert u.quote_buy({}, "F", "D", [1000, 1000, 1000]) == [(499, 999, "A"), (999, 499, "B"), None]


def _plans(*usd):
    return [(x, u.USDC, int(abs(x)) * 10, [], [("0xp", u.WETH, u.USDC)], 10) for x in usd]


def test_withdraw_limit_makes_it_try_smaller_sizes(monkeypatch):
    """12-05 のブロック 26560114：81,975〜2,459 USDC は 11003（引き出せる担保の上限）で断られ、820 USDC だけ通った（+53.60 ドル）。"""
    tried = []

    def sim(v, p, *a):
        tried.append(p[0])
        if p[0] > 60:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": step_failed(0, step_failed(2, u.LIMIT + (11003).to_bytes(32, "big")))})
        return {"net_usd": p[0] - 1}
    monkeypatch.setattr(u, "simulate", sim)
    monkeypatch.setattr(u, "plan", lambda *a: _plans(3459, 2150, 1117, 462, 154, 54))
    res = {}
    row, p = u.best_of({}, res, ["0xv"], 1, 1500, 1)
    assert row["net_usd"] == 53 and len(tried) == 6 and res["limit_hit"] == 5 and res["reverts"] == {"0.2:" + u.LIMIT.hex(): 5}
    # 上限に当たっていない取り消しでは、残りは試さない
    tried.clear()

    def short(v, p, *a):
        tried.append(p[0])
        raise u.RpcError({"code": 3, "message": "execution reverted", "data": step_failed(0, u.sel("Error(string)") + encode(["string"], ["transferFrom reverted"]))})
    monkeypatch.setattr(u, "simulate", short)
    assert u.best_of({}, {}, ["0xv"], 1, 1500, 1) == (None, "sim_revert_swap") and len(tried) == 3
    # 見積もりで赤字なら 1 回も試算しない。黒字の案だけを試す
    tried.clear()
    monkeypatch.setattr(u, "plan", lambda *a: _plans(-5, -9))
    assert u.best_of({}, {}, ["0xv"], 1, 1500, 1) == (None, "sim_negative") and tried == []
    monkeypatch.setattr(u, "plan", lambda *a: _plans(70, -9))
    u.best_of({}, {}, ["0xv"], 1, 1500, 1)
    assert tried == [70]


def test_vaults_are_read_in_parts_and_keep_their_order(monkeypatch):
    sizes = []

    def multi(calls, block="latest"):
        sizes.append(len(calls))
        return [(False, u.RESULT + encode(["uint256", "uint256"], [1, int(a[2:], 16)])) for a, _ in calls]
    monkeypatch.setattr(u, "multi", multi)
    vs = [["0x%x" % i, u.NATIVE, u.USDC, 18, 6] for i in range(1, 112)]
    got = u.look(vs)
    assert sorted(sizes) == [31, 40, 40] and [(v[0], d) for v, _, d in got] == [("0x%x" % i, i) for i in range(1, 112)]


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
        self.arts["SharedExecutor"] = solc_json(EXECUTOR)["SharedExecutor"]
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
        """取り消しの中身。"""
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}, "latest"]}, timeout=10).json()
        return bytes.fromhex(j["error"]["data"][2:])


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
    """ETH = 2000 USDC、WBTC = 60000 USDC、GHO = 1 USDC。金庫は WBTC/USDC、ETH/USDC、USDC/ETH、WBTC/GHO と、別の型が 1 つ。"""
    e = anvil
    usdc, wbtc, weth, gho = (e.deploy("Token") for _ in range(4))
    morpho = e.deploy("Morpho")
    pools = {}
    v3 = e.deploy("V3Factory")
    rates = {(weth, usdc): (2000 * 10 ** 6, 10 ** 18 * E18 // (2000 * 10 ** 6)), (wbtc, usdc): (600 * E18, E18 // 600), (gho, usdc): (10 ** 6, 10 ** 12 * E18)}
    for (a, b), (ra, rb) in rates.items():
        p = pools[(a, b)] = e.deploy("Pool", ["address", "address", "uint256", "uint256"], [a, b, ra, rb])
        e.tx(v3, "set(address,address,uint24,address)", a, b, 500, p)
        e.tx(a, "mint(address,uint256)", p, 10 ** 26)
        e.tx(b, "mint(address,uint256)", p, 10 ** 26)
    e.tx(weth, "deposit()", value=100 * E18)                     # ほどくための ETH
    for t in (usdc, weth):
        e.tx(t, "mint(address,uint256)", morpho, 10 ** 24)
    f = e.deploy("Factory")
    typ = ["address", "address", "uint8", "uint8"]
    v = {"btc": e.deploy("Vault", typ, [wbtc, usdc, 8, 6]), "eth": e.deploy("Vault", typ, [u.NATIVE, usdc, 18, 6], 20 * E18),
         "owe_eth": e.deploy("Vault", typ, [usdc, u.NATIVE, 6, 18]), "gho": e.deploy("Vault", typ, [wbtc, gho, 8, 18]),
         "eth_gho": e.deploy("Vault", typ, [u.NATIVE, gho, 18, 18], 40 * E18)}
    for k in ("btc", "gho"):
        e.tx(wbtc, "mint(address,uint256)", v[k], 10 ** 10)
    e.tx(usdc, "mint(address,uint256)", v["owe_eth"], 10 ** 12)
    for a in (*v.values(), e.deploy("OtherType")):
        e.tx(f, "add(address)", a)
    price = e.deploy("Price", ["uint160"], [int((1e12 / 2000) ** 0.5 * 2 ** 96)])
    for k, x in {"RELAY": e.url, "FACTORY": f, "MORPHO": morpho, "QUOTER": v3, "V3_FACTORY": v3, "PRICE_POOL": price, "MULTICALL3": e.deploy("Multicall"),
                 "WETH": weth, "USDC": usdc, "USDT": usdc, "MIDS": (weth, wbtc, usdc), "WBTC": wbtc, "CASH": {usdc: 6, weth: 18}, "WATCH_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    bot = e.deploy("SharedExecutor", ["address"], [e.admin])
    monkeypatch.setattr(u, "WRAPPER", e.deploy("Wrapper", ["address"], [weth]))
    monkeypatch.setattr(u, "SETTLER", e.deploy("Settler"))
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"ethereum": bot}}, raising=False)
    real = u.rpc                     # anvil のガス価格は本物と違うので、0.02 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(2 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "v": v, "usdc": usdc, "wbtc": wbtc, "weth": weth, "gho": gho, "morpho": morpho, "pool": pools[(wbtc, usdc)],
            "bot": bot}


def opened(m, k, col, debt, short=0, total=None):
    m["e"].tx(m["v"][k], "set(uint256,uint256,uint256,uint256)", col, debt, short, total if total is not None else debt * 10)


@need_evm
def test_embedded_bytecode_matches_source():
    now, got = solc_json(EXECUTOR)["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")                                       # owner の所だけ DRY_OWNER、末尾のメタデータは除く
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("k,col,debt,short,token,want", [
    ("btc", 10 ** 8, 57_000 * 10 ** 6, 0, "usdc", 3_000 * 10 ** 6),            # 1 BTC を 57,000 で
    ("eth", 10 * E18, 19_000 * 10 ** 6, 0, "usdc", 1_000 * 10 ** 6),           # ETH そのものが届く
    ("owe_eth", 4_200 * 10 ** 6, 2 * E18, 0, "weth", E18 // 10),               # ETH で返す
    ("eth_gho", 30 * E18, 57_000 * E18, 1, None, None),                      # ETH が届き、返す通貨は買う
    ("gho", 10 ** 8, 57_000 * E18, 1, None, None),                             # 返す通貨を買う。金庫が 1 wei 少なく引き取る
])
def test_unit_finds_and_real_tx_pays_owner(market, k, col, debt, short, token, want):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は owner へ、契約には何も残らない。"""
    m, e = market, market["e"]
    opened(m, k, col, debt, short)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1, r
    assert r["vaults"] == 5 and r["vaults_all"] == 6                           # 別の型は外す
    paid = r["candidate"]["flash"]
    assert want is None or paid == m[token]
    before = e.bal(paid, e.admin)
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    got = e.bal(paid, e.admin) - before
    if want is None:
        assert 2_900 < r["candidate"]["profit_usd"] < 3_100
    else:
        assert abs(got - want) <= want // 1000
    assert got == r["candidate"]["profit_raw"]
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("usdc", "wbtc", "weth", "gho"))
    for who in (m["bot"], u.WRAPPER, u.SETTLER):                               # 通り道の契約にも何も残らない
        assert int(_rpc(e.url, "eth_getBalance", [who, "latest"]), 16) == 0 and all(e.bal(m[t], who) == 0 for t in ("usdc", "wbtc", "weth", "gho"))
    assert all(e.bal(m[t], e.admin) == 0 for t in ("wbtc", "gho"))             # 換金できないものは owner にも残らない


@need_evm
def test_same_opportunity_is_not_sent_again_until_it_changes(market):
    m = market
    opened(m, "btc", 10 ** 8, 57_000 * 10 ** 6)
    st = {}
    a, b = u.step(st), u.step(st)
    assert len(a["intents"]) == 1 and a["positive"] == 1
    assert "intents" not in b and b["positive"] == 0 and b["sim_positive_now"] == 1 and b["errors"] == 0
    st["episodes"][-1]["sent_block"] -= u.RESEND_BLOCKS                        # 時間がたてば 1 回だけ出し直す（数えるのは 1 回のまま）
    c = u.step(st)
    assert len(c["intents"]) == 1 and c["positive"] == 0
    opened(m, "btc", 10 ** 8, 55_000 * 10 ** 6)                                # 利益が増えたら出し直す
    assert len(u.step(st)["intents"]) == 1


@need_evm
def test_vault_that_would_underflow_is_blocked_not_tried(market):
    """試算では額が出るのに、金庫の借金の合計が小さくて取れない形（12-23 の tBTC/USDT）。依頼を出さない。"""
    m, e = market, market["e"]
    opened(m, "btc", 10 ** 8, 57_000 * 10 ** 6, total=597)
    r = u.step({})
    assert r["big_now"] == 1 and r["positive"] == 0 and "intents" not in r and r["blocked"][0]["vault"] == m["v"]["btc"]
    assert r["fail_kind"] == {"same_state": 1}
    d = e.why(m["bot"], plain(m, 1000 * 10 ** 6, 1))
    assert u.why_of(u.RpcError({"data": "0x" + d.hex()})) == ("sim_revert_protocol", "0.1:" + u.PANIC.hex())      # 本当に送っても桁あふれで断られる


def plain(m, amt, min_profit, route=None, k="btc"):
    """WBTC/USDC の金庫を直に取る手順。"""
    v = next(x for x in u.list_vaults()[0] if x[0] == m["v"][k])
    return u.run_data(v, (0, m["usdc"], amt, [], [(m["pool"], m["wbtc"], m["usdc"])] if route is None else route, amt), min_profit, m["bot"])


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    opened(m, "btc", 10 ** 8, 57_000 * 10 ** 6)
    full, gain = 57_000 * 10 ** 6, 3_000 * 10 ** 6
    why = lambda d, frm=None: u.why_of(u.RpcError({"data": "0x" + e.why(m["bot"], d, frm).hex()}))  # noqa: E731
    assert why(plain(m, full, gain + 1)) == ("profit", gain)                   # 1 足りなくても取り消し
    before = e.bal(m["usdc"], e.admin)
    assert e.send(m["bot"], plain(m, full, gain + 1))["status"] == "0x0" and e.bal(m["usdc"], e.admin) == before
    assert e.why(m["bot"], plain(m, full, 1), e.other) == u.sel("NotOwner()")
    assert why(plain(m, full, 1, [])) == ("sim_revert_protocol", "0.3:4e487b71")          # 担保を売らないと、売れ残りの確認で取り消し
    assert e.send(m["morpho"], u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""]))["status"] == "0x0"
    opened(m, "btc", 10 ** 8, 61_000 * 10 ** 6)                                # 返す額の方が大きい
    assert why(plain(m, 61_000 * 10 ** 6, 1)) == ("sim_revert_swap", "0:4e487b71")
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) == {"sim_negative"}      # 見積もりで赤字と分かるので試算しない
    opened(m, "btc", 0, 0)                                                     # もう取られた後：清算が断られ、全部取り消し
    assert why(plain(m, full, 1))[0] == "sim_revert_protocol" and e.send(m["bot"], plain(m, full, 1))["status"] == "0x0"


@need_evm
@pytest.mark.parametrize("k", ["eth", "owe_eth", "gho"])
def test_smaller_leftover_than_planned_reverts(market, k):
    """依頼を出した後に大半を先に取られた形。うちの利益が最低利益に届かないか、買った通貨が余りすぎるので、全部取り消し。"""
    m, e = market, market["e"]
    col, debt = {"eth": (10 * E18, 19_000 * 10 ** 6), "owe_eth": (4_200 * 10 ** 6, 2 * E18), "gho": (10 ** 8, 57_000 * E18)}[k]
    opened(m, k, col, debt)
    r = u.step({})
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    opened(m, k, col // 10, debt // 10)
    assert e.send(m["bot"], data)["status"] == "0x0"
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("usdc", "wbtc", "weth", "gho"))


@need_evm
def test_dust_of_bought_token_is_capped(market):
    """返す通貨の端数は 100 万分の 1 まで捨てる。それより多く余れば取り消し（利益が足りていても）。"""
    m = market
    owe = 57_000 * E18
    for short, ok in ((owe // 10 ** 6 // 2, True), (owe // 10 ** 5, False)):
        opened(m, "gho", 10 ** 8, owe, short)
        r = u.step({})
        assert (r["positive"] == 1) is ok, r
        assert ok or any(x.startswith("0.6:") for x in r["reverts"]), r


@need_evm
def test_without_an_executor_nothing_is_requested(market, monkeypatch):
    opened(market, "btc", 10 ** 8, 57_000 * 10 ** 6)
    monkeypatch.setattr(u, "RUNNER_CTX", {}, raising=False)
    r = u.step({})
    assert r["positive"] == 1 and "intents" not in r and r["errors"] == 0


@need_evm
def test_taken_by_others_is_replayed(market, monkeypatch):
    """取られた清算：1 つ前のブロックの状態で再現し、見張っていたのに出せなかったら lost_race。"""
    m = market
    st = {}
    assert u.step(st)["fail_kind"].get("no_opportunity") == 1
    opened(m, "btc", 10 ** 8, 57_000 * 10 ** 6)
    head = int(_rpc(m["e"].url, "eth_blockNumber", []), 16)
    m["e"].tx(m["usdc"], "mint(address,uint256)", m["morpho"], 1)              # 1 ブロック進める
    m["e"].tx(m["usdc"], "mint(address,uint256)", m["morpho"], 1)
    real = u.rpc
    log = {"address": m["v"]["btc"], "blockNumber": hex(head + 1), "transactionHash": "0xabc", "data": "0x" + encode(["address", "uint256", "uint256", "address"], [m["morpho"], 1, 2, m["morpho"]]).hex()}
    monkeypatch.setattr(u, "rpc", lambda a, p, timeout=20: [log, dict(log, address="0x" + "77" * 20)] if a == "eth_getLogs" else real(a, p, timeout))
    st["fwd"], st["first_block"] = head, head - 1
    res = {"fail_kind": {}, "errors": 0}
    u.study(st, res, head + 2, 2000.0)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["replay_cum"] == {"positive": 1, "other_type": 1}, st["takes"]
    assert st["takes"][0]["net_usd"] > 2000
