"""live/bots/liq_morpho_base のテスト（ローカル EVM で MockMorpho を置いて確かめる）。"""
import importlib.util
import json
import os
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
BOTDIR = ROOT / "live" / "bots" / "liq_morpho_base"


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


spec = importlib.util.spec_from_file_location("liq_morpho_base_bot", BOTDIR / "bot.py")
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)
ANVIL, FORGE = tool("anvil"), tool("forge")
need_evm = pytest.mark.skipif(not (ANVIL and FORGE), reason="anvil/forge が無い")


def test_math_matches_morpho():
    # 借入 shares 1e6×100 → assets 100（tba=100,tbs=100e6）
    assert bot.to_assets(100 * 10 ** 6, 100, 100 * 10 ** 6) == 100
    # 担保 100、価格 1（1e36）、lltv 0.86：借入 87 は清算できる、86 はできない
    assert bot.liquidatable(87, 100, 10 ** 36, 86 * 10 ** 16)
    assert not bot.liquidatable(86, 100, 10 ** 36, 86 * 10 ** 16)


def test_selector_and_override():
    assert bot.S_LIQ == bot.sel(
        "liquidate((address,address,address,address,uint256),address,uint256,uint256,(address,uint8,address)[],uint256)")
    o = bot.dry_override()[bot.DRY_ADDR]
    assert o["code"] == bot.RUNTIME and len(o["stateDiff"]) == 2


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(100):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


def _deploy(url, frm, name, types=(), args=()):
    art = json.loads((BOTDIR / "contracts" / "out" / "MorphoLiquidator.t.sol" / f"{name}.json").read_text())
    code = art["bytecode"]["object"] + encode(list(types), list(args)).hex()
    return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "data": code, "gas": hex(8_000_000)}]))["contractAddress"]


def _tx(url, frm, to, sig, types, args):
    data = "0x" + (bot.sel(sig) + encode(types, args)).hex()
    assert _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(2_000_000)}]))["status"] == "0x1"


@pytest.fixture(scope="module")
def env():
    subprocess.run([FORGE, "build", "-q"], cwd=BOTDIR / "contracts", check=True)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--chain-id", "8453", "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    admin = _rpc(url, "eth_accounts", [])[0]
    loan = _deploy(url, admin, "Token", ["bool"], [False])
    coll = _deploy(url, admin, "Token", ["bool"], [False])
    morpho = _deploy(url, admin, "MockMorpho", ["uint256", "uint256", "uint256"], [500, 10 ** 24, 10 ** 24])
    pool = _deploy(url, admin, "MockCLPool", ["address", "address", "uint256", "uint256"], [coll, loan, 1, 1])
    _tx(url, admin, coll, "mint(address,uint256)", ["address", "uint256"], [morpho, 10 ** 24])
    _tx(url, admin, loan, "mint(address,uint256)", ["address", "uint256"], [pool, 10 ** 24])
    yield {"url": url, "loan": loan, "coll": coll, "morpho": morpho, "pool": pool}
    p.terminate()


@need_evm
def test_dryrun_simulate_picks_profit(env, monkeypatch):
    monkeypatch.setattr(bot, "RELAY", env["url"])
    monkeypatch.setattr(bot, "MORPHO", env["morpho"])
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger.json"), None)
    mid = "0x" + "11" * 32
    b.params[mid] = (env["loan"], env["coll"], "0x" + "22" * 20, "0x" + "33" * 20, 86 * 10 ** 16)
    # 工場は anvil に無いので、ルートは見つけた体で渡す（Aerodrome 等の探し方は test_find_routes で確かめる）
    b.routes[mid], b.routes_t[mid] = [[(env["pool"], 0, env["loan"])]], time.time()
    w = {"market": mid, "user": "0x000000000000000000000000000000000000beef", "ldec": 18, "lpx": 1.0}
    best = b.simulate_one(w, 100 * 10 ** 18, 200 * 10 ** 18)
    # 返済 shares 100 → 利益 5、担保 200 を全部取る → 返済 190.48・利益 9.52。大きい方を選ぶ
    assert best is not None and best["seized"] == 200 * 10 ** 18 and best["shares"] == 0
    assert best["profit"] == 200 * 10 ** 18 - 200 * 10 ** 18 * 10000 // 10500
    assert abs(best["profit_usd"] - 9.5238) < 1e-3


