"""12-31（2 つ目の監査の 2.1）：市場を測る係は 12-26 から 5 日間止まっていて、誰も気づかなかった。
本番と切り離して約 6 分おきに動かし（tools/observe_liq.py）、「0 件」と「測れていない」を分けて残すことを確かめる。取引は送らない。"""
import importlib.util
import json
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import live_health as lh  # noqa: E402

D31 = 1798642800      # 2026-12-31 00:00 JST


def load(rel, name):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
def ob():
    return load("tools/observe_liq.py", "observe_liq_t")


@pytest.fixture
def m(ob):
    return ob.load_unit()


def cnt():
    return {"errors": 0, "opps": 0, "net": 0.0, "pos": 0, "errs": {}}


SRC = {"id": "aave_x", "chain": "base", "kind": "aave", "addr": "0x" + "87" * 20, "block_sec": 2}


def log(i, usd, block=100):
    return {"blockNumber": hex(block), "transactionHash": "0x" + f"{i:064x}", "logIndex": "0x0", "topics": [], "data": hex(int(usd * 100)), "address": SRC["addr"]}


def fake(m, monkeypatch, fail=()):
    """にせのチェーン：data に書いた額が上乗せ。fail の番号の件は、読めない。ガス代は 0.01 ドル。"""
    looked = []

    def reader(src, lg, cache):
        n = int(lg["transactionHash"], 16)
        if n in fail:
            raise RuntimeError("Archive requests require a personal token")
        return {"user": "0xu", "liquidator": "0xl", "bonus_usd": int(lg["data"], 16) / 100, "debt_usd": 10000.0, "native_usd": 1.0, "bad_debt": False, "check": lambda b: True}
    monkeypatch.setitem(m.READERS, "aave", reader)
    monkeypatch.setattr(m, "gas_usd", lambda c, tx, px, full=False: (looked.append(int(tx, 16)), (0.01, "0xs", {"logs": []}))[1])
    monkeypatch.setattr(m, "rpc", lambda *a, **k: {"to": "0x2", "input": "0x"})
    monkeypatch.setattr(m, "cashout", lambda rc, to: {"kept": {}, "swaps": [], "flash": []})
    monkeypatch.setattr(m, "kept_usd", lambda *a: None)
    monkeypatch.setattr(m, "take_builder_pay", lambda *a: None)
    monkeypatch.setattr(m, "cash_gate", lambda *a: None)
    monkeypatch.setattr(m, "visible_bucket", lambda check, b, bs: (">=12s", 12))
    monkeypatch.setattr(m, "block_sec", lambda c, cache: 2)
    return looked


# ---- 本番と切り離して、読むだけで動く ----

def test_it_cannot_touch_the_live_lane_or_keys(ob, m):
    assert m.RELAY.endswith("/research/") and m.HDR == {"X-QD-Caller": "observe_liq"}          # 混んだら先に断られる列だけ
    assert load("bots/u_liq_missed/unit.py", "ulm_plain").ENABLED is False                       # runner からは動かさない（二重に数えない）
    svc = (ROOT / "deploy" / "qd-observe.service").read_text(encoding="utf-8")
    for w in ("User=qdbot", "Nice=15", "CPUQuota=30%", "MemoryMax=500M", "NoNewPrivileges=true", "tools/observe_liq.py"):
        assert w in svc, w
    limit = int(re.search(r"TimeoutStartSec=(\d+)", svc).group(1))
    assert ob.BUDGET_SEC + 60 <= limit < 360                                                       # 次の回（6 分後）と重ならない
    code = (ROOT / "tools" / "observe_liq.py").read_text(encoding="utf-8") + (ROOT / "bots" / "u_liq_missed" / "unit.py").read_text(encoding="utf-8")
    for w in ("eth_sendRawTransaction", "boto3", "secretsmanager", "8545/live", "PRIVATE"):
        assert w not in code, w


def test_the_sync_job_starts_it_and_the_stop_list_can_stop_it():
    s = (ROOT / "deploy" / "qd-sync.sh").read_text(encoding="utf-8")
    i = s.index("if ! stopped qd-observe.timer")
    assert "install -d -o qdbot" in s[i:i + 900] and "systemctl enable -q qd-observe.timer" in s[i:i + 900]
    assert "liq_days.json" in s and "liq_observe.txt" in s
    assert "qd-observe.timer" not in (ROOT / "deploy" / "stopped.txt").read_text(encoding="utf-8")


# ---- 大きい件から見る・見きれない件と読めない件を、後の回に見る ----

