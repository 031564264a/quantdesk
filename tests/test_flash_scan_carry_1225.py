"""12-25 meta（P236）：試し打ちの全体の見直しで、読めた分を次の回に持ち越す（arbitrum の見張りの一覧が 5 時間止まった）。"""
import json

import pytest

from test_liq_flash_mc_timeout import _bot, load


def _setup(monkeypatch, tmp_path, mode="dryrun", chunks=10):
    m = load()
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(m, "MODE", mode)
    monkeypatch.setattr(m, "HERE", tmp_path)
    users = ["0x" + f"{i:040x}" for i in range(1, m.CHUNK * chunks + 1)]
    near = m.encode(["uint256"] * 6, [10 ** 11, 5 * 10 ** 10, 0, 8000, 7500, int(1.001 * 10 ** 18)])
    st = {"budget": 0, "read": []}

    def mc(chain, part, want=0):
        if st["budget"] <= 0:
            raise RuntimeError("no capacity for lane paper")
        st["budget"] -= 1
        st["read"] += [c[1] for c in part]
        return [(True, near)] * len(part)
    monkeypatch.setattr(m, "_mc", mc)
    return m, _bot(m, users, []), st, users


def test_partial_reads_are_carried_to_the_next_scan(monkeypatch, tmp_path):
    m, b, st, users = _setup(monkeypatch, tmp_path)
    st["budget"] = 5
    with pytest.raises(RuntimeError):
        b.full_scan()
    assert len(b.kept) == 5 * m.CHUNK and not list(tmp_path.iterdir())
    first, st["read"] = set(st["read"]), []
    st["budget"] = 4                       # 5 + 4 = 9 割そろった
    b.full_scan()
    assert not first & set(st["read"])     # まだ読めていない人から読む
    assert b.s["scan_carried"] == 5 * m.CHUNK and len(b.kept) == 9 * m.CHUNK      # 12-26：そろった後も捨てない
    assert len(json.loads((tmp_path / "watch_polygon.json").read_text())["users"]) == m.WATCH_MAX


def test_old_reads_are_not_used(monkeypatch, tmp_path):
    m, b, st, _ = _setup(monkeypatch, tmp_path)
    st["budget"] = 5
    with pytest.raises(RuntimeError):
        b.full_scan()
    b.kept = {u: (t - m.SCAN_KEEP_SEC - 1, r) for u, (t, r) in b.kept.items()}
    st["budget"] = 5
    with pytest.raises(RuntimeError):
        b.full_scan()
    assert b.s["scan_carried"] == 0 and len(b.kept) == 5 * m.CHUNK and not list(tmp_path.iterdir())


def test_nothing_readable_keeps_the_previous_list(monkeypatch, tmp_path):
    _, b, _, users = _setup(monkeypatch, tmp_path)
    b.watch = users[:3]
    with pytest.raises(RuntimeError):
        b.full_scan()
    assert b.watch == users[:3] and not list(tmp_path.iterdir())


def test_live_bot_is_unchanged(monkeypatch, tmp_path):
    _, b, st, _ = _setup(monkeypatch, tmp_path, mode="send")
    for _ in range(2):                     # 本番は持ち越さない（8 割読めた回だけ使う。前と同じ）
        st["budget"] = 5
        with pytest.raises(RuntimeError):
            b.full_scan()
    assert b.kept == {}


def test_list_is_written_every_scan_once_enough_reads_are_carried(monkeypatch, tmp_path):
    """12-26 meta：1 回に 3 割しか読めなくても、そろった後は毎回一覧を書く（前は 3 回に 1 回だった）。"""
    m, b, st, _ = _setup(monkeypatch, tmp_path)
    wrote = []
    for _ in range(9):
        st["budget"] = 3
        f = tmp_path / "watch_polygon.json"
        f.unlink(missing_ok=True)
        try:
            b.full_scan()
        except RuntimeError:
            pass
        wrote.append(f.exists())
    assert wrote == [False, False] + [True] * 7
    st["budget"] = 10                      # 1 回で全部読めたら、持ち越しは要らない
    b.full_scan()
    assert b.kept == {}


def test_a_borrower_who_comes_back_is_not_dropped_by_an_old_read(monkeypatch, tmp_path):
    m, b, st, users = _setup(monkeypatch, tmp_path)
    none = m.encode(["uint256"] * 6, [0, 0, 0, 0, 0, 2 ** 256 - 1])
    st["budget"] = 5
    with pytest.raises(RuntimeError):
        b.full_scan()
    gone = next(iter(b.kept))
    b.kept[gone] = (b.kept[gone][0], (True, none))      # 前の回では借金なし
    st["budget"] = 4
    b.full_scan()
    assert gone not in b.users and gone not in b.kept
    b.users.add(gone)                      # また借りた
    st["budget"] = 0
    b.full_scan()                          # 1 件も読めない回
    assert gone in b.users