@need_evm
def test_batch_finds_the_deep_route_beyond_twelve(env, monkeypatch):
    """12-23：良い道が 13 本目より後にあっても見つける。利益は 1 件ずつの形と 1 wei まで同じで、チェーンの上は何も変わらない。"""
    admin = _rpc(env["url"], "eth_accounts", [])[0]
    monkeypatch.setattr(bot, "RELAY", env["url"])
    monkeypatch.setattr(bot, "MORPHO", env["morpho"])
    monkeypatch.setattr(bot, "MULTICALL3", _deploy(env["url"], admin, "MockMulticall"))
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger_b.json"), None)
    b.s = {**b.s, "sim_revert": 0, "revert_by_kind": {}, "best_beyond_12": 0}
    mid = "0x" + "11" * 32
    b.params[mid] = (env["loan"], env["coll"], "0x" + "22" * 20, "0x" + "33" * 20, 86 * 10 ** 16)
    good, dead = [(env["pool"], 0, env["loan"])], [("0x" + "66" * 20, 0, env["loan"])]
    b.routes[mid], b.routes_t[mid] = [dead] * 14 + [good], time.time()
    w = {"market": mid, "user": "0x000000000000000000000000000000000000beef", "ldec": 18, "lpx": 1.0}
    assert b.simulate_one(w, 100 * 10 ** 18, 200 * 10 ** 18) is None            # 前の形：12 本で打ち切って見つからない
    head = _rpc(env["url"], "eth_blockNumber", [])
    best = b.simulate(w, 100 * 10 ** 18, 200 * 10 ** 18)
    assert best["route"] == good and best["seized"] == 200 * 10 ** 18 and best["shares"] == 0
    assert best["profit"] == 200 * 10 ** 18 - 200 * 10 ** 18 * 10000 // 10500
    assert b.s["best_beyond_12"] == 1 and b.s["batch_sims"] == 1 and "batch_errors" not in b.s
    assert _rpc(env["url"], "eth_blockNumber", []) == head
    # 2 人目は良い道を使い回し、全部の道を探し直さない
    n = []
    real = bot.call
    monkeypatch.setattr(bot, "call", lambda *a, **k: n.append(1) or real(*a, **k))
    assert b.simulate(w, 100 * 10 ** 18, 200 * 10 ** 18)["profit"] == best["profit"] and len(n) == 2


def test_batch_error_falls_back_and_gas_error_splits(monkeypatch):
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger_f.json"), None)
    b.s = {**b.s, "sim_revert": 0, "revert_by_kind": {}, "batch_errors": 0}
    mid = "0x" + "11" * 32
    b.params[mid] = ("0x" + "44" * 20, "0x" + "55" * 20, "0x" + "22" * 20, "0x" + "33" * 20, 86 * 10 ** 16)
    b.routes[mid], b.routes_t[mid] = [[("0x" + "66" * 20, 0, "0x" + "44" * 20)]], time.time()
    w = {"market": mid, "user": "0x000000000000000000000000000000000000beef", "ldec": 18, "lpx": 1.0}
    used = []
    monkeypatch.setattr(b, "simulate_one", lambda *a: used.append(1))
    monkeypatch.setattr(bot, "call", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("state override not supported")))
    for _ in range(3):
        b.simulate(w, 10 ** 18, 10 ** 18)
    assert len(used) == 3 and b.s["batch_errors"] == 3 and b.batch_off > time.time() + 500
    b.batch_off, sizes = 0.0, []

    def heavy(to, data, override=None):
        calls = decode(["bool", "(address,bytes)[]"], data[4:])[1]
        sizes.append(len(calls))
        if len(calls) > 2:
            raise RuntimeError("out of gas: gas required exceeds: 45000000")
        return encode(["(bool,bytes)[]"], [[(False, bot.S_NEP + encode(["uint256", "uint256"], [7, bot.NO_PROFIT]))] * len(calls)])
    monkeypatch.setattr(bot, "call", heavy)
    assert b.simulate(w, 10 ** 18, 10 ** 18)["profit"] == 7 and max(sizes) > 2 and len(used) == 3
    # 本番（send）では、デプロイ済みの契約の owner だけを読み取りの中で置き換え、コードは差し込まない
    o = bot.probe_override("0x" + "aa" * 20, False)["0x" + "aa" * 20]
    assert list(o) == ["stateDiff"] and len(o["stateDiff"]) == 1