def test_the_biggest_ones_are_looked_at_first_and_the_rest_later(m, monkeypatch):
    """前は新しい順の 6 件だけで、大きい件が古いと測れていなかった（761 件のうち 166 件）。"""
    monkeypatch.setattr(m, "MAX_EVENTS_PER_SOURCE", 2)
    looked, ev, c = fake(m, monkeypatch), [], cnt()
    m.process(SRC, [log(1, 0.1, 109), log(2, 3.0, 108), log(3, 50.0, 100), log(4, 0.2, 107)], 110, time.time(), {}, ev, c, set())
    assert looked == [3, 2] and len(ev) == 4
    wait = [int(e["tx"], 16) for e in ev if e.get("lg")]
    assert wait == []                                           # 0.5 ドル未満は後の回にも見ない（件数と上乗せだけ残る）
    m.process(SRC, [log(5, 9.0), log(6, 8.0), log(7, 7.0)], 110, time.time(), {}, ev, c, set())
    assert looked == [3, 2, 5, 6] and [int(e["tx"], 16) for e in ev if e.get("lg")] == [7]
    m.later({}, time.time(), {}, ev, c)
    assert looked[-1] == 7 and next(e for e in ev if int(e["tx"], 16) == 7)["net_usd"] == 6.99 and not any(e.get("lg") for e in ev)
    json.dumps(ev)                                              # 控えに書ける形


def test_an_unreadable_one_is_tried_again_and_never_counted_as_zero(ob, m, monkeypatch):
    fail = {8}
    looked, ev, c = fake(m, monkeypatch, fail), [], cnt()
    m.process(SRC, [log(8, 40.0)], 110, time.time(), {}, ev, c, set())
    assert c["errors"] == 1 and ev[0]["lg"] and "net_usd" not in ev[0]
    ev[0]["t"] = D31 + 100
    t = ob.table(m, ev, "2026-12-31")
    assert (t["n"], t["looked"], t["net_usd"]) == (1, 0, 0)                                       # 件数には入るが、額まで測れた件には入らない
    m.later({}, time.time(), {}, ev, c)
    assert ev[0].get("lg") and not looked
    fail.clear()
    m.later({}, time.time(), {}, ev, c)
    assert looked == [8] and ev[0]["net_usd"] == 39.99 and "lg" not in ev[0]


def test_it_gives_up_after_a_few_tries(m, monkeypatch):
    fake(m, monkeypatch, {9})
    ev, c = [], cnt()
    m.process(SRC, [log(9, 40.0)], 110, time.time(), {}, ev, c, set())
    for _ in range(5):
        m.later({}, time.time(), {}, ev, c)
    assert c["errors"] == 3 and "lg" not in ev[0]                                                 # 最初の 1 回と、後の 2 回


def test_time_up_keeps_the_work_for_later(m, monkeypatch):
    looked, ev, c = fake(m, monkeypatch), [], cnt()
    late = time.time() - m.STEP_BUDGET_SEC - 1
    m.process(SRC, [log(1, 5.0)], 110, late, {}, ev, c, set())
    m.later({}, late, {}, ev, c)
    assert not looked and ev[0]["lg"]


# ---- 日ごとの表 ----

def row(i, usd, bucket=">=12s", t=D31 + 60, src="aave_x", **k):
    return {"src": src, "chain": "base", "tx": f"0x{i}", "log_index": "0x0", "t": t, "bonus_usd": usd, "net_usd": usd, "bucket": bucket, "slow": bucket in (">=60s", ">300s"), **k}


def test_daily_table_splits_what_was_left_and_what_was_not_measured(ob, m):
    ev = [row(1, 5.0, "same_block"), row(2, 3.0), row(3, 2.0, ">300s"), row(4, -0.5), row(5, 7.0, net_usd=None),
          row(1, 5.0, "same_block", src="other"),                      # 同じ清算を別の読み手も読んだ：1 回だけ
          row(6, 9.0, t=D31 - 1), row(7, 9.0, t=D31 + 86400)]          # 前の日・次の日
    t = ob.table(m, ev, "2026-12-31")
    assert (t["n"], t["looked"], t["net_usd"], t["left12"], t["left12_usd"], t["left60_usd"], t["same_block"], t["unseen_usd"]) == (5, 4, 10.0, 2, 5.0, 2.0, 1, 7.0)
    assert t["markets_n"] == 1 and t["markets"]["aave_x"]["n"] == 5
    assert ob.table(m, ev, "2026-12-30")["n"] == 1 and ob.table(m, [], "2026-12-31")["n"] == 0


def test_hours_that_were_not_read_are_reported(ob, m):
    now, day = D31 + 10 * 3600, "2026-12-31"
    full = {s["id"]: 10 * 3600 for s in m.SOURCES} | {f"chain:{c}": 10 * 3600 for c in m.DISCOVER_CHAINS}
    assert ob.gaps(m, full, day, D31 - 9e5, now) == {}
    assert ob.gaps(m, {**full, "aave_base": 7 * 3600}, day, D31 - 9e5, now) == {"aave_base": 3.0}
    assert ob.gaps(m, {k: 3600 for k in full}, day, D31 + 9 * 3600, now) == {}                       # 観測を始める前の時間は、読めていない時間に数えない


