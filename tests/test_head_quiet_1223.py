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
    assert m.head_of("polygon") == 6              # 1 つ進んだ：ここから 1.25 秒休む（12-30：0.9 → 1.25。ブロックの間隔は 95% が 1.41〜1.60 秒）
    t[0] = 1.4
    assert m.head_of("polygon") == 6
    t[0] = 1.5
    assert m.head_of("polygon") == 8              # 2 つ進んだ：遅れているので休まない
    t[0] = 1.6
    assert m.head_of("polygon") == 9
    assert "arbitrum" not in m.HEAD_QUIET_SEC and "base" not in m.HEAD_QUIET_SEC


def test_asks_often_only_when_the_next_block_is_due(m, monkeypatch):
    """12-30：来るころ（1.25 秒後から）だけ 0.04 秒おきに聞く。気づくのが 0.1 秒早くなり、1 ブロックの問い合わせは増えない。"""
    rnd, now, calls, seen = random.Random(3), [1000.0], [0], {}
    due = [1000.0]
    for _ in range(3000):
        due.append(due[-1] + rnd.uniform(1.41, 1.60))

    class Clock:
        @staticmethod
        def monotonic():
            return now[0]

        @staticmethod
        def time():
            return now[0]

    def rpc(c, method, params):
        calls[0] += 1
        now[0] += 0.02
        return hex(sum(1 for d in due[seen.get("i", 0):seen.get("i", 0) + 8] if d <= now[0]) + seen.get("i", 0) - 1)
    monkeypatch.setattr(m, "time", Clock)
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "live_twin", lambda n: False)
    m.TAG.v = "latest"
    c = m.Chain("polygon", dict(m.CHAINS["polygon"]), {}, {}, None, None)
    c.watch = ["0x1"]
    late, h = [], None
    while (h or 0) < 1500:
        n = m.head_of("polygon")
        if h is not None and n > h:
            late.append(now[0] - due[n])
        h = n
        seen["i"] = max(0, n - 2)
        now[0] += c.poll_sec()
    late.sort()
    assert sum(late) / len(late) < 0.06 and late[int(len(late) * 0.95)] < 0.1 and calls[0] / 1500 < 7


def test_late_look_estimates_when_the_block_came(m, monkeypatch):
    """試算で見に来るのが遅れたとき：ブロックの間隔から届いた時刻を見積もるので、次のブロックで休みすぎない。"""
    t, got = [100.0], iter(["0x5", "0x6", "0x7", "0x8"])
    monkeypatch.setattr(m, "time", type("C", (), {"monotonic": staticmethod(lambda: t[0])}))
    monkeypatch.setattr(m, "rpc", lambda *a: next(got))
    m._HEADS.clear(), m._HEAD_NEW.clear()
    assert m.head_of("polygon") == 5
    t[0] = 101.0
    assert m.head_of("polygon") == 6 and m._HEAD_NEW["polygon"] == 101.0
    t[0] = 103.2                                  # 102.5 に届いたはずのブロックを、0.7 秒遅れて見た
    assert m.head_of("polygon") == 7 and abs(m._HEAD_NEW["polygon"] - 102.5) < 1e-6
    t[0] = 104.0                                  # 102.5 ＋ 1.25 秒を過ぎたので、もう聞く（遅れて見た時刻から数えると 104.45 まで休んでいた）
    assert m.head_of("polygon") == 8


def test_a_door_that_lags_does_not_turn_the_number_back(m, monkeypatch):
    """12-30：遅れた口が 1 つ前の番号を答えると、次に正しい番号を聞いたとき「新しいブロック」と数えてまた 1.25 秒休み、本当の次のブロックに気づくのが遅れていた。"""
    t, got = [100.0], iter(["0x64", "0x65", "0x64", "0x65", "0x66", "0x1e", "0x1f"])
    monkeypatch.setattr(m, "time", type("C", (), {"monotonic": staticmethod(lambda: t[0])}))
    monkeypatch.setattr(m, "rpc", lambda *a: next(got))
    m._HEADS.clear(), m._HEAD_NEW.clear()
    seen = []
    for x in (100.0, 101.0, 102.3, 102.4, 102.5):
        t[0] = x
        seen.append(m.head_of("polygon"))
    assert seen == [100, 101, 101, 101, 102]      # 前は 100・101・100・101（ここでまた 103.65 まで休む）・101
    t[0] = 104.0
    assert m.head_of("polygon") == 30             # 大きく戻ったときは受け入れる（まちがって大きい番号を返した口のせいで、止まったままにならないように）
