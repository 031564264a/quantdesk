"""12-27 外部レビュー 3 回目（組 tools_b）の直し。ネットワークには出ない。"""
import importlib.util
import json
import time
from pathlib import Path

import pytest
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]


def load(unit):
    sp = importlib.util.spec_from_file_location("tb_" + unit, ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def T(a):
    return "0x" + "0" * 24 + a[2:]


def W(x):
    return "0x" + format(x, "064x")


A, B, C = "0x" + "a1" * 20, "0x" + "b2" * 20, "0x" + "c3" * 20


# ---- fb_relay_supra_eth ----
def test_relay_reads_start_block():
    u = load("fb_relay_supra_eth")
    spans = []
    u.rpc = lambda m, p, timeout=20: spans.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16))) or []
    state = {}
    u.scan(state, {"fail_kind": {}, "errors": 0}, 100_000)
    u.scan(state, {"fail_kind": {}, "errors": 0}, 100_002)
    assert any(a <= 100_000 <= b for a, b in spans)


def test_relay_unread_window_is_not_zero():
    u = load("fb_relay_supra_eth")

    def rpc(m, p, timeout=20):
        raise u.RpcError({"message": "missing trie node"})
    u.rpc = rpc
    ok, stop = u.window({"to": A, "input": "0x"}, 1000, {"fail_kind": {}, "errors": 0})
    assert ok is None


def test_relay_same_tx_counted_once():
    u = load("fb_relay_supra_eth")
    u.scan = lambda *a: None
    u.rpc = lambda m, p, timeout=20: "0x100"
    u.eth_usd = lambda: 2000.0
    u.study = lambda lg, px, res: {"block": 5, "by": A, "cash": False, "open_blocks": None}
    state = {"pending": [{"blockNumber": "0x5", "transactionHash": "0x1"}] * 2}
    u.step(state)
    assert state["cum"]["n"] == 1


def test_relay_no_eth_price_keeps_pending():
    u = load("fb_relay_supra_eth")
    u.scan = lambda *a: None
    u.rpc = lambda m, p, timeout=20: "0x100"
    u.eth_usd = lambda: 0.0
    u.study = lambda lg, px, res: {"block": 5, "by": A, "cash": False, "open_blocks": None}
    state = {"pending": [{"blockNumber": "0x5", "transactionHash": "0x1"}]}
    r = u.step(state)
    assert len(state["pending"]) == 1 and r["fail_kind"]["price_unreliable"] == 1


# ---- fb_svr_morpho_base ----
def test_svr_shared_pool_sum_does_not_win():
    u = load("fb_svr_morpho_base")
    mp = (A, B, C, A, 1)
    u.liquidations = lambda rc: [("0x" + "11" * 32, A), ("0x" + "22" * 32, B)]
    u.winning_bid = lambda rc: 10 ** 18
    u.call = lambda to, data, tag="latest", override=None: (
        encode(["address"] * 4 + ["uint256"], mp) if data[:4] == u.S_PARAMS else
        encode(["uint256"], [1]) if data[:4] == u.S_PRICE else encode(["uint256"] * 3, [0, 5, 5]))
    u.find_routes = lambda c, l: [[]] if False else [[(A, 0, l)]]
    u.prices = lambda t, ts: {A: (1.0, 0), u.WETH.lower(): (100.0, 18)}
    u.best_profit = lambda *a: 80
    r = u.replay({"blockNumber": "0x10", "gasUsed": "0x0", "effectiveGasPrice": "0x0"}, 1, {})
    assert r["margin_usd"] < 0 and r["ours_upper_usd"] == 160


def test_svr_temporary_failure_is_retried():
    u = load("fb_svr_morpho_base")

    def rpc(m, p, timeout=25):
        if m == "eth_blockNumber":
            return hex(1000)
        raise u.RpcError("timeout")
    u.rpc = rpc
    state = {"queue": ["0x1"], "next": 10_000}
    u.step(state)
    assert state["queue"] == ["0x1"]
    u.step(state)
    u.step(state)
    assert state["queue"] == [] and state["cum"]["gave_up"] == 1 and state["tries"] == {}