class Unit:
    SOURCES, DISCOVER_CHAINS = [{"id": "aave_x"}], ["base"]

    def __init__(self, real, ev):
        self.ev, self.unpriced, self.open12, self.catchable = ev, real.unpriced, real.open12, real.catchable

    def step(self, state):
        state.setdefault("events", []).extend(self.ev)
        state["cover"] = {"aave_x": state.get("cover", {}).get("aave_x", 0) + 360}
        state["dstats"] = {"base": {"sec": state.get("dstats", {}).get("base", {}).get("sec", 0) + 360}}
        self.ev = []
        return {"summary_24h": {"aave_x": {"count": len(state["events"])}}}


def test_run_writes_the_record_and_keeps_going(ob, m, tmp_path):
    u = Unit(m, [row(1, 3.0)])
    d = ob.run(u, tmp_path, now=D31 + 360)
    assert d["left12_usd"] == 3.0
    days = json.loads((tmp_path / "days.json").read_text(encoding="utf-8"))
    assert list(days) == ["2026-12-31"] and days["2026-12-31"]["from"] == D31 + 360                  # 始める前の日は「0 件」と書かない
    assert json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))["updated"] == D31 + 360
    u.ev = [row(2, 4.0, t=D31 + 86500)]
    ob.run(u, tmp_path, now=D31 + 86700)
    days = json.loads((tmp_path / "days.json").read_text(encoding="utf-8"))
    assert days["2026-12-31"]["left12_usd"] == 3.0 and days["2027-01-01"]["left12_usd"] == 4.0
    assert days["2026-12-31"]["gaps_h"] == {"aave_x": 23.8, "chain:base": 23.8}                      # 1 回（6 分）しか読んでいない日：0 件ではなく、読めていない


def test_a_failed_run_does_not_write_a_fresh_time(ob, m, tmp_path):
    u = Unit(m, [])
    u.step = lambda state: (_ for _ in ()).throw(RuntimeError("x"))
    with pytest.raises(RuntimeError):
        ob.run(u, tmp_path, now=D31)
    assert not (tmp_path / "latest.json").exists()


# ---- 見える所につなぐ ----

@pytest.fixture
def wd(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path)])
    (tmp_path / "wiki" / "status").mkdir(parents=True)
    (tmp_path / "bots" / "u_liq_missed").mkdir(parents=True)
    return load("tools/wiki_digest.py", "wd_observe")


def test_market_table_uses_the_new_record(wd, tmp_path):
    old = {"summary_24h": {"aave_old": {"count": 9, "net_pos_usd": 1.0}}}
    (tmp_path / "wiki/status/runner.scoreboard.json").write_text(json.dumps({"board": {"u_liq_missed": {"latest": old, "last_ok": D31 - 5 * 86400}}}))
    assert [r["market"] for r in wd.markets(wd.board(), {})] == ["aave_old"]
    (tmp_path / "data" / "observe").mkdir(parents=True)
    new = {"updated": D31, "summary_24h": {"aave_new": {"count": 4, "net_pos_usd": 6.0, "open12": 2, "open12_net_usd": 5.5, "detailed": 3, "chain": "base"}}}
    (tmp_path / "data/observe/latest.json").write_text(json.dumps(new))
    r = wd.markets(wd.board(), {})[0]
    assert (r["market"], r["open12_net_usd"], r["detailed"], r["observed_at"]) == ("aave_new", 5.5, 3, D31)
    assert "5.5" in wd.markets_md([r]) and "4（3）" in wd.markets_md([r])


def test_the_market_list_is_read_without_running_the_file(wd, tmp_path):
    f = tmp_path / "bots" / "u_liq_missed" / "unit.py"
    f.write_text(f"open({str(tmp_path / 'ran')!r}, 'w').write('x')\nSOURCES = [{{'id': 'a', 'addr': '0x1'}}]\n", encoding="utf-8")
    assert wd.sources() == {"a": {"id": "a", "addr": "0x1"}} and not (tmp_path / "ran").exists()
    f.write_text("SOURCES = [__import__('os')]\n", encoding="utf-8")
    assert wd.sources() == {}
    f.write_text((ROOT / "bots/u_liq_missed/unit.py").read_text(encoding="utf-8"), encoding="utf-8")
    assert len(wd.sources()) == 34 and wd.sources()["morpho_base"]["aave_pool"].startswith("0xA238")


def test_diary_says_measured_or_not_measured(tmp_path):
    dr = load("tools/daily_report.py", "dr_observe")
    assert dr.market_lines(tmp_path, D31 + 60) == ["- きのう：未計測", "- きょう：未計測"]
    day = {"n": 5, "looked": 4, "net_usd": 10.0, "left12_usd": 5.0, "left60_usd": 2.0, "unseen_usd": 7.0, "gaps_h": {"aave_x": 3.0},
           "markets": {"aave_x": {"left12_usd": 5.0}, "b": {"left12_usd": 0.0}}}
    (tmp_path / "liq_days.json").write_text(json.dumps({"2026-12-31": day}))
    a, b = dr.market_lines(tmp_path, D31 + 60)
    assert a == "- きのう：未計測"
    assert b == ("- きょう：清算 5 件（額まで測れた 4 件）・全体の利益 10.00 ドル・12 秒以上残っていた 5.00 ドル（aave_x 5.00）・60 秒以上 2.00 ドル"
                 "・まだ測れていない件の上乗せ 7.00 ドル・読めていない所 1（aave_x 3 時間）")


