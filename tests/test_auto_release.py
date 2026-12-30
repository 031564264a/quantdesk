"""12-16 19:20：本番への自動展開（オーナーのスイッチ・limits・残高・1 日の上限を守るか）。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(tmp, monkeypatch):
    s = importlib.util.spec_from_file_location("ar", ROOT / "live" / "auto_release.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.SWITCH, m.KILL, m.ENV = tmp / "AUTO_RELEASE", tmp / "KILL", tmp / "liq.env"
    m.STATE, m.OUT = tmp / "state.json", tmp / "out.json"
    m.markets = lambda: ["arbitrum", "base", "ink", "polygon"]
    m.resting = lambda: set()       # 12-30：休ませる市場の表は test_auto_release_markets.py で見る
    m.no_ticket = lambda x: None    # 12-31：見込みの票の関門は test_auto_release_markets.py で見る
    m.SPLIT_MARKETS = ()            # 12-30：許可ごとに 1 本だけ置く市場は test_interest_and_split_1223.py で見る
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: None)
    m.ENV.write_text("KMS_KEY_ID=abc\nCONTRACT_BASE=0x" + "1" * 40 + "\n")
    return m


def test_nothing_without_owner_switch(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    calls = []
    r = m.main(deploy=lambda *a: calls.append(a) or (0, ""))
    assert not calls and r["switch"] is False


def test_respects_limits_balance_and_writes_env(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    def deploy(market, key, send):
        bal = {"arbitrum": 3.0}.get(market, 0.001)
        if not send:
            return 0, f"{market}: owner 0x 残高 ${bal:.4f} / ガス 1 / maxFee 0.1 gwei / 上限の費用 $0.0100\n"
        return 0, "送信: 0xabc\nstatus 0x1 契約のアドレス: 0x" + "2" * 40 + "\n"
    r = m.main(deploy=deploy, morpho=lambda *a: None)
    assert r["markets"]["base"] == "live"                         # 既にある
    assert r["markets"]["ink"].startswith(("limits_missing", "deposit_needed"))   # limits.yaml に無いか残高が無ければ出さない
    assert r["markets"]["polygon"].startswith("deposit_needed")  # 残高不足は飛ばす
    assert r["markets"]["arbitrum"].startswith("deployed")
    assert "CONTRACT_ARBITRUM=0x" + "2" * 40 in m.ENV.read_text()


def test_no_deploy_cost_cap_but_failed_deploy_is_not_repeated(tmp_path, monkeypatch):
    """12-22 オーナー指示でデプロイ費の上限なし。失敗した市場は、同期のたびに出し直さない（残高を使い切るため）。"""
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    sent = []

    def deploy(market, key, send):
        if not send:
            return 0, f"{market}: owner 0x 残高 $3.1000 / ガス 1 / maxFee 0.1 gwei / 上限の費用 $3.0000\n"
        sent.append(market)
        return (1, "status 0x0\n") if market == "ink" else (0, "status 0x1 契約のアドレス: 0x" + "2" * 40 + "\n")
    for _ in range(3):
        r = m.main(deploy=deploy, morpho=lambda *a: None)
    assert sent.count("arbitrum") == 1 and sent.count("ink") == 1 and "polygon" in sent
    assert r["markets"]["ink"].startswith("deploy_failed")


def test_kill_switch_stops(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    m.KILL.write_text("")
    calls = []
    m.main(deploy=lambda *a: calls.append(a) or (0, ""))
    assert not calls


def test_morpho_redeploy_when_outdated(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    m.MORPHO_ENV = tmp_path / "morpho.env"
    m.MORPHO_ENV.write_text("KMS_KEY_ID=abc\nCONTRACT_BASE=0x" + "3" * 40 + "\n")
    today = {"deploys": 0, "spent_est_usd": 0.0}
    rep = {"deployed": []}
    lim = {"max_gas_gwei": {"base": 0.5}, "n_daily_loss_usd": 2}
    want = __import__("json").loads((m.MORPHO_DIR / "MorphoLiquidator.json").read_text())["deployedBytecode"].lower()
    want = want if want.startswith("0x") else "0x" + want
    assert m.morpho_redeploy(rep, today, lim, deploy=lambda k, s: 1 / 0, code=lambda c, a: want) is False and rep["morpho"].startswith("latest")

    def deploy(key, send):
        if not send:
            return 0, "base: owner 0x 残高 $1.0000 / ガス 1 / maxFee 0.1 gwei / 上限の費用 $0.0100\n"
        return 0, "status 0x1 契約のアドレス: 0x" + "4" * 40 + "\n"
    # 空の返事（読めなかった）では出さない。中身が違う（古い版）ときだけ入れ直す
    assert m.morpho_redeploy(rep, today, lim, deploy=lambda k, s: 1 / 0, code=lambda c, a: "0x") is False and rep["morpho"].startswith("code_unreadable")
    assert m.morpho_redeploy(rep, today, lim, deploy=deploy, code=lambda c, a: "0xaaaa") is True
    t = m.MORPHO_ENV.read_text()
    assert "CONTRACT_BASE=0x" + "4" * 40 in t and t.count("CONTRACT_BASE=") == 1 and "KMS_KEY_ID=abc" in t