def test_fresh_borrowers_are_retried_quickly(monkeypatch):
    """割れたばかりの人は失敗しても最大 15 秒で試し直す。起動の時点で割れていた人は前のまま（20 秒から倍々）。"""
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger_r.json"), None)
    mid, orc = "0x" + "11" * 32, "0x" + "22" * 20
    b.params[mid], b.mkt[mid] = ("0x" + "44" * 20, "0x" + "55" * 20, orc, "0x" + "33" * 20, 86 * 10 ** 16), (10 ** 24, 10 ** 24)
    mk = lambda u: {"market": mid, "user": u, "ldec": 18, "lpx": 1.0}  # noqa: E731
    b.watch["old:" + mid], b.snap["old:" + mid] = mk("old"), (1000 * 10 ** 18, 1100 * 10 ** 18)
    clock, tried = [1000.0], []
    monkeypatch.setattr(bot.time, "time", lambda: clock[0])
    monkeypatch.setattr(b, "borrow_total", lambda m, head: b.mkt[m])
    monkeypatch.setattr(bot, "to_assets", lambda s, *a: s)
    monkeypatch.setattr(b, "handle", lambda w, *a: tried.append((w["user"], clock[0])) or False)
    b.on_block(1, {orc: 10 ** 36})
    b.watch["new:" + mid], b.snap["new:" + mid] = mk("new"), (1000 * 10 ** 18, 1100 * 10 ** 18)
    for i in range(120):
        clock[0] += 1
        b.on_block(2 + i, {orc: 10 ** 36})
    assert sum(u == "new" for u, _ in tried) >= 9 and sum(u == "old" for u, _ in tried) <= 3


@need_evm
def test_not_enough_profit_reverts(env, monkeypatch):
    monkeypatch.setattr(bot, "RELAY", env["url"])
    monkeypatch.setattr(bot, "MORPHO", env["morpho"])
    mp = (env["loan"], env["coll"], "0x" + "22" * 20, "0x" + "33" * 20, 86 * 10 ** 16)
    data = bot.liq_data(mp, "0x000000000000000000000000000000000000beef", 0, 100 * 10 ** 18,
                        [(env["pool"], 0, env["loan"])], 6 * 10 ** 18)
    with pytest.raises(RuntimeError):
        bot.call(bot.DRY_ADDR, data, frm=bot.OWNER, override=bot.dry_override())


def test_refresh_watch_pages(monkeypatch):
    """12-15 21:20：1 ページ目が 1,000 件なら skip で 2 ページ目を読む。2 ページ目でエラーなら 1 ページ目は残す。"""
    def item(i):
        return {"user": {"address": "0x%040x" % i}, "market": {"marketId": "0x" + "aa" * 32, "lltv": "860000000000000000",
                "loanAsset": {"address": "0x" + "01" * 20, "decimals": 6}, "collateralAsset": {"address": "0x" + "02" * 20, "decimals": 18}},
                "state": {"borrowAssets": "1000000", "borrowAssetsUsd": 1.0}}
    seen = []

    class R:
        def __init__(self, j):
            self.j = j

        def json(self):
            return self.j

    def post(url, json=None, timeout=None):
        q = json["query"]
        seen.append("skip:" in q)
        if "skip:1000" in q:
            return R({"data": {"marketPositions": {"items": [item(1000 + i) for i in range(3)]}}})
        if "skip:" in q:
            return R({"errors": [{"message": "x"}]})
        return R({"data": {"marketPositions": {"items": [item(i) for i in range(1000)]}}})
    monkeypatch.setattr(bot.requests, "post", post)
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError()))
    monkeypatch.setattr(bot, "multicall", lambda calls: [(False, b"")] * len(calls))
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger2.json"), None)
    b.refresh_watch()
    assert seen == [False, True] and b.s["watching"] == 1003 and b.s["watch_pages"] == 2 and "api_error" not in b.s