def test_a_stopped_observer_is_noticed(tmp_path, monkeypatch):
    (tmp_path / "live" / "bots").mkdir(parents=True)
    monkeypatch.setattr(lh, "R", tmp_path)
    monkeypatch.setattr(lh, "LIVE", tmp_path / "live" / "bots")
    relay = {"providers": [], "usage": {}, "denied": {"live": 0}}
    assert lh.check(D31, {}, relay)[0] == []                                                          # まだ始めていない
    (tmp_path / "data" / "observe").mkdir(parents=True)
    (tmp_path / "data/observe/latest.json").write_text(json.dumps({"updated": D31}))
    assert lh.check(D31 + 1800, {}, relay)[0] == []                                                   # 朝の休み（約 15 分）では鳴らない
    p = lh.check(D31 + 3 * 3600, {}, relay)[0]
    assert [(x["bot"], x["kind"]) for x in p] == [("observe", "observe_stale")] and "3 時間" in p[0]["detail"]
    monkeypatch.setattr(lh, "stopped", lambda root: {"qd-observe.timer"})
    assert lh.check(D31 + 3 * 3600, {}, relay)[0] == []                                               # わざと止めたときは知らせない


def test_page_shows_what_was_left():
    t = (ROOT / "index.html").read_text(encoding="utf-8")
    assert t == (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert 'id="mk-t"' in t and "x.open12_net_usd ?? x.slow_catchable_net_usd" in t and "12 秒以上取られずに残っていた分" in t


# ---- 読めていない所の理由と、チェーンの名前（12-31：名前の書き違いで 4 チェーンが一度も読めていなかった） ----

def test_the_reason_a_place_was_not_read_is_kept(ob, m, tmp_path):
    u = Unit(m, [])
    real = u.step
    u.step = lambda state: {**real(state), "errors_detail": {"discover:base": "no capacity " + "x" * 300, "aave_ok": "一度だけの失敗"}}
    ob.run(u, tmp_path, now=D31 + 360)
    u.step = real
    ob.run(u, tmp_path, now=D31 + 86000)
    d = json.loads((tmp_path / "days.json").read_text(encoding="utf-8"))["2026-12-31"]
    assert set(d["gaps_h"]) == {"aave_x", "chain:base"}
    assert d["gaps_why"] == {"chain:base": ("no capacity " + "x" * 300)[:120]}                       # 読めていない所の分だけ。長さは切る


def test_chain_names_are_the_ones_the_relay_knows(m):
    src = (ROOT / "tools" / "build_public_rpcs.py").read_text(encoding="utf-8")
    assert not {"flare", "fraxtal", "taiko", "story"} & set(m.DISCOVER_CHAINS)                        # 公開の口の一覧での名前は flr・frax・tko-mainnet・data
    assert {"flr", "frax", "tko-mainnet", "data", "okb", "arc", "stable"} <= set(m.DISCOVER_CHAINS)
    assert len(set(m.DISCOVER_CHAINS)) == len(m.DISCOVER_CHAINS)
    assert set(m.LLAMA_CHAIN) - {"hyperevm"} <= set(m.DISCOVER_CHAINS)
    for c in ("blast", "moonbeam", "worldchain"):
        assert f'"{c}"' in src and c in m.DISCOVER_CHAINS


def test_gas_is_not_counted_at_the_price_of_eth_where_it_is_not_eth(m):
    eth = {"ethereum", "arbitrum", "base", "optimism", "scroll", "linea", "zksync", "ink", "unichain", "soneium", "mode", "blast", "katana", "worldchain", "robinhood",
           "tko-mainnet", "manta", "zircuit-mainnet", "megaeth", "abstract", "hemi", "bob", "lisk", "swellchain", "morph"}
    assert set(m.DISCOVER_CHAINS) - eth - set(m.NATIVE_CG) == set()                                  # ガスの通貨が ETH でないチェーンは、値段の引き先が要る


def test_small_chains_we_watch_stay_in_the_public_list(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["x", "2"])
    b = load("tools/build_public_rpcs.py", "bpr_1231")
    (tmp_path / "config").mkdir()
    rows = [{"name": n, "shortName": n, "chainId": i, "tvl": t, "rpc": [{"url": f"https://{n}"}]} for n, i, t in
            (("big", 1001, 9), ("mid", 1002, 5), ("small", 1003, 1), ("World Chain", 480, 0), ("Blast", 81457, 0))]
    monkeypatch.setattr(b, "ROOT", tmp_path)
    monkeypatch.setattr(b, "requests", type("R", (), {"get": staticmethod(lambda u, timeout: type("J", (), {"json": staticmethod(lambda: rows)}))}))
    monkeypatch.setattr(b, "probe", lambda url, cid: (100, True, 1))
    b.main()
    got = [(x["name"], x["chain_id"]) for x in json.loads((tmp_path / "config" / "public_rpcs.json").read_text())]
    assert got == [("big", 1001), ("mid", 1002), ("worldchain", 480), ("blast", 81457)]              # 上位 2 つ＋見ているチェーン。ほかの小さいチェーンは入らない


def test_ports_that_stopped_days_ago_are_not_listed(monkeypatch, tmp_path):
    """先頭のブロックが古いまま止まった口（12-31：Mantle 88 日前・Story 142 日前など 7 つ）は、番号が返っても一覧に入れない。"""
    monkeypatch.setattr(sys, "argv", ["x"])
    b = load("tools/build_public_rpcs.py", "bpr_1231b")
    assert b.fresh([(1, "a", True, 3), (2, "old", True, 7_600_000), (3, "slow", True, 200), (4, "?", False, None)]) == [(1, "a", True), (3, "slow", True), (4, "?", False)]
    assert b.fresh([(1, "a", True, 50_000), (2, "b", True, 50_100)]) == [(1, "a", True), (2, "b", True)]      # みんな古い＝ブロックのほとんど出来ないチェーン：落とさない
    assert b.fresh([(1, "a", True, None)]) == [(1, "a", True)] and b.fresh([]) == []
    (tmp_path / "config").mkdir()
    now, old = int(b.time.time()), 88 * 86400
    head = {"https://good": now - 2, "https://old": now - old, "https://noblock": None}

    def post(url, json, timeout):  # noqa: A002
        r = {"eth_chainId": hex(5000), "eth_blockNumber": hex(9000), "eth_getLogs": []}.get(json["method"])
        if json["method"] == "eth_getBlockByNumber":
            r = head[url] and {"timestamp": hex(head[url])}
        return type("J", (), {"json": staticmethod(lambda: {"result": r})})
    rows = [{"name": "Mantle", "shortName": "mantle", "chainId": 5000, "tvl": 1, "rpc": list(head)}]
    monkeypatch.setattr(b, "ROOT", tmp_path)
    monkeypatch.setattr(b, "requests", type("R", (), {"get": staticmethod(lambda u, timeout: type("J", (), {"json": staticmethod(lambda: rows)})), "post": staticmethod(post)}))
    b.main()
    got = json.loads((tmp_path / "config" / "public_rpcs.json").read_text())[0]["endpoints"]
    assert {e["url"] for e in got} == {"https://good", "https://noblock"}


def test_reading_stops_short_of_the_head_and_never_goes_back(m):
    assert m.span({}, "x", 100_000, 1.0, 3600) == (98_200, 99_997)                     # 初回は 30 分前から、先頭の 3 秒手前まで
    assert m.span({"x": 99_998}, "x", 100_000, 1.0, 3600) == (99_998, 99_997)          # 新しい分がまだ無い：読まない
    assert m.span({"x": 5}, "x", 100_000, 1.0, 3600, 500) == (96_400, 96_900)          # 遅れていたら 1 時間前から、1 回の幅まで
    assert m.span({"x": 1}, "x", 100_000, 0.2, 3600)[1] == 100_000 - 15 and m.span({"x": 99_990}, "x", 100_000, 12.0, 3600)[1] == 99_998
    with pytest.raises(RuntimeError, match="止まった口"):
        m.span({"x": 100_000}, "x", 95_000, 1.0, 3600)


def test_a_head_that_another_port_does_not_have_yet(m, monkeypatch):
    """口ごとに先頭が少しずれる。いちばん新しい番号を、遅れた口に聞くと空の返事（12-31：X Layer・Story が 9 時間読めていなかった）。"""
    asked = []

    def rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(10_000)
        n = int(params[0], 16)
        asked.append(n)
        return {"timestamp": hex(1_000_000 + n)} if n <= 9_996 else None
    monkeypatch.setattr(m, "rpc", rpc)
    assert m.block_sec("okb", {}) == 1.0 and max(asked) <= 9_996


def test_an_old_head_is_not_read_as_today(m, monkeypatch):
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["okb"])
    heads, logs = [50_000, 45_000, 50_060], []
    monkeypatch.setattr(m, "block_sec", lambda c, k: 1.0)
    monkeypatch.setattr(m, "rpc", lambda c, method, p: hex(heads.pop(0)))
    monkeypatch.setattr(m, "get_logs", lambda c, a, tp, f, t, **k: logs.append((f, t)) or [])
    st, errs = {}, []
    for _ in range(3):
        c = {"errors": 0, "opps": 0, "net": 0.0, "pos": 0, "errs": {}}
        m.discover(st, time.time(), {}, [], c, set())
        errs.append(c["errs"].get("discover:okb", ""))
    assert "止まった口" in errs[1] and errs[0] == errs[2] == ""
    assert sorted(set(logs)) == [(48_200, 49_997), (49_998, 50_057)] and st["dstats"]["okb"]["sec"] == 1798 + 60   # 同じ時間を 2 回数えない


