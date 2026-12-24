"""12-25 earner：さかのぼりの幅が、一時的な断りのあと元に戻る（前は fb_liq_aave3_main_eth が断り 3 回で 2,000 → 250 のまま）。
時間切れでも幅を縮め、読み飛ばし・重なりは無い。新しい側の幅は古い側の断りで縮まない。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ["fb_liq_aave3_" + x for x in ("main_eth", "spark_eth", "plasma", "celo", "megaeth", "scroll", "neverland_monad")]


@pytest.mark.parametrize("unit", UNITS)
def test_back_chunk_recovers(unit, monkeypatch):
    sp = importlib.util.spec_from_file_location("back_" + unit, ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    monkeypatch.setattr(m, "SEED_HEX", "")
    seen, bad = [], [None]
    back0 = 900_000_000

    def get_logs(frm, to, timeout=30):
        if to < back0:
            if bad[0] and (bad[0][1] is None or to - frm + 1 > bad[0][1]):
                raise RuntimeError(bad[0][0])
            assert timeout == m.BACK_TIMEOUT
            seen.append((frm, to))
        return []
    monkeypatch.setattr(m, "get_logs", get_logs)
    head = 1_000_000_000
    # いまサーバーにある記憶の形：chunk は縮んだまま、back_chunk は無い → すぐ元の幅で読む
    st = {"borrowers": {}, "markets": {}, "fwd": head - 10, "back": back0, "back_floor": 0, "chunk": m.MIN_CHUNK}

    def run(n):
        for _ in range(n):
            m.scan(st, head, {"fail_kind": {}, "errors": 0})
    run(1)
    assert seen[0] == (back0 - m.LOG_CHUNK, back0 - 1)
    for msg in ("block range too large", "Read timed out. (read timeout=10)"):
        bad[0] = (msg, None)
        was = st.get("back_chunk", m.LOG_CHUNK)
        run(1)
        assert st["back_chunk"] == max(m.MIN_CHUNK, was // 2)
    bad[0] = ("no capacity for lane paper", None)      # 混雑の断りでは幅を縮めない
    was = st["back_chunk"]
    run(1)
    assert st["back_chunk"] == was
    bad[0] = None
    run(-(-m.SLOW_UP_OK * 3 // m.BACK_CHUNKS) + 1)      # 最後に縮んだ理由は時間切れ：すぐ戻る
    assert st["back_chunk"] == m.LOG_CHUNK              # 上限まで戻り、超えない
    bad[0] = ("block range too large", None)            # 「広すぎる」で縮んだ時は、40 回続けて読めるまで戻さない
    run(1)
    bad[0], half = None, st["back_chunk"]
    run((m.CHUNK_UP_OK - 1) // m.BACK_CHUNKS)
    assert st["back_chunk"] == half < m.LOG_CHUNK
    run(2)
    assert st["back_chunk"] == m.LOG_CHUNK
    limit = max(m.MIN_CHUNK, m.LOG_CHUNK // 3)                            # 本当に狭い所では、狭い幅で読み進む
    bad[0] = ("exceed maximum block range", limit)
    before = st["back"]
    run(8)
    assert st["back"] < before and st["back_chunk"] <= m.LOG_CHUNK
    assert all(a[0] == b[1] + 1 for a, b in zip(seen, seen[1:]))
