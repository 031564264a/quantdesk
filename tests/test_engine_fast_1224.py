"""12-24：巡回エンジン。起こし方・見張りの刻み・回る頻度の調整（遠い単位は間隔を空ける）・警報（急落の間は誰も空けない、paper は待つ）。
送る条件・送る前の守りには触れない（runner は依頼ファイルを書くだけ）。"""
import importlib.util
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _m(name="runner_engine_1224"):
    s = importlib.util.spec_from_file_location(name, ROOT / "runner" / "runner.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


class Mod:
    pass


def _sb(runs=5000, **totals):
    return {"fast_runs": runs, "totals": totals, "latest": {}}


def test_head_wait_listens_finely_only_right_before_the_block():
    m = _m()
    assert m.head_wait(None, 0) == m.HEAD_POLL_SEC and m.head_wait(0.25, 0) == m.HEAD_MIN_SEC      # 前と同じ
    assert abs(m.head_wait(2.0, 0.0) - 1.8) < 1e-9                                                    # 来そうな時刻の 90% までは聞かない
    assert m.head_wait(2.0, 1.85) == m.HEAD_NEAR_SEC and m.head_wait(2.0, 2.25) == m.HEAD_NEAR_SEC    # そこから 0.5 秒だけ細かく
    assert m.head_wait(2.0, 2.4) == m.HEAD_POLL_SEC                                                   # 遅れているブロックは前と同じ 0.25 秒おき
    assert m.head_wait(12.0, 0.0) == m.HEAD_MAX_SEC                                                   # 一度に待つ上限は同じ
    # 2 秒ちょうどで来るチェーンで聞く回数は増えない（前：1.5・1.75・2.0 の 3 回。今：1.8・1.9・2.0 の 3 回）
    t, n = 0.0, 0
    while t < 2.0 - 1e-9:
        t += m.head_wait(2.0, t)
        n += 1
    assert n == 3


def test_no_cool_list_covers_every_timed_unit_in_live():
    m = _m()
    names = set()
    for f, pat in (("live/ai_live.py", r"^(?:DEPLOY_FIRST|PRE_OPEN|BURST) = \{(.*)"), ("live/early.py", r"^UNITS = \{(.*?)\}"), ("live/feed_burst.py", r"^FEED_BURST = \{(.*)")):
        src = (ROOT / f).read_text(encoding="utf-8")
        for x in re.finditer(pat, src, re.M | (re.S if "early" in f else 0)):
            names |= set(re.findall(r'"((?:fb|cx|ds)_[a-z0-9_]+)"', x.group(1)))
    assert len(names) >= 10 and names <= m.NO_COOL, names - m.NO_COOL


def test_far_units_are_spaced_and_near_or_found_ones_are_not():
    m = _m()
    p, now, mod = m.Pace(), 1000.0, Mod()
    assert p.tier("fb_a", mod, ["base"], _sb(), now) == ("cool", m.UNKNOWN_GAP_SEC)                    # 機会 0・HF は分からない（12-30：6 秒 → 2 秒）
    sb = _sb()
    sb["latest"]["nearest"] = [{"hf": 1.2, "debt_usd": 900}, {"hf": 1.001, "debt_usd": 3}]            # 3 ドルの人は数えない
    assert m.min_hf(sb["latest"]) == 1.2 and p.tier("fb_a", mod, ["base"], sb, now) == ("cold", m.COLD_GAP_SEC)
    sb["latest"]["nearest"].append({"hf": 1.004, "debt_usd": 5000})                                    # 清算の線に近い人がいる → 毎ブロック
    assert p.tier("fb_a", mod, ["base"], sb, now) == ("normal", 0.0)
    assert p.tier("fb_a", mod, ["base"], _sb(runs=100), now)[0] == "normal"                            # まだ回数が少ない
    assert p.tier("fb_a", mod, ["base"], _sb(opportunities=1), now)[0] == "normal"                     # 機会が出たことがある
    assert p.tier("fb_a", mod, ["base"], _sb(positive_verified=1), now)[0] == "normal"
    assert p.tier("fb_a", mod, ["base"], {**_sb(), "had_intent": 1}, now)[0] == "normal"
    assert p.tier("fb_liq_midnight_base", mod, ["base"], _sb(), now)[0] == "normal"                    # 時刻に合わせて送る単位
    mod2 = Mod()
    mod2.NO_COOL = True
    assert p.tier("fb_a", mod2, ["base"], _sb(), now)[0] == "normal"                                   # 単位が自分で断る
    for bad in ({"nearest": "x"}, {"nearest": [[1.0, "a"]]}, {"nearest": [{"hf": "1.0"}]}, {}, None):  # 形が違っても例外にしない
        assert m.min_hf(bad) is None


def test_nearness_is_read_in_every_shape_the_live_units_write_1230():
    """12-30：近さの書き方が違う本番の単位（Benqi・Morpho の早期清算・QiDao）も読む。線まで 5% 以内の人がいれば毎ブロック、遠ければ 12 秒、分からなければ 2 秒。"""
    m = _m()
    p, now, mod = m.Pace(), 1000.0, Mod()
    assert m.UNKNOWN_GAP_SEC == 2.0 and m.COOL_HF == 1.05
    benqi = {"nearest": [{"borrower": "0xb9", "margin_pct_of_debt": 0.03, "debt_usd": 122.7}, {"borrower": "0xb5", "margin_pct_of_debt": 0.001, "debt_usd": 9.0}]}
    assert abs(m.min_hf(benqi) - 1.0003) < 1e-9                                                       # 9 ドルの人は数えない
    far = {"nearest": [{"borrower": "0xb9", "margin_pct_of_debt": 31.0, "debt_usd": 500.0}]}
    pre = {"nearest": [[0.8529, "0xa7272afc", "0x02e2", 9784.01], [0.999, "0xa7272afc", "0x9959", 12.0]]}
    assert abs(m.min_hf(pre) - 1 / 0.8529) < 1e-9                                                     # 12 ドルの人は数えない
    qidao = {"near": [[1.054, "0x73a75537", 231], [1.081, "0xfa19c1d1", 163]]}
    assert m.min_hf(qidao) == 1.054
    for latest, want in ((benqi, ("normal", 0.0)), (far, ("cold", m.COLD_GAP_SEC)), (pre, ("cold", m.COLD_GAP_SEC)), (qidao, ("cold", m.COLD_GAP_SEC)),
                         ({"near": [[1.049, "0x73", 1]]}, ("normal", 0.0)), ({"nearest": [{"hf": 1.03, "debt_usd": 77.0}]}, ("normal", 0.0)),
                         ({"nearest": [{"account": "0xdd", "ratio": 0.0, "debt_usd": 97.0}]}, ("cool", m.UNKNOWN_GAP_SEC)),      # Dolomite の ratio は線が単位ごとに違うので読まない
                         ({"near": 0}, ("cool", m.UNKNOWN_GAP_SEC)), ({"near": []}, ("cool", m.UNKNOWN_GAP_SEC))):
        sb = _sb()
        sb["latest"].update(latest)
        assert p.tier("fb_a", mod, ["base"], sb, now) == want, latest
    for bad in ({"near": "x"}, {"near": [[]]}, {"near": [["a", 1]]}, {"near": [[True, 1]]}, {"nearest": [[0, "a", "b", 9e9]]}, {"nearest": [{"margin_pct_of_debt": "3"}]},
                {"nearest": [[-1.0, "a", "b", 900]]}, {"nearest": [{"margin_pct_of_debt": -150.0, "debt_usd": 900}]}):
        assert m.min_hf(bad) is None, bad                                                             # 形が違っても例外にしない・負の値は読まない


def test_old_opportunities_stop_holding_a_unit_after_a_day():
    """12-26 P238：昔の塵の機会だけで、ずっと毎ブロックのままにしない。プラスの試算・依頼が 1 回でもあった単位は前と同じ。"""
    m = _m()
    p, now, mod = m.Pace(), 1e6, Mod()
    old, new = now - m.OPP_KEEP_SEC - 1, now - m.OPP_KEEP_SEC + 60
    assert p.tier("fb_a", mod, ["base"], {**_sb(opportunities=9678), "opp_t": old}, now) == ("cool", m.UNKNOWN_GAP_SEC)
    assert p.tier("fb_a", mod, ["base"], {**_sb(opportunities=9678), "opp_t": new}, now) == ("normal", 0.0)
    assert p.tier("fb_a", mod, ["base"], _sb(opportunities=9678), now) == ("normal", 0.0)                # 時刻が無い＝まだ分からない
    assert p.tier("fb_a", mod, ["base"], {**_sb(opportunities=9, positive_verified=1), "opp_t": old}, now)[0] == "normal"
    assert p.tier("fb_a", mod, ["base"], {**_sb(opportunities=9), "opp_t": old, "had_intent": 1}, now)[0] == "normal"
    near = {**_sb(opportunities=9), "opp_t": old, "latest": {"nearest": [{"hf": 1.005, "debt_usd": 900}]}}
    assert p.tier("fb_a", mod, ["base"], near, now)[0] == "normal"
    s = (ROOT / "runner" / "runner.py").read_text(encoding="utf-8")
    assert 'if _num(res, "opportunities") > 0 or (sb["totals"].get("opportunities") and "opp_t" not in sb):' in s


def test_found_makes_hot_and_alerts_the_chain():
    m = _m()
    p, now, mod = m.Pace(), 1000.0, Mod()
    p.note("fb_b", ["base"], {"opportunities": 1}, now)
    assert p.tier("fb_b", mod, ["base"], _sb(), now) == ("hot", 0.0)
    assert p.tier("fb_a", mod, ["base"], _sb(), now) == ("normal", 0.0)                                # 同じチェーンは全部、毎ブロックに戻る
    assert p.tier("fb_c", mod, ["optimism"], _sb(), now)[0] == "cool"                                  # ほかのチェーンはそのまま
    assert p.tier("fb_a", mod, ["base"], _sb(), now + m.ALERT_SEC + 1)[0] == "cool"                    # 警報が切れたら戻る
    assert p.tier("fb_b", mod, ["base"], _sb(), now + m.HOT_SEC + 1)[0] == "cool"
    for res in ({"intents": [{"x": 1}]}, {"sim_positive_step": 1}, {"sim_positive_now": 2}):
        assert m.found(res)
    assert not m.found({"opportunities": 0, "intents": [], "errors": 3, "sim_positive_now": "x"})


def test_standing_opportunities_do_not_keep_the_alert_on():
    """12-25 P234：赤字の塵を毎回数える単位が、チェーンの警報を出しっぱなしにしない。増えた・プラス・依頼は知らせる。"""
    m = _m()
    p, mod = m.Pace(), Mod()
    for t in range(0, 7200, 10):                                                                       # 0 と 3 を行き来しても同じ
        p.note("fb_dust", ["arbitrum"], {"opportunities": 3 if t % 30 else 0}, 1000.0 + t)
    now = 1000.0 + 7200
    assert p.tier("fb_a", mod, ["arbitrum"], _sb(), now)[0] == "cool"                                  # 同じチェーンの遠い単位は空ける
    assert p.tier("fb_dust", mod, ["arbitrum"], _sb(opportunities=2000), now) == ("normal", 0.0)       # 本人は毎ブロックのまま
    p.note("fb_dust", ["arbitrum"], {"opportunities": 4}, now)                                         # 1 つ増えた
    assert p.tier("fb_a", mod, ["arbitrum"], _sb(), now)[0] == "normal"
    assert p.tier("fb_dust", mod, ["arbitrum"], _sb(opportunities=2000), now)[0] == "hot"
    later = now + m.ALERT_SEC + 1
    for res in ({"opportunities": 3, "sim_positive_now": 1}, {"opportunities": 3, "sim_positive_step": 1}, {"opportunities": 3, "intents": [{"x": 1}]}):
        assert p.tier("fb_a", mod, ["arbitrum"], _sb(), later)[0] == "cool"
        p.note("fb_dust", ["arbitrum"], res, later)                                                    # 数が同じでもプラス・依頼なら知らせる
        assert p.tier("fb_a", mod, ["arbitrum"], _sb(), later)[0] == "normal"
        later += m.ALERT_SEC + 1
    later += m.HOT_SEC + 1                                                                             # しばらく消えていて、また出た
    p.note("fb_dust", ["arbitrum"], {"opportunities": 1}, later)
    assert p.tier("fb_a", mod, ["arbitrum"], _sb(), later)[0] == "normal"


def test_price_move_alerts_and_crash_needs_two_units():
    m = _m()
    p, now, mod = m.Pace(), 1000.0, Mod()
    p.note("fb_a", ["base"], {"eth_usd": 1500.0}, now)
    p.note("fb_a", ["base"], {"eth_usd": 1504.0}, now + 60)                                            # 0.27%：何もしない
    assert p.tier("fb_x", mod, ["base"], _sb(), now + 60)[0] == "cool" and not p.crash(now + 60)
    p.note("fb_a", ["base"], {"eth_usd": 1480.0}, now + 120)                                           # 1.6%：このチェーンの警報
    assert p.tier("fb_x", mod, ["base"], _sb(), now + 120)[0] == "normal" and not p.crash(now + 120)
    p.note("fb_a", ["base"], {"eth_usd": 1450.0}, now + 180)                                           # 3.6% でも 1 本だけなら全体は動かさない
    assert not p.crash(now + 180) and p.tier("fb_y", mod, ["optimism"], _sb(), now + 180)[0] == "cool"
    p.note("fb_z", ["arbitrum"], {"native_usd": 1500.0}, now + 170)
    p.note("fb_z", ["arbitrum"], {"native_usd": 1455.0}, now + 190)                                    # 2 本目も言った → 急落
    assert p.crash(now + 190) and p.tier("fb_y", mod, ["optimism"], _sb(), now + 190)[0] == "normal"   # 急落の間は誰も空けない
    assert not p.crash(now + 190 + m.ALERT_SEC + 1)
    r = p.report(now + 190)
    assert r["crash"] and r["why"] and "base" in r["chains"]
    p.note("fb_q", ["base"], {"eth_usd": -1, "native_usd": "x"}, now)                                  # 変な値は無視


def test_three_chains_moving_is_a_crash_but_opportunities_alone_are_not():
    m = _m()
    p, now = m.Pace(), 1000.0
    for i, c in enumerate(("base", "optimism", "arbitrum")):
        assert not p.crash(now)
        p.note(f"fb_{i}", [c], {"opportunities": 1}, now)
    assert not p.crash(now) and len(p.report(now)["chains"]) == 3      # 機会はふだんから重なる：チェーンの警報だけで、paper は止めない
    for i, c in enumerate(("base", "optimism", "arbitrum")):
        assert not p.crash(now + 60)
        p.note(f"fb_{i}", [c], {"eth_usd": 1500.0}, now)
        p.note(f"fb_{i}", [c], {"eth_usd": 1480.0}, now + 60)          # 1.4%：急落の 2% には届かないが、3 チェーンで動いた
    assert p.crash(now + 60) and not p.crash(now + 60 + m.ALERT_SEC + 1)


def test_paper_runner_waits_only_while_the_fast_runner_says_crash(tmp_path):
    m = _m()
    f = tmp_path / "fast.json"
    now, n = time.time(), [0]

    def put(alert, age=0):
        n[0] += 1      # 大きさを毎回変える（Elsewhere は更新時刻と大きさが同じなら読み直さない）
        f.write_text(json.dumps({"serving": [], "board": {}, "alert": alert, "pad": "x" * n[0]}))
        os.utime(f, (now - age, now - age))
    e = m.Elsewhere(f)
    put({"crash": True, "until": now + 300, "since": now - 60})
    e.refresh(now)
    assert e.crash(now)
    assert not e.crash(now + 301)                                                                       # 期限を過ぎた
    put({"crash": True, "until": now + 300, "since": now - m.CRASH_HOLD_SEC - 1})
    e.refresh(now)
    assert not e.crash(now)                                                                             # 長すぎる急落：paper を止めたままにしない
    put({"crash": False, "until": 0, "since": 0})
    e.refresh(now)
    assert not e.crash(now)
    put({"crash": True, "until": now + 300, "since": now}, age=m.FAST_ALIVE_SEC + 5)                    # qd-runner-fast が止まっている
    e.refresh(now)
    assert not e.crash(now)
    put({"crash": True, "until": "x"})
    e.refresh(now)
    assert not e.crash(now)


def test_reviewed_units_keep_running_in_a_crash(tmp_path):
    """12-24 paper-judge（P194）：急落の時だけ開く単位は、急落の間に止まるとプラスが出ず、いつまでも置かれない。審査済みだけは止めない。"""
    m = _m()
    keep = m.crash_keep()
    assert {"fb_liq_revert_base", "fb_liq_revert_arb"} <= keep and "fb_liq_morphopre_eth" not in keep      # 12-25 15:00：revert_eth は審査済みになったので、未審査の例を替えた
    import json as _json
    reviewed = set(_json.loads(m.REVIEWED.read_text(encoding="utf-8")))
    assert keep - reviewed <= m.CRASH_KEEP_PAPER == {"fb_liq_aave3_multi"} <= keep      # 12-25 オーナー：未審査で動かし続けるのは、この 1 本だけ
    m.REVIEWED = tmp_path / "none.json"
    assert m.crash_keep() == frozenset()                                                                # 読めなければ前の動き（全部止める）
    src = (ROOT / "runner" / "runner.py").read_text(encoding="utf-8")
    assert src.count('if hold and (name not in keep or u.get("research")):') == 1                      # 調査専用の回しは今までどおり止める