def test_a_wide_gap_is_read_in_pieces_and_what_was_read_is_kept(m, monkeypatch):
    """Base は 0.2 秒ごとのブロック。3 時間の遅れを 1 回で聞くと時間切れになり、次の回も同じ幅なので、二度と追いつけなかった（12-31 は 10 時間の穴）。"""
    head, asked, done, stop = 1_000_000, [], [], [None]
    tp = next(iter(m.FAMILY))
    monkeypatch.setattr(m, "BY_ADDR", {})                                # 番地なしで読む道（Base は 12-31 夜から番地で読む。下の test_base_is_read_by_address）

    def rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(head)
        assert method == "eth_getLogs"
        f = params[0]
        a, b = int(f["fromBlock"], 16), int(f["toBlock"], 16)
        if b - a > 10_000 or (stop[0] and a >= stop[0]):
            raise OSError("Read timed out. (read timeout=25)")
        asked.append((f["topics"][0], a, b))
        return [{"address": "0x" + "ab" * 20, "topics": [tp], "transactionHash": hex(a)}] if f["topics"][0] == tp else []

    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "block_sec", lambda chain, cache: 0.2)
    monkeypatch.setattr(m, "process", lambda src, lgs, *a: done.append((src["id"], len(lgs))))
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["base"])
    monkeypatch.setattr(m, "DISCOVER_PER_STEP", 1)
    st = {"dcursor": {"base": head - 200_000}}
    frm, end = m.span(dict(st["dcursor"]), "base", head, 0.2, 3 * 3600)
    assert end - frm > 50_000                                            # 前はこの幅を 1 回で聞いていた

    stop[0], c = frm + 18_000, cnt()                                     # 2 つ読んだ所で口が返さなくなる
    m.discover(st, time.time(), {}, [], c, set())
    assert st["dcursor"]["base"] == frm + 18_000 and c["errors"] == 1 and "timed out" in c["errs"]["discover:base"]
    assert done == [("aave_auto_base_0xababab", 2)]                      # 読めた分は数える
    assert st["dstats"]["base"]["blocks"] == 18_000 and st["dstats"]["base"]["sec"] == 3600

    stop[0], c = None, cnt()                                             # 次の回は続きから、先頭の手前まで
    m.discover(st, time.time(), {}, [], c, set())
    assert st["dcursor"]["base"] == end + 1 and c["errors"] == 0
    got = sorted((a, b) for t, a, b in asked if t == tp)
    assert got[0][0] == frm and got[-1][1] == end and all(x[1] + 1 == y[0] for x, y in zip(got, got[1:]))      # 抜けも重なりも無い


