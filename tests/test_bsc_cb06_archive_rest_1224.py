"""12-24 earner-fable：古いログを「鍵が要る」と断られたら、さかのぼりを休み、errors に数えない。新しい側は読み続ける。"""
import importlib.util
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "bots" / "fb_liq_aavefork_bsc_cb06" / "unit.py"
MSG = '{"code": -32602, "message": "Archive requests require a personal token. Get one at: https://www.allnodes.com/publicnode"}'


def load():
    sp = importlib.util.spec_from_file_location("cb06_archive", P)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_archive_refusal_is_not_an_error_and_rests_the_back_scan(monkeypatch):
    m = load()
    m.SEED_USERS = []
    m.HEAVY_SEC = 0
    assert m.rpc_kind(RuntimeError(MSG)) == "provider_archive"
    seen, old_ok = [], [False]
    head = 100_000_000

    def get_logs(frm, to):
        seen.append((frm, to))
        if to < 90_000_000 and not old_ok[0]:
            raise RuntimeError(MSG)
        return []
    monkeypatch.setattr(m, "get_logs", get_logs)
    clock = [1_000_000.0]
    monkeypatch.setattr(m.time, "time", lambda: clock[0])
    st = {"borrowers": {}, "fwd": head - 10, "back": 90_000_000, "back_floor": 0, "back_max": m.BACK_MAX}
    res = {"fail_kind": {}, "errors": 0}
    m.scan(st, head, res)
    assert res["errors"] == 0 and res["fail_kind"] == {"provider_archive": 1}
    assert st["back"] == 90_000_000 and st["back_rest_until"] == clock[0] + m.BACK_REST_SEC and st["back_rest_n"] == 1
    assert st["fwd"] > head - 10                      # 新しい側は進んでいる
    n_old = sum(1 for s in seen if s[1] < 90_000_000)
    for _ in range(50):                               # 休みの間は古い側を聞かない
        clock[0] += 20
        head += 7
        m.scan(st, head, res)
    assert sum(1 for s in seen if s[1] < 90_000_000) == n_old == 1
    assert res["fail_kind"] == {"provider_archive": 1} and st["fwd"] > head - 10 - m.LOG_LAG - 7
    clock[0] += m.BACK_REST_SEC                       # 休みが明けたらもう 1 回だけ聞く。まだ断られればまた休む
    m.scan(st, head, res)
    assert st["back_rest_n"] == 2 and res["errors"] == 0
    old_ok[0] = True                                  # 読めるようになったら続きから進み、休みの印が消える
    clock[0] += m.BACK_REST_SEC + 1
    m.scan(st, head, res)
    assert st["back"] < 90_000_000 and "back_rest_until" not in st


def test_other_refusals_still_count(monkeypatch):
    m = load()
    assert m.rpc_kind(RuntimeError("HTTPConnectionPool: Max retries exceeded")) == "rpc_denied"
    assert m.rpc_kind(RuntimeError("only the latest 250 blocks are served")) == "provider_window"
    assert m.rpc_kind(RuntimeError("query exceeds max block range")) == "rpc_range"


def test_recent_blocks_only_refusal_rests_too_1230():
    """12-30：「新しいブロックしか出さない」提供元の断りも、古いログを持たない話。errors に数えず、さかのぼりを休む。"""
    m = load()
    assert m.rpc_kind(RuntimeError('{"code": -32601, "message": "public endpoint only serves recent blocks (last 10000)."}')) == "provider_archive"
