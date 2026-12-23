"""12-24 earner-fable：鍵の無い提供元の「古いログは鍵が要る」という断りを errors に数えない。読む位置は動かさない。"""
import importlib.util
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "bots" / "fb_morpho_hold_arb" / "unit.py"
MSG = '{"code": -32602, "message": "Archive requests require a personal token. Get one at: https://www.allnodes.com/publicnode"}'


def load():
    sp = importlib.util.spec_from_file_location("mh_arb_archive", P)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_archive_refusal_is_not_an_error(monkeypatch):
    m = load()
    assert m.rpc_kind(RuntimeError(MSG)) == "provider_archive"
    assert m.rpc_kind(RuntimeError("Max retries exceeded")) == "rpc_denied"
    assert m.rpc_kind(RuntimeError("logs_range_too_large")) == "rpc_range"

    def rpc(method, params, timeout=20):
        raise RuntimeError(MSG)
    monkeypatch.setattr(m, "rpc", rpc)
    head = 536_000_000
    st = {"fwd": head - 300, "log_chunk": 100}
    res = {"fail_kind": {}, "errors": 0}
    assert m.scan(st, head, res) == []
    assert res["errors"] == 0 and res["fail_kind"] == {"provider_archive": 1}
    assert st["fwd"] == head - 300 and st["log_chunk"] == 100      # 幅も位置も変えない
