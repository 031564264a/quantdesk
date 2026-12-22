"""bots/fb_liq_morpho_polygon のテスト。前半はネットワークなし。後半は anvil に Morpho・オラクル・集中流動性のプールのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコード（本番の契約と、大きさを探す道具 contracts/Prober.sol）と、デプロイした契約の両方で、利益・返済・取り消しを確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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

UNIT = "fb_liq_morpho_polygon"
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
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "0xf1be16254ee4ca9466e5a757690e9a49eb6d696e9fb8b1825b8ed1c0c3bf4fc0"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == [u.CHAIN] and cfg["args_" + u.CHAIN] == [u.MORPHO]     # - の入ったチェーン名の引数が読める
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_RUN.hex()
    assert set(u.DECIMALS) <= set(ai_live.CASH[u.CHAIN])                          # 利益が残る通貨はどれも換金できるお金


def test_contract_differs_from_the_reviewed_code_only_by_the_unsold_check():
    """bots/fb_liq_morpho_kaia の契約（12-22 に paper-judge が確かめた）に、売り残しの取り消しの 4 行だけを足した。"""
    code = lambda t: [ln for ln in t.replace("\r\n", "\n").split("\n") if not ln.strip().startswith("//")]  # noqa: E731
    old, new = code((ROOT / "bots/fb_liq_morpho_kaia/live/Contract.sol").read_text(encoding="utf-8")), code(SOL)
    added = [ln.strip() for ln in new if ln not in old]
    assert added == ["error Unsold(uint256 left, uint256 want);", "uint256 keep = IERC20(tokenIn).balanceOf(address(this)) - amountIn;",
                     "uint256 left = IERC20(tokenIn).balanceOf(address(this));", "if (left > keep) revert Unsold(left, keep);"]
    assert [ln for ln in new if ln.strip() not in added] == old


def test_only_plain_collateral():
    """予測市場の持ち分などを担保にした市場は通さない。"""
    assert sorted(u.COLLS.values()) == ["WBTC", "WETH", "WPOL", "wstETH"] and all(len(a) == 42 and a == a.lower() for a in (*u.COLLS, *u.DECIMALS, *u.FACTORIES))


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


def test_scan_shrinks(monkeypatch):
    m, b, by, top = "0x" + "aa" * 32, "0x" + "22" * 20, "0x" + "33" * 20, 10 ** 6
    t = lambda x: "0x" + u.pad(x).hex()  # noqa: E731
    logs = [{"topics": [u.T_LIQ, m, t(by), t(b)], "blockNumber": hex(top + 900), "transactionHash": "0x2"},
            {"topics": [u.T_BORROW, m, t("0x" + "44" * 20), t(by)], "blockNumber": hex(top - 5), "transactionHash": "0x3"}]
    assert u.T_BORROW == "0x570954540bed6b1304a87dfe815a5eda4a648f7097a16240dcd85c9b5fd42a43"   # 実際のログ（ブロック 0x98f7d26）の値

    def rpc(method, p, timeout=20):
        f, to = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        if to - f + 1 > 700:
            raise u.RpcError({"message": "block range too large"})
        return [x for x in logs if f <= int(x["blockNumber"], 16) <= to]
    monkeypatch.setattr(u, "rpc", rpc)
    st, res, got = {"fwd": top}, {"fail_kind": {}, "errors": 0}, []
    for _ in range(6):
        got += u.scan(st, top + 1200, res)
    assert got == [(top + 900, "0x2", by, b + m)] and st["fwd"] == top + 1200 - u.LOG_LAG + 1
    assert st["seen"][m] == ["0x" + "44" * 20] and st["back"] < top - 1000                # Borrow の onBehalf を借り手に足す・昔の側も進む


def test_old_logs_denied_does_not_stop_the_new_side(monkeypatch):
    """昔のログを持たない提供元に断られたら、昔の側だけ 1 時間休む。新しい側の幅は変えず、失敗（errors）にも数えない。"""
    top, asked = 10 ** 7, []

    def rpc(method, p, timeout=20):
        asked.append(int(p[0]["fromBlock"], 16))
        if asked[-1] < top - 1000:
            raise u.RpcError({"code": -32001, "message": "Historical queries outside the latest 128 blocks require an API key"})
        return []
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"fwd": top}, {"fail_kind": {}, "errors": 0}
    u.scan(st, top + 100, res)
    assert res["fail_kind"] == {"back_logs_denied": 1} and res["errors"] == 0 and st["fwd"] == top + 100 - u.LOG_LAG + 1
    n = len(asked)
    u.scan(st, top + 200, res)
    assert len(asked) == n + 1 and st["fwd"] == top + 200 - u.LOG_LAG + 1 and st["chunk"] == u.LOG_CHUNK


def test_seen_borrowers_without_the_api():
    """API が何も返さなくても、ログで見つけた人と最初の一覧の人を見る。ふだんは健全度の低かった人だけ。"""
    st = {}
    assert u.known(st) == {m: sorted(us) for m, us in u.SEED.items()} and u.known(st, False) == {}
    assert all(len(m) == 66 and all(len(a) == 42 for a in us) for m, us in u.SEED.items())
    st.update({"users": {"m1": ["a"]}, "seen": {"m1": ["b"], "m2": ["c"]}, "hot": {"m2": ["c"]}})
    assert u.known(st) == {"m1": ["a", "b"], "m2": ["c"]} and u.known(st, False) == {"m1": ["a"], "m2": ["c"]}


def test_api_keeps_old_list_on_failure(monkeypatch):
    m, a = "0x" + "AB" * 32, "0x" + "CD" * 20
    monkeypatch.setattr(u, "api", lambda q, v: {"marketPositions": {"items": [{"user": {"address": a}, "market": {"marketId": m}}]}})
    st, res = {}, {"fail_kind": {}, "errors": 0}
    u.refresh_users(st, 1000.0, res)
    assert st["users"] == {m.lower(): [a.lower()]}
    monkeypatch.setattr(u, "api", lambda q, v: (_ for _ in ()).throw(ValueError("down")))
    u.refresh_users(st, 1030.0, res)                                                # 60 秒たつまでは聞かない
    assert res["fail_kind"] == {}
    u.refresh_users(st, 1100.0, res)
    assert res["fail_kind"] == {"api_error": 1} and st["users"] == {m.lower(): [a.lower()]}


def test_judge():
    st = {"first_block": 10, "watched": ["am", "bm"], "episodes": {"am": {"block": 90, "net_usd": 1.0}}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge(st, [(100, "0x1", "0xz", "am"), (101, "0x2", "0xz", "bm"), (102, "0x3", "0xz", "cm")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1} and st["episodes"] == {}


def test_same_position_is_not_asked_again():
    st, p = {}, {"key": "k", "shares": 100}
    assert u.ask(st, p, 1000, 50) == 1 and u.ask(st, p, 1100, 60) == 0                   # 同じ持ち高・利益もほぼ同じ
    assert u.ask(st, p, 1300, 61) == 1 and u.ask(st, {**p, "shares": 90}, 1300, 62) == 1    # 利益が 2 割増えた・持ち高が変わった
    assert u.ask(st, {**p, "shares": 90}, 1300, 62 + u.REISSUE_BLOCKS) == 1


def test_sizes():
    p = {"mp": ("", "", "", "", 86 * 10 ** 16), "shares": 1000, "coll": 800, "debt": 1000, "limit": 990}
    assert u.sizes_of(p, u.ONE) == [(0, 1000), (800, 0)] and u.sizes_of(p, u.ONE * 3 // 8) == [(0, 375)]
    assert u.sizes_of({**p, "limit": 880}, u.ONE // 4) == [(200, 0)]                            # 担保が借金に足りない人は担保の側で数える


def test_best_size_finds_the_peak(monkeypatch):
    """売り場が浅い：道ごとに、増やすほど値段が下がる利益の曲線を置く。山は道 0 が 1/100、道 1 が 1/700。"""
    peak, calls = {"a": (90.0, 1 / 100), "b": (30.0, 1 / 700)}, []

    def probe(p, asks, kinds):
        calls.append(len(asks))
        out = []
        for s, sh, r in asks:
            top, at = peak[r]
            x = sh / p["shares"] / at
            out.append(int(top * (2 * x - x * x) * 1e6) if 0 < x < 2 else None)
        return out
    monkeypatch.setattr(u, "probe", probe)
    p = {"mp": ("", "", "", "", 86 * 10 ** 16), "shares": 10 ** 18, "coll": 10 ** 9, "debt": 3 * 10 ** 11, "limit": 29 * 10 ** 10}
    v, s, sh, r, part = u.best_size(p, ["b", "a"], {})
    assert r == "a" and v > 0.97 * 90e6 and s == 0 and sh == p["shares"] * round(part * u.ONE) // u.ONE and sum(calls) < 45, (v, part, calls)
    assert u.best_size(p, [], {}) is None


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
    """WETH 担保・USDC 借入の市場 1 つ。1 WETH = 1500 ドル。"""
    e = anvil
    us, wk = sorted(e.deploy("Token") for _ in range(2))                            # 実物と同じく token0 = USDC
    morpho, ora, irm, fac = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Irm"), e.deploy("Factory")
    pool = e.deploy("MockPool", ["address", "address", "uint256", "uint256"], [us, wk, E18, 1500 * 10 ** 6])
    e.tx(pool, "setSqrt(uint160)", ["uint160"], [int((1e12 / 1500) ** 0.5 * 2 ** 96)])
    wp = e.deploy("Token")
    ppool = e.deploy("MockPool", ["address", "address", "uint256", "uint256"], [*sorted((wp, us)), 1, 1])     # ガス代の通貨の値段だけに使う
    e.tx(ppool, "setSqrt(uint160)", ["uint160"], [int((0.075 / 1e12) ** 0.5 * 2 ** 96)])                       # 1 POL = 0.075 ドル
    e.tx(fac, "add(address,address,uint24,address)", ["address", "address", "uint24", "address"], [wk, us, 500, pool])
    e.tx(ora, "set(uint256)", ["uint256"], [1500 * 10 ** 6 * 10 ** 36 // E18])
    for t, who in ((us, pool), (wk, morpho), (wk, pool)):
        e.tx(t, "mint(address,uint256)", ["address", "uint256"], [who, 10 ** 30])
    mp = (us, wk, ora, irm, 77 * 10 ** 16)
    e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [mp])
    from Crypto.Hash import keccak
    mid = "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [mp])).hexdigest()
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "USDC": us, "WETH": wk, "MIDS": (wk, us), "WPOL": wp, "COLLS": {wk: "WETH"}, "DECIMALS": {us: 6, wk: 18}, "FACTORIES": {fac: ("uint24", (100, 500))}, "PRICE_POOL": pool, "POL_POOL": ppool, "MULTICALL3": e.deploy("Multicall"),
                 "api": lambda q, v: {"marketPositions": {"items": [{"user": {"address": USER}, "market": {"marketId": mid}}]}}, "LOG_LAG": 3, "NEAR_SEC": 0, "SEED": {}}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(300 * 10 ** 9) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(debt, coll):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(mid[2:]), USER, debt, coll])
    return {"e": e, "wk": wk, "us": us, "morpho": morpho, "ora": ora, "irm": irm, "pool": pool, "put": put, "mid": mid, "bot": e.deploy("Bot", ["address", "address"], [e.admin, morpho])}


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]["bin-runtime"])
    assert cut(u.PROBER[2:]) == cut(solc_json(UNITDIR / "contracts" / "Prober.sol")["Prober"]["bin-runtime"])


@need_evm
def test_price_drop_full_repay_and_real_send(world):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 1325 * E18 // 1500)                                          # 上限 1020 USDC：健全
    st = {}
    r = u.step(st)
    assert r["watching"] == 1 and r["liquidatable"] == 0 and r["errors"] == 0 and "intents" not in r, r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1440 * 10 ** 6 * 10 ** 36 // E18])           # 値下がり：上限 979
    r = u.step(st)
    c = r["candidates"][0]
    # 1000 USDC を返す → 担保 1000 × 1.0741 / 1440 を 1500 で売る
    lif = 1 / (1 - 0.3 * 0.23)
    assert r["eth_usd"] == pytest.approx(1500, rel=1e-3) and r["pol_usd"] == pytest.approx(0.075, rel=1e-3) and c["gas_usd"] == pytest.approx(c["gas"] * 300e-9 * 0.075, rel=1e-2)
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
    m["put"](1000 * 10 ** 6, int(1298.825 / 1500 * E18))                                          # 上限 1000.095…：約 950 秒で割れる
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
    m["put"](1000 * 10 ** 6, 1325 * E18 // 1500)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1440 * 10 ** 6 * 10 ** 36 // E18])
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [E18 // 12])                        # 約 125 ドル分しか売れない
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and 0.1 < c["part"] < 0.112 and c["profit"] > 0, r          # 小さく分けた形に下げる
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [E18 // 10 ** 7])
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_revert_swap" and r["positive"] == 0 and "intents" not in r
    u.step(st2 := {})
    assert len(st2["stuck"]) == 1                                                    # 売れなかった人は、寸前の見張りを止めない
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


@need_evm
def test_works_without_the_api(world, monkeypatch):
    """API が落ちていても、前に見つけた借り手を見て機会を出す。割れたのが全員の読み直しの間でも、健全度の低かった人は毎回見る。"""
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 1325 * E18 // 1500)
    monkeypatch.setattr(u, "api", lambda q, v: (_ for _ in ()).throw(ValueError("down")))
    st = {"seen": {m["mid"]: [USER]}}
    r = u.step(st)
    assert r["watching"] == 1 and st["hot"] == {m["mid"]: [USER]} and r["fail_kind"]["api_error"] == 1, r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1440 * 10 ** 6 * 10 ** 36 // E18])
    r = u.step(st)
    assert r["candidates"][0]["result"] == "sim_ok" and r["positive"] == 1, r


@need_evm
def test_prober_matches_single_calls_and_leaves_no_trace(world):
    """1 回の eth_call で並べて試した結果が、1 つずつ試した結果と同じ（前の試しが次に影響しない）。"""
    m, e = world, world["e"]
    m["put"](20_000 * 10 ** 6, 1325 * E18 // 75)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1440 * 10 ** 6 * 10 ** 36 // E18])
    st = {}
    r = u.step(st)
    assert r["candidates"][0]["part"] == 1.0 and r["candidates"][0]["result"] == "sim_ok", r
    _, rows = u.read(st, u.load_markets(st, 0))
    p, way, bad = rows[0], [[m["pool"], 0, m["us"]]], [[m["pool"], 1, m["us"]]]
    sizes = [p["shares"], p["shares"] // 3, p["shares"] // 3, p["shares"] * 2, p["shares"]] + [p["shares"] // d for d in range(5, 11)]
    kinds = {}
    got = u.probe(p, [(0, s, bad if i == 4 else way) for i, s in enumerate(sizes)], kinds)
    assert got[3] is got[4] is None and sum(kinds.values()) == 2 and got[1] == got[2]
    assert [g for i, g in enumerate(got) if i not in (3, 4)] == [u.simulate(p, 0, s, way) for i, s in enumerate(sizes) if i not in (3, 4)]


@need_evm
def test_unsold_collateral_reverts(world):
    """売り場が途中で尽きて、売れた分だけで借金を返せる場合：前の契約は担保を契約に残した。今は全部取り消す。"""
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 1325 * E18 // 1500)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1440 * 10 ** 6 * 10 ** 36 // E18])
    st, call = {}, None
    _, rows = u.read(st | {"users": {m["mid"]: [USER]}}, {m["mid"]: [m["us"], m["wk"], m["ora"], m["irm"], 77 * 10 ** 16]})
    p, way = rows[0], [[m["pool"], 0, m["us"]]]
    call = u.liq_data(p, 0, p["shares"], way, 1)
    e.tx(m["pool"], "setPartial(bool)", ["bool"], [True])
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [70 * E18 // 100])                     # 受け取る担保 約 0.746 のうち 0.70 だけ買う（1,050 USDC ＝ 借金より多い）
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], call)["status"] == "0x0" and e.bal(m["wk"], m["bot"]) == 0 and e.bal(m["us"], e.admin) == before
    with pytest.raises(u.RpcError) as x:
        u.simulate(p, 0, p["shares"], way)
    assert x.value.data[:10] == "0x" + u.sel("Unsold(uint256,uint256)").hex() and u.REVERTS[x.value.data[:10]] == "sim_revert_swap"
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [E18])                                # 売り切れるなら、同じ取引が通る
    assert e.send(m["bot"], call)["status"] == "0x1" and e.bal(m["wk"], m["bot"]) == e.bal(m["us"], m["bot"]) == 0 and e.bal(m["us"], e.admin) > before


@need_evm
def test_other_collateral_is_ignored(world, monkeypatch):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 1325 * E18 // 1500)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1440 * 10 ** 6 * 10 ** 36 // E18])
    monkeypatch.setattr(u, "COLLS", {"0x" + "99" * 20: "WBTC"})
    r = u.step({})
    assert r["watching"] == 0 and r["opportunities"] == 0 and "intents" not in r


@need_evm
def test_waiting_for_the_pool_price(world, monkeypatch):
    """割れているのに売り場の値段が安くて売れない人（証拠：ブロック 98,480,900〜98,481,196 の 0x0af11de5）は、次の回に見張り直し、値段が戻ったらその回のうちに取る。"""
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 1325 * E18 // 1500)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1470 * 10 ** 6 * 10 ** 36 // E18])               # 割れていて、割引は 7.4%
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [1])                                            # いまは売れない
    st = {}
    r = u.step(st)
    assert r["candidates"][0]["result"] == "sim_revert_swap" and len(st["stuck"]) == 1 and "woke" not in r, r
    monkeypatch.setattr(u, "NEAR_SEC", 20)
    naps = []

    def nap(x):
        naps.append(x)
        if len(naps) == 3:
            e.tx(m["pool"], "cap(uint256)", ["uint256"], [2 ** 255])
    monkeypatch.setattr(u.time, "sleep", nap)
    r = u.step(st)
    assert r["woke"] == 1 and r["looks"] == 4 and r["candidates"][0]["result"] == "sim_ok" and r["positive"] == 1 and st["stuck"] == [], r
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [1])
    e.tx(m["ora"], "set(uint256)", ["uint256"], [1100 * 10 ** 6 * 10 ** 36 // E18])               # 焦げ付き（健全度 0.75）は待たない
    u.step(st)
    n = len(naps)
    r = u.step(st)
    assert r["looks"] == 1 and len(naps) == n, r
