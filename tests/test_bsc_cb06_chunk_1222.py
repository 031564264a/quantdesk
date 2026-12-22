"""12-22 meta（P136）：縮んだ eth_getLogs の幅が、読めている間に元へ戻る。断られたらまた縮む。"""
import importlib.util
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "bots" / "fb_liq_aavefork_bsc_cb06" / "unit.py"


def load():
    sp = importlib.util.spec_from_file_location("cb06_chunk", P)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_chunk_grows_back_and_shrinks_again(monkeypatch):
    m = load()
    m.SEED_USERS = []
    m.HEAVY_SEC = 0          # さかのぼりを毎回させる（20 秒に 1 回の間引きは test_fb_liq_aavefork_bsc_cb06 で確かめる）
    seen, limit = [], [10 ** 9]

    def get_logs(frm, to):
        seen.append((frm, to))
        if to - frm + 1 > limit[0]:
            raise RuntimeError("range")
        return []
    monkeypatch.setattr(m, "get_logs", get_logs)
    monkeypatch.setattr(m, "rpc_kind", lambda e: "rpc_range")
    monkeypatch.setattr(m, "fail", lambda *a: None)
    head = 100_000_000
    st = {"borrowers": {}, "fwd": head - 1, "back": 90_000_000, "back_floor": 0, "back_max": m.BACK_MAX, "chunk": m.MIN_CHUNK}
    for _ in range(m.CHUNK_UP_OK // m.BACK_CHUNKS):
        m.scan(st, head, {})
    assert st["chunk"] == m.MIN_CHUNK * 2 and st["back"] == 90_000_000 - m.CHUNK_UP_OK * m.MIN_CHUNK
    for _ in range(100):
        m.scan(st, head, {})
    assert st["chunk"] == m.LOG_CHUNK                       # 上限は超えない
    back = [s for s in seen if s[1] < 90_000_000]
    assert all(a[0] == b[1] + 1 for a, b in zip(back, back[1:]))   # 読み飛ばし・重なりが無い
    limit[0] = 500
    for _ in range(3):
        m.scan(st, head, {})
    assert st["chunk"] <= 500
