"""bots/fb_liq_fraxlend_hyperevm のテスト（ネットワークなし）。契約は anvil の中の偽の貸し借り・売り場・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_fraxlend_hyperevm"
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
M6 = 10 ** 6
RATE = 24_841_529_858            # 12-23 05:20 の本物の利率（1 秒ごと、1e18 分のいくつ。年 約 78%）
WHO = "0x231b4d3ad5b07d1ae6be86eb667f3e8e413304a9"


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


# 12-23 に公開 RPC で読んだ本物の値（MK はブロック 54608829、VEN は 16:33 JST の最新）
MK = {"ex": 855195702148889597, "rate": RATE, "tb": 40208099253, "ts": 30933524811, "max": 83000}
VEN = {"bal": [2761461041, 1142335797, 1105869172], "rates": [1169433 * 10 ** 24, 10 ** 30, 10 ** 30], "amp": 20000, "fee": 4000000,
       "offpeg": 50000000000, "admin": 5000000000, "sqrt": 84379853691964043712069405899, "liq": 21434806505, "hl": 1.0001949, "hype_usd": 66.7,
       "v3_out": 444511706, "dirty": 9000, "clean": 10000, "proto": 1000}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.PAIR, "0xf1fb0dd74661d78d01bc0cd4644ee46ba4c7c2eb57979a42570d0bad2a14522e"):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "take" and cfg["chains"] == [u.CHAIN]
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.LENDER, u.USDC]
    assert ai_live.static_check(sol, "take") == []
    assert ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert set(u.CASH) <= set(ai_live.CASH[u.CHAIN]) and u.USDT0 not in ai_live.CASH[u.CHAIN]     # USD₮0 のままでは送れないので USDC に替える
    # 12-23 に受領書で読んだイベントの印と、BorrowerSolvent の印
    assert u.T_LIQ.startswith("0x821de4e1") and u.T_BORROW.startswith("0x01348584") and u.T_ADDCOL.startswith("0xa3243575")
    assert u.sel("BorrowerSolvent()").hex() == "75e595fa"


def test_curve_model_matches_real_get_dy():
    """12-23 に本物の get_dy が返した値と 1 単位まで同じ。"""
    for dx, a, b in ((24, 27833351, 27821956), (637, 727647409, 725914200), (3000, 1138296884, 1101990733), (10000, 1140810558, 1104377902)):
        assert u.curve_sell(VEN, VEN["bal"], 1, dx * M6)[0] == a and u.curve_sell(VEN, VEN["bal"], 2, dx * M6)[0] == b


def test_real_liquidation_is_predicted_to_the_second():
    """証拠の 1 件目：1 つ前のブロック（取られる 1 秒前）の値から、あと 1 秒と出る。大きさと分け方も。"""
    row = u.standing(MK, WHO, 531353782, 711623200)
    assert row[2] == 690665734 and row[4] == 83000 and row[5] == 1
    assert u.seized(MK, VEN, 690665751, 711623200) == 637375143       # 受領書の担保の受け取り
    ps = u.plans(MK, dict(VEN, bal=[2644445727, 1189260520, 1194441042]), row)      # そのブロックの Curve の残り。相手の残りは 45.63
    assert ps[0][1] == 531353782 and 45 * M6 < ps[0][0] < 46 * M6 and ps[0][3][0] and ps[0][3][1]
    assert ps[1][1] < ps[0][1]


def test_eta_and_size_limits():
    far = u.standing(MK, WHO, 531353782, 780 * M6)                    # 担保が 1 割多い：約 45 日後
    assert 30 * 86400 < far[5] < 60 * 86400
    assert u.standing(MK, WHO, 0, 5 * M6)[5] == 10 ** 12 and u.standing(MK, WHO, 10 ** 9, 0)[5] == 10 ** 12
    big = u.standing(MK, WHO, 10 ** 10, 10 ** 10 * MK["tb"] // MK["ts"] * MK["ex"] // 10 ** 18 * 1000 // 831)
    p = u.plans(MK, VEN, big)[0]
    assert big[5] == 0 and p[0] > 50 * M6 and p[1] < 10 ** 10 // 4     # 1.3 万ドルの借金でも、売り場の深さに合わせて一部だけ返す
    assert sum(p[3]) <= u.MAX_SELL
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 10}) == 500
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 400}) == 600


def test_errors_are_counted_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Max retries exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


def test_look_back_finds_every_change_without_reading_all_logs(monkeypatch):
    """借り手を、合計の変わり目を二分して探す。新しい方から順に全部見つけ、契約ができる前まで来たら止まる。"""
    who = ["0x" + f"{k:02x}" * 20 for k in (1, 2, 3)]
    events = {4_000_100: who[0], 4_000_900: who[1], 30_123_456: who[2]}              # ブロック → 借りた人
    logs = []

    def book(b):
        n = sum(1 for e in events if e <= b)
        return [n * 100, n * 7]

    def rpc(m, p, timeout=20):
        assert m == "eth_getLogs"
        lo, hi = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        logs.append((lo, hi))
        if len(logs) == 1:
            raise RuntimeError("block range too large")
        return [{"topics": [u.T_BORROW, "0x" + "0" * 24 + w[2:]], "data": "0x", "blockNumber": hex(b)} for b, w in events.items() if lo <= b <= hi]
    monkeypatch.setattr(u, "book", book)
    monkeypatch.setattr(u, "rpc", rpc)
    st, n = {"who": []}, 0
    while st.get("seek", {}).get("sig") != [0, 0] and n < 50:
        u.look_back(st, {"fail_kind": {}, "errors": 0}, 54_650_000)
        json.dumps(st)                                                 # 状態は保存できる形
        n += 1
    assert st["who"][0] == who[2] and set(st["who"]) == set(who) and n < 10
    assert logs[0] == logs[1] and all(hi - lo < u.SEEK_LOGS for lo, hi in logs) and len(logs) <= 5      # 断られた範囲は飛ばさず読み直す
    st = {"who": [], "cover": 0.999}
    u.look_back(st, {"fail_kind": {}, "errors": 0}, 54_650_000)
    assert st["seek"]["sig"] is None                                   # ほぼ全員が分かっていれば探さない


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["FraxlendLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["FraxlendLiquidator"]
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
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(2_900_000)}]))

    def tx(self, to, sig, *args):
        types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
        assert self.send(to, u.sel(sig) + encode(types, list(args)))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def why(self, to, data, frm=None):
        """取り消しの中身（最初の 4 バイト）。"""
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(2_900_000)}, "latest"]}, timeout=10).json()
        return bytes.fromhex(j["error"]["data"][2:10])

    def later(self, sec):
        _rpc(self.url, "evm_increaseTime", [sec])
        _rpc(self.url, "evm_mine", [])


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
    """売り場の値段は本物に近い形：Curve 1.155、v3 型 1.134、USDHL・USDC は 1 対 1、HYPE 66.7 ドル。"""
    e = anvil
    whlp, usdt0, usdhl, usdc = (e.deploy("Token") for _ in range(4))
    lender, mc = e.deploy("Morpho"), e.deploy("Multicall")
    pair = e.deploy("Pair", ["address", "address", "uint64"], [usdt0, whlp, RATE])
    curve = e.deploy("Curve", ["address"] * 3 + ["uint256"], [whlp, usdt0, usdhl, 11550])
    v3 = lambda a, b, sq, n: e.deploy("V3", ["address", "address", "uint160", "uint256"], [a, b, sq, n])  # noqa: E731
    pools = {"V3": v3(whlp, usdt0, VEN["sqrt"], 1_134_000), "HL_POOL": v3(usdhl, usdt0, 2 ** 96, M6), "OUT_POOL": v3(usdt0, usdc, 2 ** 96, 999_900),
             "HYPE_POOL": v3(usdhl, usdt0, int((66.7e-12) ** 0.5 * 2 ** 96), M6)}
    mint = lambda t, to, x: e.tx(t, "mint(address,uint256)", to, x)  # noqa: E731
    mint(usdt0, lender, 10 ** 12)
    mint(whlp, pair, 10 ** 12)
    for t, x in ((whlp, 2761 * M6), (usdt0, 1142 * M6), (usdhl, 1106 * M6)):
        mint(t, curve, x)
    mint(usdt0, pools["V3"], 444 * M6)
    mint(usdt0, pools["HL_POOL"], 10 ** 12)
    mint(usdc, pools["OUT_POOL"], 10 ** 12)
    S = u.step_of
    legs = ((S(curve, True, 1, usdt0),), (S(curve, True, 2, usdhl), S(pools["HL_POOL"], False, 0, usdt0)), (S(pools["V3"], False, 0, usdt0),))
    for k, x in {"RELAY": e.url, "LENDER": lender, "PAIR": pair, "WHLP": whlp, "USDT0": usdt0, "USDHL": usdhl, "USDC": usdc, "CASH": {usdc: 6}, "CURVE": curve,
                 "MULTICALL3": mc, "LEGS": legs, "WATCH_SEC": 0, **pools}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので、0.25 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(25 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "pair": pair, "curve": curve, "toks": (usdc, whlp, usdt0, usdhl), "lender": lender, **pools,
            "bot": e.deploy("FraxlendLiquidator", ["address"] * 3, [e.admin, lender, usdc])}


def opened(m, who, debt, ltv=0.8301):
    """割合が ltv の借り手を作る。"""
    m["e"].tx(m["pair"], "open(address,uint256,uint256)", who, debt, int(debt * 0.855195702148889597 / ltv))


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["FraxlendLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("debt", [26 * M6, 690 * M6, 9000 * M6])
def test_unit_finds_and_real_tx_pays_owner(market, debt):
    """記録から借り手を見つけ、単位が出した依頼をデプロイした契約に本当に送る：利益は USDC で owner へ。契約にも owner にもほかの通貨は残らない。"""
    m, e = market, market["e"]
    opened(m, WHO, debt)
    opened(m, "0x" + "22" * 20, 50 * M6, 0.5)                             # 健全な借り手
    st = {}
    first = u.step(st)
    assert first["fail_kind"] == {"no_opportunity": 1}, first
    assert set(st["who"]) == {WHO, "0x" + "22" * 20} and "cover" in st   # 最初の回は一覧を集めるだけ
    r = u.step(st)
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1 and r["debtors"] == 2 and r["cover"] > 0.999, r
    before = e.bal(m["toks"][0], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    got, c = e.bal(m["toks"][0], e.admin) - before, r["candidate"]
    assert abs(got - c["profit_raw"]) <= 2 + got // 10 ** 5                # 1〜2 秒ぶんの利息だけずれる
    assert 0.055 < got / 1e6 / c["repay"] < 0.075 and c["gas"] < u.SIM_GAS
    assert (c["repay"] < 2300) if debt > 2300 * M6 else abs(c["repay"] - debt / 1e6) < 0.01
    assert all(e.bal(t, m["bot"]) == 0 for t in m["toks"])
    assert all(e.bal(t, e.admin) == 0 for t in m["toks"][1:])


@need_evm
def test_interest_alone_opens_it_at_the_predicted_second(market):
    m, e = market, market["e"]
    opened(m, WHO, 690 * M6, 0.8299)
    st = {"who": [WHO]}
    r = u.step(st)
    eta = r["near"][0][3]
    assert r["open_now"] == 0 and 3000 < eta < 8000
    e.later(eta - 20)
    r = u.step(st)
    assert r["open_now"] == 0 and 0 < r["near"][0][3] <= 21
    e.later(21)
    r = u.step(st)
    assert r["open_now"] == 1 and len(r["intents"]) == 1


@need_evm
def test_same_opportunity_is_not_sent_again_until_it_changes(market):
    m, st = market, {"who": [WHO]}
    opened(m, WHO, 100 * M6)
    a, b = u.step(st), u.step(st)
    assert len(a["intents"]) == 1 and a["positive"] == 1
    assert "intents" not in b and b["positive"] == 0 and b["sim_positive_now"] == 1 and b["errors"] == 0
    st["episodes"][-1]["sent_block"] -= u.RESEND_BLOCKS                 # 時間がたてば出し直す（数えるのは 1 回のまま）
    c = u.step(st)
    assert len(c["intents"]) == 1 and c["positive"] == 0
    m["e"].tx(m["pair"], "setCollateral(address,uint256)", WHO, 500 * M6)      # 担保を足して健全に戻ったら閉じる
    assert u.step(st)["fail_kind"] == {"no_opportunity": 1} and "gone_block" in st["episodes"][-1]


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    opened(m, WHO, 200 * M6)
    mk, rows = u.people({"who": [WHO]})
    plan = u.plans(mk, u.venues(), rows[0])[0]
    good = u.simulate(WHO, plan, 66.7, 10 ** 8)["profit_raw"]
    data = lambda mp, p=plan, w=WHO: u.take_data(w, p, mp)  # noqa: E731
    assert e.why(m["bot"], data(good + 1000)) == u.sel("NotEnoughProfit(uint256,uint256)")
    assert e.why(m["bot"], data(0), e.other) == u.sel("NotOwner()")
    opened(m, "0x" + "33" * 20, 50 * M6, 0.5)
    assert e.why(m["bot"], data(0, w="0x" + "33" * 20)) == u.sel("BorrowerSolvent()")
    push = u.sel("push(address,uint256,bytes)") + encode(["address", "uint256", "bytes"], [m["bot"], 1, b""])
    assert e.why(m["lender"], push) == u.sel("BadCallback()")                      # 他人が始めた呼び戻し
    assert e.why(m["V3"], u.sel("push(address)") + encode(["address"], [m["bot"]])) == u.sel("BadCallback()")
    only = lambda k: (0, plan[1], plan[2], tuple(sum(plan[3]) if i == k else 0 for i in range(3)))  # noqa: E731
    e.tx(m["V3"], "setMaxIn(uint256)", 10 * M6)                                    # 浅くて途中までしか売れない → 売れ残りを持ち帰らず取り消し
    assert e.why(m["bot"], data(0, only(2))) == u.sel("Leftover(address,uint256)")
    e.tx(m["OUT_POOL"], "setMaxIn(uint256)", 1)                                    # USDC に替えきれない → 取り消し
    assert e.why(m["bot"], data(0)) == u.sel("Leftover(address,uint256)")
    e.tx(m["OUT_POOL"], "setMaxIn(uint256)", 10 ** 12)
    e.tx(m["curve"], "setPrice(uint256)", 10800)                                   # 引き合う値段は約 1.084
    assert e.why(m["bot"], data(0, only(0))) == u.sel("SwapShort(uint256,uint256)")
    r = u.step({"who": [WHO]})
    assert r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) <= {"sim_revert_swap", "sim_revert_route"}, r


@need_evm
def test_payout_must_reach_cash(market):
    """最後の両替の行き先が違えば通さない。道が借入の通貨に戻らなければ通さない。"""
    m, e = market, market["e"]
    opened(m, WHO, 100 * M6)
    leg = [(0, [u.LEGS[0][0]])]
    enc = lambda legs, pay: u.S_TAKE + encode([u.JOB, "uint256"], [(m["pair"], WHO, 50 * M6, 60 * M6, legs, pay), 0])  # noqa: E731
    ok = u.step_of(m["OUT_POOL"], False, 0, u.USDC)
    assert e.why(m["bot"], enc(leg, u.step_of(m["HL_POOL"], False, 0, u.USDHL))) == u.sel("BadRoute()")
    assert e.why(m["bot"], enc([(0, [u.LEGS[1][0]])], ok)) == u.sel("BadRoute()")
    assert e.why(m["bot"], enc([], ok)) == u.sel("BadRoute()")


@need_evm
def test_taken_by_others_is_replayed(market):
    """取られた清算：1 つ前のブロックの状態で再現し、見張っていたのに出せなかったら lost_race。塵は数えない。"""
    m, e = market, market["e"]
    e.tx(m["toks"][2], "mint(address,uint256)", e.admin, 10 ** 10)
    e.tx(m["toks"][2], "approve(address,uint256)", m["pair"], 10 ** 10)
    st = {}
    u.step(st)
    opened(m, WHO, 200 * M6)
    shares = int(_rpc(e.url, "eth_call", [{"to": m["pair"], "data": "0x" + (u.S_SHARES + u.pad(WHO)).hex()}, "latest"]), 16)
    e.tx(m["pair"], "liquidate(uint128,uint256,address)", 10, 2 ** 60, WHO)
    e.tx(m["pair"], "liquidate(uint128,uint256,address)", shares - 10, 2 ** 60, WHO)
    e.later(1)
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["replay_cum"] == {"positive": 1, "dust": 1}, r
    assert st["takes"][-1]["who"] == WHO and 11 < st["takes"][-1]["net_usd"] < 14
