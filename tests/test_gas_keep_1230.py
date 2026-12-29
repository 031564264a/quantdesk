"""12-30：小口がガスを使い切らない決まり（live/ai_live.py の gas_keep）。
手取り 1 ドル未満の件が使ってよいのは、そのチェーンで見たいちばん多い残高の半分まで。1 ドル以上の件はいつも送る。入金で増えれば小口もまた送る。
残高・手取りが分からない時、控えが読めない・書けない時は止めない（ほかの守りが見る）。
いまは止めてある（GAS_KEEP_FRAC = 0）。下のテストは、入れた時（0.5）の動きを確かめる。"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("t_send_path_base_gk", ROOT / "tests" / "test_send_path_1224.py")
S = importlib.util.module_from_spec(_s)
_s.loader.exec_module(S)

E15 = 10 ** 15


def test_small_ones_may_use_only_half_of_the_highest_balance_seen():
    spec = importlib.util.spec_from_file_location("ail_gk", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.GAS_KEEP_FRAC == 0 and m.gas_keep("optimism", 2 * E15, 1 * E15, 0.03, {"optimism": [100 * E15, 1e9]}, 1e9) is None      # いまは止めてある
    m.GAS_KEEP_FRAC = 0.5
    seen, now = {}, 1e9
    assert m.gas_keep("optimism", 100 * E15, 1 * E15, 0.03, seen, now) is None and seen == {"optimism": [100 * E15, now]}      # 初めて見た残高が基準
    assert m.gas_keep("optimism", 52 * E15, 1 * E15, 0.03, seen, now + 60) is None                  # 残り 51 ≥ 50
    why = m.gas_keep("optimism", 50 * E15 + 5, 1 * E15, 0.03, seen, now + 120)                      # 残り 49 < 50：小口は送らない
    assert why and "小口は残高の半分まで" in why
    assert m.gas_keep("optimism", 50 * E15 + 5, 1 * E15, 1.0, seen, now + 120) is None              # 手取り 1 ドル以上はいつも送る
    assert m.gas_keep("optimism", 2 * E15, 1 * E15, 329.08, seen, now + 180) is None                # 最後の 1 回分でも大口は送る
    assert seen == {"optimism": [100 * E15, now]}                                                   # 減っても基準は変えない
    assert m.gas_keep("base", 9 * E15, 1 * E15, 0.02, seen, now) is None and seen["base"][0] == 9 * E15      # チェーンごとに別
    assert m.gas_keep("optimism", 300 * E15, 1 * E15, 0.03, seen, now + 240) is None and seen["optimism"] == [300 * E15, now + 240]      # 入金：基準が上がり、小口もまた送る
    assert m.gas_keep("optimism", 151 * E15, 2 * E15, 0.03, seen, now + 300)                        # 新しい基準の半分（150）を割る


def test_reference_balance_is_recounted_after_two_weeks_and_unknowns_never_block():
    spec = importlib.util.spec_from_file_location("ail_gk2", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.GAS_KEEP_FRAC = 0.5
    seen, now = {"polygon": [100 * E15, 1e9]}, 1e9
    assert m.gas_keep("polygon", 10 * E15, 1 * E15, 0.03, seen, now + m.GAS_KEEP_DAYS * 86400 - 1)           # まだ前の基準
    assert m.gas_keep("polygon", 10 * E15, 1 * E15, 0.03, seen, now + m.GAS_KEEP_DAYS * 86400 + 1) is None   # 14 日で数え直す（引き出した後に止まり続けない）
    assert seen["polygon"][0] == 10 * E15
    for bal, net in ((None, 0.03), (0, 0.03), (-5, 0.03), ("0x10", 0.03), (10 * E15, None)):        # 残高・手取りが分からない：止めない
        assert m.gas_keep("polygon", bal, 9 * E15, net, {"polygon": [100 * E15, now]}, now) is None
    for bad in ({"polygon": "x"}, {"polygon": []}, {"polygon": [None, None]}, {"polygon": ["a", 1]}):              # 控えの形が違う：今の残高を基準にする
        s2 = dict(bad)
        assert m.gas_keep("polygon", 10 * E15, 1 * E15, 0.03, s2, now) is None and s2["polygon"] == [10 * E15, now]
    m.GAS_KEEP_FRAC = 0
    assert m.gas_keep("polygon", 10 * E15, 9 * E15, 0.03, {"polygon": [100 * E15, now]}, now) is None        # 0 にすれば止まる


def test_while_off_a_small_intent_is_sent_even_below_the_reserve(tmp_path, monkeypatch):
    """止めてある今は、送り方は前と同じ：基準の半分を割る小口も送る。"""
    m, now, sent, _ = S._setup(tmp_path, monkeypatch)
    real = m.rpc
    monkeypatch.setattr(m, "rpc", lambda chain, method, params, timeout=15: hex(10 ** 9) if method == "eth_getBalance" else real(chain, method, params, timeout))
    (tmp_path / "live" / m.GAS_KEEP_FILE).write_text(json.dumps({"base": [10 ** 18, m.time.time()]}))
    r = S._run(m, now)
    S._wait(lambda: len(sent) == 1)
    assert "cx_a@base" not in r["skipped"]


def test_small_intent_is_skipped_when_it_would_eat_the_reserve_and_sent_after_a_deposit(tmp_path, monkeypatch):
    """送る道を通して確かめる：基準の半分を割る小口は送らない（理由を記録）。残高が戻れば、同じ依頼を送る。"""
    bal = {"v": 10 ** 9}                                       # 基準（10**18）の半分より下
    m, now, sent, _ = S._setup(tmp_path, monkeypatch)          # 受け取りは 1 USDC。ガス代を引くと 1 ドル未満＝小口
    monkeypatch.setattr(m, "GAS_KEEP_FRAC", 0.5)
    real = m.rpc
    monkeypatch.setattr(m, "rpc", lambda chain, method, params, timeout=15: hex(bal["v"]) if method == "eth_getBalance" else real(chain, method, params, timeout))
    path = tmp_path / "live" / m.GAS_KEEP_FILE
    path.write_text(json.dumps({"base": [10 ** 18, m.time.time()]}))
    r = S._run(m, now)
    assert not sent and "小口は残高の半分まで" in r["skipped"]["cx_a@base"]
    assert json.loads(path.read_text())["base"][0] == 10 ** 18                                    # 基準はそのまま
    bal["v"] = 10 ** 18                                        # 入金
    S._run(m, now + 1)
    S._wait(lambda: len(sent) == 1)


def test_keep_file_problems_never_block(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("ail_gk3", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    (tmp_path / "live").mkdir()
    path = tmp_path / "live" / m.GAS_KEEP_FILE
    assert m.gas_keep_check("base", 40 * E15, 1 * E15, 0.03) is None and not path.exists()                     # 止めてある間は控えも作らない
    monkeypatch.setattr(m, "GAS_KEEP_FRAC", 0.5)
    assert m.gas_keep_check("base", 100 * E15, 1 * E15, 0.03) is None and json.loads(path.read_text())["base"][0] == 100 * E15
    at = path.stat().st_mtime_ns
    assert m.gas_keep_check("base", 100 * E15, 1 * E15, 0.03) is None and path.stat().st_mtime_ns == at       # 変わらなければ書かない
    assert "小口" in m.gas_keep_check("base", 40 * E15, 1 * E15, 0.03)
    path.write_text("{ こわれた")
    assert m.gas_keep_check("base", 40 * E15, 1 * E15, 0.03) is None                                          # 読めなければ今の残高が基準
    path.write_text("[1, 2]")
    assert m.gas_keep_check("base", 40 * E15, 1 * E15, 0.03) is None
    monkeypatch.setattr(m, "jsave_atomic", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    path.unlink()
    assert m.gas_keep_check("base", 40 * E15, 1 * E15, 0.03) is None                                          # 書けなくても止めない
