"""12-31：いちばん速い口（chainstack_base、月 300 万回）が月の途中で枠切れになり、混雑と数えられて、だれも気づかなかった件。
1) 月の枠切れの断りを混雑と分ける　2) 送る直前の確かめ（並走）だけに使う・1 日の上限（入れ直しても数えが残る）　3) 枠切れ・上限を、毎回読むまとめに出す"""
import json
import sys
from pathlib import Path

import pytest
import yaml

from quantdesk.agentdesk import rpc_relay as rr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import daily_report  # noqa: E402
import live_health  # noqa: E402
import relay_doctor  # noqa: E402

QUOTA = {"code": -32005, "message": "You've reached your monthly quota of Request Units (RUs). To continue using our services, either upgrade for more RUs and features, "
                                    "or enable Pay-as-you-go to continue. Your method and archive requests are paused."}
BUSY = {"code": -32005, "message": "You have exceeded the rate limit: 25 requests per second"}
OK = {"result": "0x1"}


@pytest.fixture(autouse=True)
def _day(monkeypatch):
    now = {"day": "2027-01-01"}
    monkeypatch.setattr(rr, "utc_day", lambda: now["day"])
    return now


def router(fast=None, others=("p1", "p2"), rps=50, **kw):
    """cs がいちばん速い口（config の chainstack_base と同じ印）、others はほかの本番用の口。"""
    clock = [1000.0]
    ps = [rr.Provider("cs", ["base"], "http://cs", 22, 3_000_000, ["live", "paper"], **(fast or {}))]
    ps += [rr.Provider(n, ["base"], "http://" + n, rps, 30_000_000, ["live", "paper"]) for n in others]
    r = rr.Router(ps, clock=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s), **kw)
    return r, {p.name: p for p in ps}, clock


def sender(log, said=None):
    def send(p, body):
        log.append(p.name)
        return dict((said or {}).get(p.name) or OK), 8.0 if p.name == "cs" else 30.0
    return send


def ask(r, log, lane="live", said=None, race=False, method="eth_call"):
    args = [{"to": "0x1", "data": hex(len(log) + 1000)}, "latest"]
    return r.race(lane, "base", method, args, sender(log, said)) if race else r.call(lane, "base", method, args, sender(log, said), fresh=True)


# ---------------- 1) 分類 ----------------
@pytest.mark.parametrize("text,out", [
    (QUOTA["message"], True),
    ("User monthly free request limit has been reached", True),
    ("monthly quota exceeded", True),
    ("Monthly capacity limit exceeded. Visit the dashboard to upgrade", True),
    (BUSY["message"], False),
    ("daily request limit has been reached", False),
    ("More than 3000 archived blocks queried in one day", False),
    ("rate limited", False),
    ("cu limit exceeded; Request too fast per second", False),
    ("Archive, Debug and Trace requests are not available on your current plan", False),
])
def test_only_the_monthly_quota_counts_as_out(text, out):
    assert rr.is_month_out({"code": -32005, "message": text}) is out
    assert rr.is_month_out({"code": 3, "message": "execution reverted: " + text}) is False      # 契約の取り消し


@pytest.mark.parametrize("race", [False, True])
def test_month_out_rests_the_whole_provider_for_an_hour(race):
    r, p, clock = router(others=("p1", "p2") if race else ("p1",))
    log, cs = [], p["cs"]
    p["p1"].monthly = 1 if not race else p["p1"].monthly      # ふつうの道では、cs が先に選ばれるように
    p["p1"].used_month = 0 if race else 1
    assert ask(r, log, said={"cs": {"error": QUOTA}}, race=race)["result"] == "0x1" and "cs" in log      # 呼び出し元には、ほかの口の答えが返る
    assert cs.errors["plan_limited"] == 1 and not cs.errors["rate_limited"] and not cs.errors["race_refused"]
    assert cs.cooldown_until == clock[0] + 3600 and cs.eff_rps() == 22 and cs.month_out      # 毎秒の速さは下げない
    assert "monthly quota" in cs.last_err["plan_limited"]["message"] and not cs.bad_methods      # 「method」「archive」の語があっても、提供元ごと
    log.clear()
    clock[0] += 3599
    ask(r, log, race=race)
    assert "cs" not in log
    clock[0] += 2
    r.race_ms.clear()
    ask(r, log, race=race)
    assert "cs" in log and not cs.month_out      # 枠が戻れば、答えた 1 回で印が消える


