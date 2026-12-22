"""12-22：サーバーの CPU（2 コアの 93%）を使っていた無駄の直し。結果は前と同じで、読み直しと数え直しだけを無くす。ネットに出ない。"""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

from quantdesk.agentdesk import rpc_relay as rr

ROOT = Path(__file__).resolve().parents[1]


def _load(rel, name):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _send(monkeypatch, content, method):
    class R:
        status_code = 200

        def __init__(self):
            self.content = content

        def json(self):
            return json.loads(content)

        def raise_for_status(self):
            pass
    monkeypatch.setattr(rr, "_session", lambda: SimpleNamespace(post=lambda *a, **k: R()))
    return rr.http_send(rr.Provider("a", ["base"], "http://x", 9, 9, ["paper"]), {"method": method})[0]


def test_big_block_answer_is_passed_as_bytes_and_errors_are_still_read(monkeypatch):
    big = [{"transactionHash": "0x" + "a" * 64}] * 400
    ok = json.dumps({"jsonrpc": "2.0", "id": 1, "result": big}).encode()
    assert _send(monkeypatch, ok, "eth_getBlockReceipts")["_raw"] == ok
    assert _send(monkeypatch, ok, "eth_getLogs")["result"] == big                      # 中継が中身を見るものは前のまま
    err = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": 1, "message": "x" * 30000}}).encode()
    assert _send(monkeypatch, err, "eth_getBlockReceipts")["error"]["code"] == 1


def test_raw_answer_is_not_cached():
    r = rr.Router([rr.Provider("a", ["base"], "http://x", 99, 10**9, ["paper"])])
    out = r.call("paper", "base", "eth_getBlockReceipts", ["0x1"], lambda p, b: ({"result": True, "_raw": b"{}"}, 1.0))
    assert out["_raw"] == b"{}" and not r.cache


def test_scoreboard_is_reread_only_when_it_changes(tmp_path, monkeypatch):
    m = _load("live/ai_live.py", "ai_live_load_t")
    f = tmp_path / "sb.json"
    f.write_text(json.dumps({"board": {"u": {"last_ok": 1, "latest": {"a": 1}}}}))
    monkeypatch.setattr(m, "SB", [f])
    monkeypatch.setattr(m, "INTENTS_DIR", tmp_path / "in")
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "u.json").write_text(json.dumps({"t": 5, "intents": [{"chain": "base"}]}))
    assert m.board()["u"]["latest"]["intents"]
    (tmp_path / "in" / "u.json").unlink()
    assert m.board()["u"] == {"last_ok": 1, "latest": {"a": 1}}                      # 依頼を足しても、覚えた成績表は汚れない
    f.write_text(json.dumps({"board": {"u": {"last_ok": 22}}}))
    os.utime(f, (9, 9))
    assert m.board()["u"]["last_ok"] == 22


def test_note_is_reread_when_it_changes(tmp_path):
    m = _load("bots/u_earner_verify/unit.py", "verify_load_t")
    m.EARNERS = tmp_path
    f = tmp_path / "base-1.md"
    f.write_text("# base 0x" + "1" * 40 + "\n推定利益 1.5 ドル\n証拠の取引：0x" + "a" * 64, encoding="utf-8")
    assert m.read_notes({}, None)[0]["claim_24h"] == 1.5
    f.write_text("# base 0x" + "1" * 40 + "\n推定利益 22.5 ドル\n", encoding="utf-8")
    got = m.read_notes({}, None)
    assert got[0]["claim_24h"] == 22.5 and got[0]["txs"] == []


def test_skim_export_uses_the_index(tmp_path):
    m = _load("tools/tx_skim.py", "skim_load_t")
    m.DB = tmp_path / "x.db"
    con = m.db()
    plan = con.execute("EXPLAIN QUERY PLAN SELECT dst FROM profit p2 WHERE p2.chain = 'a' AND p2.frm = 'b' GROUP BY dst").fetchall()
    con.close()
    assert "profit_actor" in str(plan)
