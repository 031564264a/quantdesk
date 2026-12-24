"""bots/fb_liq_fraxlend_frax のテスト（ネットワークなし）。契約は anvil の中の偽の貸し借り・借り先・売り場で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_fraxlend_frax"
UNITDIR = ROOT / "bots" / UNIT
SRC = UNITDIR / "contracts" / "src" / "FraxlendLiquidator.sol"
sys.path.insert(0, str(ROOT))
E18, M6 = 10 ** 18, 10 ** 6
WHO, SAFE = "0x231b4d3ad5b07d1ae6be86eb667f3e8e413304a9", "0x" + "22" * 20
EV = "0xda49377881e9905334ffc988f556574019d53d6ccfab0db8e04d071b19ee59e7"


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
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
PAIR = next(iter(u.MARKETS))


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
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src and "intents\"" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, PAIR, EV):
        assert key in man
    assert EV in src and "塵" in src
    assert not (UNITDIR / "live").exists()                              # 塵の証拠しか無いので本番用は付けない
    sol = SRC.read_text(encoding="utf-8")
    assert ai_live.static_check(sol, "take") == [] and ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert u.USDC in ai_live.CASH[u.CHAIN] and u.FRXUSD not in ai_live.CASH[u.CHAIN]      # frxUSD のままでは送れないので USDC に替える
    assert u.T_LIQ.startswith("0x821de4e1") and u.T_BORROW.startswith("0x01348584")      # 受領書・記録で読んだ印
    assert u.sel("BorrowerSolvent()").hex() == "75e595fa"


def test_routes_end_in_frxusd():
    for name, route in u.MARKETS.values():
        assert route[-1][4] == u.FRXUSD and all(h[1] in (0, 1) and h[2] != h[3] for h in route), name
    assert u.PAYOUT[4] == u.USDC


def test_evidence_receipt_is_reproduced_to_the_wei():
    """証拠の取引：1 つ前のブロックの値段と受領書の返済額から、受け取った担保が 1 単位まで合う。"""
    mk = {"ex": 3005408593412877682, "clean": 10000, "dirty": 9000, "proto": 2000}
    assert u.seized(mk, 22368232934899, 74180281602087) == 71810470822679      # 受け取りの計算だけは、返済額（…900）の切り捨て側を使う
    assert u.seized(mk, 22368232934900, 10 ** 12) == 98 * 10 ** 10       # 担保が足りなければ、あるだけ（2% を引く）


def test_standing_and_min_profit():
    mk = {"ex": 3 * E18, "tb": 125, "ts": 100, "max": 75000}
    r = u.standing(mk, PAIR, WHO, 80 * E18, 400 * E18)
    assert r[3] == 100 * E18 and r[5] == 75000
    assert u.standing(mk, PAIR, WHO, 5, 0)[5] == 0
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 10}) == 500
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 400}) == 600


def test_errors_are_counted_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Max retries exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["positive"] == 0


def test_look_back_finds_every_borrower(monkeypatch):
    """合計の変わり目を二分して、市場ごとに借り手を全部見つける。断られた範囲は飛ばさない。"""
    p2 = list(u.MARKETS)[1]
    events = {(PAIR, 4_000_100): "01", (PAIR, 4_000_900): "02", (p2, 30_123_456): "03"}
    logs = []

    def rpc(m, p, timeout=20):
        lo, hi, pair = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16), p[0]["address"][0]
        logs.append((lo, hi))
        if len(logs) == 1:
            raise RuntimeError("block range too large")
        return [{"address": q, "topics": [u.T_BORROW, "0x" + "0" * 24 + w * 20], "data": "0x", "blockNumber": hex(b)} for (q, b), w in events.items() if q == pair and lo <= b <= hi]
    monkeypatch.setattr(u, "sums", lambda pair, b: sum(1 for q, e in events if q == pair and e <= b))
    monkeypatch.setattr(u, "rpc", rpc)
    st = {"who": {p: [] for p in u.MARKETS}, "cover": {p: 1.0 for p in list(u.MARKETS)[2:]}}
    for _ in range(40):
        u.look_back(st, {"fail_kind": {}, "errors": 0})
        json.dumps(st)
    assert sorted(st["who"][PAIR]) == ["0x" + "01" * 20, "0x" + "02" * 20] and st["who"][p2] == ["0x" + "03" * 20]
    assert logs[0] == logs[1] and all(hi - lo < u.SEEK_LOGS for lo, hi in logs)
    assert list(st["seek"]) == [PAIR, p2]                                # 全員見えている市場は探さない


def test_look_back_starts_with_the_most_hidden_debt(monkeypatch):
    """見えていない借金の多い組から探す（並び順だと 1 つ目の組が枠を使い切り、後ろの組が進まなかった）。"""
    ps = list(u.MARKETS)
    asked = []

    def sums(pair, b):
        asked.append(pair)
        return 7                                  # どこまで下っても変わらない（1 つ目の組が枠を使い切る形）
    monkeypatch.setattr(u, "sums", sums)
    st = {"who": {p: [] for p in ps}, "cover": {ps[0]: 0.97, ps[1]: 0.76, ps[3]: 0.0, **{p: 1.0 for p in (ps[2], ps[4], ps[5])}},
          "hidden": {ps[0]: 448.0, ps[1]: 14735.0, ps[3]: 82676.0}}
    u.look_back(st, {"fail_kind": {}, "errors": 0})
    assert set(asked) == {ps[3]} and len(asked) == u.BACK_CALLS      # 枠はいちばん見えていない組に使う
    assert st["seek"][ps[3]]["hi"] < u.SEED_BLOCK and st["seek"][ps[0]]["hi"] == u.SEED_BLOCK
    st["hidden"][ps[3]], st["cover"][ps[3]], asked[:] = 0.0, 1.0, []  # 見つけ終わったら次に多い組へ
    u.look_back(st, {"fail_kind": {}, "errors": 0})
    assert set(asked) == {ps[1]}


def test_read_logs_takes_borrower_from_repay(monkeypatch):
    """返済の記録は 2 番目が借り手（1 番目は払った人）。清算の記録だけを返す。"""
    w = lambda x: "0x" + "0" * 24 + x * 20
    logs = [{"address": PAIR, "topics": [u.T_REPAY, w("aa"), w("bb")], "data": "0x"},
            {"address": PAIR, "topics": [u.T_BORROW, w("cc"), w("dd")], "data": "0x"},
            {"address": PAIR, "topics": [u.T_LIQ, w("ee")], "data": "0x"}]
    seen = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: seen.append(p[0]["topics"][0]) or logs)
    st = {"who": {p: [] for p in u.MARKETS}}
    liqs = u.read_logs(st, 1, 2)
    assert st["who"][PAIR] == ["0x" + "bb" * 20, "0x" + "cc" * 20, "0x" + "ee" * 20] and liqs == [logs[2]]
    assert u.T_REPAY in seen[0] and u.T_REPAY == "0x" + u.kec(b"RepayAsset(address,address,uint256,uint256)").hex()


def test_alt_source_reads_depth_and_caches(monkeypatch):
    """dUSD の発行額ごとに、手に入る frxUSD と往復の目減りを残す。10 分は読み直さない。読めない額は 0。"""
    calls = []

    def multi(cs, block="latest"):
        to, data = cs[0]
        calls.append(to)
        x = int.from_bytes(data[-32:], "big")
        if to == u.DUSD_SFRX and data[4:36] == u.word(0):            # dUSD → sfrxUSD（6 桁 → 18 桁、1.25 dUSD で 1 枚）
            return [(x <= 10_000 * 10 ** 6, u.word(x * 10 ** 12 * 4 // 5))]
        if to == u.DUSD_SFRX:                                        # sfrxUSD → dUSD（0.1% 引かれる）
            return [(True, u.word(x * 5 // 4 // 10 ** 12 * 999 // 1000))]
        return [(True, u.word(x * 5 // 4 if data[:4] == u.sel("previewRedeem(uint256)") else x * 4 // 5))]
    monkeypatch.setattr(u, "multi", multi)
    st = {}
    rows = u.alt_source(st, 1000.0)
    assert rows[0] == [2000, 2000.0, 2.0] and rows[1] == [10000, 10000.0, 10.0] and rows[2] == [15000, 0.0, None]
    n = len(calls)
    assert u.alt_source(st, 1000.0 + u.ALT_SEC - 1) == rows and len(calls) == n
    u.alt_source(st, 1000.0 + u.ALT_SEC + 1)
    assert len(calls) > n
    json.dumps(st)


def test_scan_reads_twice_and_retries_refused_range(monkeypatch):
    asked, refuse = [], [True]

    def rpc(m, p, timeout=20):
        rng = (int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16))
        if refuse:
            refuse.pop()
            raise RuntimeError("block range too large")
        asked.append(rng)
        return []
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"who": {p: [] for p in u.MARKETS}}, {"fail_kind": {}, "errors": 0}
    head = u.SEED_BLOCK + 9000
    for _ in range(4):
        u.scan(st, res, head)
    seen = [b for a, z in asked for b in (a, z)]
    assert res["fail_kind"] == {"rpc_range": 1} and min(seen) == u.SEED_BLOCK
    assert st["fwd"] == head - u.LOG_LAG + 1 and st["again"] > u.SEED_BLOCK + 7000
    assert sum(z - a + 1 for a, z in asked) == st["fwd"] + st["again"] - 2 * u.SEED_BLOCK      # 2 回ずつ、すき間も重なりも無い


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["FraxlendLiquidator"] = solc_json(SRC)["FraxlendLiquidator"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def receipt(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        code = "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()
        r = self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": code, "gas": hex(6_000_000)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None):
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(u.SIM_GAS)}]))

    def tx(self, to, sig, *args):
        types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
        assert self.send(to, u.sel(sig) + encode(types, list(args)))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.S_BAL + u.pad(who)).hex()}, "latest"]), 16)

    def why(self, to, data, frm=None):
        """取り消しの中身（最初の 4 バイト）。"""
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(u.SIM_GAS)}, "latest"]}, timeout=10).json()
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
    """2 つの市場：WFRAX（1 段・番号 uint256）と sfrxETH（int128 → uint256 の 2 段）。値段は 12-24 に近い形。借り先の残高は 560 frxUSD。"""
    e = anvil
    frxusd, frxeth, wfrax, sfrx, usdc = (e.deploy("Token") for _ in range(5))
    vault, mc = e.deploy("Vault"), e.deploy("Multicall")
    pw = e.deploy("Pair", ["address", "address", "uint256"], [frxusd, wfrax, 32 * 10 ** 17])
    pe = e.deploy("Pair", ["address", "address", "uint256"], [frxusd, sfrx, 56 * 10 ** 13])
    curve = lambda a, b, c, k, p, d: e.deploy("Curve", ["address"] * 3 + ["bool", "uint256", "uint256"], [a, b, c, k, p, d])  # noqa: E731
    tri = curve(frxusd, frxeth, wfrax, True, 31 * 10 ** 16, 60_000 * E18)
    eth = curve(frxusd, frxeth, wfrax, True, 1500 * E18, 20 * E18)
    lst = curve(frxeth, sfrx, sfrx, False, 118 * 10 ** 16, 10 ** 6 * E18)
    out = curve(frxusd, usdc, usdc, False, 1_004_000, 10 ** 7 * E18)
    for t, to, x in ((frxusd, vault, 560 * E18), (wfrax, pw, 10 ** 24), (sfrx, pe, 10 ** 24), (frxusd, tri, 10 ** 24), (frxusd, eth, 10 ** 24), (frxeth, lst, 10 ** 24), (usdc, out, 10 ** 15)):
        e.tx(t, "mint(address,uint256)", to, x)
    mk = {pw: ("WFRAX", [(tri, 1, 2, 0, frxusd)]), pe: ("sfrxETH", [(lst, 0, 1, 0, frxeth), (eth, 1, 1, 0, frxusd)])}
    for k, x in {"RELAY": e.url, "VAULT": vault, "FRXUSD": frxusd, "FRXETH": frxeth, "WFRAX": wfrax, "USDC": usdc, "MULTICALL3": mc, "P_TRI": tri,
                 "PAYOUT": (out, 0, 0, 1, usdc), "MARKETS": mk, "SEED_BLOCK": 1, "AGAIN_LAG": 1}.items():
        monkeypatch.setattr(u, k, x)
    return {"e": e, "wfrax": pw, "eth": pe, "vault": vault, "tri": tri, "lst": lst, "out": out, "toks": (usdc, frxusd, frxeth, wfrax, sfrx),
            "bot": e.deploy("FraxlendLiquidator", ["address"] * 3, [e.admin, vault, usdc])}


def opened(m, pair, who, debt, ltv):
    e, p = m["e"], m[pair]
    ex = int(_rpc(e.url, "eth_call", [{"to": p, "data": "0x" + u.sel("lo()").hex()}, "latest"]), 16)
    e.tx(p, "open(address,uint256,uint256)", who, debt, int(debt * ex // E18 / ltv))


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(SRC)["FraxlendLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("pair,debt,low,high", [("wfrax", 100, 4.5, 7), ("wfrax", 5000, 12, 20), ("eth", 300, 10, 22)])
def test_unit_finds_and_real_tx_pays_owner(market, pair, debt, low, high):
    """記録から借り手を見つけ、最良の案をデプロイした契約に本当に送る：利益は USDC で owner へ。ほかの通貨はどこにも残らない。"""
    m, e = market, market["e"]
    opened(m, pair, WHO, debt * E18, 0.7505)
    opened(m, pair, SAFE, 50 * E18, 0.5)
    st = {}
    for _ in range(4):
        _rpc(e.url, "evm_mine", [])
    u.step(st)                                                           # 最初の回は一覧を集めるだけ
    assert set(st["who"][m[pair]]) == {WHO, SAFE}
    r = u.step(st)
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1 and r["debtors"] == 2 and r["open_now"] == 1, r
    assert r["book"][u.MARKETS[m[pair]][0]]["cover"] == 1.0
    c = r["candidate"]
    assert low < c["net_usd"] < high and c["repay"] <= min(debt, 560)
    mks, rows, cash, usd = u.look({m[pair]: [WHO]})
    row, plan = u.best_of(mks[m[pair]], rows[0], cash, usd, 10 ** 6)
    before = e.bal(m["toks"][0], e.admin)
    assert e.send(m["bot"], u.take_data(rows[0], plan, u.min_profit_for(row)))["status"] == "0x1"
    assert e.bal(m["toks"][0], e.admin) - before == row["profit_raw"] == c["profit_raw"]
    assert all(e.bal(t, m["bot"]) == 0 for t in m["toks"]) and all(e.bal(t, e.admin) == 0 for t in m["toks"][1:])
    assert e.bal(m["toks"][1], m["vault"]) == 560 * E18


@need_evm
def test_same_opportunity_counts_once_and_closes(market):
    m, st = market, {"who": {}}
    opened(m, "wfrax", WHO, 100 * E18, 0.7505)
    for _ in range(4):
        _rpc(m["e"].url, "evm_mine", [])
    u.step(st)
    a, b = u.step(st), u.step(st)
    assert a["positive"] == 1 and b["positive"] == 0 and b["sim_positive_now"] == 1 and b["est_net_usd"] == 0
    m["e"].tx(m["wfrax"], "setRate(uint256)", 3 * E18)                    # 担保が値上がりして健全に戻る
    c = u.step(st)
    assert c["fail_kind"] == {"no_opportunity": 1} and "gone_block" in st["episodes"][-1]
    near = c["book"]["WFRAX"]["near"][0]
    assert near[0] == WHO and 5 < near[2] < 7                             # あと約 6% の値下がりで割れる


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    opened(m, "wfrax", WHO, 200 * E18, 0.7505)
    opened(m, "wfrax", SAFE, 50 * E18, 0.5)
    mks, rows, cash, usd = u.look({m["wfrax"]: [WHO, SAFE]})
    row, plan = u.best_of(mks[m["wfrax"]], rows[0], cash, usd, 10 ** 6)
    data = lambda mp, r=rows[0]: u.take_data(r, plan, mp)  # noqa: E731
    assert e.why(m["bot"], data(row["profit_raw"] + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")
    assert e.why(m["bot"], data(0), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["toks"][0], 0]), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(0, rows[1])) == u.sel("BorrowerSolvent()")
    # 他人が Vault から始めた呼び戻しは受け付けない
    push = u.sel("flashLoan(address,address[],uint256[],bytes)") + encode(["address", "address[]", "uint256[]", "bytes"], [m["bot"], [m["toks"][1]], [1], b""])
    assert e.why(m["vault"], push, e.other) == u.sel("BadCallback()")
    e.tx(m["tri"], "setMaxIn(uint256)", E18)                              # 途中までしか売れない → 取り消し
    assert e.why(m["bot"], data(0)) == u.sel("Leftover(address,uint256)")
    e.tx(m["tri"], "setMaxIn(uint256)", 2 ** 255)
    e.tx(m["out"], "setMaxIn(uint256)", 1)                                # USDC に替えきれない → 取り消し
    assert e.why(m["bot"], data(0)) == u.sel("Leftover(address,uint256)")
    e.tx(m["out"], "setMaxIn(uint256)", 2 ** 255)
    e.tx(m["vault"], "setFee(uint256)", 100 * E18)                        # 手数料が利益を超える → 取り消し
    assert e.why(m["bot"], data(0)) == u.sel("SwapShort(uint256,uint256)")
    # 契約に frxUSD が残っていても、足りない返済の穴埋めに使わない
    e.tx(m["toks"][1], "mint(address,uint256)", m["bot"], 1000 * E18)
    assert e.why(m["bot"], data(0)) == u.sel("SwapShort(uint256,uint256)")
    e.tx(m["vault"], "setFee(uint256)", 0)
    e.tx(m["tri"], "setPrice(uint256)", 28 * 10 ** 16)                    # 売値が契約の値段より 1 割安い → 案が出ない
    r = u.step({"who": {m["wfrax"]: [WHO]}})
    assert r["positive"] == 0 and r["fail_kind"].get("sim_negative") == 1, r


@need_evm
def test_payout_and_route_must_be_right(market):
    m, e = market, market["e"]
    opened(m, "wfrax", WHO, 100 * E18, 0.7505)
    usdc, frxusd = m["toks"][:2]
    enc = lambda route, pay: u.S_TAKE + encode([u.JOB, "uint256"], [(m["wfrax"], WHO, 40 * E18, 60 * E18, route, pay), 0])  # noqa: E731
    good = [(m["tri"], 1, 2, 0, frxusd)]
    assert e.why(m["bot"], enc(good, (m["tri"], 1, 0, 1, m["toks"][2]))) == u.sel("BadRoute()")
    assert e.why(m["bot"], enc([], u.PAYOUT)) == u.sel("BadRoute()")
    assert e.why(m["bot"], enc([(m["tri"], 2, 2, 0, frxusd)], u.PAYOUT)) == u.sel("BadRoute()")
    assert e.send(m["bot"], enc(good, u.PAYOUT))["status"] == "0x1"         # 正しい道なら通る


@need_evm
def test_taken_by_others_is_replayed_once(market):
    """取られた清算：1 つ前のブロックの状態で再現し、見張っていたのに出せなかったら lost_race。塵は数えず、読み直しでも 2 度数えない。"""
    m, e = market, market["e"]
    e.tx(m["toks"][1], "mint(address,uint256)", e.admin, 10 ** 21)
    e.tx(m["toks"][1], "approve(address,uint256)", m["wfrax"], 10 ** 21)
    st = {}
    u.step(st)
    opened(m, "wfrax", WHO, 200 * E18, 0.7505)
    e.tx(m["wfrax"], "liquidate(uint128,uint256,address)", 10, 2 ** 60, WHO)
    e.tx(m["wfrax"], "liquidate(uint128,uint256,address)", 160 * E18 - 10, 2 ** 60, WHO)
    for _ in range(4):
        _rpc(e.url, "evm_mine", [])
    for _ in range(3):
        u.step(st)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["replay_cum"] == {"dust": 1, "positive": 1}, st["takes"]
    assert st["takes"][-1]["who"] == WHO and 9 < st["takes"][-1]["net_usd"] < 14
