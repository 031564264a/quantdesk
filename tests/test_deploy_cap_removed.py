"""12-19 23:35 オーナー指示：デプロイの 1 日 3 回の上限を無くす（費用の上限は残す）。残高の表示は本番のチェーンを全部見る。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def test_no_count_cap_but_usd_caps_stay():
    for rel in ("live/ai_live.py", "live/auto_release.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "MAX_DEPLOYS_PER_DAY = 0" in src and "if MAX_DEPLOYS_PER_DAY and today" in src, rel
        assert 'today["deploys"] >= MAX_DEPLOYS_PER_DAY' not in src.replace("if MAX_DEPLOYS_PER_DAY and today", "X"), rel
        assert "n_daily_loss_usd" in src, rel   # 1 日の費用の上限は残っている


def test_balances_cover_limits_chains_and_keep_last_value(monkeypatch, tmp_path):
    import yaml
    import live_now as ln
    lim = yaml.safe_load((ROOT / "live" / "limits.yaml").read_text(encoding="utf-8"))["max_gas_gwei"]
    assert set(lim) <= set(ln.NATIVE)
    ln.LAST_BAL.clear()
    ln.LAST_BAL.update({"polygon": {"native": 17.0, "usd": 1.5}})

    class R:
        def __init__(self, j): self._j = j
        def json(self): return self._j
    monkeypatch.setattr(ln.requests, "get", lambda *a, **k: R({"coins": {}}))

    def post(url, **k):
        if url.endswith("/polygon"):
            raise OSError("denied")
        if "/research/" in url:
            raise OSError("denied")
        return R({"result": hex(10 ** 15)})
    monkeypatch.setattr(ln.requests, "post", post)
    out = ln.balances()
    assert out["polygon"] == {"native": 17.0, "usd": 1.5, "stale": True}
    assert out["base"]["native"] == 0.001     # research が断られても paper で読めた
