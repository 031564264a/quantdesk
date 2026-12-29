"""12-24 12:50 paper-judge：fb_liq_aave4_savax_avax の古いログの読みが断られ続けるときに休み、狭くなった幅を戻す。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _unit(monkeypatch, clock):
    sp = importlib.util.spec_from_file_location("savax_unit", ROOT / "bots" / "fb_liq_aave4_savax_avax" / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    monkeypatch.setattr(m.time, "time", lambda: clock[0])
    return m


def _res():
    return {"errors": 0, "fail_kind": {}, "error_detail": [], "fail_by_kind": {}}


def _state(m, **kw):
    return dict({"fwd": 103_000_000, "back": 102_000_000, "back_floor": 89_000_000, "seed_n": m.seed_id() if hasattr(m, "seed_id") else len(m.SEED_HEX)}, **kw)


def test_back_rests_after_a_refusal_and_front_keeps_reading(monkeypatch):
    clock = [1_800_000_000.0]
    m = _unit(monkeypatch, clock)
    asked = []

    def logs(frm, to):
        asked.append("back" if to < 102_000_000 else "fwd")
        if to < 102_000_000:
            raise m.RpcError({"code": -32005, "message": "no capacity for lane paper"})
        return []
    monkeypatch.setattr(m, "get_logs", logs)
    st, head = _state(m), 103_000_100
    for _ in range(10):                   # 30 秒おきに 10 回 = 5 分
        m.scan(st, head, _res())
        assert st["heavy"] is True        # 休みの間も全員の読み直しは続く
        clock[0] += 30
        head += 30
    assert asked.count("back") == 2       # 前の版は 10
    assert asked.count("fwd") == 10
    assert st["back"] == 102_000_000      # 読めていない区間は飛ばさない


def test_chunk_comes_back_after_steady_reads(monkeypatch):
    clock = [1_800_000_000.0]
    m = _unit(monkeypatch, clock)
    spans = []
    monkeypatch.setattr(m, "get_logs", lambda a, b: spans.append((a, b)) or [])
    st = _state(m, chunk=2500)
    m.scan(st, 103_000_000, _res())
    assert st["chunk"] == 5000
    clock[0] += 30
    m.scan(st, 103_000_000, _res())
    assert spans[-1][1] - spans[-1][0] + 1 == 5000
    assert all(x[0] == y[1] + 1 for x, y in zip(spans, spans[1:]))   # すき間も重なりも無い


ARCHIVE = "Archive, Debug and Trace requests are not available on your current plan. Visit https://console.chainstack.com/user/settings/billing to upgrade.."


def _relay():
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    big, small = (Provider(n, ["base"], "u", 10 ** 6, 10 ** 6, ["paper"]) for n in ("big", "small"))
    r = Router([big, small])
    big.heads["base"] = small.heads["base"] = 1_000_000
    return r, big, small


def test_one_archive_refusal_does_not_take_the_latest_reads_away():
    r, big, small = _relay()
    used = []

    def send(p, payload):
        block = payload["params"][1]
        used.append((p.name, block))
        if p is big and block != "latest" and int(block, 16) < 999_000:
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32002, "message": ARCHIVE}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0

    def ask(n, block):
        return r.call("paper", "base", "eth_call", [{"to": "0x" + "1" * 40, "data": hex(n)}, block], send, fresh=True)
    for n in range(8):                                  # 古い読みは、断られても別の提供元が答える
        assert ask(n, hex(500_000))["result"] == "0x1"
    assert big.errors["plan_limited"] == 1              # 1 回で覚え、古い読みはもう送らない
    assert "eth_call" not in big.bad_methods and big.cooldown_until <= r.clock()
    used.clear()
    small.bad_methods["eth_call"] = r.clock() + 60      # もう片方が使えなくても、最新の読みは通る（前の版は断られていた）
    assert ask(99, "latest")["result"] == "0x1" and used == [("big", "latest")]


def test_archive_text_on_a_new_block_or_trace_still_blocks_the_method():
    r, big, _ = _relay()

    def send(p, payload):
        if p is big:
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32002, "message": ARCHIVE}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": "0x1"}, 1.0
    for n in range(4):
        r.call("paper", "base", "eth_call", [{"to": "0x" + "1" * 40, "data": hex(n)}, "latest"], send, fresh=True)
        r.call("paper", "base", "debug_traceTransaction", [hex(n)], send, fresh=True)
    assert "eth_call" in big.bad_methods and "debug_traceTransaction" in big.bad_methods