def test_find_routes(monkeypatch):
    """12-15 22:50（Aerodrome 対応）：直のプール（Aerodrome 旧プールなど）と WETH 経由の 2 段を候補にする。"""
    coll, loan = "0x" + "c0" * 20, "0x" + "10" * 20
    aero, cl1, wpool = "0x" + "a1" * 20, "0x" + "a2" * 20, "0x" + "a3" * 20

    def fake_multicall(calls):
        out = []
        for to, data in calls:
            a = "0x" + data[16:36].hex()
            b = "0x" + data[48:68].hex()
            hit = None
            if (a, b) == (coll, loan) and to == bot.AERO_V2_FACTORY and data[-1] == 0:
                hit = aero
            if (a, b) == (coll, bot.WETH.lower()) and to == bot.CL_FACTORIES[1] and data[:4] == bot.S_CLPOOL:
                hit = cl1
            if (a, b) == (bot.WETH.lower(), loan) and to == bot.UNI_V2_FACTORY:
                hit = wpool
            out.append((True, encode(["address"], [hit or bot.ZERO])))
        return out
    monkeypatch.setattr(bot, "multicall", fake_multicall)
    monkeypatch.setattr(bot, "WETH", bot.WETH.lower())
    r = bot.find_routes(coll, loan)
    assert r[0] == [(aero, 1, loan)]
    assert [(cl1, 0, bot.WETH.lower()), (wpool, 3, loan)] in r
    assert bot.find_routes(loan, loan) == [[]]


def test_hot_markets_queried_per_market(monkeypatch):
    """12-16 Opus（P47）：他人が清算した市場は市場ごとに問い合わせ、見張りに入る。"""
    b = bot.Bot.__new__(bot.Bot)
    b.s = {"liqs_seen": 0, "liqs_watched": 0, "liqs_unwatched": 0}
    b.watch, b.tried, b.params, b.log_from = {}, {}, {"0x" + "ab" * 32: None}, 1
    b.seen, b.block_sec = {}, bot.BLOCK_SEC
    mid, user = "0x" + "ab" * 32, "0x" + "cd" * 20
    lg = {"topics": ["0x0", mid, "0x" + "0" * 24 + "ee" * 20, "0x" + "0" * 24 + user[2:]], "blockNumber": "0x5", "transactionHash": "0x1"}
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: [lg])
    monkeypatch.setattr(bot, "log_event", lambda ev: None)
    b.check_logs(5 + bot.LOG_LAG)
    assert b.s["hot_markets"] == [mid] and b.s["liqs_unwatched"] == 1
    sent = []

    class R:
        def __init__(self, j): self.j = j
        def json(self): return self.j

    def post(url, json=None, timeout=None):
        sent.append(json)
        if "m" in json["variables"]:
            it = {"user": {"address": user}, "market": {"marketId": mid, "lltv": "860000000000000000",
                  "loanAsset": {"address": "0x" + "11" * 20, "decimals": 6}, "collateralAsset": {"address": "0x" + "22" * 20, "decimals": 18}},
                  "state": {"borrowAssets": "1000000", "borrowAssetsUsd": 1.0}}
            return R({"data": {"marketPositions": {"items": [it]}}})
        return R({"data": {"marketPositions": {"items": []}}})
    monkeypatch.setattr(bot.requests, "post", post)
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    b.refresh_watch()
    assert any("marketUniqueKey_in" in j["query"] for j in sent)
    assert f"{user}:{mid}" in b.watch and b.s["hot_items"] == 1


