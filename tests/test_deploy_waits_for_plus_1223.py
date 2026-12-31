"""12-23 オーナー決定：審査済みでも、試算のプラスか依頼が 1 回出るまで置かない。時刻が決まっている単位は先に置く。"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(tmp_path, monkeypatch, unit, board, ticket=None):
    s = importlib.util.spec_from_file_location("ail_plus", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    d = tmp_path / "bots" / unit / "live"
    d.mkdir(parents=True)
    (d / "live.yaml").write_text("x")
    sent = []
    for k, v in {"ROOT": tmp_path, "LEDGER": tmp_path / "led.json", "REG": tmp_path / "reg.json", "ready": lambda r: "k",
                 "load_limits": lambda: {}, "board": lambda: {unit: board}, "finish": lambda r: r, "native_usd": lambda c: 1000.0,
                 "gate": lambda u, b: (True, [], {"chains": ["base", "celo"], "src": ""}), "fees": lambda c, lim: (10 ** 9, 0, 10 ** 9),
                 "rpc": lambda c, meth, p: hex(10 ** 5) if meth == "eth_estimateGas" else hex(10 ** 18),
                 "send_tx": lambda c, *a: sent.append(c) or "0xh",
                 "wait_receipt": lambda c, h: {"status": "0x1", "contractAddress": "0x" + "22" * 20}}.items():
        monkeypatch.setattr(m, k, v)
    if ticket:
        monkeypatch.setattr(m, "no_ticket", ticket)
    rep = m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")["units"][unit]
    return m, sent, rep


@pytest.mark.parametrize("board", [{}, {"totals": {"positive": 9, "positive_verified": 0}, "latest": {"intents": None}},
                                   {"latest": {"intents": [{"chain": "base", "due_at": 1}, {"chain": "bsc"}]}}])
def test_no_plus_no_deploy_and_no_cost(tmp_path, monkeypatch, board):
    m, sent, rep = load(tmp_path, monkeypatch, "fb_x", board)
    assert sent == [] and all(v.startswith("plus_waiting") for v in rep.values()) and not m.REG.exists()


def test_deploys_at_first_plus_or_intent(tmp_path, monkeypatch):
    m, sent, rep = load(tmp_path, monkeypatch, "fb_x", {"latest": {"intents": [{"chain": "celo", "data": "0x"}]}})
    assert sent == ["celo"] and rep["base"].startswith("plus_waiting")      # 依頼が出たチェーンだけ
    assert list(json.loads(m.REG.read_text())["fb_x"]) == ["celo"]


def test_verified_plus_deploys(tmp_path, monkeypatch):
    assert load(tmp_path, monkeypatch, "fb_x", {"totals": {"positive_verified": 1}})[1] == ["base", "celo"]


@pytest.mark.parametrize("unit", ["fb_keeper_rain_poly", "fb_keeper_vlcvx_kick_eth", "fb_liq_midnight_eth", "fb_liq_aave2_avax"])
def test_timed_units_go_first_where_the_ticket_passes(tmp_path, monkeypatch, unit):
    """12-31 オーナー決定：先に置いてよい単位も、置くのは見込みの票が通ったチェーンだけ（票が読めないときは置かない）。票の中身は tests/test_ticket_gate_1231.py で見る。"""
    m, sent, rep = load(tmp_path / "a", monkeypatch, unit, {}, ticket=lambda u, c: None if c == "celo" else "見込みの票が無い")
    assert sent == ["celo"] and rep["base"] == "見込みの票が無い"
    assert load(tmp_path / "b", monkeypatch, unit, {}, ticket=lambda u, c: None)[1] == ["base", "celo"]
    m, sent, rep = load(tmp_path / "c", monkeypatch, unit, {})      # 票の道具が無い（読めない）
    assert sent == [] and all("票" in v for v in rep.values()) and not m.REG.exists()


def test_already_deployed_units_keep_sending():
    src = (ROOT / "live" / "ai_live.py").read_text(encoding="utf-8")
    assert src.count("plus_seen(") == 2      # 定義と deploy の中だけ。送る側（execute・gate）は見ない


def test_abra_is_placed_before_the_first_plus():
    """12-24 11:00 オーナー決定：fb_liq_abra_weth_arb だけは、試算のプラスが 0 回でも先に置く。ほかの審査済みの清算は今までどおり待つ。"""
    import live.ai_live as al
    none = {"totals": {"positive_verified": 0}, "latest": {}}
    assert al.plus_seen("fb_liq_abra_weth_arb", "arbitrum", none)
    assert not al.plus_seen("fb_liq_silo1_all_arb", "arbitrum", none)


def test_place_ahead_is_only_reviewed_units_and_keeps_the_rest_waiting():
    """12-24 14:00 オーナー指示「あなたが全て判断してデプロイして」：選んだ審査済みの単位だけ先に置く。未審査は入れない。
    12-26 オーナー指示「専用の入り口は本番でいいです」「本番にデプロイさせといて」で fb_liq_moonwell_early_base を足した（別の役の審査済み）。
    12-29 オーナー「はい」（値段の更新の直前から送る）で、その専用の契約 fb_liq_moonwell_timed_base を足した（別の役の審査を通ってから載る）。
    12-30 オーナー「利益が1ドルでも出るなら本番に出すことに優先してほしい」で、30 日の見込みが 1 ドル以上・審査済み・未設置の 3 つを足した。
    12-30 オーナー「現状で利益が出ない要因を…全て修正」で fb_liq_aave3_scroll を足した（契約が無いと 30 秒おきにしか動かない。置く費用は L1 の分だけで約 0.37 ドル）。
    01-01 見込みの票が通った fb_sweep_comet を足した（別の役の審査済み。取れるのは急落の日の最初の 1 秒で、依頼が出てから置くと間に合わない。Base だけ、約 0.02 ドル）。
    01-01 オーナー「本番出していいですよ」で、同じ契約の Arbitrum の分 fb_sweep_comet_arb を足した（見込みの票が通り、別の役の審査済み。約 0.07 ドル）。"""
    import json
    from pathlib import Path
    import live.ai_live as al
    none = {"totals": {"positive_verified": 0}, "latest": {}}
    reviewed = json.loads((Path(al.__file__).parent / "ai_reviewed.json").read_text(encoding="utf-8"))
    assert al.PLACE_AHEAD == {"fb_liq_revert_base", "fb_liq_revert_arb", "fb_liq_aave3_zksync", "fb_liq_venus_zksync", "fb_liq_aave3_xlayer",
                              "fb_liq_morpho_plume", "fb_liq_aave3_sei",
                              "fb_liq_moonwell_early_base", "fb_liq_moonwell_timed_base",
                              "fb_liq_fluid_poly", "fb_liq_rmm_gnosis", "fb_liq_mendi_linea",
                              "fb_liq_aave3_scroll", "fb_sweep_comet", "fb_sweep_comet_arb"} and all(u in reviewed for u in al.PLACE_AHEAD)
    assert al.plus_seen("fb_liq_revert_base", "base", none) and al.plus_seen("fb_liq_revert_arb", "arbitrum", none)
    assert al.plus_seen("fb_liq_rmm_gnosis", "gnosis", none) and not al.plus_seen("fb_keeper_mento_cdp_celo", "celo", none)

