"""fb_liq_aave2_avax：重くない回は、借入 20 ドル以上の hot と、もう割れている人だけを読む（12-24、meta の P179）。
ネットワークなし。hot 411 人は 12-24 17:01 の成績表の数。うち 20 ドル以上 80 人・割れている小口 59 人は仮の内訳。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "fb_liq_aave2_avax"
UNIT8 = 10 ** 8


def load():
    spec = importlib.util.spec_from_file_location(NAME + "_hot", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def setup(u, monkeypatch):
    users = ["0x" + f"{i + 1:040x}" for i in range(1099)]
    debt, hf = {}, {}
    for i, b in enumerate(users):
        debt[b] = (100 if i < 80 else 3) * UNIT8
        hf[b] = int(0.9e18) if 80 <= i < 139 else int(1.05e18) if i < 411 else int(2e18)
    reads = {b: 0 for b in users}
    batches = []

    def fake_mc(calls, *a, **k):
        batches.extend(range(0, len(calls), u.MC_CHUNK))
        out = []
        for _to, data in calls:
            b = "0x" + bytes(data)[-20:].hex()
            reads[b] += 1
            out.append((True, b"".join(int(x).to_bytes(32, "big") for x in (0, debt[b], 0, 0, 0, hf[b]))))
        return out

    monkeypatch.setattr(u, "multicall", fake_mc)
    state = {"borrowers": {b: 1 for b in users}, "acct": {b: (debt[b], hf[b]) for b in users}, "unit": UNIT8, "heavy": False}
    return users, debt, hf, reads, batches, state


def test_light_run_reads_big_and_underwater_only(monkeypatch):
    u = load()
    assert u.HOT_OFTEN_USD == 20.0
    users, _d, _h, reads, batches, state = setup(u, monkeypatch)
    res = {}
    bad = u.unhealthy(state, res)
    assert (res["hot"], res["hot_read"], len(batches)) == (411, 139, 1)        # 前は 411 人＝まとめ読み 3 回
    assert all(reads[b] == 1 for b in users[:139]) and sum(reads.values()) == 139
    assert {b for b, _debt, _hf in bad} == set(users[80:139])                  # 割れている小口は、重くない回でも試す側に出る


def test_before_value_and_heavy_run_reads_all_hot(monkeypatch):
    u = load()
    users, _d, _h, reads, batches, state = setup(u, monkeypatch)
    monkeypatch.setattr(u, "HOT_OFTEN_USD", 0.0)                               # 前の動き
    u.unhealthy(state, {})
    assert len(batches) == 3 and sum(reads.values()) == 411
    monkeypatch.setattr(u, "HOT_OFTEN_USD", 20.0)
    for b in reads:
        reads[b] = 0
    state["heavy"] = True
    u.unhealthy(state, {})
    assert all(reads[b] == 1 for b in users[:411])                             # 重い回は hot の全員


def test_small_borrower_found_underwater_in_heavy_run_is_tried_next_light_run(monkeypatch):
    u = load()
    users, _d, hf, _reads, _batches, state = setup(u, monkeypatch)
    small = users[300]
    hf[small] = int(0.97e18)                                                   # 小口が割れた
    assert small not in {b for b, _x, _y in u.unhealthy(state, {})}            # 重くない回では読まない
    state["heavy"] = True
    u.unhealthy(state, {})
    state["heavy"] = False
    assert small in {b for b, _x, _y in u.unhealthy(state, {})}
