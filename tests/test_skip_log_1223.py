"""送らなかった理由の記録：1 つの単位が待ち続けても、ほかの単位の理由が消えない。"""
from live import ai_live as m


def test_one_noisy_unit_does_not_push_out_the_others(tmp_path, monkeypatch):
    monkeypatch.setitem(m._SKIP_LOG, "rows", None)
    out = tmp_path / "x.json"

    def note(unit, run, why):
        r = {"updated": "t", "skipped": {f"{unit}@base": why}}
        m.note_skips(r, {unit: {"last_ok": run, "latest": {"intents": [{"chain": "base", "why": "w"}]}}}, out)
        return r["last_skips"]
    note("quiet", 1, "利益なし")
    for i in range(100):
        rows = note("noisy", 10 + i, "時刻を待っている")
    assert [r["why"] for r in rows if r["unit"] == "quiet@base"] == ["利益なし"]
    noisy = [r["run"] for r in rows if r["unit"] == "noisy@base"]
    assert noisy == list(range(110 - m.SKIPS_PER_UNIT, 110))               # 新しい方を、古い順に
    for u in range(300):
        rows = note(f"u{u}", 1, "x")
    assert len(rows) == m.SKIPS_MAX and rows[-1]["unit"] == "u299@base"
