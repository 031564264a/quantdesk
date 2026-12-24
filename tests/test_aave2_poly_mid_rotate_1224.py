"""fb_liq_aave2_poly_3f4a：健全度 1.03 超〜1.1 の小口を、20 秒に 1 回の回で全員ではなく順番に読む（12-24、meta の P179）。
ネットワークなし。near 1,342 人（12-24 17:01 の成績表の数）。うち 1.03 以下 228 人・大口 30 人は仮の内訳。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "fb_liq_aave2_poly_3f4a"
ETH = 10 ** 18


def load():
    spec = importlib.util.spec_from_file_location(NAME + "_mid", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def setup(u, monkeypatch):
    users = ["0x" + f"{i + 1:040x}" for i in range(1342)]
    bu = 1500.0                                             # 基準通貨（ETH）のドル
    hf, debt = {}, {}
    for i, b in enumerate(users):
        hf[b] = int(1.01 * ETH) if i < 228 else int(1.06 * ETH)
        debt[b] = int((2000 if 228 <= i < 258 else 20) / bu * ETH)      # 258 人目までの 30 人は大口（2,000 ドル）
    batches, reads = [], {b: 0 for b in users}

    def fake_mc(calls, n=None, gas=None):
        n = n or u.MC_CHUNK
        batches.extend(range(0, len(calls), n))
        out = []
        for _to, data in calls:
            b = "0x" + bytes(data)[-20:].hex()
            reads[b] += 1
            out.append((True, b"".join(int(x).to_bytes(32, "big") for x in (0, debt[b], 0, 0, 0, hf[b]))))
        return out

    monkeypatch.setattr(u, "multicall", fake_mc)
    monkeypatch.setattr(u, "SEEDS", set())
    state = {"borrowers": {b: 1 for b in users}, "hf": {b: [debt[b], hf[b]] for b in users}, "unit": ETH, "base_usd": bu}
    return users, hf, batches, reads, state


def test_due_run_reads_fewer_batches(monkeypatch):
    u = load()
    assert (u.MID_PER_RUN, u.ACCT_CHUNK) == (240, 60)
    _users, _hf, batches, _reads, state = setup(u, monkeypatch)
    u.unhealthy(state)
    after, stats = len(batches), dict(state["read_stats"])
    monkeypatch.setattr(u, "MID_PER_RUN", 10 ** 9)          # 前の動き：near の全員
    batches.clear()
    state["rest_t"] = 0
    u.unhealthy(state)
    assert (len(batches), after) == (23, 9)                 # 1,342 人 → 228 + 30 + 240 = 498 人
    assert (stats["near"], stats["mid"], stats["mid_read"], stats["read_near"]) == (1342, 1084, 240, 498)


def test_very_near_and_big_every_due_run_and_mid_cycle(monkeypatch):
    u = load()
    users, _hf, _batches, reads, state = setup(u, monkeypatch)
    for _ in range(5):                                      # 20 秒に 1 回の回 5 回 ＝ 約 100 秒
        state["rest_t"] = 0
        u.unhealthy(state)
    assert all(reads[b] == 5 for b in users[:258])          # 1.03 以下と大口は毎回
    assert min(reads[b] for b in users[258:]) >= 1          # 小口 1,084 人は 5 回で一巡
    assert max(reads[b] for b in users[258:]) <= 2


def test_underwater_mid_is_still_reported_when_read(monkeypatch):
    u = load()
    users, hf, _batches, _reads, state = setup(u, monkeypatch)
    hf[users[300]] = int(0.98 * ETH)                        # 小口の 1 人が割れた（最初の 240 人の中）
    bad = u.unhealthy(state)
    assert [b for b, _d, _h in bad] == [users[300]]


def test_few_mid_people_are_all_read(monkeypatch):
    u = load()
    users, _hf, batches, _reads, state = setup(u, monkeypatch)
    for b in users[400:]:
        state["borrowers"].pop(b)
        state["hf"].pop(b)
    u.unhealthy(state)
    assert state["read_stats"]["read_near"] == 400 and "mid" not in state["read_stats"]
