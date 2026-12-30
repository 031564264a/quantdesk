"""12-31 オーナー決定「はい、変えていいです」：前の指示の「数を出す」「全チェーンに当てる」「審査待ちを審査する」「審査が通れば利益が出ていなくても置く」は、
利益の見込みを測って条件を通った bot だけに当てる。ここは 4 つ目（live/ai_live.py の deploy と no_ticket）のテスト。
変わらないもの：いま動いている単位、試算でプラスが出た単位を置くこと（12-16 決定 A・12-22）、もう置いた契約の送信。"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_ai_live import GOOD  # noqa: E402
from test_prospect_gate_1230 import REV, good  # noqa: E402

CTR = "0x" + "22" * 20
PLUS = {"totals": {"positive_verified": 1}}


@pytest.fixture
def m(tmp_path, monkeypatch):
    s = importlib.util.spec_from_file_location("ail_ticket", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    for k, v in {"ROOT": tmp_path, "SWITCH": tmp_path / "AUTO_RELEASE", "KILL": tmp_path / "KILL", "KMS_ENV": tmp_path / "env", "REG": tmp_path / "reg.json",
                 "LEDGER": tmp_path / "led.json", "OUT": tmp_path / "out.json"}.items():
        monkeypatch.setattr(m, k, v)
    monkeypatch.setattr(m, "finish", lambda r, *a, **k: r)            # 本物の wiki/status/ai_live.json に書かない
    monkeypatch.setattr(m, "native_usd", lambda chain: 2000.0)        # 値段を外のサイトに聞きに行かない
    (tmp_path / "live").mkdir()
    (tmp_path / "agents").mkdir()
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 0.5\nn_daily_loss_usd: 2\nmax_gas_gwei: {base: 0.5}\n")
    (tmp_path / "env").write_text("KMS_KEY_ID=k\n")
    (tmp_path / "AUTO_RELEASE").write_text("")
    (tmp_path / "agents" / "running_baseline.txt").write_text("# 説明\nfb_runs base   # 動いている\npaper:fb_only_paper\n", encoding="utf8")
    (tmp_path / "agents" / "prospect_grandfathered.txt").write_text("# 説明\nfb_runs\nfb_only_paper\nfb_old\n", encoding="utf8")
    for u in ("fb_runs", "fb_only_paper", "fb_old", "fb_new"):
        d = tmp_path / "bots" / u / "live"
        d.mkdir(parents=True)
        (d / "Contract.sol").write_text(GOOD)
        (d / "live.yaml").write_text("guarantor: flashloan_revert\nentry: liquidate\nchains: [base]\nargs_base: [0x" + "11" * 20 + "]\n")
    return m


def ticket(m, unit, **kw):
    (m.ROOT / "bots" / unit / "prospect.json").write_text(json.dumps(good(**{"chain": "base", **kw})), encoding="utf8")


def test_only_the_running_units_pass_without_a_ticket(m):
    assert m.no_ticket("fb_runs", "base") is None and "prospect.json）が無い" in m.no_ticket("fb_runs", "polygon")      # 一覧に書いたチェーンだけ
    for u in ("fb_old", "fb_new", "fb_only_paper"):      # 前からある単位・新しい単位・試算だけで動かしている単位
        assert "prospect.json）が無い" in m.no_ticket(u, "base"), u


def test_a_unit_passes_only_with_a_ticket_that_says_build(m):
    ticket(m, "fb_new")
    assert m.no_ticket("fb_new", "base") is None and "に polygon が無い" in m.no_ticket("fb_new", "polygon")
    ticket(m, "fb_new", chain="avalanche,base", our_delay_sec=9.0)
    assert m.no_ticket("fb_new", "base") is None and m.no_ticket("fb_new", "polygon")
    ticket(m, "fb_new", measured_at="2026-12-01")                                   # 日付の古さは、作る前と審査の前に見る（置くときは見ない）
    assert m.no_ticket("fb_new", "base") is None
    ticket(m, "fb_new", catchable_usd=151.0, unseen_usd=1.0)                        # 最大の日を除くと月 1.03 ドル：新しい単位の線（30）に届かない
    assert "線 30 ドル" in m.no_ticket("fb_new", "base")
    ticket(m, "fb_old", catchable_usd=151.0, unseen_usd=1.0)                        # 前からある単位を戻す線（月 1 ドル）には届く
    assert m.no_ticket("fb_old", "base") is None
    ticket(m, "fb_new", decision="watch", revisit=REV)
    assert "build の単位だけ" in m.no_ticket("fb_new", "base")
    for broken in ("{", "[]", "null", '{"decision": "build"}'):
        (m.ROOT / "bots" / "fb_new" / "prospect.json").write_text(broken)
        assert m.no_ticket("fb_new", "base").startswith("票が無いか通らない"), broken
    (m.ROOT / "agents" / "running_baseline.txt").unlink()                           # 一覧が読めないときは、だれも先には置かない（次の回にまた見る）
    assert "確かめられない" in m.no_ticket("fb_runs", "base")


def go(m, monkeypatch, plus):
    """4 つの単位（どれも審査済み）を deploy に通し、見込みの票で止まった単位と、契約を置く計算まで進んだ単位を返す。"""
    units = ("fb_runs", "fb_only_paper", "fb_old", "fb_new")
    monkeypatch.setattr(m, "_reviewed", lambda: {u: "確かめた" for u in units})
    monkeypatch.setattr(m, "changed_after_review", lambda u, s: False)
    monkeypatch.setattr(m, "PLACE_AHEAD", set(units))
    monkeypatch.setattr(m, "only_units", lambda: frozenset(units))
    monkeypatch.setattr(m, "board", lambda: {u: PLUS if plus else {} for u in units})

    def stop(*a, **k):
        raise RuntimeError("ここで止める")
    monkeypatch.setattr(m, "rpc", stop)
    r = m.deploy(compile_fn=lambda s, n="Contract": ("6000", []), signer_cls=lambda k: object())["units"]
    assert set(r) == set(units) and all(set(v) == {"base"} for v in r.values())
    return {u for u, v in r.items() if "票が" in v["base"]}, {u for u, v in r.items() if "ここで止める" in v["base"]}


def test_nothing_is_placed_ahead_without_a_ticket(m, monkeypatch):
    """「先に置いてよい」単位でも、試算のプラスがまだ無ければ、票が通るまで置かない。"""
    assert go(m, monkeypatch, plus=False) == ({"fb_only_paper", "fb_old", "fb_new"}, {"fb_runs"})
    ticket(m, "fb_new")
    assert go(m, monkeypatch, plus=False) == ({"fb_only_paper", "fb_old"}, {"fb_runs", "fb_new"})


def test_a_unit_that_showed_a_profit_is_placed_as_before(m, monkeypatch):
    """12-16 の決定 A「paper でプラスなら…そのまま本番に出す」と 12-22「利益が出た時点で本番デプロイして」は、12-31 の返事では変えていない。"""
    held, went = go(m, monkeypatch, plus=True)
    assert not held and went == {"fb_runs", "fb_only_paper", "fb_old", "fb_new"}


def test_sending_does_not_look_at_the_ticket(m, monkeypatch):
    """もう置いた契約の送信は変えない：票の道具が壊れていても、一覧が無くても、送る前の確認まで進む。"""
    units = ("fb_runs", "fb_old")
    monkeypatch.setattr(m, "no_ticket", lambda *a: 1 / 0)
    monkeypatch.setattr(m, "_reviewed", lambda: {u: "確かめた" for u in units})
    monkeypatch.setattr(m, "changed_after_review", lambda u, s: False)
    monkeypatch.setattr(m, "board", lambda: {u: dict(PLUS, last_ok=990.0, latest={"intents": [{"chain": "base", "data": m.selector_of(GOOD, "liquidate") + "00" * 96, "why": "純益 1.0 ドル"}]}) for u in units})
    asked = []
    monkeypatch.setattr(m, "rpc", lambda chain, method, params, timeout=15: asked.append(method) or 1 / 0)
    m.REG.write_text(json.dumps({u: {"base": CTR} for u in units}))
    r = m.execute(signer_cls=lambda k: object(), now=1000.0)
    assert {k.split("@")[0] for k in r["skipped"]} == set(units) and "eth_call" in asked and not any("票" in str(v) or "gate" in str(v) for v in r["skipped"].values())


def test_a_shared_unit_is_not_attached_without_a_ticket(m, monkeypatch):
    """12-24 の「審査が通ったら、paper で利益が出なくてもデプロイ」は、票が通った単位だけに当てる。プラスが出ていれば、票が無くてもつなぐ。"""
    d = m.ROOT / "bots" / "fb_new"
    (d / "live" / "Contract.sol").unlink()
    (d / "live" / "live.yaml").write_text("guarantor: atomic_revert\nentry: run\nshared: executor\nchains: [base]\n")
    (d / "unit.py").write_text("# u\n")
    (m.ROOT / "live" / "shared").mkdir()
    src = (ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf8")
    (m.ROOT / "live" / "shared" / "Executor.sol").write_text(src, encoding="utf8", newline="\n")
    import hashlib
    monkeypatch.setattr(m, "_reviewed", lambda: {"fb_new": "確かめた", m.SHARED_KEY: "確かめた sha256:" + hashlib.sha256(src.encode()).hexdigest()})
    monkeypatch.setattr(m, "changed_after_review", lambda u, s: False)
    monkeypatch.setattr(m, "SHARED_REG", m.ROOT / "shared.json")
    m.SHARED_REG.write_text(json.dumps({"base": CTR}))
    plus = {}
    monkeypatch.setattr(m, "board", lambda: plus)
    put = lambda: m.deploy(compile_fn=lambda s, n="Contract": ("6000", []), signer_cls=lambda k: object())["units"]["fb_new"]["base"]  # noqa: E731
    reg = lambda: json.loads(m.REG.read_text() if m.REG.exists() else "{}").get("fb_new")  # noqa: E731
    assert "票が" in put() and not reg()
    ticket(m, "fb_new")
    assert "費用 0" in put() and reg() == {"base": CTR}
    m.REG.unlink()
    (d / "prospect.json").unlink()
    plus["fb_new"] = PLUS
    assert "費用 0" in put() and reg() == {"base": CTR}


def test_the_running_list_names_every_chain_the_units_use():
    """本物の一覧で：いま送る単位（と、直前から送る専用の契約）は、live.yaml のどのチェーンでも票の関門で止まらない（後ろに書くチェーンの抜け・書き間違いを見つける）。"""
    s = importlib.util.spec_from_file_location("ail_ticket_real", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    pick = m.only_units() | {c["contract"] for c in m.moon_timed.MOON_TIMED.values()}
    pairs = [(u, c) for u in sorted(pick) for c in m.load_yaml_flat(ROOT / "bots" / u / "live" / "live.yaml")["chains"]]
    assert pairs and [(u, c, why) for u, c in pairs for why in [m.no_ticket(u, c)] if why] == []
    for u in ("fb_arb_ussd_par_sonic", "fb_lp_kitten_hyperevm"):      # 試算だけの 2 本は、一覧にあっても「動いている単位」には数えない
        if not (ROOT / "bots" / u / "prospect.json").exists():
            assert m.no_ticket(u, "sonic") and m.no_ticket(u, "hyperevm"), u
