"""Avalanche の Aave v2 の 3 単位（tri・curve・aave2v3）：順番読みを 1 回 600 人 → 200 人に減らす（12-24、meta の P179）。
ネットワークなし。借り手 1,060 人・hot 67 人（12-24 17:01 の成績表の数）で、重い回の口座の読み（multicall の回数）を数える。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ("fb_liq_aave2_tri_avax", "fb_liq_aave2_curve_avax", "fb_liq_aave2v3_avax")


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_sweep", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def setup(u, monkeypatch, n=1060, hot=67):
    users = ["0x" + f"{i + 1:040x}" for i in range(n)]
    hf = {b: (1.05 if i < hot else 2.0) for i, b in enumerate(users)}
    parts = []

    def fake_part(part, block):
        parts.append(len(part))
        out = []
        for _to, data in part:
            b = "0x" + bytes(data)[-20:].hex()
            out.append((True, b"".join(int(x).to_bytes(32, "big") for x in (0, 100 * 10 ** 8, 0, 0, 0, int(hf[b] * 1e18)))))
        return out

    monkeypatch.setattr(u, "_mc_part", fake_part)
    state = {"borrowers": {b: 1 for b in users}, "acct": {b: (100.0, hf[b]) for b in users}, "unit": 10 ** 8, "heavy": True}
    return users, hf, parts, state


@pytest.mark.parametrize("name", UNITS)
def test_heavy_run_reads_three_batches_not_seven(name, monkeypatch):
    u = load(name)
    assert u.SWEEP_CHUNKS == 2 and u.MC_CHUNK == 100
    _users, _hf, parts, state = setup(u, monkeypatch)
    state["sweep_at"] = 400                            # 順番読みが hot の 67 人と重ならない所から（どちらも同じ所から数える）
    u.unhealthy(state, {"errors": 0})
    after = len(parts)
    monkeypatch.setattr(u, "SWEEP_CHUNKS", 6)          # 前の値
    parts.clear()
    state["sweep_at"] = 400
    u.unhealthy(state, {"errors": 0})
    assert (len(parts), after) == (7, 3)


@pytest.mark.parametrize("name", UNITS)
def test_everyone_is_still_read_within_six_heavy_runs_and_hot_every_run(name, monkeypatch):
    u = load(name)
    users, hf, parts, state = setup(u, monkeypatch)
    seen_reads = {b: 0 for b in users}

    def fake_part(part, block):
        out = []
        for _to, data in part:
            b = "0x" + bytes(data)[-20:].hex()
            seen_reads[b] += 1
            out.append((True, b"".join(int(x).to_bytes(32, "big") for x in (0, 100 * 10 ** 8, 0, 0, 0, int(hf[b] * 1e18)))))
        return out

    monkeypatch.setattr(u, "_mc_part", fake_part)
    for _ in range(6):                                  # 20 秒に 1 回の重い回 6 回 ＝ 約 2 分
        u.unhealthy(state, {"errors": 0})
    assert min(seen_reads.values()) >= 1                # 1,060 人の全員が一巡している
    assert all(seen_reads[b] >= 6 for b in users[:67])  # 割れそうな人は毎回


@pytest.mark.parametrize("name", UNITS)
def test_unread_borrower_goes_first_and_underwater_is_reported(name, monkeypatch):
    u = load(name)
    users, hf, _parts, state = setup(u, monkeypatch)
    new = "0x" + "ab" * 20
    hf[new] = 0.97
    state["borrowers"][new] = 5
    bad = u.unhealthy(state, {"errors": 0})
    assert [b for b, _d, _h in bad] == [new]