@pytest.mark.parametrize("race", [False, True])
def test_busy_and_old_log_quota_are_treated_as_before(race):
    r, p, clock = router(others=("p1", "p2") if race else ("p1",))
    if not race:
        p["p1"].monthly = p["p1"].used_month = 1
    ask(r, [], said={"cs": {"error": BUSY}}, race=race)
    assert p["cs"].errors["rate_limited"] == 1 and 0 < p["cs"].cooldown_until - clock[0] <= 10 and p["cs"].eff_rps() == 11 and not p["cs"].month_out
    r, p, clock = router(others=("p1",))
    p["p1"].monthly = p["p1"].used_month = 1
    ask(r, [], said={"cs": {"error": {"code": -32005, "message": "More than 3000 archived blocks queried in one day"}}})
    assert p["cs"].cooldown_until <= clock[0] and not p["cs"].errors["rate_limited"] and not p["cs"].errors["plan_limited"]


# ---------------- 2) 配り方 ----------------
FAST = {"race_only": True, "daily": 5}


def test_reserved_provider_serves_only_the_race_and_sending():
    r, p, _ = router(FAST)
    log = []
    for lane in ("live", "unit", "paper", "research"):
        for _ in range(5):
            ask(r, log, lane)
    assert "cs" not in log and p["cs"].day_used() == 0
    ask(r, log, race=True)
    assert log.count("cs") == 1 and p["cs"].day_used() == 1
    log.clear()
    assert r.call("live", "base", "eth_sendRawTransaction", ["0x00"], sender(log))["result"] and "cs" in log      # 署名済みの取引は今までどおり全部の口に出す


def test_reserved_provider_is_asked_alone_when_the_others_are_full():
    r, p, _ = router(FAST, rps=1)
    log = []
    ask(r, log)
    ask(r, log)
    log.clear()
    assert ask(r, log, race=True)["result"] == "0x1" and log == ["cs"]
    r, p, _ = router({}, rps=1)      # 印の無い口が 1 つだけなら、前と同じく並走しない（ふつうの道へ）。使ったことにもしない
    for n in ("p1", "p2"):
        p[n].window.append(1000.0)
    assert ask(r, [], race=True) is None and p["cs"].calls == 0


def test_nobody_waits_for_a_reserved_provider():
    r, p, clock = router(FAST, others=())
    t = clock[0]
    assert ask(r, [], "live")["error"]["message"].startswith("no capacity") and clock[0] == t      # 10 秒待たずに断る


def test_daily_cap_stops_reads_until_the_next_day_but_not_sending(_day):
    r, p, _ = router(FAST)
    log = []
    for _ in range(9):
        ask(r, log, race=True)
    assert log.count("cs") == 5 and p["cs"].day_used() == 5
    r.call("live", "base", "eth_sendRawTransaction", ["0x00"], sender(log))
    assert log.count("cs") == 6
    _day["day"] = "2027-01-02"
    ask(r, log, race=True)
    assert log.count("cs") == 7 and p["cs"].day_used() == 1


def test_without_the_marks_nothing_changes():
    r, p, _ = router()
    log = []
    for lane in ("live", "paper"):
        ask(r, log, lane)
    assert log == ["cs", "p1"] and p["cs"].day_ok() and "daily" not in r.stats()["providers"][0]


def _written(tmp_path, r):
    f = tmp_path / "relay_stats.json"
    f.write_text(json.dumps(rr.merge_stats({"providers": []}, {1: r.stats()}, lambda c: False)), encoding="utf-8")
    return f


