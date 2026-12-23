"""fb_keeper_mento_cdp_celo：偽のチェーンで動かす（ネットワークなし）。数字は 12-23 の本物の回（ブロック 86,107,598〜599）に合わせた。
後半は anvil に為替プール・補充・Uniswap v3 のまね（contracts/test/Mocks.sol）を置き、契約の利益・下限・取り消し・残り 0 を確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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
UNITDIR = ROOT / "bots" / "fb_keeper_mento_cdp_celo"
UNIT = UNITDIR / "unit.py"
SOL = UNITDIR / "live" / "Contract.sol"
SENDER = "0x734c6d8ad360dee39a72f63641da9574e1421396"
E18 = 10 ** 18
START = 86_107_598


@pytest.fixture()
def u():
    s = importlib.util.spec_from_file_location("mento_unit", UNIT)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


class Chain:
    """GBPm のプールは空。安定プールの預かり sp のうち、下限 5,000 を超えた分（全体の 2 割まで）だけ補充できる。市場は 1 GBPm ＝ market USDT。"""

    def __init__(self, u):
        self.u, self.now, self.head = u, 1_798_008_000.0, START
        self.sp, self.market, self.last, self.logs, self.down, self.calls = 5000.8474, 1.3206, 1_796_973_127, [], set(), []
        self.quote_ok, self.closed, self.sim_revert = True, False, False
        u.rpc, u.time = self.rpc, self

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s

    def refill(self):
        return max(0.0, min(self.sp * 0.2, self.sp - 5000)) if self.now >= self.last + 300 else 0.0

    def one(self, to, d, done):
        u, s, w = self.u, d[:4], lambda *x: encode(["uint256"] * len(x), [int(v) for v in x])
        name = next((k for k, v in u.POOLS.items() if to in v or (s in (u.S_CONFIG, u.S_REBALANCE) and "0x" + d[-20:].hex() == v[0])), None)
        gbp = name == "GBPm"
        if s == u.S_STATE:
            if self.closed:
                raise ValueError(u.FX_CLOSED)
            return w(E18, 1.27611 * E18 if gbp else E18, 1, 1, 0, 3333, 9999 if gbp else 500)
        if s == u.S_RESERVES:
            return w(7591 * E18, 10 ** 12 + (int(self.refill() * E18) if gbp and "GBPm" in done else 0), self.now)
        if s == u.S_CONFIG:
            return w(0, self.last, 300, 1, 0, 0, 0, 0)
        if s == u.S_SP:
            return w(int(self.sp * E18) if gbp else 6000 * E18)
        if s == u.S_REBALANCE:
            assert to == u.STRATEGY
            if not gbp or not self.refill():
                raise ValueError("be8070a8" if not gbp else "d69ce2e6")
            done.add(name)
            return b""
        if s == u.S_OUT:
            return w(E18 / 1.27995 if gbp else E18)
        assert to == u.QUOTER and self.quote_ok
        tin, tout, amt, fee, lim = decode(["(address,address,uint256,uint24,uint160)"], d[4:])[0]
        assert fee == 100 and lim == 0
        if s == u.S_QOUT:
            assert (tin, tout) == (u.USDT, u.USDM)
            return w(amt * 1.0011 / 1e12, 0, 0, 0)
        return w({u.WCELO: 0.0478, u.POOLS["GBPm"][1]: self.market}[tin] * amt / 1e12, 0, 0, 0)

    def rpc(self, method, params, timeout=0):
        self.calls.append(method)
        if method in self.down:
            raise RuntimeError("timeout")
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(200 * 10 ** 9)
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            assert hi - lo < 5000 and params[0]["address"] == self.u.STRATEGY
            return [x[0] for x in self.logs if lo <= int(x[0]["blockNumber"], 16) <= hi]
        if method == "eth_getTransactionReceipt":
            return next(x[1] for x in self.logs if x[0]["transactionHash"] == params[0])
        if method == "eth_estimateGas":
            return hex(900_000)
        d = bytes.fromhex(params[0]["data"][2:])
        if params[0]["to"] == self.u.DRY_ADDR:
            assert params[2] == self.u.dry_override() and params[0]["from"] == self.u.DRY_OWNER
            if self.sim_revert:
                raise self.u.RpcError({"code": 3, "message": "execution reverted"})
            fpmm, market, refill, pay, low = decode(["address", "address", "bool", "uint256", "uint256"], d[4:])
            assert (fpmm, market, refill, low) == (self.u.POOLS["GBPm"][0], self.u.MARKETS["GBPm"], True, 1)
            return "0x" + encode(["uint256"], [int(pay / 1e12 * (self.market / 1.27995 - 1.0011))]).hex()
        if params[0]["to"] != self.u.MULTICALL3:
            return "0x" + encode(["uint256"], [int(self.sp_before * E18)]).hex()
        out, done = [], set()
        for to, allow, data in decode(["(address,bool,bytes)[]"], d[4:])[0]:
            assert allow
            try:
                out.append((True, self.one(to, data, done)))
            except (ValueError, AssertionError) as e:
                out.append((False, bytes.fromhex(str(e)) if isinstance(e, ValueError) else b""))
        return "0x" + encode(["(bool,bytes)[]"], [out]).hex()

    def take(self, block, moved, sp_before, usdt=35.880507, to=None):
        """相手の取引（LiquidityMoved と、送り主への USDT・USDm の移動）。"""
        u, pad = self.u, lambda a: "0x" + a[2:].rjust(64, "0")
        self.sp_before, h = sp_before, "0x" + hex(block)[2:].rjust(64, "a")
        lg = {"address": u.STRATEGY, "topics": [u.T_MOVED + "0" * 56, pad(u.POOLS["GBPm"][0]), pad("0x" + "0" * 40)], "blockNumber": hex(block), "transactionHash": h,
              "data": "0x" + encode(["address", "uint256", "address", "uint256"], [u.POOLS["GBPm"][1], int(moved * E18), u.USDM, int(moved * 1.27675 * E18)]).hex()}
        to = to or u.EARNER
        tr = lambda tok, v: {"address": tok, "topics": [u.T_TRANSFER, pad(to), pad(SENDER)], "data": hex(v)}  # noqa: E731
        self.logs.append((lg, {"from": SENDER, "to": to, "gasUsed": hex(957_000), "effectiveGasPrice": hex(200 * 10 ** 9), "logs": [lg, tr(u.USDT, int(usdt * 1e6)), tr(u.USDM, int(2.4 * E18))]}))


def go(u, st):
    r = u.step(st)
    json.dumps([r, st])
    return r


def test_floor_leaves_nothing_to_take(u):
    """相手の 1 ブロック前と同じ状態：預け入れなしで動く分は 0.8474 GBPm だけ → 機会は 0。"""
    c, st = Chain(u), {}
    r = go(u, st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1}, r
    g = r["table"]["GBPm"]
    assert g["rebalance"] and g["refill"] == pytest.approx(0.8474, abs=1e-3) and g["best"] is None and g["have"] == 0
    assert r["table"]["EURm"]["why"] == "0xbe8070a8" and r["celo_usd"] == 0.0478
    c.sp = 4000.0
    assert go(u, st)["table"]["GBPm"]["why"] == "0xd69ce2e6"


def test_deposits_above_floor_open_once(u):
    """預かりが 7,000 なら 1,400 GBPm が正規に動く。続いている間は 1 回だけ数え、市場の値段が下がれば閉じる。"""
    c, st = Chain(u), {}
    c.sp = 7000.0
    r = go(u, st)
    want = 1400 * 1.3206 - 1400 * 1.27995 * 1.0011
    assert r["positive"] == r["opportunities"] == 1 and r["table"]["GBPm"]["best"]["gross_usd"] == pytest.approx(want, abs=0.01), r
    assert r["est_net_usd"] == pytest.approx(want - 900_000 * 200e9 / 1e18 * 0.0478, abs=0.01) and r["open"]["GBPm"]["first_ok"] == START
    low = decode(["address", "address", "bool", "uint256", "uint256"], bytes.fromhex(r["intents"][0]["data"][10:]))[4]
    assert len(r["intents"]) == 1 and low == pytest.approx(want / 2 * 1e6, abs=2)
    c.now += 30
    r = go(u, st)
    assert r["positive"] == 0 and r["sim_positive_now"] == 1 and r["est_net_usd"] == 0 and "intents" not in r      # 1 分以内は出し直さない
    c.now += 30
    assert len(go(u, st)["intents"]) == 1
    c.market = 1.27
    r = go(u, st)
    assert r["open"] == {} and r["fail_kind"].get("sim_negative") == 1 and r["sim_positive_now"] == 0


def test_cooldown_and_unreadable_quote(u):
    c, st = Chain(u), {}
    c.sp, c.last = 7000.0, c.now - 299
    assert go(u, st)["opportunities"] == 0
    c.now += 1
    c.quote_ok = False
    r = go(u, st)
    assert r["opportunities"] == 0 and r["table"]["GBPm"]["best"] is None and r["celo_usd"] == 0 and r["gas_usd"] == pytest.approx(0.08)   # 値段が読めないときは高めの値


def test_takes_bypass_and_race(u):
    c, st = Chain(u), {}
    go(u, st)
    c.take(START + 1, 1250.1, 5000.8474)
    c.head, c.now = START + 20, c.now + 20
    r = go(u, st)
    t = r["last_takes"][0]
    assert t["bypass"] is True and t["kept_usd"] == pytest.approx(38.2805, abs=1e-3) and t["sp_before"] == 5000.85 and r["earner_seen"] == 1
    assert r["race_cum"] == {"lost_race": 1} and "race_lost" not in r["fail_kind"]           # 下限を越えた回は、こちらの取り逃しに数えない
    c.sp = 7000.0
    go(u, st)
    c.take(START + 25, 1400, 7000.0, to="0x" + "11" * 20)
    c.head += 20
    r = go(u, st)
    assert r["last_takes"][-1]["bypass"] is False and r["last_takes"][-1]["race"] == "won_race" and r["earner_seen"] == 1 and r["scan_left"] == 0


def test_starts_at_evidence_and_scans_in_chunks(u):
    c, st = Chain(u), {}
    c.head = u.LOG_FROM + 30_000
    c.take(86_107_599, 1250.1, 5000.8474)
    r = go(u, st)
    assert r["earner_seen"] == 1 and r["scan_left"] > 0 and "race" not in r["last_takes"][0]        # 動き始める前の回は勝ち負けに数えない
    go(u, st)
    assert go(u, st)["scan_left"] == 0 and len(st["takes"]) == 1


def test_errors_are_counted(u):
    c, st = Chain(u), {}
    c.down = {"eth_getLogs"}
    r = go(u, st)
    assert r["errors"] == 1 and set(r["table"]) == set(u.POOLS)
    c.down = {"eth_call"}
    r = go(u, st)
    assert r["errors"] >= 1 and "timeout" in r["last_error"] and r["positive"] == 0


def test_weekend_is_not_an_error(u):
    c, st = Chain(u), {}
    c.sp, c.closed = 7000.0, True
    r = go(u, st)
    assert r["errors"] == 0 and r["table"] == {k: {"closed": True} for k in u.POOLS} and r["opportunities"] == 0


def test_failed_full_run_is_not_counted(u):
    c, st = Chain(u), {}
    c.sp, c.sim_revert = 7000.0, True
    r = go(u, st)
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"].get("sim_revert_swap") == 1 and "sim_negative" not in r["fail_kind"]


def test_min_profit(u):
    assert u.min_profit_for(1000, 0) == 500 and u.min_profit_for(10 ** 6, 0.5) == 750_000 and u.min_profit_for(10 ** 6, 9) == 10 ** 6


def test_gate(u):
    from agents_ds.builder import check_code
    from live import ai_live
    assert check_code(UNIT.read_text(encoding="utf-8")) == []
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    src = SOL.read_text(encoding="utf-8")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["celo"] and cfg["args_celo"] == [u.STRATEGY, u.USDM, u.USDT, u.CASH_POOL]
    assert ai_live.static_check(src, cfg["entry"]) == [] and ai_live.selector_of(src, cfg["entry"]) == "0x" + u.S_RUN.hex()
    assert u.USDT in ai_live.CASH["celo"]


# ---------- anvil ----------

def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url, u):
        self.url, self.u = url, u
        self.arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), "Bot": solc_json(SOL)["MentoRefill"]}
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def wait(self, h):
        for _ in range(300):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        r = self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex(), "gas": hex(6_000_000)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None):
        return self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}]))

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, self.u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def why(self, to, data, frm=None):
        """取り消しの理由の先頭 4 バイト（通れば None）。"""
        try:
            _rpc(self.url, "eth_call", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex()}, "latest"])
        except RuntimeError as e:
            return e.args[0]["data"][:10]
        return None

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (self.u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)


@pytest.fixture(params=[False, True], ids=["fx_is_token1", "fx_is_token0"])
def world(u, request):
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
        e = Env(url, u)
        usdm, usdt, fx = (e.deploy("Token") for _ in range(3))
        fpmm = e.deploy("MockFpmm", ["address", "address", "uint256"], [usdm, fx, int(1.28 * E18)])
        strat = e.deploy("MockStrategy")
        flip = request.param                                             # 売り場の並びは 2 通りとも通ること
        rate = int(1.32 * 10 ** 6) if flip else 10 ** 36 // int(1.32 * 10 ** 6)          # USDT は 6 桁
        market = e.deploy("MockV3", ["address", "address", "uint256"], [fx, usdt, rate] if flip else [usdt, fx, rate])
        cash = e.deploy("MockV3", ["address", "address", "uint256"], [usdt, usdm, 10 ** 30])
        for t, who in ((usdm, cash), (usdt, market), (fx, strat), (usdt, cash), (usdm, fpmm)):
            e.tx(t, "mint(address,uint256)", ["address", "uint256"], [who, 10 ** 26])
        e.tx(strat, "set(uint256)", ["uint256"], [1000 * E18])
        bot = e.deploy("Bot", ["address"] * 5, [e.admin, strat, usdm, usdt, cash])
        run = lambda refill=True, pay=1280 * E18, low=1, pool=fpmm, mk=market: u.S_RUN + encode(["address", "address", "bool", "uint256", "uint256"], [pool, mk, refill, pay, low])  # noqa: E731
        yield {"e": e, "usdm": usdm, "usdt": usdt, "fx": fx, "fpmm": fpmm, "strat": strat, "market": market, "cash": cash, "bot": bot, "run": run, "flip": flip}
    finally:
        p.terminate()


@need_evm
def test_embedded_code_matches_source(u):
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(SOL)["MentoRefill"]["bin-runtime"])


@need_evm
def test_profit_reaches_owner_and_nothing_stays(u, world):
    """補充した 1,000 枚を 1,280 で買い、1,320 で売る ＝ 40 USDT。"""
    m, e = world, world["e"]
    name = lambda s: "0x" + u.sel(s).hex()  # noqa: E731
    want = int(_rpc(e.url, "eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + m["run"]().hex()}, "latest"]), 16)
    assert want == pytest.approx(40 * 10 ** 6, abs=5)
    assert e.why(m["bot"], m["run"](low=want + 1)) == name("NotEnoughProfit(uint256,uint256)")
    e.tx(m["usdt"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 7])               # 前からある残りは利益に数えない
    assert e.why(m["bot"], m["run"](low=want + 1)) == name("NotEnoughProfit(uint256,uint256)")
    assert e.why(m["bot"], m["run"](), e.other) == name("NotOwner()")
    assert e.send(m["bot"], m["run"](low=want))["status"] == "0x1"
    assert e.bal(m["usdt"], e.admin) == want and e.bal(m["usdt"], m["bot"]) == 7 and e.bal(m["usdm"], m["bot"]) == e.bal(m["fx"], m["bot"]) == 0
    assert e.send(m["bot"], m["run"]())["status"] == "0x0"                                      # 休みの間（補充できない）は取り消し
    assert e.why(m["bot"], u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["usdt"], 7]), e.other) == name("NotOwner()")
    assert e.send(m["bot"], u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["usdt"], 7]))["status"] == "0x1"


@need_evm
def test_losses_leftovers_and_strangers_are_refused(u, world):
    m, e = world, world["e"]
    name = lambda s: "0x" + u.sel(s).hex()  # noqa: E731
    d = encode(["address"], [m["usdt"]])
    e.tx(m["usdt"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 9])
    for pool in (m["cash"], m["market"]):                                                       # 本物の売り場からでも、run の外では払わない
        assert e.send(pool, u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], d]))["status"] == "0x0"
    assert e.why(m["bot"], u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 0, d])) == name("NotPool()")
    assert e.bal(m["usdt"], m["bot"]) == 9
    assert e.why(m["bot"], m["run"](mk=m["cash"])) == name("BadPool()")
    e.tx(m["fpmm"], "setShort(bool)", ["bool"], [True])                                         # USDm が残る形
    assert e.why(m["bot"], m["run"]()) == name("Leftover()")
    e.tx(m["fpmm"], "setShort(bool)", ["bool"], [False])
    e.tx(m["market"], "setRate(uint256)", ["uint256"], [int(1.27 * 10 ** 6) if m["flip"] else 10 ** 36 // int(1.27 * 10 ** 6)])      # 市場が安い
    assert e.send(m["bot"], m["run"]())["status"] == "0x0" and e.bal(m["usdt"], m["bot"]) == 9
