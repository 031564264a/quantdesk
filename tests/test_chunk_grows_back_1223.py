"""12-23 paper-judge（P139）：縮んだ eth_getLogs の幅が、さかのぼりが読めている間に元へ戻る。断られたらまた縮む。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("unit", ["fb_liq_moola_celo", "fb_liq_euler_base_c64f"])
def test_chunk_grows_back_and_shrinks_again(unit, monkeypatch):
    sp = importlib.util.spec_from_file_location("chunk_" + unit, ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    seen, limit = [], [10 ** 9]

    def get_logs(*a):
        frm, to = a[-2:]
        seen.append((frm, to))
        if to - frm + 1 > limit[0]:
            raise RuntimeError("range")
        return []
    monkeypatch.setattr(m, "get_logs", get_logs)
    monkeypatch.setattr(m, "rpc_kind", lambda e: "rpc_range")
    monkeypatch.setattr(m, "fail", lambda *a: None)
    head = 100_000_000
    extra = (0,) if unit == "fb_liq_euler_base_c64f" else ()      # この単位の scan は now も受け取る
    st = {"borrowers": {}, "accounts": {}, "fwd": head - 1, "back": 90_000_000, "back_floor": 0, "chunk": m.MIN_CHUNK}
    for _ in range(-(-m.CHUNK_UP_OK // m.BACK_CHUNKS)):
        m.scan(st, head, {}, *extra)
    assert st["chunk"] == m.MIN_CHUNK * 2
    for _ in range(300):
        m.scan(st, head, {}, *extra)
    assert st["chunk"] == m.LOG_CHUNK                              # 上限は超えない
    back = [s for s in seen if s[1] < 90_000_000]
    assert all(a[0] == b[1] + 1 for a, b in zip(back, back[1:]))   # 読み飛ばし・重なりが無い
    limit[0] = 500
    for _ in range(8):
        m.scan(st, head, {}, *extra)
    assert st["chunk"] <= 500
