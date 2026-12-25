"""12-24：工程ごとの所要（ms）の記録。計測だけで、送るかどうか・送る前の守りは変えない。"""
import importlib.util
import json
from pathlib import Path

import test_ai_live as T

ROOT = Path(__file__).resolve().parents[1]


def _runner(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNNER_INTENTS", str(tmp_path / "intents"))
    sp = importlib.util.spec_from_file_location("runner_stage_1224", ROOT / "runner/runner.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    monkeypatch.setattr(m, "INTENTS_DIR", tmp_path / "intents")
    return m


def test_intent_file_carries_timing_only_when_given(tmp_path, monkeypatch):
    m = _runner(tmp_path, monkeypatch)
    m.write_intents("fb_a", {"intents": [{"chain": "base", "data": "0x12"}]}, 123.0, {"base": 9})
    assert "tm" not in json.loads((tmp_path / "intents" / "fb_a.json").read_text())          # 渡さなければ前と同じ形
    m.write_intents("fb_a", {"intents": []}, 124.0, {"base": 10}, {"t0": 123.5, "head_seen": {"base": 123.2}})
    j = json.loads((tmp_path / "intents" / "fb_a.json").read_text())
    assert j["tm"] == {"t0": 123.5, "head_seen": {"base": 123.2}} and j["t"] == 124.0 and j["intents"] == []


def test_stage_before_reads_the_runner_times_and_survives_bad_ones(tmp_path, monkeypatch):
    m = T._load(tmp_path, monkeypatch)
    v = {"last_ok": 100.4, "intent_tm": {"t0": 100.1, "head_seen": {"base": 100.0}}}
    assert m.stage_before(v, "base", 100.45) == {"start_ms": 100, "step_ms": 300, "pickup_ms": 50}
    assert m.stage_before({"last_ok": 100.4}, "base", 100.45) == {"pickup_ms": 50}             # 古い形の依頼（tm なし）
    assert m.stage_before({"last_ok": "x", "intent_tm": "bad"}, "base", 1.0) == {}             # 読めなくても例外にしない
    assert m.pct([]) is None and m.pct([5, 1, 3]) == {"p50": 3, "p95": 3, "p99": 3, "n": 3}


def test_sent_row_has_every_stage_and_skips_keep_theirs(tmp_path, monkeypatch):
    m = T._load(tmp_path, monkeypatch)
    ctr, now = T._one_intent(m, monkeypatch, tmp_path)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)

    class Signer:
        def sign_digest(self, d):
            return 0, 1, 1

    T._exec_env(m, monkeypatch, ctr, {"eth_getTransactionCount": "0x1", "eth_chainId": "0x2105", "eth_sendRawTransaction": "0xh"})
    r = m.execute(signer_cls=lambda k: Signer(), now=now)
    st = r["sent"][0]["stage_ms"]
    assert {"pickup_ms", "quote_ms", "trap_ms", "signer_ms", "nonce_ms", "sign_ms", "send_ms", "receipt_ms"} <= set(st)
    assert all(isinstance(x, int) and x >= 0 for x in st.values())
    assert r["execute_ms"] >= 0 and "pickup_ms" in r
    # 送らなかった依頼：理由は前と同じ。調べた所までの所要が残る
    m2 = T._load(tmp_path / "b", monkeypatch) if (tmp_path / "b").mkdir() is None else None
    ctr, now = T._one_intent(m2, monkeypatch, tmp_path / "b")
    monkeypatch.setattr(m2.time, "sleep", lambda s: None)
    sent = []
    monkeypatch.setattr(m2, "send_tx", lambda *a: sent.append(a) or "0xh")
    T._exec_env(m2, monkeypatch, ctr, {"eth_call": RuntimeError("execution reverted")})
    r = m2.execute(signer_cls=lambda k: object(), now=now)
    assert not sent and not r["sent"] and "試算で取り消し" in r["skipped"]["cx_a@base"]
    assert "checked_ms" in r["last_skips"][-1]["stage_ms"] and "sign_ms" not in r["last_skips"][-1]["stage_ms"]


def test_pickup_counts_only_new_nonempty_intents_after_warmup(tmp_path, monkeypatch):
    m = T._load(tmp_path, monkeypatch)
    v = {"last_ok": 10.0}
    m.note_pickup("u", v, 10.2)                    # 起動の直後に溜まっていた分は数えない
    assert m._PICK["ms"] == []
    m._PICK["warm"] = True
    m.note_pickup("u", v, 10.3)                    # 同じ回は 2 度数えない
    m.note_pickup("u", {"last_ok": 11.0}, 11.07)
    m.note_pickup("u", {"last_ok": "bad"}, 12.0)   # 読めなくても例外にしない
    assert m._PICK["ms"] == [70]


def test_practice_stops_before_signing_and_records_stages(tmp_path, monkeypatch):
    """12-26：送信が無くても、署名の直前までを本番と同じ関数で測る。署名・送信の口には触れない。"""
    m = T._load(tmp_path, monkeypatch)
    asked = []

    def rpc(chain, method, params, timeout=15):
        asked.append(method)
        assert method not in ("eth_sendRawTransaction",)
        return {"eth_call": "0x" + "00" * 31 + "0a", "eth_estimateGas": "0x100000", "eth_getBalance": hex(10 ** 18), "eth_getTransactionCount": "0x5",
                "eth_maxPriorityFeePerGas": "0x1", "eth_getBlockByNumber": {"baseFeePerGas": "0x4c4b40"}, "eth_chainId": "0x2105"}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "native_usd", lambda c: 1500.0)
    monkeypatch.setattr(m, "cached_signer", lambda *a: (_ for _ in ()).throw(AssertionError("署名の係に触れた")))
    monkeypatch.setattr(m, "sim_early", lambda *a: None)
    monkeypatch.setattr(m, "no_trap_check", lambda *a: (True, "", 1.0))
    over = m.practice_over({"token": "0x" + "11" * 20, "holder": "0x" + "22" * 20, "slot": 9, "amount": "5"})
    st = m.practice("fb_x", "base", "0x" + "33" * 20, "0x1234", over, {"x_per_tx_usd": 5, "max_gas_gwei": {"base": 2}})
    assert st["safe"] and {"quote_ms", "trap_ms", "build_ms", "total_ms", "r_call_ms", "r_gas_ms", "r_nonce_ms"} <= set(st), st
    monkeypatch.setattr(m, "no_trap_check", lambda *a: (False, "閉じ込めの恐れ", None))
    st = m.practice("fb_x", "base", "0x" + "33" * 20, "0x1234", over, {"x_per_tx_usd": 5, "max_gas_gwei": {"base": 2}})
    assert not st["safe"] and st["why"] == "閉じ込めの恐れ"


def test_landing_counts_from_the_block_where_the_second_changes(tmp_path, monkeypatch):
    m = T._load(tmp_path, monkeypatch)
    ts = {75021383: 652, 75021384: 652, 75021385: 652, 75021386: 652, 75021387: 653, 75021388: 653}
    monkeypatch.setattr(m, "rpc", lambda c, me, p: {"timestamp": hex(ts[int(p[0], 16)])})
    out = m.landing("base", {"blockNumber": hex(75021388), "transactionIndex": "0x23"}, 651.4, 652.832)
    assert out == {"land_after_send_ms": 368, "land_after_intent_ms": 1800, "tx_index": 35}
    assert m.landing("polygon", {}, 0, 0) == {}
