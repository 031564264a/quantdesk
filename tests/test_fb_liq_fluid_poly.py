"""bots/fb_liq_fluid_poly のテスト（ネットワークなし）。契約は anvil の中の偽の金庫・プール・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_fluid_poly"
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
ZERO = "0x" + "00" * 20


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
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "take" and cfg["chains"] == [u.CHAIN]
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MORPHO, u.WETH]
    assert ai_live.static_check(sol, "take") == []
    assert ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert set(u.CASH) <= set(ai_live.CASH[u.CHAIN])            # 利益は送る係が換金できると認める通貨だけ


def test_answer_and_paths():
    assert u.answer(u.RESULT + encode(["uint256", "uint256"], [7, 9])) == (7, 9)
    assert u.answer(b"") is None and u.answer(u.PANIC + bytes(64)) is None
    key = lambda f, a, b: f"uni-{f}-{min(a, b)}-{max(a, b)}"  # noqa: E731
    pools = {key(500, u.WBTC, u.USDC): "0x01", key(500, u.WBTC, u.ETH): "0x03", key(3000, u.ETH, u.USDC): "0x04"}
    ps = u.paths(u.WBTC, u.USDC, pools)
    assert set(ps) == {(("uni", 500, u.USDC),), (("uni", 500, u.ETH), ("uni", 3000, u.USDC))}
    assert u.hops(u.WBTC, ps[1], pools) == [("0x03", 0, 0, 0, u.ETH), ("0x04", 0, 0, 0, u.USDC)]
    assert u.packed(u.ETH, (("uni", 500, u.USDC),)).hex() == u.ETH[2:] + "0001f4" + u.USDC[2:]


def test_prices_and_debt_size(monkeypatch):
    """POL と ETH の値段を取り違えない（ガスは POL、担保・利益は ETH のことがある）。"""
    q = lambda x: encode(["uint160"], [int(x ** 0.5 * 2 ** 96)])  # noqa: E731
    monkeypatch.setattr(u, "ETH_USD", {"v": 0.0})
    monkeypatch.setattr(u, "multi", lambda calls, block="latest": [(True, q(0.06 / 1e12)), (True, q(1e12 / 1500))])
    pol = u.eth_price()
    assert pol == pytest.approx(0.06) and u.ETH_USD["v"] == pytest.approx(1500)
    row = lambda tok, dec: ["0xv", u.NATIVE, tok, 18, dec]  # noqa: E731
    assert u.debt_usd(row(u.USDC, 6), 3400, pol) == pytest.approx(0.0034)
    assert u.debt_usd(row(u.WBTC, 8), 10 ** 6, pol) == pytest.approx(450)
    assert u.debt_usd(row(u.NATIVE, 18), 100 * E18, pol) == pytest.approx(6)
    assert u.usd(u.ETH, E18 // 100, pol) == pytest.approx(15) and u.usd(u.WETH, 10 * E18, pol) == pytest.approx(0.6) and u.usd(u.USDT, 10 ** 6, pol) == 1


def test_reads_are_split_when_node_runs_out_of_gas(monkeypatch):
    seen = []

    def multi(calls, block="latest"):
        seen.append(len(calls))
        if len(calls) > 2:
            raise u.RpcError({"code": -32000, "message": "out of gas"})
        return [(True, c) for c in calls]
    monkeypatch.setattr(u, "multi", multi)
    assert [b for _, b in u.multi_split(list(range(7)))] == list(range(7)) and max(seen) == 7
    monkeypatch.setattr(u, "multi", lambda *a, **k: (_ for _ in ()).throw(u.RpcError({"message": "rate limit"})))
    with pytest.raises(u.RpcError):
        u.multi_split([1, 2])                                      # ほかの断りは隠さない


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
        self.arts["FluidLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["FluidLiquidator"]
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
    """ETH = 2000 USDC、WBTC = 60000 USDC、GHO = 1 USDC。金庫は WBTC/USDC、ETH/USDC、USDC/ETH、WBTC/GHO と、別の型が 1 つ。"""
    e = anvil
    usdc, wbtc, weth, gho, usdt = (e.deploy("Token") for _ in range(5))
    morpho = e.deploy("Morpho")
    pools = {}
    v3 = e.deploy("V3Factory")
    rates = {(weth, usdc): (2000 * 10 ** 6, 10 ** 18 * E18 // (2000 * 10 ** 6)), (wbtc, usdc): (600 * E18, E18 // 600), (gho, usdc): (10 ** 6, 10 ** 12 * E18),
             (usdt, usdc): (E18 * 9999 // 10000, E18 * 9999 // 10000)}
    for (a, b), (ra, rb) in rates.items():
        p = pools[(a, b)] = e.deploy("Pool", ["address", "address", "uint256", "uint256"], [a, b, ra, rb])
        e.tx(v3, "set(address,address,uint24,address)", a, b, 500, p)
        e.tx(a, "mint(address,uint256)", p, 10 ** 26)
        e.tx(b, "mint(address,uint256)", p, 10 ** 26)
    e.tx(weth, "deposit()", value=100 * E18)                     # ほどくための ETH
    for t in (usdc, weth, usdt):
        e.tx(t, "mint(address,uint256)", morpho, 10 ** 24)
    ausd = e.deploy("Token")                                     # AUSD は Fluid DEX でしか買えない
    dex, dexes = e.deploy("FluidDex", ["address", "address"], [ausd, usdc]), e.deploy("DexFactory")
    e.tx(dexes, "add(address)", dex)
    for x in (ausd, usdc):
        e.tx(x, "mint(address,uint256)", dex, 10 ** 13)
    f = e.deploy("Factory")
    typ = ["address", "address", "uint8", "uint8"]
    v = {"btc": e.deploy("Vault", typ, [wbtc, usdc, 8, 6]), "eth": e.deploy("Vault", typ, [u.NATIVE, usdc, 18, 6], 20 * E18),
         "owe_eth": e.deploy("Vault", typ, [usdc, u.NATIVE, 6, 18]), "gho": e.deploy("Vault", typ, [wbtc, gho, 8, 18]), "ausd": e.deploy("Vault", typ, [wbtc, ausd, 8, 6])}
    for k in ("btc", "gho", "ausd"):
        e.tx(wbtc, "mint(address,uint256)", v[k], 10 ** 10)
    e.tx(usdc, "mint(address,uint256)", v["owe_eth"], 10 ** 12)
    v["mix"] = e.deploy("VaultT3", ["address"] * 3, [wbtc, usdc, usdt])        # 借金が USDC と USDT の配合
    v["mix_eth"] = e.deploy("VaultT3", ["address"] * 3, [u.NATIVE, usdc, usdt], 20 * E18)
    e.tx(wbtc, "mint(address,uint256)", v["mix"], 10 ** 10)
    for a in (*v.values(), e.deploy("OtherType")):
        e.tx(f, "add(address)", a)
    price = e.deploy("Price", ["uint160"], [int((2000 / 1e12) ** 0.5 * 2 ** 96)])
    eth_pool = e.deploy("Price", ["uint160"], [int((1e12 / 2000) ** 0.5 * 2 ** 96)])
    for k, x in {"RELAY": e.url, "FACTORY": f, "DEX_FACTORY": dexes, "MORPHO": morpho, "QUOTER": v3, "V3_FACTORY": v3, "PRICE_POOL": price, "ETH_POOL": eth_pool, "MULTICALL3": e.deploy("Multicall"),
                 "WETH": weth, "USDC": usdc, "USDT": usdt, "WBTC": wbtc, "MIDS": (usdc, weth, wbtc), "CASH": {usdc: 6, usdt: 6, weth: 18}, "WATCH_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので、0.02 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(2 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "v": v, "usdc": usdc, "usdt": usdt, "wbtc": wbtc, "weth": weth, "gho": gho, "ausd": ausd, "dex": dex, "morpho": morpho, "pool": pools[(wbtc, usdc)],
            "bot": e.deploy("FluidLiquidator", ["address"] * 3, [e.admin, morpho, weth])}


def opened(m, k, col, debt, short=0, total=None):
    m["e"].tx(m["v"][k], "set(uint256,uint256,uint256,uint256)", col, debt, short, total if total is not None else debt * 10)


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["FluidLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("k,col,debt,short,token,want", [
    ("btc", 10 ** 8, 57_000 * 10 ** 6, 0, "usdc", 3_000 * 10 ** 6),            # 1 BTC を 57,000 で
    ("eth", 10 * E18, 19_000 * 10 ** 6, 0, "usdc", 1_000 * 10 ** 6),           # ETH そのものが届く
    ("owe_eth", 4_200 * 10 ** 6, 2 * E18, 0, "weth", E18 // 10),               # ETH で返す
    ("gho", 10 ** 8, 57_000 * E18, 1, "usdc", None),                           # 返す通貨を買う。金庫が 1 wei 少なく引き取る
    ("ausd", 10 ** 8, 57_000 * 10 ** 6, 1, "usdc", None),                      # 返す通貨を Fluid DEX で買う
])
def test_unit_finds_and_real_tx_pays_owner(market, k, col, debt, short, token, want):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は owner へ、契約には何も残らない。"""
    m, e = market, market["e"]
    opened(m, k, col, debt, short)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1, r
    assert r["vaults"] == 7 and r["vaults_smart"] == 2 and r["vaults_all"] == 8                           # 別の型は外す
    before = e.bal(m[token], e.admin)
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    got = e.bal(m[token], e.admin) - before
    if want is None:
        assert 2_900 * 10 ** 6 < got < 3_100 * 10 ** 6
    else:
        assert abs(got - want) <= want // 1000
    assert got == r["candidate"]["profit_raw"]
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("usdc", "wbtc", "weth", "gho", "ausd"))
    assert int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    assert all(e.bal(m[t], e.admin) == 0 for t in ("wbtc", "gho", "ausd"))             # 換金できないものは owner にも残らない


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
    job = (m["v"]["btc"], m["usdc"], m["wbtc"], m["usdc"], 1000 * 10 ** 6, 0, True, 0, ZERO, 0, [], [(m["pool"], 0, 0, 0, m["usdc"])])
    assert e.why(m["bot"], u.S_TAKE + encode([u.JOB, "uint256"], [job, 0])) == u.PANIC      # 本当に送っても桁あふれで断られる


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    opened(m, "btc", 10 ** 8, 57_000 * 10 ** 6)
    route = [(m["pool"], 0, 0, 0, m["usdc"])]
    data = lambda amt, mp, rout=route: u.S_TAKE + encode([u.JOB, "uint256"], [(m["v"]["btc"], m["usdc"], m["wbtc"], m["usdc"], amt, 0, True, 0, ZERO, 0, [], rout), mp])  # noqa: E731
    full = 57_000 * 10 ** 6
    assert e.why(m["bot"], data(full, 3_000 * 10 ** 6 + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")   # 1 足りなくても取り消し
    assert e.why(m["bot"], data(full, 0), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(full, 0, [])) == u.sel("BadRoute()")
    assert e.send(m["morpho"], u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""]))["status"] == "0x0"
    opened(m, "btc", 10 ** 8, 61_000 * 10 ** 6)                                # 返す額の方が大きい
    assert e.why(m["bot"], data(61_000 * 10 ** 6, 0)) == u.sel("SwapShort(uint256,uint256)")
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) == {"sim_revert_swap"}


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
    u.study(st, res, head + 1 + u.LOG_LAG, 2000.0)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["replay_cum"] == {"positive": 1, "other_type": 1}, st["takes"]
    assert st["takes"][0]["net_usd"] > 2000