def test_count_survives_restarts(tmp_path, _day):
    r, p, _ = router(FAST)
    for _ in range(3):
        ask(r, [], race=True)
    f = _written(tmp_path, r)
    r, p, _ = router(FAST)                     # 入れ直し
    rr.restore_day(r.providers, f)
    assert p["cs"].day_used() == 3 and p["cs"].calls == 0
    log = []
    ask(r, log, race=True)
    f = _written(tmp_path, r)
    r, p, _ = router(FAST)                     # もう 1 回
    rr.restore_day(r.providers, f)
    assert p["cs"].day_used() == 4
    for _ in range(4):
        ask(r, log, race=True)
    assert p["cs"].day_used() == 5             # 上限 5 で止まる
    _day["day"] = "2027-01-02"
    r, p, _ = router(FAST)                     # 日が変わった後の入れ直し：前の日の分は数えない
    rr.restore_day(r.providers, f)
    assert p["cs"].day_used() == 0


def test_out_mark_survives_restarts_until_the_first_answer(tmp_path, _day):
    r, p, clock = router(FAST)
    ask(r, [], said={"cs": {"error": QUOTA}}, race=True)
    f = _written(tmp_path, r)
    _day["day"] = "2027-01-02"
    r, p, clock = router(FAST)                 # 入れ直し（日が変わっていても）
    rr.restore_day(r.providers, f)
    assert p["cs"].month_out and p["cs"].day_used() == 0 and r.stats()["providers"][0]["daily"]["out"]
    log = []
    ask(r, log, race=True)                     # 印は知らせるためだけ：入れ直しの後もすぐに 1 度聞き、答えれば消える
    assert "cs" in log and not p["cs"].month_out


@pytest.mark.parametrize("text", [None, "", "{", "[]", '{"providers": [{"name": "cs", "daily": {"day": "2027-01-01"}}]}', '{"providers": [{"name": "cs", "daily": 7}]}', '{"providers": [{"name": "p1"}]}'])
def test_unreadable_file_counts_from_zero(tmp_path, text):
    f = tmp_path / "relay_stats.json"
    if text is not None:
        f.write_text(text, encoding="utf-8")
    r, p, _ = router(FAST)
    rr.restore_day(r.providers, f)
    assert p["cs"].day_used() == 0 and p["cs"].day_ok()


def test_config_keeps_a_month_and_build_router_reads_the_marks(monkeypatch, tmp_path):
    cfg = yaml.safe_load((ROOT / "config" / "agentdesk.yaml").read_text(encoding="utf-8"))
    row = next(p for p in cfg["rpc"]["providers"] if p["name"] == "chainstack_base")
    assert row["race_only"] is True and 60_000 < row["daily"] and row["daily"] * 31 <= row["monthly"] * 0.95      # 残りは、入れ直しの数え漏れの分
    monkeypatch.setenv("QD_RELAY_KEYED", "0")
    monkeypatch.setenv("CHAINSTACK_BASE_URL", "http://cs")
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"providers": [{"name": "chainstack_base", "daily": {"used": 1234, "day": "2027-01-01", "max": 90000, "out": False}}]}))
    monkeypatch.setattr(rr, "DAY_FILE", f)
    r = rr.build_router(cfg)
    cs = next(p for p in r.providers if p.name == "chainstack_base")
    assert cs.race_only and cs.daily == row["daily"] and cs.day_used() == 1234
    assert not any(p.race_only or p.daily for p in r.providers if p is not cs)      # ほかの口は今までどおり
    assert not any(rr.lane_ok(lane, cs) for lane in ("live", "unit", "paper", "research"))


# ---------------- 3) 知らせる所 ----------------
def health_root(tmp_path):
    live_health.R, live_health.LIVE = tmp_path, tmp_path / "live" / "bots"
    live_health.LIVE.mkdir(parents=True)


def test_the_summary_shows_that_the_fastest_one_is_out(tmp_path):
    r, p, _ = router({"race_only": True, "daily": 90000})
    st = r.stats()
    st["usage"], st["denied"] = {}, {"live": 0}
    health_root(tmp_path)
    assert live_health.check(1e9, {}, st)[0] == [] and relay_doctor.examine(st, [], {}, 1e9)[0]["quota_out"] == []
    ask(r, [], said={"cs": {"error": QUOTA}}, race=True)
    st = {**r.stats(), "denied": {"live": 0}}
    probs = live_health.check(1e9, {}, st)[0]
    assert [x["kind"] for x in probs] == ["quota_out"] and "いちばん速い口（cs）の月の無料枠が切れている" in probs[0]["detail"] and probs[0]["chain"] == "base"
    assert live_health.quota_out({"name": "p1"}) == []
    rep = relay_doctor.examine(st, [], {}, 1e9)[0]
    assert rep["quota_out"] == ["cs"] and any("いちばん速い口（cs）" in a for a in rep["actions"])
    (tmp_path / "relay_stats.json").write_text(json.dumps(st), encoding="utf-8")
    day = daily_report.report(tmp_path, tmp_path, {})
    assert "- いちばん速い口（cs。送る直前の確かめ専用）：月の無料枠が切れている・今日 1 回／上限 90,000 回" in (tmp_path / "daily" / f"{day}.md").read_text(encoding="utf-8")


