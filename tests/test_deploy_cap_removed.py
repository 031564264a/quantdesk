"""12-19 23:35 オーナー指示：デプロイの 1 日 3 回の上限を無くす（費用の上限は残す）。残高の表示は本番のチェーンを全部見る。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def test_no_count_cap_and_no_deploy_cost_cap():
    for rel in ("live/ai_live.py", "live/auto_release.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "MAX_DEPLOYS_PER_DAY = 0" in src and "if MAX_DEPLOYS_PER_DAY and today" in src, rel
        assert 'today["deploys"] >= MAX_DEPLOYS_PER_DAY' not in src.replace("if MAX_DEPLOYS_PER_DAY and today", "X"), rel
        # 12-22 オーナー指示で、デプロイ費の上限と残高 1.5 倍を外した。代わりに、失敗した同じ契約はその日は出さない
        assert "cost * 1.5" not in src and "deploy_failed" in src, rel
    ai = (ROOT / "live/ai_live.py").read_text(encoding="utf-8")
    assert 'elif day_loss() + cost > limits.get("n_daily_loss_usd", 0)' in ai and 'return others_loss() + row["loss_usd"] - row.get("deploy_usd", 0.0)' in ai   # 送る取引の 1 日の上限は残る
    assert 'cost > limits.get("x_per_tx_usd", 0)' in ai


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
    assert out["polygon"] == {"native": 17.0, "usd": 1.5, "stale": 1}
    assert out["base"]["native"] == 0.001     # research が断られても paper で読めた


def test_holdings_partial_and_slow_cache_saved_stepwise(monkeypatch, tmp_path):
    """遅い調査が途中で止まっても、WETH と担保の行は out に入っていて、済んだ分の調査は保存されている。"""
    import json
    import live_now as ln
    monkeypatch.setattr(ln, "OUT", tmp_path / "live_now.json")
    monkeypatch.setattr(ln, "R", tmp_path)
    d = tmp_path / "live" / "bots" / "morpho_hold_base"
    d.mkdir(parents=True)
    (d / "ledger.json").write_text(json.dumps({"held": [{"collateral_token": "0xtok", "market": "0x" + "1" * 64,
                                                         "collateral_amount": "1000", "cost_usd": 3.0, "tx": "0xab"}]}))
    monkeypatch.setattr(ln, "_call", lambda ch, to, data: hex(5 * 10 ** 17) if data.startswith("0x70a08231") else (_ for _ in ()).throw(OSError("x")))
    monkeypatch.setattr(ln, "sell_quote", lambda *a: None)
    monkeypatch.setattr(ln, "token_info", lambda t: {"symbol": "sUSDX"})

    def boom(t):
        raise SystemExit   # 時間切れの代わり：ここでスレッドが止まる
    monkeypatch.setattr(ln, "vault_info", boom)
    part = {}
    try:
        ln.holdings(1500.0, part)
    except SystemExit:
        pass
    assert part["weth"] == 0.5 and part["held"][0]["cost_usd"] == 3.0
    saved = json.loads((tmp_path / "holdings_cache.json").read_text())
    assert saved["0xtok"]["info"] == {"symbol": "sUSDX"} and "vault" not in saved["0xtok"]


def test_ai_paper_fills_rows_from_scoreboard(monkeypatch, tmp_path):
    """12-20：本番に出した AI の単位の行（前は全部「—」）に paper の数字を出す。"""
    import json
    import live_now as ln
    monkeypatch.setattr(ln, "R", tmp_path)
    (tmp_path / "runner").mkdir()
    (tmp_path / "runner" / "scoreboard_ds.json").write_text(json.dumps({"board": {"fb_x": {
        "runs": 9, "last_ok": 123.5, "totals": {"opportunities": 5, "positive": 1, "positive_verified": 1, "errors": 3,
                              "fail_by_kind": {"sim_negative": 2}}, "latest": {"borrowers": 40, "watched_accounts": 7}}}}))
    got = ln.ai_paper({"fb_x": {"base": "0x1"}, "fb_missing": {"base": "0x2"}})
    assert got == {"fb_x": {"watching": 7, "candidates": 5, "sim_ok": 3, "sim_positive": 1, "errors": 3, "runs": 9, "updated": 123.5}}
