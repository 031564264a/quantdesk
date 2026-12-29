"""bots/fb_auction_folio_base のテスト。前半はネットワークなし。後半は anvil に Folio・v3・v4・WETH のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードと、デプロイした契約の両方を動かして、利益・支払い・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_auction_folio_base"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
HTTP = requests.Session()          # 接続を使い回す（1 回ごとに開くと、全テストを同時に流したときに PC の空きポートが尽きる）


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
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")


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
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "0x99b3724fdb3d1af2490bd72d389126a9b629bb27"):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "take" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []          # 12-23 05:00 判定役が呼び戻しの名前 2 つを許可表に足した
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_TAKE.hex()
    assert [a.lower() for a in cfg["args_base"]] == [u.WNATIVE, u.V4_MANAGER]
    assert u.WNATIVE in ai_live.CASH[u.CHAIN]                      # 利益が残る通貨は換金できるお金の表にある
    # 12-23 05:00 判定役（作った役とは別）が契約を確かめて載せた。契約が変わると sha256 が合わず、デプロイの前に止まる
    assert UNIT in ai_live.jload(ROOT / "live" / "ai_reviewed.json", {}) and not ai_live.changed_after_review(UNIT, sol)


def test_known_ids():
    """証拠の v4 の売り場（ALTT）の番号を、鍵の材料から同じに作れる。"""
    assert u.v4_key("0x1b5ce2a593a840e3ad3549a34d7b3dec697c114d", 9000, 90, True).hex() == "4d34806808539c139d66c64f41a235879e2674350d442d3a0e9d3d95ab49b9fa"
    assert u.T_BID == "0x8eda72ced8404ff0ffda416826fcbaed9d7326fbbc62f3bfbfb3b048f8bfe481"


def test_small_helpers():
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000
    g = [((0, "0xa", 0, 0),), ((0, "0xb", 0, 0),), ((0, "0xc", 0, 0),)]
    assert [[x[4] for x in s] for s in u.spreads(g)] == [[8000, 10000], [5000, 10000], [3333, 3333, 10000]]
    assert u.spreads(g[:1]) == [] and u.spreads([()]) == []


def test_step_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_judge_counts_the_time_to_compute_and_send():
    """12-29 オーナー指摘「競争勝率が過大評価」：見たブロックではなく、依頼ができた時刻 + 送信の 1.5 秒（7.5 ブロック）と比べる。"""
    m = {"block": 200, "ready": 215}                                   # 計算に 3 秒
    assert u.judge(m, False, [223]) == "won_race"                      # 215 + 7.5 より後
    assert u.judge(m, False, [222]) == "unknown"                       # 送っている間に取られた：並んだかもしれない
    assert u.judge(m, False, [215]) == u.judge(m, False, [201]) == "lost_race"      # 依頼ができる前（前の判定では「勝ち」だった）
    assert u.judge(m, False, [150, 223]) == "won_race"                 # 見る前の落札は、見た値段に入っている
    assert u.judge(m, False, [150, 200]) == "unknown"                  # 見た後にだれも取っていない
    assert u.judge(None, False, [300]) == "lost_race" and u.judge(None, True, [300]) == "unknown"
    assert u.judge({"block": 200}, False, [207]) == "unknown"          # 前の形の記録（ready が無い）


def test_study_race(monkeypatch):
    s, y = "0x" + "aa" * 20, "0x" + "bb" * 20
    topic = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    logs = [{"blockNumber": hex(b), "transactionHash": hex(b), "topics": [u.T_BID, "0x7", topic(a), topic(z)]} for b, a, z in ((150, s, y), (300, s, y), (305, s, y), (310, y, s))]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: [x for x in logs if int(p[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(p[0]["toBlock"], 16)])
    st = {"open": {"ABX/7": {"from": 100, "late": False, "ended": 5000}}, "seen": {f"ABX/7/{s[:8]}/{y[:8]}": {"block": 200, "ready": 210, "net_usd": 1}}}
    res = {"fail_kind": {}, "errors": 0}
    u.study(st, res, 6000)
    # 落札は 4 件だが、組は 2 つ＝1 勝 1 敗（前は同じ組の 2 件で 2 勝になった）
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0} and st["open"] == {} and len(st["bids"]) == 2
    assert [(b["block"], b["race"], b["n"], b["ready"]) for b in st["bids"]] == [(300, "won_race", 3, 210), (310, "lost_race", 1, None)]
    st["open"] = {"ABX/8": {"from": 100, "late": True, "ended": 5000}}
    u.study(st, res, 6000)
    assert st["race_cum"]["unknown"] == 2


def test_look_records_when_the_order_was_ready(monkeypatch):
    """依頼ができた時刻は、回の始めからの時間をブロックに直して足したもの。1 回の長さも残す。"""
    now = [1000.0]
    monkeypatch.setattr(u.time, "time", lambda: now[0])
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x" + u.encode(["address[]", "uint256[]"], [["0x" + "aa" * 20], [1]]).hex())
    monkeypatch.setattr(u, "legs_for", lambda *a: {})
    monkeypatch.setattr(u, "bids", lambda *a: [])
    bid = ("0x" + "aa" * 20, "0x" + "bb" * 20, 1, 1)
    monkeypatch.setattr(u, "screen", lambda *a: ([bid], {}))
    monkeypatch.setattr(u, "value_usd", lambda *a: 100)

    def plans(*a):
        now[0] += 2.0
        return [(10 ** 16, "plan")]
    monkeypatch.setattr(u, "best_plans", plans)
    monkeypatch.setattr(u, "confirm", lambda p, usd: (10 ** 16, 1, 5.0, "0x"))
    st, res = {}, {"opportunities": 0, "positive": 0, "sim_positive_step": 0, "est_net_usd": 0.0, "fail_kind": {}, "errors": 0}
    u.look(st, res, "ABX", "0x" + "cc" * 20, 7, 1500, 200, since=999.0)
    m = next(iter(st["seen"].values()))
    assert (m["block"], m["ready"], m["took_sec"]) == (200, 215, 3.0) and st["look_sec"] == [2.0]


def test_screen_keeps_the_best_pairs(monkeypatch):
    """組が多いときは、粗い試算の良い順に 4 組だけ残す。外した組の額は成績に残す。売り場の無い組は落ちる。"""
    monkeypatch.setattr(u, "try_plans", lambda plans, block="latest": [None if p[4] == 9 else p[4] - 100 for p in plans])
    legs = {"a": [(0, "x", 0, 0), (1, "y", 0, 0)], "b": [(0, "z", 0, 0)]}
    todo = [("a", "b", 4 * n, 8) for n in (50, 9, 300, 200, 120, 90)] + [("c", "b", 4000, 8)]
    keep, rest = u.screen("f", 1, todo, legs)
    assert [b[2] // 4 for b in keep] == [300, 200, 120, 90] and rest == {("a", "b"): -50}
    assert u.screen("f", 1, todo[:4], legs) == (todo[:4], {})


def test_plans_are_asked_in_smaller_groups_when_gas_runs_out(monkeypatch):
    """12-03 の BGCI の競売：12 通りを 1 回に詰めるとガスが足りず、17 回の試算が全部止まって 1 件も見えなかった。"""
    sizes, limit = [], [3]

    def agg(calls, override=None, gas=None, block="latest"):
        sizes.append(len(calls))
        if len(calls) > limit[0]:
            raise u.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 25000000"})
        return [(False, u.NOT_ENOUGH + encode(["int256", "uint256"], [int(d.hex(), 16), 0])) for _, d in calls]
    monkeypatch.setattr(u, "aggregate", agg)
    monkeypatch.setattr(u, "take_data", lambda n, _huge: n.to_bytes(4, "big"))
    monkeypatch.setitem(u.SIZE, "n", u.PLAN_CHUNK)
    plans = [(i,) for i in range(1, 26)]
    assert u.try_plans(plans) == list(range(1, 26))                      # 順番のまま、全部の答えが返る
    assert sizes[:3] == [12, 6, 3] and u.SIZE["n"] == 3                  # 通る数を覚え、次は最初からその数で聞く
    sizes.clear()
    assert u.try_plans(plans) == list(range(1, 26)) and max(sizes) == 3
    limit[0] = 0                                                         # 1 通りでも足りなければ、その分だけ None
    assert u.try_plans(plans[:2]) == [None, None] and u.SIZE["n"] == 1
    assert u.try_plans([]) == []

    def down(*a, **k):
        raise u.RpcError({"code": -32005, "message": "rate limit"})
    monkeypatch.setattr(u, "aggregate", down)
    with pytest.raises(u.RpcError):                                      # 読めないだけの時は、今までどおり読めない理由で終わる
        u.try_plans(plans)


def test_discover_only_known_implementations(monkeypatch):
    """名簿に無い Folio は、中身の契約が証拠と同じ版のときだけ足す。にせの印を出した契約は触らない。"""
    good, fake, asked = "0x" + "11" * 20, "0x" + "22" * 20, []

    def rpc(m, p, timeout=20):
        if m == "eth_getLogs":
            assert p[0]["topics"] == [u.T_OPEN] and "address" not in p[0]
            asked.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)))
            return [{"address": a} for a in (good, fake, u.FOLIOS["ABX"])]
        return "0x" + "0" * 24 + (u.TRUSTED_IMPL[0] if p[0] == good else "0x" + "33" * 20)[2:]
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {}, {"fail_kind": {}, "errors": 0}
    u.discover(st, res, 20_000)
    assert list(st["found"]) == [good] and list(st["untrusted"]) == [fake] and res["errors"] == 0
    assert u.folios(st) == {**u.FOLIOS, good[:10]: good}
    assert asked == [(11000, 11999), (12000, 12999), (13000, 13999)] and st["open_next"] == 14000
    u.discover(st, res, 20_000)                       # 20 秒たつまで読まない
    assert len(asked) == 3


# ---------- anvil ----------

def _rpc(url, m, p):
    j = HTTP.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["FolioBidder"] = solc_json(UNITDIR / "live" / "Contract.sol")["FolioBidder"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def receipt(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def send(self, to, data, frm=None, value=0):
        tx = {"from": frm or self.admin, "data": "0x" + data.hex(), "gas": hex(8_000_000), "value": hex(value)}
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [dict(tx, to=to) if to else tx]))

    def deploy(self, name, types=(), args=(), value=0):
        r = self.send(None, bytes.fromhex(self.arts[name]["bin"]) + encode(list(types), list(args)), value=value)
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def tx(self, to, sig, types=(), args=(), value=0):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)), value=value)["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def now(self):
        return int(_rpc(self.url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)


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
        p.wait(10)


@pytest.fixture
def market(anvil, monkeypatch):
    """売り物 A（1 WETH＝1,000 A）と代金 B（1 WETH＝2,000 B）。A は v3（手数料 1%）、B は native の v4（0.9%）と v3（3%）で買える。
    競売は A を 1,000 個、代金 1,900 B（黒字は 約 0.031 WETH）。"""
    e = anvil
    w, a, b = e.deploy("Weth"), e.deploy("Token"), e.deploy("Token")
    e.tx(w, "deposit()", value=500 * E18)
    # num/den ＝ token0 1 つあたりの token1
    price = lambda t, per: (per, 1) if w < t else (1, per)  # noqa: E731
    sqrt = lambda t, per: int((per if w < t else 1 / per) ** 0.5 * 2 ** 96)  # noqa: E731
    T6 = ["address", "address", "uint256", "uint256", "uint256", "uint160"]
    pa = e.deploy("MockV3", T6, [w, a, *price(a, 1000), 100, sqrt(a, 1000)])
    pb = e.deploy("MockV3", T6, [w, b, *price(b, 2000), 300, sqrt(b, 2000)])
    usd = e.deploy("MockV3", T6, [w, b, 1, 1, 0, int((1450 / 1e12) ** 0.5 * 2 ** 96)])
    v4 = e.deploy("MockV4", ["uint256", "uint256"], [2000, 1], value=50 * E18)        # currency0 ＝ ETH
    folio = e.deploy("MockFolio", ["address", "address"], [a, b])
    fac = e.deploy("MockFactory")
    e.tx(fac, "set(address,address,uint24,address)", ["address", "address", "uint24", "address"], [w, a, 10000, pa])
    e.tx(fac, "set(address,address,uint24,address)", ["address", "address", "uint24", "address"], [w, b, 3000, pb])
    for tok, to, amt in ((a, folio, 10 ** 24), (b, v4, 10 ** 24), (b, pb, 10 ** 24)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])
    for p in (pa, pb):
        e.tx(w, "transfer(address,uint256)", ["address", "uint256"], [p, 100 * E18])
    for k, x in {"RELAY": e.url, "WNATIVE": w, "V4_MANAGER": v4, "V4_VIEW": v4, "USD_POOL": usd, "MULTICALL3": e.deploy("Multicall"),
                 "FOLIOS": {"ABX": folio}, "FACTORIES": ((fac, "uint24", (3000, 10000)),), "LOOP_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    e.tx(v4, "setOnly(bytes32)", ["bytes32"], [u.v4_key(b, 9000, 90, True)])
    real = u.rpc                          # anvil のガス価格は本物の Base と違うので、0.01 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(10 ** 7) if me == "eth_gasPrice" else real(me, p, timeout))
    m = {"e": e, "w": w, "a": a, "b": b, "pa": pa, "pb": pb, "v4": v4, "folio": folio, "bot": e.deploy("FolioBidder", ["address", "address", "address"], [e.admin, w, v4])}
    open_auction(m, 1000 * E18, 1900 * E18)
    return m


def open_auction(m, left, pay, start=-900, end=900):
    t = m["e"].now()
    m["e"].tx(m["folio"], "set(uint256,uint256,uint256,uint256)", ["uint256"] * 4, [left, pay, t + start, t + end])


V3 = lambda p, bps=10000: (0, p, 0, 0, bps)  # noqa: E731
V4 = lambda k=1, bps=10000: (k, "0x" + "0" * 40, 9000, 90, bps)  # noqa: E731


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["FolioBidder"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_unit_finds_simulates_and_real_tx_pays_owner(market):
    """単位が見つけた依頼（minProfit 入り）を、デプロイした契約に本当に送る：利益は WETH で owner へ、Folio には代金の全額、契約には何も残らない。"""
    m, e, st = market, market["e"], {}
    r = u.step(st)
    assert r["sim_positive_step"] == r["positive"] == 1 and r["errors"] == 0, r
    # 1000 A → 0.99 WETH、1900 B ← 1900/2000/0.991 = 0.95863 WETH。差 0.03137 WETH × 1450 ドル
    want = 0.99 - 1900 / 2000 / 0.991
    assert r["est_net_usd"] == pytest.approx(want * 1450, rel=0.01)
    before = e.bal(m["w"], e.admin)
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert (e.bal(m["w"], e.admin) - before) / E18 == pytest.approx(want, rel=1e-4)
    assert e.bal(m["b"], m["folio"]) == 1900 * E18
    assert all(e.bal(m[t], m["bot"]) == 0 for t in "wab") and int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    assert e.send(m["bot"], data)["status"] == "0x0"                                     # もう売り切れなので取り消し
    r2 = u.step(st)
    assert r2["positive"] == 0 and "intents" not in r2


@need_evm
def test_counted_once_thin_and_closed(market):
    m, st = market, {}
    assert [u.step(st)["positive"] for _ in range(3)] == [1, 0, 0]
    open_auction(m, 1000 * E18, 1961 * E18)                      # 黒字だが 約 0.8 ドル ＝ 売り物の値打ち（約 1,450 ドル）の 0.1% より小さい量も試す
    r = u.step({})
    assert r["fail_kind"] == {"dust_skipped": 1} and "intents" not in r and r["positive"] == 0, r
    open_auction(m, 1000 * E18, 2100 * E18)                      # 赤字：赤字の大きさが読める
    r = u.step({})
    assert "intents" not in r and -5 > list(r["gaps_usd"].values())[0] > -10 and r["opportunities"] == 0, r   # いちばん小さい量（1/16）の赤字
    open_auction(m, 1000 * E18, 1900 * E18, -2000, -100)         # 終わった競売：落札の記録を読んで閉じる
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and st["open"] == {} and st["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0}
    open_auction(m, 1000 * E18, 1900 * E18, 500, 900)            # まだ開いていない
    assert "intents" not in u.step({})


@need_evm
def test_every_kind_of_pool(market):
    """v3・native の v4・WETH の v4 を、売る側・買う側・分け売りで通す。"""
    m, e = market, market["e"]

    def go(sells, buys, q=100 * E18):
        d = u.take_data(m["folio"], 7, m["a"], m["b"], q, 2 ** 255, sells, buys, 1)
        return int(_rpc(e.url, "eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + d.hex()}, "latest"]), 16) / E18
    v3_only = 0.099 - 190 / 2000 / 0.97
    assert go([V3(m["pa"])], [V3(m["pb"])]) == pytest.approx(v3_only, rel=1e-6)
    v4_buy = 0.099 - 190 / 2000 / 0.991
    assert go([V3(m["pa"])], [V4()]) == pytest.approx(v4_buy, rel=1e-6)
    assert v3_only < go([V3(m["pa"], 5000), V3(m["pa"])], [V4(1, 5000), V3(m["pb"])]) < v4_buy
    # v4 で売る（native を受け取る）。値段は 2,000 A＝1 ETH なので、代金を安くして黒字にする
    e.tx(m["v4"], "setOnly(bytes32)", ["bytes32"], [u.v4_key(m["a"], 9000, 90, True)])
    open_auction(m, 1000 * E18, 500 * E18)
    assert go([V4()], [V3(m["pb"])]) == pytest.approx(0.05 * 0.991 - 50 / 2000 / 0.97, rel=1e-6)
    # WETH と組の v4（番地の並びで値段の向きが変わるので、向きに合わせた窓口を置く）
    ab = e.deploy("MockV4", ["uint256", "uint256"], [2000, 1] if m["w"] < m["b"] else [1, 2000])
    e.tx(m["b"], "mint(address,uint256)", ["address", "uint256"], [ab, 10 ** 24])
    e.tx(ab, "setOnly(bytes32)", ["bytes32"], [u.v4_key(m["b"], 9000, 90, False)])
    m["bot"] = e.deploy("FolioBidder", ["address", "address", "address"], [e.admin, m["w"], ab])
    open_auction(m, 1000 * E18, 1900 * E18)
    assert go([V3(m["pa"])], [V4(2)]) == pytest.approx(v4_buy, rel=1e-6)


@need_evm
def test_weth_as_one_side(market, monkeypatch):
    """売り物か代金が WETH そのものでも通る（LCAP の証拠に SOL → WETH がある）。"""
    m, e = market, market["e"]
    f = e.deploy("MockFolio", ["address", "address"], [m["a"], m["w"]])
    g = e.deploy("MockFolio", ["address", "address"], [m["w"], m["b"]])
    e.tx(m["a"], "mint(address,uint256)", ["address", "uint256"], [f, 10 ** 24])
    e.tx(m["w"], "transfer(address,uint256)", ["address", "uint256"], [g, 10 * E18])
    for x, pay, want in ((f, 95 * 10 ** 16, 0.99 - 0.95), (g, 1900 * E18, 1 - 1900 / 2000 / 0.991)):
        monkeypatch.setattr(u, "FOLIOS", {"ABX": x})
        open_auction({"e": e, "folio": x}, 1000 * E18 if x == f else E18, pay)
        r = u.step({})
        assert r["est_net_usd"] == pytest.approx(want * 1450, rel=0.01), r
        before = e.bal(m["w"], e.admin)
        assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
        assert (e.bal(m["w"], e.admin) - before) / E18 == pytest.approx(want, rel=1e-3) and e.bal(m["w"], m["bot"]) == 0


@need_evm
def test_reverts(market):
    m, e = market, market["e"]
    sg = lambda s: "0x" + u.sel(s).hex()  # noqa: E731

    def why(data, frm=None, to=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": to or m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data[:10]
    good = (m["folio"], 7, m["a"], m["b"], 100 * E18, 2 ** 255, [V3(m["pa"])], [V4()])
    assert why(u.take_data(*good, E18)) == sg("NotEnough(int256,uint256)")
    assert why(u.take_data(*good, 1), frm=e.other) == sg("NotOwner()")
    assert why(u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["w"], 1]), frm=e.other) == sg("NotOwner()")
    assert why(u.take_data(*good[:6], [], [V4()], 1)) == sg("BadLegs()")
    e.tx(m["pa"], "setStuck(uint256)", ["uint256"], [90 * E18])                     # 売り物の一部しか売れない：残りを抱えずに取り消す
    open_auction(m, 1000 * E18, 100 * E18)
    assert why(u.take_data(*good, 1)) == sg("Leftover(address,uint256)")
    # 呼び戻しは、落札の途中の決まった相手だけ
    bad = sg("BadCallback()")
    assert why(u.sel("bidCallback(address,uint256,bytes)") + encode(["address", "uint256", "bytes"], [m["w"], 1, b""])) == bad
    for s in ("uniswapV3SwapCallback(int256,int256,bytes)", "pancakeV3SwapCallback(int256,int256,bytes)"):
        assert why(u.sel(s) + encode(["int256", "int256", "bytes"], [1, 0, b""])) == bad
    assert why(u.sel("unlockCallback(bytes)") + encode(["bytes"], [b""])) == bad
    for t in (m["pa"], m["v4"]):                                                     # 本物の売り場からでも、交換していないときは断る
        assert why(u.sel("poke(address)") + encode(["address"], [m["bot"]]), to=t) == bad