def test_nothing_read_leaves_the_place_where_it_was(m, monkeypatch):
    def rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(1_000_000)
        raise OSError("Read timed out. (read timeout=25)")
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "block_sec", lambda chain, cache: 2)
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["base"])
    monkeypatch.setattr(m, "DISCOVER_PER_STEP", 1)
    st, c = {"dcursor": {"base": 999_000}}, cnt()
    m.discover(st, time.time(), {}, [], c, set())
    assert st["dcursor"]["base"] == 999_000 and c["errors"] == 1 and not st["dstats"].get("base")


def test_the_budget_stops_between_pieces(m, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(m, "BY_ADDR", {})

    def rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(1_000_000)
        clock[0] += 30
        return []
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m.time, "time", lambda: clock[0])
    monkeypatch.setattr(m, "block_sec", lambda chain, cache: 0.2)
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["base"])
    monkeypatch.setattr(m, "DISCOVER_PER_STEP", 1)
    st, c = {"dcursor": {}}, cnt()
    st["dcursor"]["base"] = 1_000_000 - 54_000
    m.discover(st, 1000.0, {}, [], c, set())
    k = len(m.FAMILY) * 30
    pieces = -(-m.STEP_BUDGET_SEC // k)                                  # 1 つ読むたびに時間を見る（読みかけの 1 つは最後まで読む）
    assert st["dcursor"]["base"] == 1_000_000 - 54_000 + 9_000 * pieces and c["errors"] == 0


def test_when_the_old_part_is_refused_the_newest_part_is_read(m, monkeypatch):
    """鍵なしの口の多くは最新の 10,000 ブロックしか持たない。古い所だけを頼み続けて、Base の穴が時計と同じ速さで増えていた（12-31 の夕方）。"""
    head, asked = 1_000_000, []

    def rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(head)
        a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        if a < head - 10_000:
            raise RuntimeError("{'code': -32005, 'message': 'pruned history unavailable'}")
        asked.append((a, b))
        return []
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "block_sec", lambda chain, cache: 0.2)
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["base"])
    monkeypatch.setattr(m, "DISCOVER_PER_STEP", 1)
    st, c = {"dcursor": {"base": head - 54_000}}, cnt()
    m.discover(st, time.time(), {}, [], c, set())
    end = m.span({}, "base", head, 0.2, 3 * 3600)[1]
    assert st["dcursor"]["base"] == end + 1 and min(a for a, _ in asked) == end - m.RECENT + 1 and max(b for _, b in asked) == end
    assert st["dstats"]["base"]["sec"] == m.RECENT * 0.2                 # 飛ばした分は読んだことにしない（「読めていない時間」に残る）
    assert c["errors"] == 1 and "pruned" in c["errs"]["discover:base"]   # 読めなかった理由は最初のもの

    asked.clear()                                                        # 次の回は、続きだけを普通に読む
    head += 4_500
    c = cnt()
    m.discover(st, time.time(), {}, [], c, set())
    assert min(a for a, _ in asked) == end + 1 and c["errors"] == 0