def test_the_summary_shows_the_daily_cap(tmp_path):
    health_root(tmp_path)
    st = {"providers": [{"name": "cs", "chains": ["base"], "daily": {"used": 90000, "day": "2027-01-01", "max": 90000, "out": False}}], "usage": {}, "denied": {"live": 0}}
    probs = live_health.check(1e9, {}, st)[0]
    assert [x["kind"] for x in probs] == ["quota_out"] and "今日の上限 90,000 回に達した" in probs[0]["detail"]


def test_it_is_a_notice_that_asks_nothing_of_the_owner(tmp_path, monkeypatch):
    """枠切れに、オーナーがすることは無い。「要対応」（画面・Slack）でなく、AI が毎回読むまとめの「お知らせ」に出す。中継の入れ直しの間（None）も消えない。"""
    import notify_live
    import wiki_digest
    health_root(tmp_path)
    said = []
    monkeypatch.setattr(notify_live, "notify", lambda title, body, **k: said.append(body))
    monkeypatch.setattr(notify_live, "HEALTH", {"last": None, "seen": {}, "alerted": set()})
    monkeypatch.setattr(live_health, "STATE", tmp_path / "prev.json")
    out = {"providers": [{"name": "cs", "chains": ["base"], "daily": {"used": 3, "day": "2027-01-01", "max": 90000, "out": True}}], "usage": {}, "denied": {"live": 0}}
    for i, relay in enumerate([out, out, None, out, out]):
        monkeypatch.setattr(live_health, "relay_stats", lambda: relay)
        rep = live_health.run(1e9 + 60 * i)
        assert rep["ok"] is True and rep["problems"] == [] and [x["kind"] for x in rep["notes"]] == ["quota_out"], (i, rep)
        (tmp_path / "live" / "health_now.json").write_text(json.dumps(rep), encoding="utf-8")
        notify_live.health_step(tmp_path)
    assert said == []
    monkeypatch.setattr(live_health, "relay_stats", lambda: None)      # 中継が 2 回続けて答えない：こちらは今までどおり「要対応」
    live_health.run(1e9 + 400)
    rep = live_health.run(1e9 + 460)
    assert rep["ok"] is False and [x["kind"] for x in rep["problems"]] == ["relay_down"] and len(rep["notes"]) == 1
    monkeypatch.setattr(wiki_digest, "ST", tmp_path)
    (tmp_path / "live_health.json").write_text(json.dumps(rep), encoding="utf-8")
    first, note = wiki_digest.health_lines()
    assert first.startswith("- 健康診断：**要対応** relay relay_down（") and note.startswith("- お知らせ（オーナーの操作は要らない）：いちばん速い口（cs）の月の無料枠が切れている")
    out["providers"][0]["daily"]["out"] = False
    monkeypatch.setattr(live_health, "relay_stats", lambda: out)
    assert live_health.run(1e9 + 999)["notes"] == []


def test_doctor_reads_the_text_counted_as_busy():
    """直しの前の中継の記録（混雑に数えられた文）でも、点検に名前が出る。"""
    st = {"providers": [{"name": "chainstack_base", "calls": 1, "errors": {"rate_limited": 1}, "cooldown_sec": 3000.0, "last_err": {
        "rate_limited": {"code": -32005, "message": QUOTA["message"][:160], "method": "eth_call", "at": 1.0},
        "plan_limited": {"code": -32002, "message": "Archive, Debug and Trace requests are not available on your current plan", "method": "eth_getLogs", "at": 0.5}}}]}
    assert relay_doctor.examine(st, [], {}, 1e9)[0]["quota_out"] == ["chainstack_base"]
