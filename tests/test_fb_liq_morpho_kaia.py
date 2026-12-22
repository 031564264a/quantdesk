"""bots/fb_liq_morpho_kaia のテスト。前半はネットワークなし。後半は anvil に Morpho・オラクル・PancakeSwap v3 型のプールのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードと、デプロイした契約の両方で、利益・返済・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_liq_morpho_kaia"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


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
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "0x2734e804a4cfbf015473c7c9b2acab389073fe34639c1d84dc42a4b16b3387d2"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == [u.CHAIN] and cfg["args_" + u.CHAIN] == [u.MORPHO]     # - の入ったチェーン名の引数が読める
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_RUN.hex()
    assert set(u.DECIMALS) == set(ai_live.CASH[u.CHAIN]) and ai_live.NATIVE_CG[u.CHAIN] == "kaia"
    assert '"' + UNIT + '"' in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")      # 12-22 paper-judge が契約を確かめて載せた
    assert all(len(m) == 66 for m in u.SEEDS) and sum(map(len, u.SEEDS.values())) == 42


def test_contract_is_the_live_one_plus_one_guarded_callback():
    base = (ROOT / "live/bots/liq_morpho_base/contracts/src/MorphoLiquidator.sol").read_text(encoding="utf-8").replace("\r\n", "\n")
    sol = SOL.replace("\r\n", "\n")
    i = sol.index("\n    /// 同じもの。Kaia")
    j = sol.index("\n    /// 契約に残ったトークン")
    assert sol[:i] + sol[j:] == base
    from live import ai_live
    bad = sol[:i] + sol[i:j].replace("if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();", "") + sol[j:]
    assert any("pancakeV3SwapCallback" in p for p in ai_live.static_check(bad, "liquidate"))


def test_cross_time_of_the_real_case():
    """0x5ee14982…（ブロック 235707674）：1 つ前のブロックの状態から、割れる時刻を 1 秒の違いで当てる。"""
    at, last = 1797913628, 1797827992
    p = {"shares": 14240403582503516158976927205, "tba": 15147061863229914499987, "tbs": 14242293562702172786341272180, "rate": 56387079156, "last": last,
         "limit": u.limit_of(15693374144012681338562, 1127594830000000000000000000000000000, 86 * 10 ** 16)}
    assert abs(u.cross_in(p, at - 600) - 600) <= 1 and u.cross_in(p, at + 1) == 0
    assert u.debt_of(p["shares"], p["tba"], p["tbs"]) < p["limit"]                # 利息なしの見方では健全
    assert u.cross_in({**p, "rate": 0}, at) is None


def test_min_profit():
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


def test_scan_shrinks_and_learns_new_borrowers(monkeypatch):
    m, a, b, by = list(u.SEEDS)[0], "0x" + "11" * 20, "0x" + "22" * 20, "0x" + "33" * 20
    t = lambda x: "0x" + u.pad(x).hex()  # noqa: E731
    top = u.SEEDED_TO
    logs = [{"topics": [u.T_BORROW, m, t(a), t(by)], "blockNumber": hex(top + 5), "transactionHash": "0x1"},
            {"topics": [u.T_LIQ, m, t(by), t(b)], "blockNumber": hex(top + 900), "transactionHash": "0x2"}]

    def rpc(method, p, timeout=20):
        f, to = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        if to - f + 1 > 700:
            raise u.RpcError({"message": "block range too large"})
        return [x for x in logs if f <= int(x["blockNumber"], 16) <= to]
    monkeypatch.setattr(u, "rpc", rpc)
    st, res, got = {}, {"fail_kind": {}, "errors": 0}, []
    for _ in range(6):
        got += u.scan(st, top + 1200, res)
    assert got == [(top + 900, "0x2", by, b + m)] and {a, b} <= set(st["users"][m]) and st["fwd"] == top + 1200 - u.LOG_LAG + 1
    assert a not in u.SEEDS[m]                                                     # 元の一覧は書き換えない


def test_judge():
    st = {"first_block": 10, "watched": ["am", "bm"], "episodes": {"am": {"block": 90, "net_usd": 1.0}}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge(st, [(100, "0x1", "0xz", "am"), (101, "0x2", "0xz", "bm"), (102, "0x3", "0xz", "cm")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1} and st["episodes"] == {}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]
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
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def view(self, to, sig, types=(), args=()):
        return bytes.fromhex(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()}, "latest"])[2:])

    def bal(self, tok, who):
        return u.word(self.view(tok, "balanceOf(address)", ["address"], [who]))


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


USER = "0x" + "77" * 20


@pytest.fixture
def world(anvil, monkeypatch):
    """WKAIA 担保・USDT 借入の市場 1 つ。1 WKAIA = 0.025 ドル。"""
    e = anvil
    wk, us = sorted(e.deploy("Token") for _ in range(2))                            # 実物と同じく token0 = WKAIA
    morpho, ora, irm, fac = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Irm"), e.deploy("Factory")
    pool = e.deploy("MockPool", ["address", "address", "uint256", "uint256"], [wk, us, 25_000, E18])       # 1e18 WKAIA → 0.025e6 USDT
    e.tx(pool, "setSqrt(uint160)", ["uint160"], [int((0.025 / 1e12) ** 0.5 * 2 ** 96)])
    e.tx(fac, "add(address,address,uint24,address)", ["address", "address", "uint24", "address"], [wk, us, 1000, pool])
    e.tx(ora, "set(uint256)", ["uint256"], [25_000 * 10 ** 36 // E18])
    for t, who in ((us, pool), (wk, morpho), (wk, pool)):
        e.tx(t, "mint(address,uint256)", ["address", "uint256"], [who, 10 ** 30])
    mp = (us, wk, ora, irm, 77 * 10 ** 16)
    e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [mp])
    from Crypto.Hash import keccak
    mid = "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [mp])).hexdigest()
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "USDT": us, "WKAIA": wk, "DECIMALS": {us: 6, wk: 18}, "FACTORY": fac, "PRICE_POOL": pool, "MULTICALL3": e.deploy("Multicall"),
                 "SEEDS": {mid: (USER,)}, "SEEDED_TO": 0, "NEAR_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(25 * 10 ** 9) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(debt, coll):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(mid[2:]), USER, debt, coll])
    return {"e": e, "wk": wk, "us": us, "morpho": morpho, "ora": ora, "irm": irm, "pool": pool, "put": put, "mid": mid, "bot": e.deploy("Bot", ["address", "address"], [e.admin, morpho])}


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]["bin-runtime"])


@need_evm
def test_price_drop_full_repay_and_real_send(world):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 53_000 * E18)                                          # 上限 1020 USDT：健全
    st = {}
    r = u.step(st)
    assert r["watching"] == 1 and r["liquidatable"] == 0 and r["errors"] == 0 and "intents" not in r, r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])           # 値下がり：上限 979
    r = u.step(st)
    c = r["candidates"][0]
    # 1000 USDT を返す → 担保 1000 × 1.0741 / 0.024 を 0.025 で売る
    lif = 1 / (1 - 0.3 * 0.23)
    assert c["result"] == "sim_ok" and c["part"] == 1.0 and c["profit"] / 1e6 == pytest.approx(1000 * lif * 25 / 24 - 1000, rel=1e-3) and c["by_interest"] == 0, r
    assert r["positive"] == r["sim_positive_step"] == 1 and u.step(st)["positive"] == 0      # 同じ機会は 1 回だけ
    data, before = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["us"], e.admin)
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"                       # owner 以外は呼べない
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["us"], e.admin) - before == c["profit"] and e.bal(m["us"], m["bot"]) == e.bal(m["wk"], m["bot"]) == 0
    assert e.send(m["bot"], data)["status"] == "0x0"                                    # 2 回目は健全なので取り消し
    _rpc(e.url, "anvil_mine", [hex(5)])                                               # ログは先頭から数ブロック遅れて読む
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["watching"] == 0                        # ログから清算を読んで数える


@need_evm
def test_interest_only_crossing(world):
    m, e = world, world["e"]
    e.tx(m["irm"], "set(uint256)", ["uint256"], [10 ** 11])                            # 1 秒 1e-7
    m["put"](1000 * 10 ** 6, 51_953 * E18)                                          # 上限 1000.095…：約 950 秒で割れる
    r = u.step({})
    left = r["nearest"][0]["next_cross_sec"]
    assert r["liquidatable"] == 0 and 900 < left < 1000, r
    _rpc(e.url, "evm_increaseTime", [left - 20])
    _rpc(e.url, "evm_mine", [])
    assert u.step({})["liquidatable"] == 0
    _rpc(e.url, "evm_increaseTime", [30])
    _rpc(e.url, "evm_mine", [])
    r = u.step({})
    assert r["liquidatable"] == 1 and r["candidates"][0]["by_interest"] == 1 and r["candidates"][0]["result"] == "sim_ok" and r["positive"] == 1, r


@need_evm
def test_thin_pool_and_not_enough_profit(world):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 53_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [5_000 * E18])                        # 5,000 WKAIA 分しか売れない
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == 0.1 and c["profit"] > 0, r          # 小さく分けた形に下げる
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [100 * E18])
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_revert_swap" and r["positive"] == 0 and "intents" not in r
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [2 ** 255])
    p = {"mp": (m["us"], m["wk"], m["ora"], m["irm"], 77 * 10 ** 16), "user": USER}
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], u.liq_data(p, 0, 10 ** 15, [[m["pool"], 0, m["us"]]], 10 ** 12))["status"] == "0x0"      # 最低利益に届かなければ全部取り消し
    assert e.bal(m["us"], e.admin) == before


@need_evm
def test_callbacks_cannot_be_called_by_others(world):
    m, e = world, world["e"]
    e.tx(m["us"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 10 ** 9])
    a = e.deploy("Attacker")
    assert decode(["bool", "bool", "bool"], e.view(a, "hit(address)", ["address"], [m["bot"]])) == (False, False, False)
    assert e.send(a, u.sel("hit(address)") + encode(["address"], [m["bot"]]))["status"] == "0x1" and e.bal(m["us"], m["bot"]) == 10 ** 9
