"""12-20 オーナー指示「切り分けて、1 と 2 を改善して、1 は全ての bot に」：
Morpho の本番 bot の試算の失敗の切り分け、遅くても取れた額の数え方（要因 2）、同じブロックで送る（要因 1）。"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load(name, path):
    pytest.importorskip("eth_abi")
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def morpho():
    return _load("liq_morpho_base_1220", ROOT / "live/bots/liq_morpho_base/bot.py")


def flash():
    return _load("liq_flash_l2_1220b", ROOT / "live/bots/liq_flash_l2/bot.py")


# ---- Morpho の切り分け ----
def test_revert_kind_reads_json_and_separates_nodata_and_rpc():
    m = morpho()
    panic = "0x4e487b71" + "11".rjust(64, "0")
    assert m.revert_kind(RuntimeError('{"code": 3, "message": "execution reverted", "data": "%s"}' % panic)) == "0x4e487b71/0x11"
    assert m.revert_kind(RuntimeError('{"message": "execution reverted", "code": 3, "data": "0xba0e3cc3' + "0" * 128 + '"}')) == "0xba0e3cc3"
    assert m.revert_kind(RuntimeError('{"code": 3, "message": "execution reverted"}')) == "nodata"
    assert m.revert_kind(RuntimeError('{"code": -32005, "message": "no capacity for lane live"}')) == "rpc:-32005"


def test_fake_oracle_markets_are_skipped():
    m = morpho()
    w = {"ldec": 6, "lpx": 1.0, "coll_usd_api": 0.002}
    # 担保 15,000 個（18 桁）をオラクルが 1 個 1,333 USDC と言う作り物の市場（notes/earners/base-0x0b1fa504.md）
    assert m.fake_oracle(15_000 * 10 ** 18, 1333 * 10 ** 6 * 10 ** 36 // 10 ** 18, w)
    real = {"ldec": 6, "lpx": 1.0, "coll_usd_api": 9_500.0}
    assert not m.fake_oracle(3 * 10 ** 18, 3200 * 10 ** 6 * 10 ** 36 // 10 ** 18, real)   # 3 ETH × 3,200
    assert not m.fake_oracle(1, 1, {"ldec": 6, "lpx": 1.0})                                # 古い形の見張り（API の値なし）


def test_log_reader_never_asks_more_than_the_relay_can_split():
    m = morpho()
    assert m.LOG_SPAN_MAX <= 400


def test_copy_route_counts_swaps_not_the_rate_model():
    m = morpho()
    assert "0x7120161a" not in m.SWAP_TOPICS          # 金利モデル（AdaptiveCurveIrm）の BorrowRateUpdate
    assert m.SWAP_TOPICS["0x40e9cecb"] == "v4" and m.SWAP_TOPICS["0xc42079f9"] == "v3"


# ---- 要因 2：数え方 ----
def missed():
    sp = importlib.util.spec_from_file_location("u_liq_missed_1220", ROOT / "bots/u_liq_missed/unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_self_funded_slow_liquidations_are_not_catchable_and_tx_counted_once():
    m = missed()
    safe = {"flash": [], "swaps": [], "kept": {"0x657d": "112"}}
    ev = [{"src": "morpho_ethereum", "chain": "ethereum", "t": 100, "tx": "0xe7ab", "log_index": "0x1", "net_usd": 181.48,
           "slow": True, "bucket": ">300s", "liquidator": "safe", "route": safe},
          {"src": "morpho_ethereum", "chain": "ethereum", "t": 100, "tx": "0xe7ab", "log_index": "0x2", "net_usd": 114.54,
           "slow": True, "bucket": ">300s", "liquidator": "safe", "route": safe},
          {"src": "morpho_auto_ethereum", "chain": "ethereum", "t": 100, "tx": "0xe7ab", "log_index": "0x1", "net_usd": 181.48,
           "slow": True, "bucket": ">300s", "liquidator": "safe", "route": safe},
          {"src": "morpho_ethereum", "chain": "ethereum", "t": 100, "tx": "0xf1", "log_index": "0x1", "net_usd": 7.0,
           "slow": True, "bucket": ">300s", "liquidator": "bot", "route": {"flash": [{"by": "morpho"}], "swaps": [{"kind": "v3"}]}}]
    s = m.summarize(ev, 200)
    me = s["morpho_ethereum"]
    assert me["slow_catchable_net_usd"] == 7.0                 # 前は 303.02
    assert me["slow_self_funded_net_usd"] == 296.02
    assert "morpho_auto_ethereum" not in s                      # 同じ清算を別の読み手が読んでも 1 回
    assert [e["tx"] for e in me["evidence"]] == ["0xf1", "0xe7ab"]   # 取引ごとに 1 つ、まねられる方が先
    assert me["evidence"][1]["self_funded"] is True


# ---- 要因 1：同じブロックで送る ----
def test_relay_sends_pending_calls_to_flashblocks_and_keeps_it_for_them():
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    fb = Provider("base_flashblocks", ["base"], "u", 100, 10 ** 9, ["live"], pending=True)
    other = Provider("alchemy_base", ["base"], "u", 100, 10 ** 9, ["live"])
    r = Router([other, fb])
    used = []
    send = lambda p, payload: (used.append(p.name) or ({"result": "0x1"}, 5.0))  # noqa: E731
    r.call("live", "base", "eth_call", [{"to": "0x1"}, "pending"], send, fresh=True)
    r.call("live", "base", "eth_call", [{"to": "0x1"}, "latest"], send, fresh=True)
    assert used == ["base_flashblocks", "alchemy_base"]
    fb.cooldown_until = 10 ** 12                                     # Flashblocks が使えないときは待たずにふつうの提供元へ
    r.call("live", "base", "eth_call", [{"to": "0x2"}, "pending"], send, fresh=True)
    assert used[-1] == "alchemy_base" and r.pending_fallback["base"] == 1


def test_flash_bot_reads_pending_on_base_and_can_fall_back():
    m = flash()
    assert "base" in m.PENDING_CHAINS and m.PENDING_POLL_SEC <= 0.25
    seen = {}
    m.rpc = lambda chain, method, params, timeout=8, bulk=False: seen.setdefault("p", params) and "0x"  # noqa: E731
    m.TAG.v = "pending"
    m.call("base", "0x" + "11" * 20, b"\x00")
    assert seen["p"][1] == "pending"
    assert m.pending_unsupported(RuntimeError('{"code": -32602, "message": "pending block is not supported"}'))
    assert not m.pending_unsupported(RuntimeError('{"code": 3, "message": "execution reverted"}'))
    m.TAG.v = "latest"


def test_ai_executor_picks_up_intents_every_second():
    src = (ROOT / "live/ai_live.py").read_text(encoding="utf-8")
    assert 'QD_AI_EXEC_POLL_SEC", "1"' in src and "time.time() - last_run >= EXEC_POLL_SEC" in src


def test_unrealized_profit_is_not_catchable():
    m = missed()
    route = {"flash": [{"by": "morpho"}], "swaps": [{"kind": "v4"}], "kept": {"0xbb4c": "1612450041680090"}}
    ev = [{"src": "aave_auto_bsc_0xe29a55", "chain": "bsc", "t": 100, "tx": "0xf53b", "log_index": "0x1", "net_usd": 10854.19,
           "slow": True, "liquidator": "x", "route": route, "kept_usd": 1.05},
          {"src": "aave_auto_bsc_0xe29a55", "chain": "bsc", "t": 100, "tx": "0xaa", "log_index": "0x1", "net_usd": 12.0,
           "slow": True, "liquidator": "y", "route": route, "kept_usd": 11.0}]
    s = m.summarize(ev, 200)["aave_auto_bsc_0xe29a55"]
    assert s["slow_catchable_net_usd"] == 12.0 and s["slow_unrealized_net_usd"] == 10854.19
    assert s["evidence"][0]["tx"] == "0xaa" and s["evidence"][1]["unrealized"] is True


def test_kept_usd_prices_what_was_left(monkeypatch):
    m = missed()
    monkeypatch.setattr(m, "llama_usd", lambda chain, tok, cache: 650.0)
    monkeypatch.setattr(m, "decimals", lambda chain, tok, cache: 18)
    assert m.kept_usd("bsc", {"kept": {"0xbb4c": str(16 * 10 ** 14)}}, {}) == 1.04
