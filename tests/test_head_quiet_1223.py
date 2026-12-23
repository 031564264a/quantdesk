"""P172：Polygon は新しいブロックの直後、次がまだ来ない間は番号を聞かない。気づくのは遅くならない。"""
import importlib.util
import random
from pathlib import Path

import pytest

P = Path(__file__).resolve().parents[1] / "live/bots/liq_flash_l2/bot.py"


@pytest.fixture()
def m():
    s = importlib.util.spec_from_file_location("flash_head_quiet", P)
    b = importlib.util.module_from_spec(s)
    s.loader.exec_module(b)
    return b


def simulate(m, monkeypatch, chain, quiet, blocks=2000, step=1.5, jitter=0.3):
    """（1 ブロックあたりの問い合わせ, 気づくまでの平均秒, 90% 点）。提供元に届くのはブロックごとに 0〜jitter 秒遅れる。"""
    rnd, now, calls, seen = random.Random(7), [1000.0], [0], {}
    due = [1000.0 + i * step + rnd.random() * jitter for i in range(blocks + 50)]

    class Clock:
        @staticmethod
        def monotonic():
            return now[0]

    def rpc(c, method, params):
        calls[0] += 1
        now[0] += 0.04
        return hex(max([i for i in range(max(0, int((now[0] - 1000) / step) - 2), int((now[0] - 1000) / step) + 1) if due[i] <= now[0]] or [0]))
    monkeypatch.setattr(m, "time", Clock)
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "HEAD_QUIET_SEC", quiet)
    for d in (m._HEADS, m._HEAD_NEW):
        d.clear()
    h = 0
    while h < blocks:
        h = m.head_of(chain)
        seen.setdefault(h, now[0])
        now[0] += 0.25
    late = sorted(seen[i] - due[i] for i in seen if i > 2)
    return calls[0] / blocks, sum(late) / len(late), late[int(len(late) * 0.9)], len(seen)


def test_fewer_calls_and_not_later(m, monkeypatch):
    q = dict(m.HEAD_QUIET_SEC)
    a = simulate(m, monkeypatch, "polygon", {})
    b = simulate(m, monkeypatch, "polygon", q)
    print("前", a, "後", b)
    assert b[0] < a[0] * 0.65
    assert b[1] <= a[1] + 0.03 and b[2] <= a[2] + 0.03
    assert b[3] >= a[3] - 2                       # 飛ばしたブロックは増えない


def test_other_chains_unchanged_and_no_rest_after_jump(m, monkeypatch):
    t, got = [0.0], iter(["0x5", "0x6", "0x8", "0x9"])
    monkeypatch.setattr(m, "time", type("C", (), {"monotonic": staticmethod(lambda: t[0])}))
    monkeypatch.setattr(m, "rpc", lambda *a: next(got))
    m._HEADS.clear(), m._HEAD_NEW.clear()
    assert m.head_of("polygon") == 5
    t[0] = 0.2
    assert m.head_of("polygon") == 6              # 1 つ進んだ：ここから 0.9 秒休む
    t[0] = 1.0
    assert m.head_of("polygon") == 6
    t[0] = 1.2
    assert m.head_of("polygon") == 8              # 2 つ進んだ：遅れているので休まない
    t[0] = 1.4
    assert m.head_of("polygon") == 9
    assert "arbitrum" not in m.HEAD_QUIET_SEC and "base" not in m.HEAD_QUIET_SEC