# ---- keeper ----
def test_aura_restart_does_not_recount():
    u = load("keeper_paper_aura")
    stats = {"chains": {"base": {"shots": 9, "errors": 2}}}
    u.bot.new_ctx = lambda: {"state": {}, "stats": stats, "meta": {}}
    u.bot.tick = lambda c: c["stats"]
    out = u.step({})
    assert out["opportunities"] == 0 and out["errors"] == 0


def test_beefy_failed_balance_is_unverified():
    u = load("keeper_paper_beefy")
    u.multicall = lambda c, calls, batch=100: [(True, encode(["address"], [A]))]
    u.rpc = lambda c, m, p: [{"calls": [{"status": "0x0", "returnData": "0x"}, {"status": "0x1"},
                                        {"status": "0x1", "returnData": W(10 ** 18)}]}]
    assert u.sim_fee("base", B) is None


def test_beefy_unverified_reward_not_best(tmp_path):
    u = load("keeper_paper_beefy")
    u.HERE = tmp_path
    u.CHAINS = {"base": ("base", "ethereum", 0.0)}
    u.load_strategies = lambda now: {"base": [A]}
    u.prices = lambda k: {"coingecko:ethereum": 3000.0}
    u.rpc = lambda c, m, p: {"eth_blockNumber": "0x10", "eth_gasPrice": "0x1"}[m]
    u.multicall = lambda c, calls, batch=100: [(True, encode(["uint256"], [10 ** 18])), (True, encode(["uint256"], [1]))]
    u.estimate_gas = lambda c, s: (100000, "revert")
    out = u.step({}, 1_000_000)
    assert out["best_net_usd"]["base"] is None and out["best_net_usd_unverified"]["base"] > 1000


# ---- u_beefy_check ----
def test_beefy_check_gas_once_per_tx():
    u = load("u_beefy_check")
    row = {"tx": "0x1", "from": A, "to": B, "call_fee_weth": 0.1, "gas_eth": 0.01}
    assert u.aggregate([dict(row, strategy="s1"), dict(row, strategy="s2")])[A]["gas_eth"] == pytest.approx(0.01)


def test_beefy_check_zero_fee_ratio(tmp_path):
    u = load("u_beefy_check")
    u.ROOT, u.STRATS_FILE = tmp_path, tmp_path / "none.json"
    u.requests = type("R", (), {"get": staticmethod(lambda *a, **k: (_ for _ in ()).throw(OSError()))})
    u.strategy_info = lambda s: {A: {"call_reward_weth": 1.0, "last_harvest": 1}}
    u.simulate = lambda s: {"ok": True, "call_fee_weth": 0.0}
    u.rpc = lambda m, p: {"timestamp": "0x10"} if m == "eth_getBlockByNumber" else "0x0"
    u.harvest_logs = lambda w, h: []
    u.step({})
    out = json.loads((tmp_path / "wiki" / "status" / "beefy_check.json").read_text(encoding="utf-8"))
    assert "now_top" in out
    u.rpc = lambda m, p: {"timestamp": "0x10"} if m == "eth_getBlockByNumber" else "0x5"
    u.step({})
    out = json.loads((tmp_path / "wiki" / "status" / "beefy_check.json").read_text(encoding="utf-8"))
    assert out["now_top"][0]["sim_vs_callreward"] == 0


# ---- u_candidate_check ----
def test_candidate_uses_reserve_id():
    u = load("u_candidate_check")
    reads = []

    def call(chain, to, data):
        s = data[:4]
        if s == u.sel("getUserAccountData(address)"):
            return encode(["uint256"] * 6, [0, 100, 0, 0, 0, 9 * 10 ** 17])
        if s == u.sel("getReservesList()"):
            return encode(["address[]"], [[A, C]])        # ID 1 が欠番
        if s == u.sel("getUserConfiguration(address)"):
            return encode(["uint256"], [1 << 4])          # ID 2 の借入
        if s == u.sel("getReserveAddressById(uint16)"):
            assert int.from_bytes(data[4:], "big") == 2
            return encode(["address"], [C])
        if s == u.sel("getReserveData(address)"):
            return encode(["uint256"] * 15, [6 << 48] + [0] * 14)
        if s == u.sel("getAssetPrice(address)"):
            return encode(["uint256"], [10 ** 8])
        if s == u.sel("balanceOf(address)"):
            reads.append(to)
            return encode(["uint256"], [5 * 10 ** 6])
        if s == u.sel("symbol()"):
            return encode(["string"], ["X"])
        return encode(["address"], [B])
    u.call = call
    r = u.check("arbitrum", A)
    assert [x["asset"].lower() for x in r["assets"]] == [C] and len(reads) == 2