def test_logs_read_behind_head(monkeypatch):
    """12-16 01:20 Opus（P54）：他人の清算ログは最新から LOG_LAG 手前までだけ読み、範囲を飛ばさない。"""
    b = bot.Bot.__new__(bot.Bot)
    b.s = {"liqs_seen": 0, "liqs_watched": 0, "liqs_unwatched": 0}
    b.watch, b.tried, b.log_from = {}, {}, 100
    asked = []
    monkeypatch.setattr(bot, "rpc", lambda m, p, t=8: asked.append(p[0]) or [])
    b.check_logs(100 + bot.LOG_LAG - 1)
    assert asked == [] and b.log_from == 100
    b.check_logs(110 + bot.LOG_LAG)
    assert asked[0]["fromBlock"] == hex(100) and asked[0]["toBlock"] == hex(110) and b.log_from == 111
    assert b.s["logs_calls"] == 1 and b.s["logs_nonempty"] == 0


def test_simulate_stops_at_deadline(monkeypatch):
    # 12-16 03:20 Opus（P56）：時間枠を過ぎたら残りのルートを試さない（1 件で 60 回の eth_call を撃ち切らない）
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger_dl.json"), None)
    mid = "0x" + "11" * 32
    b.params[mid] = ("0x" + "44" * 20, "0x" + "55" * 20, "0x" + "22" * 20, "0x" + "33" * 20, 86 * 10 ** 16)
    b.routes[mid], b.routes_t[mid] = [[("0x" + "66" * 20, 0, "0x" + "44" * 20)]] * 3, time.time()
    n = []

    def fake_call(*a, **k):
        n.append(1)
        raise RuntimeError("execution reverted")
    monkeypatch.setattr(bot, "call", fake_call)
    w = {"market": mid, "user": "0x000000000000000000000000000000000000beef", "ldec": 18, "lpx": 1.0}
    assert b.simulate(w, 10 ** 18, 10 ** 18, deadline=time.time() - 1) is None
    assert n == [] and b.s["sim_cut"] == 1
    assert b.simulate_one(w, 10 ** 18, 10 ** 18) is None and len(n) == 6   # 12-16 23:50：1 段目だけ（3 ルート×（借金の 1/10・担保の 1/10））。通らなければ 2 段目は無い


def test_copy_route_from_others_liquidation(monkeypatch):
    # 12-16 04:20 Opus（P50）：他人の清算の receipt から換金のプールを写し、自分のルート候補と比べる
    b = bot.Bot.__new__(bot.Bot)
    b.s = {"liqs_seen": 0, "liqs_watched": 0, "liqs_unwatched": 0}
    mid, ours, other = "0x" + "ab" * 32, "0x" + "66" * 20, "0x" + "77" * 20
    b.routes = {mid: [[(ours, 0, "0x" + "44" * 20)]]}
    d = "0x" + "".join(f"{v:064x}" for v in (5, 4, 9, 0, 0))
    lg = {"transactionHash": "0xaa", "data": d}
    rc = {"to": "0x" + "99" * 20, "gasUsed": "0x10", "logs": [
        {"address": bot.MORPHO, "topics": ["0x1234"]},
        {"address": "0x" + "88" * 20, "topics": ["0xddf252ad" + "0" * 56]},
        {"address": ours, "topics": ["0xc42079f9" + "0" * 56]},
        {"address": other, "topics": ["0xd78ad95f" + "0" * 56]}]}
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: rc)
    ev = []
    monkeypatch.setattr(bot, "log_event", ev.append)
    b.copy_route(lg, mid)
    c = b.s["copied_routes"][mid]
    assert [p for p, _ in c["pools"]] == [ours, other] and c["in_ours"] == [ours]
    assert c["repaid"] == 5 and c["seized"] == 9 and c["gas_used"] == 16
    assert b.s["copied_pools_ours"] == 1 and b.s["copied_pools_missing"] == 1 and ev[0]["event"] == "copy_route"