def test_a_full_lane_is_asked_once_more_and_the_time_limit_ends_the_search(m, monkeypatch):
    calls, slept = [], []

    def rpc(chain, method, params):
        calls.append(params)
        if len(calls) == 1:
            raise RuntimeError("{'code': -32005, 'message': 'no capacity for lane research'}")
        return ["log"]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m.time, "sleep", slept.append)
    assert m.get_logs("base", None, "0x1", 1, 10, until=time.time() + 60) == ["log"] and slept == [2] and len(calls) == 2
    calls.clear()
    with pytest.raises(RuntimeError, match="no capacity"):               # 探索のほか（決め打ちの市場）は前と同じで、聞き直さない
        m.get_logs("base", "0xabc", "0x1", 1, 10)
    calls.clear()
    with pytest.raises(RuntimeError, match="時間切れ"):
        m.get_logs("base", None, "0x1", 1, 10, until=time.time() - 1)
    assert not calls
    calls.clear()                                                        # 残りが 2 秒より短ければ、聞き直さない
    with pytest.raises(RuntimeError, match="no capacity"):
        m.get_logs("base", None, "0x1", 1, 10, until=time.time() + 1)
    assert len(calls) == 1 and slept == [2]


def test_the_search_ends_before_the_server_kills_the_round(m, monkeypatch):
    """1 回は 330 秒で打ち切られ、その回に読んだ分は全部消える。探索は、最後の 1 つの返事（最大 25 秒）を待っても、それより前に終わる。"""
    kill = int(re.search(r"TimeoutStartSec=(\d+)", (ROOT / "deploy" / "qd-observe.service").read_text(encoding="utf-8")).group(1))
    limits = []
    monkeypatch.setattr(m, "rpc", lambda c, method, p: hex(1_000_000))
    monkeypatch.setattr(m, "block_sec", lambda c, k: 0.2)
    monkeypatch.setattr(m, "get_logs", lambda c, a, tp, f, t, until=None: limits.append(until) or [])
    t0 = time.time()
    m.discover({}, t0, {}, [], cnt(), set())
    assert limits and max(limits) - t0 + 25 < kill


def test_a_chain_that_was_not_reached_is_first_next_time(m, monkeypatch):
    seen = []
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["a", "b", "c", "d", "e"])
    monkeypatch.setattr(m, "DISCOVER_PER_STEP", 3)
    monkeypatch.setattr(m, "block_sec", lambda c, k: seen.append(c) or 1.0)
    monkeypatch.setattr(m, "rpc", lambda c, method, p: hex(1_000_000))
    monkeypatch.setattr(m, "get_logs", lambda *a, **k: [])
    st, now = {}, [0.0]
    monkeypatch.setattr(m.time, "time", lambda: now[0])
    real = m.span
    monkeypatch.setattr(m, "span", lambda cur, key, *a: (now.__setitem__(0, now[0] + 0.6 * m.STEP_BUDGET_SEC), real(cur, key, *a))[1])
    m.discover(st, 0.0, {}, [], cnt(), set())
    assert seen == ["a", "b"] and st["drr"] == 2                         # 3 つ目に行く前に時間が来た
    now[0] = 0.0
    m.discover(st, 0.0, {}, [], cnt(), set())
    assert seen[2:] == ["c", "d"]


MOON = ["0x" + "%040x" % (0xaa00 + i) for i in range(21)]