# ---- u_copy_replay ----
def copy_env(u, px, deltas):
    rc = {"blockNumber": "0x64", "gasUsed": "0x5208", "effectiveGasPrice": "0x1", "logs": [
        {"address": t, "topics": [u.T_TRANSFER, T(A), T(B)], "data": W(1)} for t in (B, C)]}

    def rpc(chain, method, params, timeout=30):
        if method == "eth_getTransactionByHash":
            return {"from": A, "to": C, "input": "0x12345678", "value": "0x0"}
        if method == "eth_getTransactionReceipt":
            return rc
        if params[0]["to"] == u.PROBE:
            return "0x" + encode(["bool", "bytes", "int256[]", "int256"], [True, b"", deltas, 0]).hex()
        return "0x"
    u.rpc = rpc
    u.prices = lambda keys, c: c.update({k: px.get(k.split(":")[-1], (None, None)) for k in keys}) or c


def test_copy_unpriced_spend_is_held():
    u = load("u_copy_replay")
    copy_env(u, {B: (1.0, 0), "ethereum": (2000.0, 18)}, [100, -5])
    assert u.replay("base", "0x1", A, {})["verdict"] == "no_price"
    copy_env(u, {B: (1.0, 0), C: (1.0, 0)}, [100, 0])      # ガス代の値段が無い
    assert u.replay("base", "0x1", A, {})["verdict"] == "no_price"


def test_copy_best_is_largest_net():
    u = load("u_copy_replay")
    u.plausible_notes = lambda: ["n"]
    u.note_txs = lambda n: ("base", A, ["0x1", "0x2"])
    u.replay = lambda chain, tx, e, p: {"tx": tx, "verdict": "copy_ok", "copy_net_usd": {"0x1": 1.0, "0x2": 9.0}[tx]}
    assert u.step({})["est_net_usd"] == 9.0


# ---- u_earner_follow ----
def test_follow_hours_use_block_time():
    u = load("u_earner_follow")
    u.rpc = lambda c, m, p, timeout=30: ({"gasUsed": "0x0", "blockNumber": "0x5", "logs": []} if m == "eth_getTransactionReceipt"
                                        else {"timestamp": hex(3 * 3600)} if m == "eth_getBlockByNumber" else {"from": A})
    u.prices = lambda keys, c: c.update({k: (1.0, 18, time.time()) for k in keys})
    row = u.analyze("base", "0x1", {A}, {})
    row["t"] = 0
    assert u.summarize([row])["active_hours_jst"] == [12]
    u.prices = lambda keys, c: c.update({k: (None, None, time.time()) for k in keys})
    assert u.analyze("base", "0x1", {A}, {})["unpriced"] == 1


def test_follow_blockwalk_counts_only_read(tmp_path):
    u = load("u_earner_follow")
    u.HERE = tmp_path
    e = {"note": "n", "chain": "unichain", "addr": A, "contract": None, "verdict": "plausible", "evidence": []}
    u.targets = lambda data=None: [e]
    clock = [1000.0]
    u.time = type("Tm", (), {"time": staticmethod(lambda: clock[0]), "gmtime": time.gmtime, "sleep": staticmethod(lambda s: None)})

    def rpc(c, m, p, timeout=30):
        if m == "eth_blockNumber":
            return hex(1000)
        clock[0] += 6
        return {"transactions": []}
    u.rpc = rpc
    state = {"data": {"n": {"seen": [], "rows": [], "back": None, "blockwalk": True}}}
    u.step(state)
    d = state["data"]["n"]
    assert d["walked"] == 3 and d["last_head"] == 1000 - u.BLOCKWALK_MAX + 3


