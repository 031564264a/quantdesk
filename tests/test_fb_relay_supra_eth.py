"""bots/fb_relay_supra_eth のテスト（ネットワークなし。中継のまねで、数え方・前のブロックでの再現・ログの幅の縮め方を確かめる）。"""
import importlib.util
import json
import sys
from pathlib import Path

UNIT = "fb_relay_supra_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
SUPRA = "0xdc7404100a092c898e93708ef73f3322a7acc213"
BY = "0x2606094dafd0ff89135a387ac726fdec482329de"
UPDATER = "0x9846485d6964d92f66e68920d63121044d520b7a"
HEAD = 1_000_000


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()


def word(x):
    return hex(x)[2:].rjust(64, "0")


def topic_addr(a):
    return "0x" + a[2:].rjust(64, "0")


class Chain:
    """中継のまね。deliveries：{tx: (block, 手数料のトークン, 額, 届けられるようになったブロック, to)}。"""

    def __init__(self, deliveries, upgrades=(), max_range=2000, no_state_depths=(), base_fee=2 * 10 ** 8, updates=()):
        self.d, self.up, self.max_range, self.no_state, self.base_fee = deliveries, list(upgrades), max_range, set(no_state_depths), base_fee
        self.updates = list(updates)
        self.calls = []

    def __call__(self, method, params, timeout=20):
        self.calls.append((method, params))
        if method == "eth_blockNumber":
            return hex(HEAD)
        if method == "eth_getLogs":
            a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            assert params[0]["address"] == [u.BRIDGE, u.LIGHT] and a <= b
            if b - a + 1 > self.max_range:
                raise u.RpcError({"code": -32005, "message": "log range too large"})
            out = [{"address": u.BRIDGE, "blockNumber": hex(blk), "transactionHash": tx, "topics": [u.T_DELIVERED, word(8), word(10), topic_addr(tok)], "data": "0x"}
                   for tx, (blk, tok, _, _, _) in self.d.items() if a <= blk <= b]
            for src in (u.BRIDGE, u.LIGHT):         # 入れ替えは 2 つの契約で同じ印が出る。橋の分だけ数える
                out += [{"address": src, "blockNumber": hex(blk), "transactionHash": "0xup%d" % blk, "topics": [u.T_UPGRADED, topic_addr("0x" + "5b" * 20)], "data": "0x"}
                        for blk in self.up if a <= blk <= b]
            out += [{"address": u.LIGHT, "blockNumber": hex(blk), "transactionHash": "0xsu%d" % blk, "topics": [u.T_UPDATED, topic_addr(UPDATER)], "data": "0x"}
                    for blk in self.updates if a <= blk <= b]
            return out
        if method == "eth_getTransactionReceipt":
            blk, tok, amt, _, _ = self.d[params[0]]
            logs = [{"address": tok, "topics": [u.T_TRANSFER, topic_addr("0x" + "4a" * 20), topic_addr("0x" + "77" * 20)], "data": "0x" + word(amt * 50)},
                    {"address": tok, "topics": [u.T_TRANSFER, topic_addr("0x" + "4a" * 20), topic_addr(BY)], "data": "0x" + word(amt)}]
            return {"from": BY, "status": "0x1", "gasUsed": hex(490_000), "effectiveGasPrice": hex(3 * 10 ** 8), "logs": logs}
        if method == "eth_getTransactionByHash":
            return {"to": self.d[params[0]][4], "input": "0x486359f2" + params[0][2:], "value": "0x1"}
        if method == "eth_call":
            call, tag = params
            if call["to"] == u.ETH_USD:
                return "0x" + word(1500 * 10 ** 8)
            if call["to"] == u.QUOTER:
                assert call["data"][:10] == "0xc6a5026a" and u.SUPRA[2:] in call["data"] and u.WETH[2:] in call["data"]
                amount = int(call["data"][10 + 128:10 + 192], 16)
                return "0x" + word(amount * 53 // 10 ** 9) + word(0) * 3          # 1 SUPRA ＝ 0.000000053 WETH
            assert call["from"] == u.PROBE_FROM and call["value"] == "0x1" and call["gas"] == hex(u.SIM_GAS)
            tx = "0x" + call["data"][10:]
            blk, _, _, opened, _ = self.d[tx]
            depth = blk - int(tag, 16)
            if depth in self.no_state:
                raise u.RpcError({"code": -32603, "message": "upstream does not have the requested block yet"})
            if int(tag, 16) < opened:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0xe66caa47"})
            return "0x"
        if method == "eth_feeHistory":
            n = int(params[0], 16)
            return {"baseFeePerGas": [hex(self.base_fee)] * (n + 1)}
        raise AssertionError(method)


def run(chain, state=None, steps=1):
    state = {} if state is None else state
    u.rpc = chain
    res = None
    for _ in range(steps):
        res = u.step(state)
    return state, res


def test_manifest_and_gate():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.NAME == UNIT
    assert "/paper/ethereum" in u.RELAY and "8545/live" not in src
    assert not (UNITDIR / "live").exists()          # 数えるだけ。契約も依頼も無い


def test_counts_fee_minus_gas_and_window():
    # 手数料 0.00045833 WETH・ガス 49 万 × 0.3 gwei。届けの 504 ブロック前から通っていた → 300 までは通り、600 で 0xe66caa47。
    ch = Chain({"0x" + "a1" * 32: (HEAD - 100, WETH, 458_330_000_000_000, HEAD - 100 - 504, u.BRIDGE)})
    state, res = run(ch)
    row = res["last_takes"][0]
    assert row["by"] == BY and row["token"] == "WETH" and row["cash"] is True
    assert abs(row["fee_usd"] - 0.6875) < 1e-3 and abs(row["gas_usd"] - 0.2205) < 1e-3 and abs(row["net_usd"] - 0.467) < 2e-3
    assert row["open_blocks"] == 300 and row["open_sec"] == 3600 and row["stop"] == "0xe66caa47@600"
    assert row["min_base_gwei"] == 0.2 and abs(row["net_at_min_base_usd"] - (0.6875 - 0.147)) < 2e-3
    assert res["observed_deliveries"] == 1 and res["observed_slow_n"] == 1 and abs(res["observed_net_usd"] - row["net_usd"]) < 1e-9
    # 他人の利益は自分の成績に数えない。依頼も出さない
    assert res["opportunities"] == 0 and res["positive"] == 0 and res["est_net_usd"] == 0.0 and "intents" not in res
    assert res["errors"] == 0 and res["idle_hours"] == round(100 * 12 / 3600, 1)


def test_same_block_race_is_not_slow_and_noncash_not_money():
    ch = Chain({"0x" + "b1" * 32: (HEAD - 50, WETH, 458_330_000_000_000, HEAD - 50, u.BRIDGE),       # 1 つ前でも通らない
                "0x" + "b2" * 32: (HEAD - 40, SUPRA, 5075 * 10 ** 18, HEAD - 40 - 2000, u.BRIDGE),   # お金でないトークン
                "0x" + "b3" * 32: (HEAD - 30, WETH, 458_330_000_000_000, HEAD - 30 - 2000, "0x" + "99" * 20)})   # 別の契約ごし
    state, res = run(ch)
    rows = {r["tx"][2:4]: r for r in res["last_takes"]}
    assert rows["b1"]["open_blocks"] == 0 and rows["b1"]["stop"] == "0xe66caa47@1"
    assert rows["b2"]["cash"] is False and rows["b2"]["net_usd"] is None and rows["b2"]["open_blocks"] == 1200
    # SUPRA の手数料は、今のプールで売った見積もりを別に数える（5,075 SUPRA × 0.000000053 WETH × 1,500 ドル ＝ 0.4035 ドル、ガス 0.2205 ドル）
    assert abs(rows["b2"]["sell_quote_usd"] - 0.4035) < 1e-3 and abs(rows["b2"]["net_if_sold_usd"] - 0.183) < 2e-3
    assert res["observed_supra_n"] == 1 and abs(res["observed_supra_net_if_sold_usd"] - 0.183) < 2e-3 and "sell_quote_usd" not in rows["b1"]
    assert rows["b3"]["open_blocks"] is None and rows["b3"]["stop"] == "via_other_contract"
    assert res["observed_deliveries"] == 3 and res["observed_cash_deliveries"] == 2 and res["observed_slow_n"] == 0
    assert res["senders"] == [(BY, 3)] or res["senders"] == [[BY, 3]]


def test_missing_old_state_is_skipped_not_treated_as_closed():
    ch = Chain({"0x" + "c1" * 32: (HEAD - 10, WETH, 458_330_000_000_000, HEAD - 10 - 400, u.BRIDGE)}, no_state_depths=(25, 100))
    state, res = run(ch)
    row = res["last_takes"][0]
    assert row["open_blocks"] == 300 and res["fail_kind"].get("rpc_denied") == 2


def test_backfill_progress_dedupe_and_upgrade():
    ch = Chain({"0x" + "d1" * 32: (HEAD - 5000, WETH, 458_330_000_000_000, HEAD - 5600, u.BRIDGE)}, upgrades=[HEAD - 3000])
    state, res = run(ch)
    assert state["scan"]["back"] == HEAD + 1 - u.CHUNK * u.CHUNKS_PER_STEP and res["observed_deliveries"] == 1
    assert res["upgrades"][0]["block"] == HEAD - 3000 and res["upgrades"][0]["impl"] == "0x" + "5b" * 20
    for _ in range(40):
        res = u.step(state)
    assert state["scan"]["back"] == state["scan"]["floor"] == HEAD - u.FIRST_BACK
    assert res["observed_deliveries"] == 1 and len(res["upgrades"]) == 1 and res["pending"] == 0
    assert res["fail_kind"] == {"no_opportunity": 1}
    json.dumps(state), json.dumps(res)                 # 成績と状態は JSON で残せる


def test_log_range_refused_halves_chunk_and_keeps_place():
    ch = Chain({"0x" + "e1" * 32: (HEAD - 300, WETH, 458_330_000_000_000, HEAD - 900, u.BRIDGE)}, max_range=600)
    state, res = run(ch)
    assert res["fail_kind"].get("rpc_range") == 1 and state["scan"]["chunk"] == 1000 and state["scan"]["back"] == HEAD + 1
    state, res = run(ch, state)
    assert state["scan"]["chunk"] == 500 and state["scan"]["back"] == HEAD + 1
    state, res = run(ch, state)
    assert state["scan"]["back"] == HEAD + 1 - 1500 and res["observed_deliveries"] == 1 and res["last_takes"][0]["open_blocks"] == 600
    assert state["scan"]["chunk"] == 1000                                # 全部読めた回は幅を戻す


def test_non_range_log_error_keeps_chunk():
    def archive_refused(method, params, timeout=20):
        if method == "eth_getLogs":
            raise u.RpcError({"code": -32602, "message": "Archive requests require a personal token"})
        return Chain({})(method, params, timeout)
    state = {}
    u.rpc = archive_refused
    res = u.step(state)
    assert state["scan"]["chunk"] == u.CHUNK and state["scan"]["back"] == HEAD + 1 and res["fail_kind"].get("rpc_denied") == 1 and "rpc_range" not in res["fail_kind"]


def test_unreadable_receipt_does_not_block_the_rest():
    ch = Chain({"0x" + "f1" * 32: (HEAD - 300, WETH, 458_330_000_000_000, HEAD - 900, u.BRIDGE),
                "0x" + "f2" * 32: (HEAD - 200, WETH, 458_330_000_000_000, HEAD - 900, u.BRIDGE)})
    inner = ch.__call__

    def flaky(method, params, timeout=20):
        if method == "eth_getTransactionReceipt" and params[0] == "0x" + "f1" * 32:
            return None
        return inner(method, params, timeout)
    state = {}
    u.rpc = flaky
    res = u.step(state)
    assert res["observed_deliveries"] == 1 and res["pending"] == 1 and res["fail_kind"].get("rpc_denied") == 1
    res = u.step(state)
    res = u.step(state)
    assert res["pending"] == 0 and res["observed_unread"] == 1 and res["observed_deliveries"] == 1


def test_state_updates_are_counted_as_the_leading_signal():
    ch = Chain({"0x" + "a7" * 32: (HEAD - 100, WETH, 458_330_000_000_000, HEAD - 295, u.BRIDGE)}, updates=[HEAD - 295, HEAD - 3000], upgrades=[HEAD - 50])
    state, res = run(ch)
    assert res["updates_seen"] == 2 and res["last_update_block"] == HEAD - 295 and res["update_idle_hours"] == round(295 * 12 / 3600, 1)
    assert res["updaters"] in ([(UPDATER, 2)], [[UPDATER, 2]])
    assert len(res["upgrades"]) == 1 and res["observed_deliveries"] == 1        # 口（LIGHT）の入れ替えの印は橋の入れ替えに数えない
    state, res = run(Chain({}), {})
    assert res["updates_seen"] == 0 and res["last_update_block"] is None and res["update_idle_hours"] is None


def test_log_timeout_narrows_chunk():
    def slow(method, params, timeout=20):
        if method == "eth_getLogs":
            assert timeout == 12
            raise RuntimeError("HTTPConnectionPool(host='127.0.0.1', port=8545): Read timed out. (read timeout=12)")
        return Chain({})(method, params, timeout)
    state = {}
    u.rpc = slow
    res = u.step(state)
    assert state["scan"]["chunk"] == u.CHUNK // 2 and state["scan"]["back"] == HEAD + 1 and res["fail_kind"].get("rpc_range") == 1