def test_fluid_dex_hop_direction_and_quote():
    """Fluid DEX は番地の小さい方が token0。向きと、取り消しの中身で返る見積もりを取り違えない。"""
    lo, hi = "0x" + "11" * 20, "0x" + "22" * 20
    pools = {f"fdex-0-{lo}-{hi}": "0xdex"}
    assert u.paths(hi, lo, pools) == [(("fdex", 0, lo),)]
    assert u.hops(lo, (("fdex", 0, hi),), pools) == [("0xdex", 2, 1, 0, hi)] and u.hops(hi, (("fdex", 0, lo),), pools) == [("0xdex", 2, 0, 0, lo)]
    to, d = u.quote_call(pools, hi, (("fdex", 0, lo),), 5)
    assert to == "0xdex" and d[:4] == u.S_DEXIN and d[4:36] == bytes(32) and d[-20:].hex() == u.DEAD[2:]
    assert u.quote_read((("fdex", 0, lo),), False, u.DEX_RESULT + (7).to_bytes(32, "big")) == 7
    assert u.quote_read((("fdex", 0, lo),), False, u.PANIC + bytes(32)) == 0 and u.quote_read((("uni", 500, lo),), False, bytes(31) + b"\x05") == 0


def mix(m, k, col, shares, extra=0):
    """1 持ち分 = 1.8 USDC + 0.26 USDT。"""
    m["e"].tx(m["v"][k], "set(uint256,uint256,uint256,uint256,uint256)", col, shares, 1_800_000, 260_000, extra)


