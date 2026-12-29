"""12-27 外部レビューの指摘の直し（組 keeper_a：競売と清算の呼び出しの 12 単位 ＋ 同じコードの powercity・stabilize）。ネットワークなし（RPC は全部偽物）。"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18
BAD = (False, b"")


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_review3ka", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def W(*xs):
    """32 バイトの語を並べる。"""
    return b"".join(int(x).to_bytes(32, "big") for x in xs)


def ok(*xs):
    return True, W(*xs)


def H(n):
    return "0x%064x" % n


# ---------- 66 fb_auction_comet_multi ----------

COMET, ASSETS = A(0xC1), (A(0xA1), A(0xA2))


def comet(monkeypatch, chains):
    """偽の Comet。w["stock"][(チェーン, 資産)]：在庫（None は読めない）。w["best"]：チェーンごとの純益（文字列なら、その理由で試算できない）。"""
    u = load("fb_auction_comet_multi")
    w = {"head": 100, "stock": {}, "noquote": set(), "best": {}, "logs": [], "asked_logs": []}
    monkeypatch.setattr(u, "CHAINS", {c: {"comets": (COMET,), "weth": A(1), "usdc": A(2), "native_src": (COMET, ASSETS[0]), "lender": A(3),
                                          "l1_usd": 0.0, "min_usd": 5.0} for c in chains})
    market = {"t": 0, "comets": {COMET: {"base": A(2), "scale": 10 ** 6, "assets": {a: {"feed": A(9), "scale": E18} for a in ASSETS}}}}
    monkeypatch.setattr(u, "load_market", lambda st, ch, now: market)

    def multicall(chain, calls, block="latest"):
        out = []
        for _, d in calls:
            s, a = bytes(d[:4]), "0x" + bytes(d[16:36]).hex()
            if s == u.S_BLOCK:
                out.append(ok(w["head"]))
            elif s == u.S_PRICE:
                out.append(ok(2000 * 10 ** 8))
            elif s == u.S_STOCK:
                x = w["stock"].get((chain, a), 0)
                out.append(BAD if x is None else ok(x))
            else:
                assert s == u.S_QUOTE
                out.append(BAD if (chain, a) in w["noquote"] else ok(E18))          # 1,000 ドルで 1 個
        return out

    def simulate(state, chain, lot, now, deadline, reverts, fee, px, block="latest"):
        x = w["best"].get(chain, 50)
        if isinstance(x, str):
            reverts.append((x, x))
            return None
        return {"route": [[A(5), 0, A(2)]], "amount": 10 ** 6, "profit": int(x * 10 ** 6), "gas": (100_000, "estimate"), "over": False}

    def rpc(chain, method, params, timeout=5):
        assert method == "eth_getLogs"
        lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        w["asked_logs"].append((lo, hi))
        return [{"address": COMET, "topics": [u.T_BUY, "0x" + A(0xBEEF)[2:].rjust(64, "0"), "0x" + a[2:].rjust(64, "0")], "blockNumber": hex(b), "data": "0x" + W(1, 2).hex(),
                 "transactionHash": H(b)} for a, b in w["logs"] if lo <= b <= hi]
    monkeypatch.setattr(u, "multicall", multicall)
    monkeypatch.setattr(u, "simulate", simulate)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "read_fee", lambda chain: (10 ** 6, (10 ** 6, 0, None)))
    monkeypatch.setattr(u, "warm", lambda *a: (1, 1))
    return u, w


def test_66_the_fourth_offer_is_asked_in_the_next_round(monkeypatch):
    """3 件の枠に入らなかった在庫は、依頼していないので 45 秒待たずに次の回で出る。"""
    u, w = comet(monkeypatch, ("c1", "c2", "c3", "c4"))
    for i, c in enumerate(u.CHAINS):
        w["stock"][c, ASSETS[0]], w["best"][c] = E18, 10 * (i + 1)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and [x["chain"] for x in r["intents"]] == ["c4", "c3", "c2"] and "offers" not in r
    r = u.step(st)
    assert [x["chain"] for x in r.get("intents", [])] == ["c1"]                   # 出した 3 件は 45 秒は出し直さない
    assert "intents" not in u.step(st)
    json.dumps(st)


def test_66_unread_stock_or_quote_is_not_gone(monkeypatch):
    """在庫か値段が読めないだけの回は、機会を消さず、勝敗も数えない。読めたら、読めない間の買い取りを 1 回だけ数える。"""
    u, w = comet(monkeypatch, ("c1",))
    k = ("c1", ASSETS[0])
    w["stock"][k] = 10 * E18
    st = {}
    assert u.step(st)["positive"] == 1
    w["head"], w["stock"][k] = 101, None                                           # 在庫が読めない
    r = u.step(st)
    assert r["positive"] == 0 and r["open_episodes"] == 1 and w["asked_logs"] == []
    w["head"], w["stock"][k] = 102, 10 * E18
    r = u.step(st)
    assert (r["positive"], r["est_net_usd"], r["race_cum"]) == (0, 0.0, None)        # 同じ機会を数え直さない
    w["head"], w["noquote"] = 103, {k}                                             # 値段だけ読めない
    assert u.step(st)["open_episodes"] == 1
    w["head"], w["noquote"] = 104, set()
    assert u.step(st)["positive"] == 0
    w["head"], w["stock"][k] = 105, 0                                              # 0 と読めたら、機会は終わり
    assert u.step(st)["open_episodes"] == 0


def test_66_a_buy_while_unread_is_counted_once(monkeypatch):
    u, w = comet(monkeypatch, ("c1",))
    a, b = ("c1", ASSETS[0]), ("c1", ASSETS[1])
    w["stock"].update({a: 10 * E18, b: 10 * E18})
    st = {}
    u.step(st)
    w["head"], w["stock"][a], w["stock"][b] = 103, None, 9 * E18                    # a は読めない。その間に a も b も買われた
    w["logs"] = [(ASSETS[0], 102), (ASSETS[1], 102)]
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}            # b だけ
    w["head"], w["stock"][a], w["stock"][b] = 106, 6 * E18, 8 * E18
    w["logs"].append((ASSETS[1], 105))
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 3, "lost_race": 0, "unknown": 0}            # a の 102 と b の 105。b の 102 は二重に数えない
    assert w["asked_logs"][-1] == (101, 106)


def test_66_rpc_failure_keeps_the_episode(monkeypatch):
    """試算が通信の失敗・時間切れだけで終わった回は、機会を消さない（次に通ったときに、もう 1 回黒字と数えてしまう）。"""
    u, w = comet(monkeypatch, ("c1",))
    w["stock"]["c1", ASSETS[0]] = E18
    st = {}
    assert u.step(st)["positive"] == 1
    for why in ("rpc_denied", "budget_cut"):
        w["best"]["c1"] = why
        r = u.step(st)
        assert r["fail_kind"] == {why: 1} and r["open_episodes"] == 1
        w["best"]["c1"] = 50
        assert u.step(st)["positive"] == 0
    w["best"]["c1"] = "sim_revert_swap"                                             # 売れないと分かったら、機会は終わり
    assert u.step(st)["open_episodes"] == 0
    w["best"]["c1"] = 50
    assert u.step(st)["positive"] == 1


# ---------- 67 fb_auction_folio_base ----------

FOLIO_UNITS = ("fb_auction_folio_base", "fb_auction_folio_bsc")      # bsc は base と同じ直し（12-29 に追加）


def folio(monkeypatch, nets, name):
    """偽の Folio。nets：{名前: 純益}。w["au"]：{名前: (番号, 開始, 終わり) か None（読めない）}。"""
    u = load(name)
    w = {"head": 1000, "now": 500, "au": {n: (7, 0, 900) for n in nets}, "logs": []}
    fs = {n: A(0xF0 + i) for i, n in enumerate(nets)}
    names = {a: n for n, a in fs.items()}
    monkeypatch.setattr(u, "FOLIOS", fs)
    monkeypatch.setattr(u, "discover", lambda *a: None)

    def aggregate(calls, override=None, gas=None, block="latest"):
        out = []
        for to, d in calls:
            s, x = bytes(d[:4]), w["au"].get(names.get(to))
            if s == u.S_TIME:
                out.append(ok(w["now"]))
            elif s == u.S_SLOT0:
                out.append(ok(int((1500 / 1e12) ** 0.5 * 2 ** 96)))
            elif s == u.S_NEXT:
                out.append(ok(x[0] + 1) if x else BAD)
            else:
                assert s == u.S_AUCTION
                out.append(ok(0, x[1], x[2]) if x else BAD)
        return out

    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(w["head"])
        if method == "eth_getLogs":
            return w["logs"]
        assert method == "eth_call"                                                # totalAssets()
        return "0x" + encode(["address[]", "uint256[]"], [[A(0xA), A(0xB)], [1, 1]]).hex()
    monkeypatch.setattr(u, "aggregate", aggregate)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "LOOP_SEC", -1)                                          # 1 回の中で読み続けない（本物の時計で 20 秒待たない）
    monkeypatch.setattr(u, "legs_for", lambda state, tokens: {})
    monkeypatch.setattr(u, "bids", lambda f, auction, tokens, block="latest": [(A(0xA), A(0xB), E18, E18)])
    monkeypatch.setattr(u, "best_plans", lambda f, auction, todo, legs, block="latest": [(E18, f)])
    monkeypatch.setattr(u, "confirm", lambda plan, usd: (E18, 100_000, nets[names[plan]], "0x" + plan[-2:]))
    monkeypatch.setattr(u, "value_usd", lambda *a: 0.0)
    return u, w, fs


@pytest.mark.parametrize("name", FOLIO_UNITS)
def test_67_two_auctions_are_sorted_once(monkeypatch, name):
    """同じ時に 2 つ（3 つ）の競売が開いていても、全部を比べて大きい順に出す。"""
    u, w, fs = folio(monkeypatch, {"ABX": 1.0, "LCAP": 5.0, "C": 3.0, "D": 0.5}, name)
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == 4, r
    assert [x["data"][2:] for x in r["intents"]] == [fs[n][-2:] for n in ("LCAP", "C", "ABX")]
    assert all(set(x) == {"chain", "why", "data"} for x in r["intents"])


@pytest.mark.parametrize("name", FOLIO_UNITS)
def test_67_unread_folio_is_not_ended(monkeypatch, name):
    """競売の情報が一度読めないだけでは終わりにしない。番号が進んだか、終わりの時刻を過ぎたら閉じる。"""
    u, w, _ = folio(monkeypatch, {"ABX": -1.0}, name)
    st = {}
    u.step(st)
    assert st["open"]["ABX/7"]["from"] == 1000
    w["head"], w["now"], w["au"]["ABX"] = 1010, 520, None                           # 読めない回
    r = u.step(st)
    assert list(st["open"]) == ["ABX/7"] and "ended" not in st["open"]["ABX/7"], r
    w["head"], w["au"]["ABX"] = 1020, (7, 0, 900)
    u.step(st)
    assert st["open"]["ABX/7"]["from"] == 1000                                      # 見始めたブロックが残る
    w["head"], w["au"]["ABX"] = 1030, (8, 0, 900)                                   # 次の競売に進んだ
    u.step(st)
    assert list(st["open"]) == ["ABX/8"]
    w["head"], w["now"], w["au"]["ABX"] = 1040, 901, None                           # 読めないまま、終わりの時刻を過ぎた
    u.step(st)
    assert st["open"] == {}


# ---------- 68 fb_auction_hai_op ----------

def hai(monkeypatch):
    """偽の HAI の競売。w["left"]：{(市場, 番号): 残り}。"""
    u = load("fb_auction_hai_op")
    w = {"head": 5000, "count": {"WETH": 0, "WSTETH": 0}, "left": {}, "asked": 0}
    names = {v[0]: m for m, v in u.MARKETS.items()}

    def aggregate(calls, tag):
        out = []
        for to, d in calls:
            if d[:4] == u.S_ANSWER:
                out.append(ok(2000 * 10 ** 8))
            elif d[:4] == u.S_COUNT:
                out.append(ok(w["count"][names[to]]))
            else:
                w["asked"] += 1
                out.append(ok(w["left"].get((names[to], int.from_bytes(d[4:36], "big")), 0)))
        return out
    monkeypatch.setattr(u, "aggregate", aggregate)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(w["head"]) if m == "eth_blockNumber" else hex(10 ** 6) if m == "eth_gasPrice" else [])
    monkeypatch.setattr(u, "attempt", lambda *a: (_ for _ in ()).throw(u.RpcError({"message": "execution reverted", "data": "0x8b29af59"})))
    return u, w


def test_68_an_old_open_auction_is_still_read(monkeypatch):
    """新しい競売が 12 件立っても、まだ担保が残る古い競売を見続け、残りが 0 になったら閉じる。"""
    u, w = hai(monkeypatch)
    w["count"]["WETH"], w["left"]["WETH", 1] = 1, 7 * E18
    st = {}
    assert u.step(st)["opportunities"] == 1
    w["head"], w["count"]["WETH"], w["left"]["WETH", 14] = 5010, 14, 3 * E18
    r = u.step(st)
    assert sorted(st["open"]) == ["WETH:1", "WETH:14"] and st["open"]["WETH:1"]["from"] == 5000 and r["opportunities"] == 1 and not r["last_closed"]
    w["head"], w["left"]["WETH", 1] = 5020, 0
    r = u.step(st)
    assert list(st["open"]) == ["WETH:14"] and [x["lot"] for x in r["last_closed"]] == ["WETH:1"]
    # 古いものを足しても、読む数には上限がある
    st = {"counts": {"WETH": 100, "WSTETH": 0}, "open": {f"WETH:{i}": {"from": 1} for i in range(1, 60)}}
    w["count"]["WETH"], w["asked"] = 100, 0
    u.step(st)
    assert w["asked"] == u.LAST_IDS + u.OLD_IDS


def test_68_log_range_is_at_most_900_blocks(monkeypatch):
    u, w = hai(monkeypatch)
    got = []
    monkeypatch.setattr(u, "follow", lambda state, res, lo, hi: got.append((lo, hi)))
    for back, want, skipped in ((900, 900, 0), (901, 900, 1), (950, 900, 50)):
        st = {"seen": w["head"] - back}
        r = u.step(st)
        lo, hi = got[-1]
        assert (hi, hi - lo + 1, r["skipped_blocks"]) == (w["head"], want, skipped), back


# ---------- 69 fb_keeper_arcadia_base ----------

def arcadia(monkeypatch):
    """偽の Arcadia。w["acc"]：{口座: {"value","used","debt","inauc","liq","end"}}。値が None なら、その 1 行だけ読めない。"""
    u = load("fb_keeper_arcadia_base")
    w = {"head": 9000, "acc": {}, "asked": []}

    def multicall(calls, block="latest"):
        out = []
        for to, d in calls:
            s = bytes(d[:4])
            if s == u.S_BLOCK:
                out.append(ok(w["head"]))
            elif s == u.S_PRICE:
                out.append(ok((2000 if to == u.FEEDS[0] else 100_000) * 10 ** 8))
            elif s in (u.S_DEBT, u.S_END):
                x = w["acc"]["0x" + bytes(d[16:36]).hex()]["debt" if s == u.S_DEBT else "end"]
                out.append(BAD if x is None else ok(x))
            else:
                k = {u.S_VALUE: "value", u.S_USED: "used", u.S_INAUC: "inauc", u.S_LIQABLE: "liq"}[s]
                w["asked"].append((k, to))
                x = w["acc"][to][k]
                out.append(BAD if x is None else ok(x))
        return out
    monkeypatch.setattr(u, "multicall", multicall)
    monkeypatch.setattr(u, "scan", lambda *a: None)
    monkeypatch.setattr(u, "study", lambda *a: None)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 7) if m == "eth_gasPrice" else (_ for _ in ()).throw(ConnectionError("x")))
    return u, w


def acc(**k):
    return {"value": 102 * 10 ** 6, "used": 100 * 10 ** 6, "debt": 5000 * 10 ** 6, "inauc": 0, "liq": 0, "end": None, **k}


def test_69_unread_value_keeps_the_account(monkeypatch):
    """競売中の口座の値が読めなくても一覧に残り、終わりの報酬を試し続ける。借金 0・競売の終わりと読めたら消える。"""
    u, w = arcadia(monkeypatch)
    a = A(0xAC1)
    w["acc"][a] = acc(inauc=1, value=None)
    st = {"debt": {a: [0, 5000 * 10 ** 6, 0.97, 50]}, "auction": [a], "px": [2000.0, 100_000.0]}
    now = 1000.0
    u.read_values(st, now)
    assert st["debt"][a][:3] == [0, 5000 * 10 ** 6, 0.97] and st["debt"][a][3]      # 前の値のまま（0 ＝ 未読 にはしない：続けて回さない）
    assert u.watch(st)[1] == [] and st["auction"] == [a]
    w["acc"][a].update(debt=0, end=1)                                               # 持ち主が返した。まだ競売中
    u.read_values(st, now + 20)
    assert a in st["debt"] and u.watch(st)[1] == [("end", a)]
    w["acc"][a]["inauc"] = None                                                     # 競売中かが読めない回も、競売中のまま
    assert u.watch(st)[1] == [("end", a)] and st["auction"] == [a]
    w["acc"][a].update(inauc=0, end=None, value=102)
    u.watch(st)
    u.read_values(st, now + 40)
    assert st["debt"] == {} and not st.get("value_miss")


def test_69_unread_accounts_do_not_block_the_others(monkeypatch):
    """ずっと読めない口座が続いても、ほかの口座の読み直しと、割れを聞く枠を取らない。"""
    u, w = arcadia(monkeypatch)
    bad, good = [A(0xB000 + i) for i in range(60)], [A(0xC000 + i) for i in range(10)]
    w["acc"] = {**{x: acc(value=None) for x in bad}, **{x: acc() for x in good}}
    st = {"debt": {x: [0, 5000 * 10 ** 6, None, 0] for x in bad + good}, "px": [2000.0, 100_000.0]}
    now = 1000.0
    for i in range(20):
        w["asked"].clear()
        u.read_values(st, now + 20 * i)
        assert len(w["asked"]) <= 2 * 90                                            # 1 回の中で回り続けない
    assert all(st["debt"][x][2] == 1.02 and st["debt"][x][3] >= now + 20 * 15 for x in good)
    assert set(st["debt"]) == set(bad + good) and set(st["value_miss"]) == set(bad)
    w["asked"].clear()
    u.watch(st)
    assert {x for k, x in w["asked"] if k == "liq"} >= set(good) and sum(k == "liq" for k, _ in w["asked"]) == u.MAX_HOT


def test_69_new_share_is_by_debt(monkeypatch):
    """前から見えている大口と、新しい小口を 1 本にまとめた回：新しい分は人数でなく借金の割合で数える（報酬は借金に比例）。"""
    u, w = arcadia(monkeypatch)
    big, small = A(0xAC1), A(0xAC2)
    w["acc"] = {big: acc(liq=1, debt=100_000 * 10 ** 6), small: acc(liq=0, debt=1000 * 10 ** 6)}
    monkeypatch.setattr(u, "simulate", lambda p, items, block="latest": sum(w["acc"][x]["debt"] for _, x in items) * 12 // 10_000)
    monkeypatch.setattr(u, "gas_of", lambda p, items: (1_000_000 * len(items), 0))
    st = {"debt": {x: [0, w["acc"][x]["debt"], 0.99, 50] for x in (big, small)}, "px": [2000.0, 100_000.0]}
    cost = lambda n: n * 10 ** 6 * 10 ** 7 / 1e18 * 2000 + u.L1_FEE_USD  # noqa: E731
    assert u.step(st)["est_net_usd"] == pytest.approx(120 - cost(1), abs=1e-6)       # 1 件だけのときは今までどおり
    w["head"], w["acc"][small]["liq"] = 9100, 1
    r = u.step(st)
    assert r["positive"] == 1 and r["est_net_usd"] == pytest.approx(1.2 - cost(2) / 2, abs=1e-6)


# ---------- 70 fb_keeper_enosys_flr ----------

def enosys(monkeypatch):
    """偽の Enosys。w["ids"]：市場ごとの建玉（None は件数が読めない）。w["logs"]：市場の番地 → ログ。w["closed"]：もう清算済み、w["broken"]：いま割れている建玉。"""
    u = load("fb_keeper_enosys_flr")
    w = {"head": 10_000, "ids": [[11, 12], [21, 22], [31], [41]], "logs": {}, "asked": [], "closed": set(), "broken": set()}
    at = {m[1]: i for i, m in enumerate(u.MARKETS)}

    def multicall(calls, block="latest"):
        out, dead = [], set(w["closed"])
        for to, d in calls:
            s, part = bytes(d[:4]), w["ids"][at[to]] if to in at else None
            if s == u.S_FEED:
                out.append(ok(E18))
            elif s == u.S_COUNT:
                out.append(BAD if part is None else ok(len(part)))
            elif s == u.S_ID_AT:
                out.append(ok(part[int.from_bytes(d[4:36], "big")]))
            elif s == u.S_ICR:
                out.append(ok(2 * E18))
            elif s == u.S_BATCH:
                got = decode(["uint256[]"], d[4:])[0]
                w["asked"].append((at[to], got))
                new = w["broken"] & set(got) - dead
                dead |= new
                out.append(ok() if new else (False, u.NOTHING))
            else:
                assert s == u.S_STATUS
                out.append(ok(3 if int.from_bytes(d[4:36], "big") in dead else 1))
        return out

    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(w["head"])
        if method == "eth_getLogs":
            return [x for x in w["logs"].get(params[0]["address"], []) if int(params[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(params[0]["toBlock"], 16)]
        return {"from": A(0xBEEF)}
    monkeypatch.setattr(u, "multicall", multicall)
    monkeypatch.setattr(u, "rpc", rpc)
    return u, w


def test_70_unread_count_keeps_the_market(monkeypatch):
    """1 つの市場の件数が読めない回：その市場は前の一覧のまま見続け、10 分ではなく 1 分で読み直す。"""
    u, w = enosys(monkeypatch)
    now, full = [100_000.0], list(w["ids"])
    monkeypatch.setattr(u.time, "time", lambda: now[0])
    st = {}
    assert u.step(st)["troves"] == {"FXRP": 2, "WFLR": 2, "stXRP": 1, "sFLR": 1}
    now[0], w["ids"] = now[0] + 700, [None, [21, 22, 23], [31], [41]]
    r = u.step(st)
    assert r["troves"] == {"FXRP": 2, "WFLR": 3, "stXRP": 1, "sFLR": 1} and r["fail_kind"] == {"no_opportunity": 1, "rpc_denied": 1}
    now[0], w["ids"] = now[0] + 90, [[11, 12, 13], *full[1:]]
    r = u.step(st)
    assert r["troves"]["FXRP"] == 3 and r["errors"] == 0
    # 全部読めない回も、前の一覧で見続ける
    now[0], w["ids"] = now[0] + 700, [None] * 4
    w["asked"].clear()
    r = u.step(st)
    assert r["fail_kind"]["market_config_bad"] == 1 and (0, (11, 12, 13)) in w["asked"] and r["head"] == 10_000
    # 一覧がまだ無ければ、今までどおりその回は終わる
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and "head" not in r


def test_70_already_liquidated_trove_is_not_counted(monkeypatch):
    """一覧が古くて清算済みの建玉が混ざっていても、いま割れているものだけを数える（前の一覧で見続ける回に起きやすい）。"""
    u, w = enosys(monkeypatch)
    w["closed"], w["broken"] = {11, 41}, {12}
    assert u.find_broken([[str(t) for t in x] for x in w["ids"]]) == ([["12"], [], [], []], ["", "", "", ""])


def test_70_a_broken_log_is_read_again(monkeypatch):
    """ログの中身が壊れていて数えられない回は、読んだ所を進めない。直ったら 1 回だけ数える。"""
    u, w = enosys(monkeypatch)
    now = [100_000.0]
    monkeypatch.setattr(u.time, "time", lambda: now[0])
    m = u.MARKETS[1][1]
    good = [{"address": m, "blockNumber": hex(9990), "transactionIndex": "0x1", "transactionHash": H(1), "topics": [u.T_LIQ], "data": "0x" + W(*[0] * 10).hex()},
            {"address": m, "blockNumber": hex(9990), "transactionIndex": "0x1", "transactionHash": H(1), "topics": [u.T_OP, H(21)], "data": "0x" + W(5, *[0] * 6).hex()}]
    st = {"heads": [9980]}
    w["logs"][m] = [good[0], {**good[1], "data": "0x"}]
    r = u.step(st)
    assert r["errors"] >= 1 and (r.get("race_cum") or {}).get("lost_race", 0) == 0
    now[0], w["head"], w["logs"][m] = now[0] + 200, 10_100, good
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["last_takes"][-1]["n"] == 1, r
    now[0], w["head"] = now[0] + 200, 10_200
    assert u.step(st)["race_cum"]["lost_race"] == 1


# ---------- 71・73・74・97 Liquity 型（felix・nerite・quill・powercity。stabilize も同じコード） ----------

FORKS = {"felix": "fb_keeper_felix_hyperevm", "nerite": "fb_keeper_nerite_arb", "quill": "fb_keeper_quill_scroll", "powercity": "fb_keeper_powercity_pls",
         "stabilize": "fb_keeper_stabilize_avax"}


def liquity(monkeypatch, name):
    """偽の Liquity 型。w["ids"]：市場ごとの建玉（None は件数が読めない、中の None はその 1 行が読めない）。w["icr"]：担保の割合（None は読めない）。
    w["closed"]：もう清算済み、w["broken"]：いま割れている建玉。w["nobal"]：清算の後に残高が読めないトークン。"""
    u = load(FORKS[name])
    k = len(u.MARKETS)
    w = {"head": 1000, "now": 100_000.0, "ids": [[0xA000 + 256 * i + j for j in range(3)] for i in range(k)], "icr": {}, "asked": [], "nobal": set(),
         "fetch": [ok(10 ** 18, 0)] * k, "last": [ok(10 ** 18)] * k, "closed": set(), "broken": set(), "batch": [], "logs": [], "receipts": {}, "txs": {}, "net": {}}
    mk, feed = {m[1]: i for i, m in enumerate(u.MARKETS)}, {m[4]: i for i, m in enumerate(u.MARKETS)}

    def multicall(calls, block="latest"):
        out, dead, paid = [], set(w["closed"]), 0
        for to, d in calls:
            s, n = bytes(d[:4]), int.from_bytes(d[4:36], "big")
            if to in feed:
                out.append(w["fetch" if s == u.sel("fetchPrice()") else "last"][feed[to]])
                continue
            if to not in mk:
                assert s == u.sel("balanceOf(address)")
                out.append(BAD if paid and to in w["nobal"] else ok(paid))
                continue
            i = mk[to]
            m, v2 = u.MARKETS[i], u.MARKETS[i][2] == "v2"
            if s == u.c_count(m)[:4]:
                out.append(BAD if w["ids"][i] is None else ok(len(w["ids"][i])))
            elif s == u.c_at(m, 0)[:4]:
                out.append(BAD if w["ids"][i][n] is None else ok(w["ids"][i][n]))
            elif s == u.c_icr(m, "5" if v2 else A(5), 1)[:4]:
                w["asked"].append((i, int.from_bytes(d[36:68], "big")))
                x = w["icr"].get(n, 2 * 10 ** m[6])
                out.append(BAD if x is None else ok(x))
            elif s == u.c_batch(m, [])[:4]:
                got = [int(x) if v2 else int(x, 16) for x in decode(["uint256[]" if v2 else "address[]"], bytes(d[4:]))[0]]
                w["batch"].append((i, got))
                new = w["broken"] & set(got) - dead
                dead, paid = dead | new, paid + E18 * len(new)
                out.append(ok() if new else (False, u.NOTHING))
            else:
                assert s == u.c_status(m, "5" if v2 else A(5))[:4]
                out.append(ok(3 if n in dead else 1))
        return out

    def rpc(method, params, timeout=20):
        w.setdefault("rpc", []).append(method)
        if method == "eth_blockNumber":
            return hex(w["head"])
        if method == "eth_gasPrice":
            return hex(10 ** 9)
        if method == "eth_getLogs":
            return [x for x in w["logs"] if int(params[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(params[0]["toBlock"], 16)]
        if method == "eth_getTransactionReceipt":
            return w["receipts"].get(params[0])
        if method == "eth_getTransactionByHash":
            return {"from": A(0xBEEF), "gasPrice": "0x1", "input": "0x", **w["txs"].get(params[0], {})}
        raise u.RpcError({"message": method})
    monkeypatch.setattr(u, "multicall", multicall)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "native_usd", lambda: 10.0)
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    return u, w


def tid(u, i, n):
    return str(n) if u.MARKETS[i][2] == "v2" else A(n)


def test_71_one_unread_market_does_not_stop_the_others(monkeypatch):
    """1 つの市場の件数か中身が読めない回も、ほかの市場は新しい一覧で、その市場は前の一覧で見る。1 分後に読み直す。"""
    u, w = liquity(monkeypatch, "felix")
    st, full = {}, [list(x) for x in w["ids"]]
    r = u.step(st)
    assert r["errors"] == 0 and sorted(w["batch"]) == list(enumerate(full))
    for bad in (None, [full[1][0], None, full[1][2]]):
        w["now"], w["ids"] = w["now"] + 700, [full[0] + [0xA0FF], bad, full[2], full[3]]
        w["batch"].clear()
        r = u.step(st)
        assert sorted(w["batch"]) == [(0, full[0] + [0xA0FF]), (1, full[1]), (2, full[2]), (3, full[3])], bad
        assert r["fail_kind"] == {"rpc_denied": 1, "no_opportunity": 1} and r["errors"] == 1
        w["now"], w["ids"] = w["now"] + 90, [full[0], full[1] + [0xA1FF], full[2], full[3]]
        w["batch"].clear()
        assert u.step(st)["errors"] == 0 and (1, full[1] + [0xA1FF]) in w["batch"]
        st["ids"][1].pop()
    w["now"], w["ids"] = w["now"] + 700, [None] * 4                                 # 全部読めない回も、前の一覧で見る
    w["batch"].clear()
    r = u.step(st)
    assert r["fail_kind"]["market_config_bad"] == 1 and len(w["batch"]) == 4 and r["broken_now"] == 0
    r = u.step({})                                                                  # 一覧がまだ無ければ、今までどおりその回は終わる
    assert r["fail_kind"] == {"market_config_bad": 1} and "broken_now" not in r


def test_71_requests_go_to_the_best_three(monkeypatch):
    """4 市場で同時に割れたら、市場の順ではなく純益の大きい 3 つを依頼に出す。"""
    u, w = liquity(monkeypatch, "felix")
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xEE)}}
    w["broken"] = {x[0] for x in w["ids"]}
    net = (1.0, 2.0, 4.0, 3.0)
    sim = lambda i, *a: ({"profit_raw": 100 * E18, "profit_usd": net[i], "gas": 1, "gas_guess": 0, "gas_usd": 0.01, "net_usd": net[i], "toks": [], "rewards": {}}, None)  # noqa: E731
    monkeypatch.setattr(u, "simulate", sim)
    st = {}
    r = u.step(st)
    assert r["sim_positive_step"] == 4 and [x["why"].split()[0] for x in r["intents"]] == ["kHYPE", "wstHYPE", "feUBTC"] and "offers" not in r
    w["now"] += 30
    assert [x["why"].split()[0] for x in u.step(st)["intents"]] == ["WHYPE"]          # 出せなかった 1 つは次の回に出る

    def cut(i, *a):
        if i == 2:
            raise ConnectionError("Max retries exceeded")
        return sim(i)
    monkeypatch.setattr(u, "simulate", cut)
    r = u.step({})
    assert [x["why"].split()[0] for x in r["intents"]] == ["feUBTC", "WHYPE"] and r["errors"] == 1 and "offers" not in r      # 途中で通信が切れても、そこまでの依頼は失わない


@pytest.mark.parametrize("name", ["nerite", "powercity"])
def test_73_another_trove_in_the_market_is_not_won(monkeypatch, name):
    """先に試算できていたのが別の建玉なら、勝ちにしない。どの建玉か分からなければ unknown。"""
    u, w = liquity(monkeypatch, name)
    m, (a, b) = u.MARKETS[0], (0xA001, 0xA002)

    def go(receipt, tx, opened=True):
        w["logs"] = [{"address": m[1], "blockNumber": hex(960), "transactionIndex": "0x1", "transactionHash": H(1)}]
        w["receipts"], w["txs"], w["rpc"] = {H(1): receipt}, {H(1): tx}, []
        st, res = {"open": {f"0:{tid(u, 0, a)}": {"block": 900, "seen": w["now"]}} if opened else {}, "heads": [[900, w["now"]]], "fwd": 950}, {"fail_kind": {}, "errors": 0}
        u.study(st, w["head"], w["now"], res)
        return st["takes"][-1]["race"], st["takes"][-1]["blocks_open"], res["fail_kind"]

    def rc(*ids):
        return {"logs": [{"address": m[1], "topics": [H(7)]}, {"address": A(0x99), "topics": [H(8), H(a)]}] + [{"address": m[1].upper().replace("0X", "0x"), "topics": [H(9), H(x)]} for x in ids]}
    assert go(rc(b), {}) == ("lost_race", None, {"race_lost": 1})                    # 別の建玉。ほかの契約のログの番号は見ない
    assert go(rc(b, a), {}) == ("won_race", 60, {})
    assert go(rc(), {"input": "0xabcd" + H(a)[2:]}) == ("won_race", 60, {})          # 番号の印が出ない作り：送った中身で確かめる
    assert go(rc(), {"input": "0xabcd" + H(b)[2:]})[0] == "unknown"
    assert go(None, {})[0] == "unknown"
    assert go(None, {}, opened=False)[0] == "lost_race" and "eth_getTransactionReceipt" not in w["rpc"]      # 見ていた建玉が無ければ読まない


@pytest.mark.parametrize("name", list(FORKS))
def test_73_failed_price_call_is_not_a_price(monkeypatch, name):
    """値段の呼び出しが取り消された回は、返ってきた理由の文を値段として読まない。lastGoodPrice も同じ。"""
    u, w = liquity(monkeypatch, name)
    why = False, bytes.fromhex("08c379a0") + encode(["string"], ["PriceFeed: the oracle is frozen and this is a long reason " * 3])
    w["fetch"], w["last"] = [why] * len(u.MARKETS), [ok(7 * 10 ** 17)] * len(u.MARKETS)
    st = {}
    u.step(st)
    assert w["asked"] and {p for _, p in w["asked"]} == {7 * 10 ** 17}
    assert all(x["price"] == 7 * 10 ** 17 / 10 ** m[6] and "price_unreadable" not in x for x, m in zip(st["nearest"].values(), u.MARKETS))
    before, w["last"], w["now"] = [list(x) for x in st["ids"]], [why] * len(u.MARKETS), w["now"] + 700
    w["asked"].clear()
    assert u.step(st)["errors"] == 0 and {p for _, p in w["asked"]} <= {0}
    assert st["ids"] == before and all(x["price_unreadable"] == 1 and x["lowest_icr_pct"] is None for x in st["nearest"].values())


def test_97_unread_ratio_does_not_take_the_slots(monkeypatch):
    """担保の割合が読めない建玉は、先頭ではなく後ろへ。400 件の枠を、割れに近い建玉から奪わない。"""
    u, w = liquity(monkeypatch, "powercity")
    ids = [0xB000 + j for j in range(401)]
    w["ids"][0] = ids
    w["icr"] = {n: 11 * E18 // 10 + (400 - j) * E18 // 100 for j, n in enumerate(ids)}      # 後ろの番号ほど割れに近い
    w["icr"].update({ids[0]: None, ids[1]: None})
    st = {}
    r = u.step(st)
    want = [A(n) for n in reversed(ids[2:])] + [A(ids[0])]
    assert st["ids"][0] == want and r["nearest"]["PXDC"]["lowest_icr_pct"] == 110.0


def test_74_unread_balance_holds_the_request(monkeypatch):
    """清算の後の残高が読めない回は、届いたトークンの換金が抜けた手順を出さず、次の回まで待つ。"""
    u, w = liquity(monkeypatch, "quill")
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xEE)}}
    coll, sent = u.MARKETS[0][3], []

    def eth_call(tx, block="latest", override=None):
        sent.append(tx["data"])
        raise u.RpcError({"message": "execution reverted", "data": "0x" + (u.E_NOPROFIT + W(E18, 2 ** 200)).hex()})
    monkeypatch.setattr(u, "eth_call", eth_call)
    w["broken"], w["nobal"] = {w["ids"][0][0]}, {coll}
    st = {}
    r = u.step(st)
    assert not sent and "intents" not in r and r["fail_kind"] == {"rpc_denied": 1} and r["candidates"][0]["result"] == "rpc_denied" and r["positive"] == 0
    w["nobal"], w["now"] = set(), w["now"] + 60
    r = u.step(st)
    pool = u.SELLS[coll][0][1][2:]
    assert len(r["intents"]) == 1 and pool in r["intents"][0]["data"] and all(pool in x for x in sent)


@pytest.mark.parametrize("name", list(FORKS))
def test_74_already_liquidated_trove_is_not_counted(monkeypatch, name):
    """一覧が古くて清算済みの建玉が混ざっていても、いま割れているものだけを数える。"""
    u, w = liquity(monkeypatch, name)
    a, b, _ = w["ids"][0]
    w["closed"], w["broken"] = {a}, {a, b}
    ids = [[tid(u, i, n) for n in x] for i, x in enumerate(w["ids"])]
    broken, why = u.find_broken(ids)
    assert broken == [[tid(u, 0, b)]] + [[]] * (len(ids) - 1) and not any(why)


@pytest.mark.parametrize("name", list(FORKS))
def test_74_failed_second_read_keeps_the_broken(monkeypatch, name):
    """いまの状態を読む 2 回目の通信が落ちても、割れた建玉は試算へ進める（12-29）。"""
    u, w = liquity(monkeypatch, name)
    a, real, n = w["ids"][0][0], u.multicall, []
    w["broken"] = {a}

    def once(calls, block="latest"):
        n.append(1)
        if len(n) > 1:
            raise u.RpcError({"message": "timed out"})
        return real(calls, block)
    monkeypatch.setattr(u, "multicall", once)
    broken, _ = u.find_broken([[tid(u, i, x) for x in y] for i, y in enumerate(w["ids"])])
    assert broken[0] == [tid(u, 0, a)] and not any(broken[1:]) and len(n) == 2


# ---------- 72 fb_keeper_fxusd_eth ----------

def fxusd(monkeypatch, profit, gwei):
    """profit(金庫, 払う額, 道) → 残る USDC（6 桁の整数）か、断りの data。ガスは直接売る道 70 万、2 段 120 万。ETH は 1,500 ドル。"""
    u = load("fb_keeper_fxusd_eth")
    w = {"head": 1000, "calls": []}

    def rpc(method, params, timeout=20):
        w["calls"].append(method)
        if method == "eth_blockNumber":
            return hex(w["head"])
        if method == "eth_gasPrice":
            return hex(int(gwei * 1e9))
        if method == "eth_getLogs":
            return []
        if len(params) == 2:
            return "0x" + W(int((1e12 / 1500) ** 0.5 * 2 ** 96)).hex()
        pool, _, amt, route, _ = decode(["address", "address", "uint256", "(address,address)[]", "uint256"], bytes.fromhex(params[0]["data"][10:]))
        if method == "eth_estimateGas":
            return hex(700_000 if len(route) == 1 else 1_200_000)
        v = next(i for i, x in enumerate(u.VAULTS) if x[1] == pool)
        r = profit(v, amt // 10 ** 6, next(i for i, x in enumerate(u.VAULTS[v][3]) if [list(h) for h in x] == [list(h) for h in route]))
        if isinstance(r, str):
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": r})
        return "0x" + W(r).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    return u, w, "0x" + u.sel("NothingReceived()").hex()


def test_72_the_route_is_picked_after_gas(monkeypatch):
    """粗利は 2 段の道が少し多くても、ガスの安い直接の売りのほうが残るなら、そちらを出す。"""
    closed = "0x" + load("fb_keeper_fxusd_eth").sel("NothingReceived()").hex()
    usdc = {0: 2_300_000, 1: 2_200_000, 2: 2_000_000}                              # 残り：2 段 2.30 − 2.16、直接 2.00 − 1.26
    u, w, _ = fxusd(monkeypatch, lambda v, amt, r: closed if v == 0 else usdc[r], 1.2)
    r = u.step({})
    c = r["candidates"][0]
    assert (c["vault"], c["route"], c["gas"]) == ("WBTC", 2, 700_000) and c["net_usd"] == pytest.approx(0.74, abs=0.01) and r["positive"] == 1
    assert len(decode(["address", "address", "uint256", "(address,address)[]", "uint256"], bytes.fromhex(r["intents"][0]["data"][10:]))[3]) == 1
    assert w["calls"].count("eth_estimateGas") == 2                                # 見積もりは 2 案まで
    u, w, _ = fxusd(monkeypatch, lambda v, amt, r: closed if v == 0 else usdc[r] * 100, 1.2)
    assert u.step({})["candidates"][0]["route"] == 0                              # 粗利の差が大きければ 2 段のまま


def test_72_unknown_revert_is_not_an_open_vault(monkeypatch):
    """知らない断り方をした金庫は、通る額が見つかるまで「開いている」と数えない。売ると足りない（既知）は今までどおり開いている。"""
    u, w, closed = fxusd(monkeypatch, lambda v, amt, r: closed if v else "0xdeadbeef", 1.0)
    r = u.step({})
    assert r["open_now"] == [] and r["opportunities"] == 0 and r["candidates"] == [] and r["fail_kind"] == {"no_opportunity": 1, "sim_revert_protocol": 1}
    u, w, closed = fxusd(monkeypatch, lambda v, amt, r: closed if v else "0xdeadbeef" if amt > 60_000 else 50 * 10 ** 6, 1.0)
    r = u.step({})
    assert r["open_now"] == ["wstETH"] and r["opportunities"] == r["positive"] == 1 and len(r["intents"]) == 1
    short = "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "0" * 128
    u, w, closed = fxusd(monkeypatch, lambda v, amt, r: closed if v else short, 1.0)
    r = u.step({})
    assert r["open_now"] == ["wstETH"] and r["opportunities"] == 1 and r["positive"] == 0


# ---------- 75 fb_keeper_thusd_eth ----------

def thusd(monkeypatch):
    """Trove 3 つ（A1・A2・A3）。値段 40,000。w["bad"]：読めない番地（"tcr" は全体の割合）、w["closed"]：閉じた番地、w["gain"]：試算で残る WETH（None は取り消し）。"""
    u = load("fb_keeper_thusd_eth")
    w = {"head": 1000, "now": 100_000.0, "price": 40_000, "tcr": 200, "bad": {}, "closed": set(), "gain": None, "reads": [],
         "troves": {A(0xA1): (30_000, 1), A(0xA2): (10_000, 1), A(0xA3): (10_000, 2)}}

    def one(to, d):
        s, live = bytes(d[:4]), [a for a in w["troves"] if a not in w["closed"]]
        if s == u.sel("fetchPrice()"):
            return None if w["price"] is None else W(w["price"] * E18)
        if s == u.sel("getTroveOwnersCount()"):
            return W(len(live))
        if s == u.sel("TroveOwners(uint256)"):
            return W(int(live[int.from_bytes(d[4:36], "big")], 16))
        if s == u.sel("getTCR(uint256)"):
            w["bad"]["tcr"] = w["bad"].get("tcr", 0) - 1
            return None if w["bad"]["tcr"] >= 0 else W(w["tcr"] * 10 ** 16)
        a = "0x" + bytes(d[16:36]).hex()
        if a in w["bad"]:
            return w["bad"][a]
        debt, coll = w["troves"][a] if a in live else (0, 0)
        return W(debt * E18, coll * E18, 0, 0)

    def read_many(calls):
        w["reads"].append(len(calls))
        return [one(to, d) for to, d in calls]

    def simulate(who, feed_price=None):
        if feed_price or w["gain"] is None:
            raise u.RpcError({"message": "execution reverted", "data": "0x" + (u.E_STEP + encode(["uint256", "bytes"], [2, b""])).hex()})
        return w["gain"], "v3"

    def rpc(method, params, timeout=20):
        return {"eth_blockNumber": hex(w["head"]), "eth_gasPrice": hex(10 ** 9), "eth_estimateGas": hex(10 ** 6)}[method]
    monkeypatch.setattr(u, "read_many", read_many)
    monkeypatch.setattr(u, "simulate", simulate)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "native_usd", lambda: 2000.0)
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    return u, w


@pytest.mark.parametrize("bad", [None, W(30_000 * E18)], ids=["empty", "short"])
def test_75_unread_trove_is_not_gone(monkeypatch, bad):
    """1 つの建玉が読めない（空・短い応答）回は、消えたと数えない。読めるようになっても新しい機会として数え直さない。"""
    u, w = thusd(monkeypatch)
    st, a, zero = {}, A(0xA1), {"won_race": 0, "lost_race": 0, "unknown": 0}
    w["price"], w["gain"] = 32_000, E18 // 10                                       # A1 が割れて、プラスを見た
    r = u.step(st)
    assert r["opportunities"] == r["positive"] == 1
    w["bad"], w["head"], w["now"] = {a: bad}, 1001, w["now"] + 30
    r = u.step(st)
    assert r["race_cum"] == zero and not st.get("gone") and st["watch"][a]["positive_block"] == 1000
    assert r["fail_kind"].get("rpc_denied") == r["errors"] == 1 and r["n_troves"] == 2
    w["bad"], w["head"], w["now"] = {}, 1002, w["now"] + 30
    r = u.step(st)
    assert r["race_cum"] == zero and r["opportunities"] == r["positive"] == 0 and r["errors"] == 0 and r["sim_positive_now"] == 1
    w["closed"], w["head"], w["now"] = {a}, 1003, w["now"] + 30                      # 本当に清算されたら、今までどおり 1 回だけ数える
    assert u.step(st)["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and a not in st["watch"]


def test_75_all_unread_is_not_all_closed(monkeypatch):
    """全部の建玉が読めない回は「全部閉じた」ではない。"""
    u, w = thusd(monkeypatch)
    st = {}
    u.step(st)
    w["bad"], w["now"] = {a: None for a in w["troves"]}, w["now"] + 30
    r = u.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1 and len(st["watch"]) == 3 and not st.get("gone")
    w["bad"], w["closed"], w["now"] = {}, set(w["troves"]), w["now"] + 30
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["race_cum"]["unknown"] == 3 and r["errors"] == 0


def test_75_unread_price_is_not_no_opportunity(monkeypatch):
    """値段が読めない回は「機会なし」ではなく、読めなかったと数える。見ていた建玉はそのまま。"""
    u, w = thusd(monkeypatch)
    st = {}
    u.step(st)
    w["price"], w["now"] = None, w["now"] + 30
    r = u.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1 and len(st["watch"]) == 3 and not st.get("gone")


def test_75_unread_tcr_is_not_zero(monkeypatch):
    """全体の担保の割合が読めない時は、その場で 1 回だけ読み直す。だめなら 0 とはせず、110% 未満だけを候補にして、次の回に決め直す。"""
    u, w = thusd(monkeypatch)
    w["tcr"], w["gain"], st = 140, E18 // 10, {}                                     # 回復の状態。A1 は 133% ＜ 140%
    w["bad"] = {"tcr": 1}
    r = u.step(st)
    assert r["broken_now"] == 1 and r["tcr_pct"] == 140.0 and r["errors"] == 0       # 読み直しで候補に入る
    w["bad"], w["now"], st = {"tcr": 2}, w["now"] + 30, {}
    r = u.step(st)
    assert r["broken_now"] == 0 and r["tcr_pct"] is None and r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1
    w["now"] += 30
    assert u.step(st)["broken_now"] == 1                                            # 次の回に読めれば候補に戻る
    n = len(w["reads"])
    u.step(st)
    assert len(w["reads"]) - n == 2                                                 # 読める回の読む回数は今までと同じ
    w["bad"], w["price"], st = {"tcr": 2}, 32_000, {}
    assert u.step(st)["broken_now"] == 1                                            # 110% 未満は、全体の割合が読めなくても候補


def test_75_failed_tcr_reread_keeps_the_broken(monkeypatch):
    """全体の割合の読み直しで通信が落ちても、110% 未満の依頼は出す（12-29）。"""
    u, w = thusd(monkeypatch)
    w["bad"], w["price"], w["gain"], real = {"tcr": 1}, 32_000, E18 // 10, u.read_many

    def read_many(calls):
        if len(calls) == 1 and bytes(calls[0][1][:4]) == u.sel("getTCR(uint256)"):
            raise u.RpcError({"message": "timed out"})
        return real(calls)
    monkeypatch.setattr(u, "read_many", read_many)
    monkeypatch.setattr(u, "executor", lambda: A(0xE8))
    r = u.step({})
    assert r["broken_now"] == 1 and r["tcr_pct"] is None and len(r["intents"]) == 1


# ---------- 76 fb_keeper_vlcvx_kick_eth ----------

OPENS = 1798070400                                                                 # 2026-12-24 00:00 UTC（木曜）


@pytest.mark.parametrize("n,want", [(1, [1]), (2, [2]), (3, [3]), (4, [4, 3]), (7, [5, 3])])
def test_76_same_people_are_asked_once(monkeypatch, n, want):
    """開く前の依頼：5 人の組と 3 人の組が同じ顔ぶれなら、試算も依頼も 1 回だけ。"""
    u, seen = load("fb_keeper_vlcvx_kick_eth"), []
    monkeypatch.setattr(u.time, "time", lambda: OPENS - 70.0)
    monkeypatch.setattr(u, "eth_usd", lambda: 1500.0)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: hex(10 ** 8))
    monkeypatch.setattr(u, "alive", lambda rows, at: rows[:n])
    monkeypatch.setattr(u, "eth_call", lambda tx, at=None, ov=None: seen.append(tx["data"]) or W(10 ** 17))
    r = u.step({})
    who = [decode(["address[]", "uint256"], bytes.fromhex(x["data"][10:]))[0] for x in r["intents"]]
    assert [len(x) for x in who] == want and len(seen) == len(want) and r["errors"] == 0
    assert all(list(x) == [a for _, a in u.locks_for(OPENS)[:len(x)]] for x in who)


def test_76_request_is_returned_before_the_side_jobs(monkeypatch):
    """開いた直後に依頼ができた回は、次の週の予行と相手のログの照合を後に回してすぐ返す。依頼が出続けても、5 分に 1 回は照合する。"""
    u = load("fb_keeper_vlcvx_kick_eth")
    w = {"now": OPENS - 3650.0, "calls": [], "open": True}

    def call(name, out):
        w["calls"].append(name)
        w["now"] += 1.0                                                            # 1 回の読みに 1 秒かかる
        return out

    def eth_call(tx, at=None, ov=None):
        return call("next_week" if at and at > OPENS + 60 else "sim", W(10 ** 17))
    monkeypatch.setattr(u, "LOCKS", {OPENS - u.DELAY: "a1" * 20 + ":40000", OPENS - u.DELAY + u.WEEK: "c3" * 20 + ":40000"})
    monkeypatch.setattr(u, "alive", lambda rows, at: rows if at or (w["open"] and w["now"] >= OPENS) else [])
    monkeypatch.setattr(u, "eth_usd", lambda: 1500.0)
    monkeypatch.setattr(u, "eth_call", eth_call)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: call(m, {"eth_blockNumber": hex(1000 + int(w["now"] - OPENS + 4000) // 12), "eth_gasPrice": hex(10 ** 8),
                                                                    "eth_estimateGas": hex(800_000), "eth_getLogs": []}[m]))
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    monkeypatch.setattr(u.time, "sleep", lambda s: w.__setitem__("now", w["now"] + s))
    st = {}

    def go(at):
        w["now"], w["calls"] = at, []
        r = u.step(st)
        assert r["errors"] == 0, r
        return r, w["calls"], w["now"] - at
    assert "eth_getLogs" in go(OPENS - 3650.0)[1] and "eth_getLogs" in go(OPENS - 85.0)[1]      # ふだんは毎回照合する
    r, calls, sec = go(OPENS + 2.0)
    assert len(r["intents"]) == 1 and r["positive"] == 1 and calls == ["eth_blockNumber", "eth_gasPrice", "sim", "eth_estimateGas"] and sec == 4.0
    late = [at for at in range(32, 602, 30) if "eth_getLogs" in go(OPENS + float(at))[1]]
    assert late == [242, 542] and st["rehearse_t"] == OPENS + 242.0                 # 依頼が出続けても、最後の照合（開く 85 秒前）から 5 分ごとに 1 回。予行もその回に
    w["open"] = False
    assert "eth_getLogs" in go(OPENS + 632.0)[1]                                    # 依頼が無くなれば、すぐ次の回に照合する


# ---------- 77 fb_redeem_base_6b29 ----------

def test_77_only_a_paying_arb_ends_the_episode(monkeypatch):
    """手持ちだけの償還・赤字の裁定・手取りの分からない裁定は unknown。先に見ていたプラスは残し、後から来た黒字の裁定と見比べる。"""
    u = load("fb_redeem_base_6b29")
    ev = lambda blk, kind, net: {"block": blk, "tx": H(blk), "index": 1, "kind": kind, "their_net_usd": net}  # noqa: E731
    st, res = {"episode": {"block": 100, "t": 0, "net_usd": 1.0}, "sim_block": 50}, {"fail_kind": {}, "errors": 0}
    assert u.judge_races(st, [ev(110, "redeem_only", None)], res) == {"won_race": 0, "lost_race": 0, "unknown": 1}
    assert st["episode"]["block"] == 100 and "won" not in st
    assert u.judge_races(st, [ev(130, "arb", 0.5), ev(112, "arb", -0.2), ev(113, "arb", None)], res) == {"won_race": 1, "lost_race": 0, "unknown": 2}
    assert "episode" not in st and [x["their_block"] for x in st["won"]] == [130] and res["fail_kind"] == {}
    assert u.judge_races(st, [ev(140, "arb", 0.5)], res)["lost_race"] == 1            # プラスを見ていない時の黒字の裁定は、今までどおり負け
    st = {"episode": {"block": 100, "t": 0, "net_usd": 1.0, "gone_block": 120}, "sim_block": 50}
    assert u.judge_races(st, [ev(130, "arb", 0.5)], res)["won_race"] == 0             # 見ていたプラスが消えた後の取引も、今までどおり勝ちにしない


def test_77_empty_receipt_is_asked_again(monkeypatch):
    """受領書が空の取引は捨てずに 5 回まで読み直す。通信の失敗は回数に数えない。"""
    u = load("fb_redeem_base_6b29")
    good = {"status": "0x1", "blockNumber": hex(500), "transactionIndex": "0x1", "from": A(1), "to": A(2), "gasUsed": hex(400_000), "effectiveGasPrice": hex(10 ** 7),
            "logs": [{"address": A(3), "logIndex": "0x1", "topics": [u.T_TRANSFER, H(4), H(0)], "data": "0x" + W(9 * E18).hex()},
                     {"address": u.TROVE_MANAGER, "logIndex": "0x2", "topics": [u.T_REDEMPTION], "data": "0x" + W(9 * E18, 9 * E18, E18, 0).hex()}]}
    ans = []

    def rpc(method, params, timeout=20):
        x = ans.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"queue": [[H(7), 500]]}, {"fail_kind": {}, "errors": 0}
    ans[:] = [None, u.RpcError({"message": "rate limit"}), None, good]
    assert u.process_queue(st, res, 3000.0) == [] and len(st["queue"]) == 1 and st["queue"][0][:2] == [H(7), 500]
    assert [len(u.process_queue(st, res, 3000.0)) for _ in range(3)] == [0, 0, 1]
    assert st["queue"] == [] and st["stats"]["txs"] == 1 and st["stats"]["redeem_only"] == 1 and "no_receipt" not in st["stats"] and res["errors"] == 1
    st, ans[:] = {"queue": [[H(8), 500]]}, [None] * 4 + [u.RpcError({"message": "rate limit"})] + [None] * 5
    for _ in range(10):
        u.process_queue(st, res, 3000.0)
    assert st["queue"] == [] and st["stats"]["no_receipt"] == 1 and len(ans) == 4        # 空 5 回（と通信の失敗 1 回）でやめる
    st, ans[:] = {"queue": [[H(9), 500, 1]], "fwd": 0}, []                               # 回数つきの行が残っていても、並べ直しと二重の確かめは今までどおり
    monkeypatch.setattr(u, "rpc", lambda *a, **k: [{"transactionHash": H(9), "blockNumber": hex(500)}, {"transactionHash": H(10), "blockNumber": hex(600)}])
    u.scan(st, 1000, res)
    assert st["queue"] == [[H(10), 600], [H(9), 500, 1]]


# ---------- 100 fb_keeper_stabilize_avax の 0（共通部分。keeper_b から受け取った） ----------

@pytest.mark.parametrize("px", [1.02, 1.0, 0.998, 0.95])
def test_100_the_reward_is_not_always_one_dollar(monkeypatch, px):
    """利益が値下がり中のステーブル（DAI.e）の時は、係の値段で数える。1 ドルより高くは見ない。最低利益の枚数も、その値段でガス代の 1.5 倍。"""
    u, w = liquity(monkeypatch, "stabilize")
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xEE)}}
    w["fetch"], w["broken"] = [ok(int(px * 1000) * 10 ** 15)], {w["ids"][0][0]}
    gas, got = 2_000_000, 25 * 10 ** 16                                             # ガス代 2,000,000 × 1 gwei × 10 ドル ＝ 0.02 ドル、受け取り 0.25 DAI.e

    def eth_call(tx, block="latest", override=None):
        raise u.RpcError({"message": "execution reverted", "data": "0x" + (u.E_NOPROFIT + W(w["got"], 2 ** 200)).hex()})
    rpc = u.rpc
    monkeypatch.setattr(u, "eth_call", eth_call)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(gas) if m == "eth_estimateGas" else rpc(m, p, timeout))
    unit, st = min(1.0, px), {}
    w["got"] = got
    r = u.step(st)
    assert r["candidates"][0]["net_usd"] == pytest.approx(0.25 * unit - 0.02, abs=1e-4) and r["est_net_usd"] == pytest.approx(0.25 * unit - 0.02, abs=1e-4)
    row = {"gas_usd": 0.1, "profit_raw": E18}
    assert u.min_profit_for({**row, "profit_raw": 2 * 10 ** 17}, unit) / E18 * unit >= 0.15       # 下限の枚数をドルに直すと、ガス代の 1.5 倍以上
    low = decode(["(address,address,address,uint256,bytes)[]", "address", "uint256", "address[]"], bytes.fromhex(r["intents"][0]["data"][10:]))[2]
    assert low == got // 2                                                          # 受け取りの半分のほうが大きい時は、今までと同じ


def test_100_unread_profit_price_holds_the_request(monkeypatch):
    """係の値段が読めない回は 1 ドルとみなさず、依頼も黒字も出さない。ほかの 4 単位は、読む回数も数字も今までと同じ。"""
    u, w = liquity(monkeypatch, "stabilize")
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xEE)}}
    st = {}
    u.step(st)
    w["broken"], w["fetch"], w["now"] = {w["ids"][0][0]}, [BAD], w["now"] + 60
    r = u.step(st)
    assert r["fail_kind"] == {"price_unreliable": 1} and "intents" not in r and r["positive"] == 0 and r["broken_now"] == 1
    for name in ("felix", "nerite", "quill", "powercity"):
        u, w = liquity(monkeypatch, name)
        monkeypatch.setattr(u, "multicall", lambda *a, **k: pytest.fail("読まない"))
        assert u.PROFIT_IS_USD is False and u.unit_usd(12.5) == 12.5