def test_potential_and_cbbtc_mid():
    """12-16 23:50：清算報酬の見込み（ほこりを飛ばす）と、cbBTC 経由のルート。"""
    w = {"ldec": 6, "lpx": 1.0}
    lltv = 86 * 10 ** 16
    assert abs(bot.lif_of(lltv) - 1.0438) < 1e-3
    # 借金 1,000・担保 1,100（同じ単位、価格 1）→ 返済 1,000 × 0.0438 ≒ 43.8 ドル
    assert abs(bot.potential_usd(1000 * 10 ** 6, 1100 * 10 ** 6, 10 ** 36, lltv, w) - 43.84) < 0.1
    # 回収できない借金（担保 100）→ 返済できるのは担保で賄える分だけ
    assert bot.potential_usd(1000 * 10 ** 6, 100 * 10 ** 6, 10 ** 36, lltv, w) < 4.3
    assert bot.CBBTC in bot.MIDS


def test_interest_uses_the_real_block_interval(monkeypatch):
    """12-23：Base は 1 ブロック 0.2 秒。100 ブロック後の利息は 20 秒分（前は 2 秒と置いて 200 秒分を足し、早く割れたと見ていた）。"""
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger_bs.json"), None)
    m, ta, rate = "0x" + "11" * 32, 10 ** 24, 10 ** 10
    b.mkt[m], b.acc[m], b.clock = (ta, ta), (1000, rate), (500, 1000)
    monkeypatch.setattr(bot, "BLOCK_TAG", ["latest"])
    assert b.borrow_total(m, 600)[0] == bot.with_interest(ta, rate, 20)
    # 間隔が変わっても、読み直しの時刻から測り直す
    pack = lambda *v: [(True, x.to_bytes(32, "big")) for x in v]  # noqa: E731
    monkeypatch.setattr(bot, "multicall", lambda *a, **k: pack(600, 1100))
    b.read_rates({})
    assert b.block_sec == 1.0 and b.s["block_sec"] == 1.0
    monkeypatch.setattr(bot, "multicall", lambda *a, **k: pack(610, 1100))
    b.read_rates({})
    assert b.block_sec == 1.0                      # 近すぎる 2 点では測らない


def test_liquidated_borrower_counts_as_listed_before(monkeypatch):
    """清算されて一覧から消えた人を「見張り外」と数えない。後から一覧に入った人は「前から居た」と数えない。"""
    b = bot.Bot({}, bot.Ledger("/tmp/_morpho_ledger_sn.json"), None)
    b.s = {**b.s, "liqs_listed_before": 0, "liqs_not_listed_before": 0}
    clock = [10_000.0]
    monkeypatch.setattr(bot.time, "time", lambda: clock[0])
    monkeypatch.setattr(b, "copy_route", lambda *a: None)
    monkeypatch.setattr(bot, "log_event", lambda ev: None)
    m = "0x" + "11" * 32
    b.params[m] = ("0x" + "44" * 20, "0x" + "55" * 20, "0x" + "22" * 20, "0x" + "33" * 20, 86 * 10 ** 16)
    item = lambda u: {"user": {"address": u}, "market": {"marketId": m, "lltv": str(86 * 10 ** 16), "loanAsset": {"address": "0x" + "44" * 20, "decimals": 18},  # noqa: E731
                      "collateralAsset": {"address": "0x" + "55" * 20}}, "state": {"borrowAssets": "1000000000000000000", "borrowAssetsUsd": 1}}
    gone, late = "0x" + "a1" * 20, "0x" + "b2" * 20
    b.apply_watch(([item(gone)], {}, [], None))
    clock[0] += 60
    b.apply_watch(([item(late)], {}, [], None))         # gone は清算されて消え、late が入った
    head = 5000
    b.log_from = head - 200
    lg = lambda u: {"topics": ["0x", m, "0x" + "00" * 32, "0x" + "00" * 12 + u[2:]], "blockNumber": hex(head - 100), "transactionHash": "0x"}  # noqa: E731
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: [lg(gone), lg(late)])       # どちらも 20 秒前の清算
    b.check_logs(head)
    assert b.s["liqs_listed_before"] == 1 and b.s["liqs_not_listed_before"] == 1