@need_evm
@pytest.mark.parametrize("k,col,extra", [("mix", 10 ** 8, 0), ("mix", 10 ** 8, 7 * 10 ** 6), ("mix_eth", 10 * E18, 0)])
def test_two_token_debt_vault_pays_owner(market, k, col, extra):
    """借金が 2 通貨の配合の金庫：単位の依頼を本当に送る。比が 0.1% ほど動いても通り、余った USDT は USDC に戻って契約にも owner にも残らない。"""
    m, e = market, market["e"]
    worth = 60_000 if k == "mix" else 20_000
    shares = worth * 95 * E18 // 206                                          # 担保の値打ちの 95% 分の借金
    mix(m, k, col, shares)
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == 1 and r["candidate"]["vault"] == m["v"][k], r
    if extra:
        mix(m, k, col, shares, extra)                                         # 依頼を出した後に USDT の分が増えた
    before = e.bal(m["usdc"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    got = e.bal(m["usdc"], e.admin) - before
    assert got == pytest.approx(worth * 0.05 * 10 ** 6 - extra, rel=0.005)
    if not extra:
        assert got == r["candidate"]["profit_raw"]
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("usdc", "usdt", "wbtc", "weth")) and e.bal(m["usdt"], e.admin) == e.bal(m["wbtc"], e.admin) == 0
    assert int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0


@need_evm
def test_two_token_debt_vault_reverts(market):
    m, e = market, market["e"]
    shares = 27_000 * E18
    mix(m, "mix", 10 ** 8, shares)                                            # 55,620 ドルの借金に 60,000 ドルの担保
    pool = u.multi([(u.V3_FACTORY, u.sel("getPool(address,address,uint24)") + u.pad(m["usdc"]) + u.pad(m["usdt"]) + (500).to_bytes(32, "big"))])[0][1]
    buy, out = [("0x" + pool[-20:].hex(), 0, 0, 0, m["usdt"])], [(m["pool"], 0, 0, 0, m["usdc"])]

    def data(mp=0, two=m["usdt"], rin=buy, flash=56_000 * 10 ** 6, pay2=7_100 * 10 ** 6, debt=m["usdc"]):
        return u.S_TAKE + encode([u.JOB, "uint256"], [(m["v"]["mix"], debt, m["wbtc"], m["usdc"], flash, 0, True, shares, two, pay2, rin, out), mp])
    assert e.why(m["bot"], data(5_000 * 10 ** 6)) == u.sel("NotEnoughProfit(uint256,uint256)")
    assert e.why(m["bot"], data(), e.other) == u.sel("NotOwner()")
    bad = u.sel("BadRoute()")
    assert e.why(m["bot"], data(rin=[])) == bad and e.why(m["bot"], data(two=m["usdc"])) == bad and e.why(m["bot"], data(two=m["wbtc"])) == bad
    assert e.why(m["bot"], data(rin=[(*buy[0][:1], 1, 0, 0, m["usdt"])])) == bad and e.why(m["bot"], data(pay2=56_000 * 10 ** 6)) == bad
    assert e.why(m["bot"], data(debt=m["gho"])) == bad
    assert e.send(m["bot"], data(pay2=6_000 * 10 ** 6))["status"] == "0x0"     # 2 番目の通貨が足りなければ取り消し
    mix(m, "mix", 10 ** 8, 30_000 * E18)                                       # 61,800 ドルの借金：赤字なので出さない
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r


def test_two_token_calldata_shape():
    v = ["0x" + "11" * 20, u.ETH, u.USDC, 0, 18, u.USDT, "0x" + "22" * 20]
    assert u.smart(v) and not u.smart(v[:5]) and u.ask(v, 5)[:4] == u.S_PERFECT and u.ask(v[:5], 5)[:4] == u.S_LIQ
    assert u.debt_usd(v, 100 * E18, 0.06) == pytest.approx(206)
    from eth_abi import decode
    job, _ = decode([u.JOB, "uint256"], u.take_data(v, (1.0, u.USDC, 9, [], [], (7, 3)), 0)[4:])
    assert job[7:10] == (7, u.USDT, 3) and decode([u.JOB, "uint256"], u.take_data(v[:5], (1.0, u.USDC, 9, [], []), 0)[4:])[0][7:10] == (0, ZERO, 0)


def test_thin_pools_are_not_used(monkeypatch):
    """中身の薄いプールは見積もりのまとめ読みを out of gas で落とすので、売り場にしない。値段の分からない通貨は、分かる側だけで見る。"""
    monkeypatch.setattr(u, "ETH_USD", {"v": 1500.0})
    odd = "0x" + "99" * 20
    key = lambda f, a, b: f"uni-{f}-{min(a, b)}-{max(a, b)}"  # noqa: E731
    pools = {key(500, u.WBTC, u.USDC): "0x" + "01" * 20, key(3000, u.WBTC, u.USDC): "0x" + "02" * 20, key(500, odd, u.USDC): "0x" + "03" * 20, "fdex-0-a-b": "0xdex"}
    have = {("0x" + "01" * 20, u.USDC): 5_000 * 10 ** 6, ("0x" + "01" * 20, u.WBTC): 10 ** 7,          # 5,000 ドル・4,500 ドル
            ("0x" + "02" * 20, u.USDC): 9_000 * 10 ** 6, ("0x" + "02" * 20, u.WBTC): 10 ** 4,          # 片側が 4.5 ドル
            ("0x" + "03" * 20, u.USDC): 2_000 * 10 ** 6, ("0x" + "03" * 20, odd): 1}
    monkeypatch.setattr(u, "multi", lambda calls, block="latest": [(True, have[("0x" + d[-20:].hex(), t)].to_bytes(32, "big")) for t, d in calls])
    assert set(u.thick(pools, 0.06)) == {key(500, u.WBTC, u.USDC), key(500, odd, u.USDC), "fdex-0-a-b"}


def test_three_step_route_ends_with_bridged_usdc():
    key = lambda f, a, b: f"uni-{f}-{min(a, b)}-{max(a, b)}"  # noqa: E731
    pools = {key(500, u.WBTC, u.ETH): "0x01", key(500, u.ETH, u.USDCE): "0x02", key(100, u.USDCE, u.USDC): "0x03"}
    assert u.paths(u.WBTC, u.USDC, pools) == [(("uni", 500, u.ETH), ("uni", 500, u.USDCE), ("uni", 100, u.USDC))]
    assert u.paths(u.WBTC, u.USDT, pools) == [] and u.paths(u.USDC, u.USDT, pools) == []


def test_refused_logs_rest_then_continue_from_the_same_block(monkeypatch):
    calls = []

    def refuse(m, p, timeout=20):
        calls.append(p[0]["fromBlock"])
        raise u.RpcError({"code": -32005, "message": "no capacity for lane paper"})
    monkeypatch.setattr(u, "rpc", refuse)
    st, res = {"vaults": [["0x" + "11" * 20]], "fwd": 1000}, {"fail_kind": {}, "errors": 0}
    u.study(st, res, 2000, 0.06)
    u.study(st, res, 2100, 0.06)                                   # 休んでいる間は聞かない
    assert len(calls) == 1 and res["errors"] == 1 and st["fwd"] == 1000
    st["log_rest"] = 0
    u.study(st, res, 2200, 0.06)                                   # 休みが明けたら同じ所から
    assert calls == [hex(1000)] * 2