def by_addr(m, monkeypatch, bare=None, moon=None):
    """Base の口のまね：番地なしは断り（bare があればその記録を返す）、番地は 10 個まで。→ 聞かれた (署名, 番地, 始め, 終わり)"""
    asked, done = [], []

    def rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(1_000_000)
        if method == "eth_call":
            if moon is not None:
                raise RuntimeError(moon)
            return "0x" + "%064x%064x" % (32, len(MOON)) + "".join(a[2:].rjust(64, "0") for a in MOON)
        f = params[0]
        a, b, adr = int(f["fromBlock"], 16), int(f["toBlock"], 16), f.get("address")
        asked.append((f["topics"][0], adr, a, b))
        if adr is None:
            if bare is None:
                raise RuntimeError("{'code': -32701, 'message': 'Please specify an address in your request'}")
            return [x for x in bare if x["topics"] == f["topics"]]
        assert len(adr) <= 10 and b - a <= 45_000
        return [{"address": x, "topics": f["topics"], "transactionHash": x} for x in adr if x == MOON[20] and f["topics"][0] == m.T_COMP2]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "block_sec", lambda chain, cache: 0.2)
    monkeypatch.setattr(m, "process", lambda src, lgs, *a: done.append((src["id"], len(lgs))))
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["base"])
    monkeypatch.setattr(m, "DISCOVER_PER_STEP", 1)
    return asked, done


def test_base_is_read_by_address(m, monkeypatch):
    """番地なしを断る口しか空いていなくても、知っている契約の分は全部読め、「読めていない時間」にならない。"""
    asked, done = by_addr(m, monkeypatch)
    known = {"id": "x", "chain": "base", "kind": "euler", "addr": "0x" + "ee" * 20, "first_seen": 1, "seen": 1}
    other = {**known, "id": "y", "chain": "arbitrum", "addr": "0x" + "dd" * 20}
    st, c, cache = {"dcursor": {"base": 1_000_000 - 200_000}, "auto": {"x": known, "y": other}}, cnt(), {}
    frm, end = m.span(dict(st["dcursor"]), "base", 1_000_000, 0.2, 3 * 3600)
    m.discover(st, time.time(), cache, [], c, set())
    assert c["errors"] == 0 and st["dcursor"]["base"] == end + 1 and st["dstats"]["base"]["sec"] == round((end - frm + 1) * 0.2)
    named = [x for x in asked if x[1]]
    got = {t: {a for tt, adr, _, _ in named if tt == t for a in adr} for t in m.FAMILY}
    assert got[m.T_COMP2] == set(MOON) and got[m.T_COMET_BUY] == set(m.BY_ADDR["base"]["comet"]) and got[m.T_EULER] == {known["addr"]}
    assert not got[m.T_AAVE] and not got[m.T_MORPHO]                     # 番地を知らない種類は聞かない（決め打ちの市場は step が別に読む）
    for t, adr in {(t, tuple(adr)) for t, adr, _, _ in named}:           # どの番地も、抜けも重なりも無く、始めから終わりまで
        r = sorted((a, b) for tt, x, a, b in named if tt == t and tuple(x) == adr)
        assert r[0][0] == frm and r[-1][1] == end and all(x[1] + 1 == y[0] for x, y in zip(r, r[1:]))
    assert done == [("comp2_base_0x000000", 2)] and len(named) == 2 * 5  # 54,000 ブロックを 2 つに分けて、1 つにつき 5 回（前は 1 つの署名を 27 個に分けて聞く幅だった）
    assert all(b - a < m.NEW_BLOCKS for _, adr, a, b in asked if adr is None)
    n = len(asked)
    m.discover(st, time.time(), cache, [], c, set())
    assert len(asked) - n <= 6 and c["errors"] == 0                      # 次の回は続きだけ。市場の一覧は 1 日 1 回しか聞かない


def test_base_still_finds_new_contracts(m, monkeypatch):
    new = {"address": "0x" + "cc" * 20, "topics": [m.T_EULER], "transactionHash": "0x1"}
    old = {"address": m.BY_ADDR["base"]["comet"][0].upper().replace("0X", "0x"), "topics": [m.T_COMET_BUY], "transactionHash": "0x2"}
    _, done = by_addr(m, monkeypatch, bare=[new, old], moon="execution reverted")      # Moonwell の一覧が読めなくても、ほかは読む
    st, c = {"dcursor": {"base": 999_000}}, cnt()
    m.discover(st, time.time(), {}, [], c, set())
    assert done == [("euler_base_0xcccccc", 1)] and c["errors"] == 0     # 知っている契約の記録を 2 回数えない
    assert {x["addr"] for x in st["auto"].values()} == {new["address"]}


def test_a_full_lane_is_asked_again(m, monkeypatch):
    n, naps = [0], []

    def rpc(chain, method, params):
        n[0] += 1
        if n[0] < 4:
            raise RuntimeError("no capacity for lane research")
        return ["ok"]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m.time, "sleep", naps.append)
    assert m.get_logs("base", None, "0x1", 1, 9, until=time.time() + 60) == ["ok"] and naps == [2, 2, 2]
    n[0] = -9
    with pytest.raises(RuntimeError, match="no capacity"):
        m.get_logs("base", None, "0x1", 1, 9, until=time.time() + 60)
    assert n[0] == -5                                                    # 4 回であきらめる
