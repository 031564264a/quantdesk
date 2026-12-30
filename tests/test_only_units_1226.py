"""12-26：1 本だけ残して止める仕組み（live/only_units.txt と deploy/stopped.txt）。"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_both_readers_agree(tmp_path, monkeypatch):
    from live import ai_live as a
    r = _load("runner_only_1226", "runner/runner.py")
    (tmp_path / "live").mkdir()
    monkeypatch.setattr(r, "BOTS", tmp_path / "bots")
    monkeypatch.setattr(a, "ROOT", tmp_path)
    assert r.only_units() == a.only_units() == frozenset()          # 無ければ全部動く
    f = tmp_path / "live" / "only_units.txt"
    f.write_text("# 説明\n\nfb_a  # 理由\n fb_b\n", encoding="utf-8")
    assert r.only_units() == a.only_units() == {"fb_a", "fb_b"}


def test_paper_mark_runs_but_never_sends(tmp_path, monkeypatch):
    """12-29：「paper:名前」は runner と画面だけが見る。送る係は、デプロイも送信もしない。全部が paper: でも「空＝全部」にならない。"""
    from live import ai_live as a
    r, lv = _load("runner_only_1229", "runner/runner.py"), _load("live_now_1229", "tools/live_now.py")
    (tmp_path / "live").mkdir()
    monkeypatch.setattr(r, "BOTS", tmp_path / "bots")
    monkeypatch.setattr(a, "ROOT", tmp_path)
    monkeypatch.setattr(lv, "R", tmp_path)
    f = tmp_path / "live" / "only_units.txt"
    f.write_text("fb_a\npaper:fb_b   # 試算だけ\n", encoding="utf-8")
    assert r.only_units() == {"fb_a", "fb_b"} == set(lv.only_units()) and a.only_units() == {"fb_a"}
    f.write_text("paper:fb_b\n", encoding="utf-8")
    assert r.only_units() == {"fb_b"} and a.only_units() and "fb_b" not in a.only_units() and not any(n.startswith("fb_") for n in a.only_units())


def test_live_units_are_reviewed_and_run_apart_from_moonwell():
    """12-30 オーナー「利益が1ドルでも出るなら本番に出すことに優先してほしい」：送る単位は全部審査済みで、Moonwell のほかは別のプロセス。
    12-29 に試算だけへ戻した Folio も、届くまで 2 秒の前提で 1 ドル以上なので本番に入れた。"""
    from live import ai_live as a
    if not (ROOT / "live" / "only_units.txt").exists():
        return
    reviewed = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    cfg = json.loads((ROOT / "runner/fast_split.json").read_text(encoding="utf-8"))
    live = a.only_units()
    assert "fb_auction_folio_base" in live and all(u in reviewed for u in live - a.EV_UNITS)      # Moonwell の 1 本は、審査の一覧でなく試算のプラスで通っている
    assert live - a.EV_UNITS <= set(cfg["units2"]) and not a.EV_UNITS & set(cfg["units2"])
    assert "scroll" in a.L1_ORACLE and {"fb_liq_aave3_scroll", "fb_liq_morphopre_base", "fb_liq_qidao_base"} <= live      # Scroll は、送る直前の計算に L1 の費用が入ったので本番に


def test_kept_unit_still_has_everything_it_needs():
    f = ROOT / "live" / "only_units.txt"
    if not f.exists():
        return
    for n in {ln.split("#")[0].strip().removeprefix("paper:") for ln in f.read_text(encoding="utf-8").splitlines()} - {""}:
        assert (ROOT / "bots" / n / "unit.py").exists() and not (ROOT / "bots" / n / "DISABLED").exists()
    names = {ln.split()[0] for ln in (ROOT / "deploy/stopped.txt").read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")}
    # 残す単位に要るもの：動かす係・成績を写す係・送る係・中継・同期・通知
    assert not names & {"qd-runner-fast.service", "qd-runner-ds.service", "qd-ai-exec.service", "qd-relay.service", "qd-sync.timer", "qd-notify.service"}
    if set(json.loads((ROOT / "runner/fast_split.json").read_text(encoding="utf-8")).get("units2", [])) & {ln.split("#")[0].strip().removeprefix("paper:") for ln in f.read_text(encoding="utf-8").splitlines()}:
        assert "qd-runner-fast2.service" not in names      # 12-29：別のプロセスで動かす単位があるなら、そのプロセスも止めない


def test_runner_restarts_when_the_file_is_newer_than_the_process():
    """12-26：コミットの後・取り込みの前に起動した runner は、コミットの時刻だけでは古いと分からなかった。"""
    sh = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")
    i = sh.index("ct=$($U git log -1 --format=%ct -- runner ")
    assert i < sh.index("stat -c %Y runner/runner.py") < sh.index("st=$(started_at qd-runner)")
    assert '"only": sorted(pick)' in (ROOT / "runner/runner.py").read_text(encoding="utf-8")


def test_dashboard_does_not_show_stopped_bots_as_online():
    """12-26 オーナー「ダッシュボードではオンラインですが」：時刻の無い行を全部緑にしていた。止めた bot は「停止中」と出す。"""
    for p in ("index.html", "docs/index.html"):
        h = (ROOT / p).read_text(encoding="utf-8")
        # 12-31：「動いている」に出すのは state が live の bot だけ。止めた bot は、閉じた「停止中」の中（state は tests/test_dashboard_1231.py）
        assert '<details class="fold" id="f-off"><summary>停止中 ' in h and 'const live = of("live")' in h and '["off", "off"]' in h
    t = (ROOT / "tools/live_now.py").read_text(encoding="utf-8")
    assert '"only": only_units()' in t and '"updated": v.get("last_ok")' in t