# ---- u_earner_verify ----
def test_verify_method_from_profitable_tx(tmp_path):
    u = load("u_earner_verify")
    u.EARNERS = tmp_path
    e = {"note": "a.md", "chain": "base", "addr": A, "claim_24h": 1.0, "count_24h": 1, "txs": ["s", "l"]}
    u.read_notes = lambda done=None, n=-1: [] if done else [e]
    u.tx_net = lambda c, tx, a, p: {"tx": tx, "net_usd": {"s": 1.0, "l": -1.0}[tx], "events": {"s": ["swap"], "l": ["liquidation"]}[tx]}
    state = {}
    r = u.step(state)
    assert r["earners"][0]["method"] == "arb_or_trade" and r["cumulative"]["plausible_evented"] == []


def test_verify_unpriced_spend_is_not_profit(tmp_path):
    u = load("u_earner_verify")
    u.EARNERS = tmp_path
    logs = [{"address": B, "topics": [u.T_TRANSFER, T(C), T(A)], "data": W(100)},
            {"address": C, "topics": [u.T_TRANSFER, T(A), T(C)], "data": W(100)}]
    u.rpc = lambda c, m, p: {"logs": logs, "from": A} if m == "eth_getTransactionReceipt" else {"to": None}
    u.prices = lambda keys, cache: {k: ((1.0, 0) if not k.endswith(C) else (None, None)) for k in keys}
    u.read_notes = lambda done=None, n=-1: [] if done else [{"note": "a.md", "chain": "base", "addr": A, "claim_24h": 1.0, "count_24h": 1, "txs": ["x"]}]
    assert u.step({})["earners"][0]["verdict"] == "unverified"


# ---- u_event_ledger ----
def test_ledger_failed_sender_is_retried(tmp_path):
    u = load("u_event_ledger")
    u.DB = tmp_path / "l.db"
    con = u.db()
    con.execute("INSERT INTO ev(chain, addr, sig, block, ts, tx, li) VALUES('base','0xp','aave',1,1,'0x1',0)")

    def bad(*a, **k):
        raise RuntimeError("timeout")
    u.rpc = bad
    assert u.enrich(con, time.time() + 10) == 0
    u.rpc = lambda c, m, p, timeout=25: {"from": A, "to": B}
    assert u.enrich(con, time.time() + 10) == 0              # 間を置く
    con.execute("UPDATE txfail SET at = at - 7200")
    assert u.enrich(con, time.time() + 10) == 1
    assert con.execute("SELECT frm FROM txs").fetchall() == [(A,)]
    u.EXPORT = tmp_path / "e.json"
    assert "当日分" in u.export(con, int(time.time()))["flash_n_24h_means"]


# ---- u_gas_monitor ----
def test_gas_median_drops_old_and_survives_bad_config():
    u = load("u_gas_monitor")
    u.CHAINS = ["base"]

    def chains():
        raise ValueError("bad json")
    u.chains = chains
    u.requests = type("R", (), {"post": staticmethod(lambda *a, **k: (_ for _ in ()).throw(OSError()))})
    now = int(time.time())
    state = {"hist": {"base": [99.0, [now - 90000, 50.0], [now - 100, 1.0], [now - 50, 2.0]]}}
    r = u.step(state)
    assert r["gwei_median_24h"]["base"] == 1.5 and r["gwei_samples_24h"]["base"] == 2 and r["config_error"]


# ---- u_liq_missed ----
def test_liq_gas_once_per_tx_and_no_price():
    u = load("u_liq_missed")
    r = {"user": A, "liquidator": B, "bonus_usd": 10.0, "debt_usd": 100.0, "native_usd": 1.0, "bad_debt": False}
    u.READERS["comp2"] = lambda src, lg, cache: dict(r)
    u.gas_usd = lambda chain, tx, px, want=False: (3.0, A, {"logs": []})
    u.rpc = lambda *a: (_ for _ in ()).throw(RuntimeError("x"))
    src = {"id": "s", "chain": "base", "kind": "comp2", "addr": A, "block_sec": 2}
    lgs = [{"transactionHash": "0x1", "logIndex": hex(i), "blockNumber": "0x10"} for i in range(2)]
    events, cnt = [], {"errors": 0, "opps": 0, "net": 0.0, "pos": 0, "errs": {}}
    u.process(src, lgs, 16, time.time(), {}, events, cnt, set())
    assert sum(e["net_usd"] for e in events) == 17.0
    r["native_usd"] = 0
    u.native_usd = lambda chain, cache: None
    events = []
    u.process(src, lgs[:1], 16, time.time(), {}, events, cnt, set())
    assert "net_usd" not in events[0]


def test_liq_builder_pay_once_per_tx():
    u = load("u_liq_missed")
    u.native_usd = lambda chain, cache: 1.0
    u.builder_pay_usd = lambda *a: 2.0
    ev = [{"chain": "ethereum", "tx": "0x1", "log_index": hex(i), "block": 1, "net_usd": 10.0} for i in range(2)]
    for e in ev:
        u.take_builder_pay(e, {}, ev)
    assert sum(e["net_usd"] for e in ev) == 18.0


def test_liq_slow_share_counts_60s_lower_bound():
    u = load("u_liq_missed")
    e = {"src": "s", "chain": "base", "tx": "0x1", "t": time.time(), "bucket": ">=60s"}
    assert u.summarize([e], time.time())["s"]["slow_share"] == 1.0


# ---- u_protocol_survey ----
def test_survey_fork_is_not_measured_by_family():
    u = load("u_protocol_survey")
    mk = {"base": [("aave_base", 1, 1), ("aave_auto_base_0x12345678", 1, 1)]}
    assert u.measured(mk, "base", {"name": "Aave V3"}) == "events_measured"
    assert u.measured(mk, "base", {"name": "Seamless", "forkedFrom": ["Aave V3"]}) is None
    assert u.measured(mk, "base", {"name": "Aave V2"}) is None
    assert u.measured({"base": [("aave_auto_base_0x12345678", 1, 1)]}, "base", {"name": "Aave V3"}) is None


def test_survey_hyphen_chain_name_is_kept(tmp_path):
    u = load("u_protocol_survey")
    data = [{"name": "X", "category": "Lending", "chains": ["Foo-Chain", "Ethereum-borrowed"]}]
    u.requests = type("R", (), {"get": staticmethod(lambda *a, **k: type("J", (), {"json": lambda s: data})())})
    u.market_kinds, u.NOTES = lambda: {}, tmp_path
    assert u.step({})["protocol_chains"] == 1


# ---- u_scout_tx_earners ----
def scout(u, tmp_path, ts, native=1.0):
    def rpc(chain, method, params, timeout=30):
        if method == "eth_blockNumber":
            return hex(1000)
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(ts), "transactions": [{"hash": "0x1", "to": B, "from": A, "input": "0x", "value": "0x0"}]}
        return [{"transactionHash": "0x1", "gasUsed": "0x0", "logs": [
            {"address": C, "topics": [u.T_TRANSFER, T(C), T(A)], "data": W(100)},
            {"address": B, "topics": [u.T_TRANSFER, T(A), T(C)], "data": W(50)}]}]
    u.rpc = rpc
    u.HITS_DIR = tmp_path
    u.CHAINS = {"base": ("base", u.ETH, 1)}
    u.BACK_BLOCKS = 0
    u.prices = lambda keys, c: c.update({k: ((native, 0, time.time()) if k == u.ETH else (1.0, 0, time.time())) for k in keys}) or c


def test_scout_old_block_is_not_in_24h(tmp_path):
    u = load("u_scout_tx_earners")
    scout(u, tmp_path, int(time.time()) - 2 * 86400)
    r = u.step({})
    assert r["profitable_txs_found"] == 1 and r["hits_24h"] == 0 and r["hits_24h_true"] == 0 and r["earners"] == []


def test_scout_sender_breakdown_and_no_native_price(tmp_path):
    u = load("u_scout_tx_earners")
    scout(u, tmp_path, int(time.time()))
    e = u.step({})["earners"][0]
    assert e["top_sender_usd"] == 50 and e["top_sender_count"] == 1
    scout(u, tmp_path, int(time.time()), native=None)
    assert u.step({})["profitable_txs_found"] == 0
