"""12-23 オーナー許可の 2 つ：利息だけで割れる清算を割れる最初のブロックに合わせて送る（interest.py）／Polygon を分けて売る契約に入れ替える。"""
import importlib.util
import json
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / "live" / "bots" / "liq_flash_l2"


def _mod(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    sys.modules[name] = m
    s.loader.exec_module(m)
    return m


I = _mod("interest_1223", BOT / "interest.py")
F = _mod("follow_1223", BOT / "follow.py")
A = "0x" + "aa" * 20
U = "0x" + "11" * 20


@pytest.fixture
def b(monkeypatch, tmp_path):
    m = _mod("bot_1223", BOT / "bot.py")
    monkeypatch.setattr(m, "MODE", "send")
    monkeypatch.setattr(m, "HERE", tmp_path)
    monkeypatch.setattr(m, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(m, "CASH_TOKENS", {"polygon": {A}, "arbitrum": {A}})
    monkeypatch.setattr(m, "log_event", lambda ev: None)
    monkeypatch.setattr(m, "quiet", lambda *a: False)
    return m


def _it(b, chain="polygon", profit=50_000_000, opens=1000, native=0.054, base=250e9, tip=30e9, limits=None):
    lim = {"x_per_tx_usd": 2, "n_daily_loss_usd": 20, **(limits or {})}
    ch = b.Chain(chain, dict(b.CHAINS[chain]), {}, lim, b.Ledger(b.HERE / "l.json"), None)
    ch.contract, ch.reserves = "0x" + "cc" * 20, {A: 1}
    ch.positions = lambda u: ([(A, 1_000_000_000, 6, 10 ** 8, 1000.0)], [(A, 1_300_000_000, 6, 10 ** 8, 1300.0)])
    ch.native_usd, ch.tip_quote, ch.balance_quote = lambda: native, lambda: int(tip), lambda: 10 ** 20
    it = I.Interest(ch, b)
    asked = []

    def rpc(c, m, p, *a, **k):
        if m == "eth_call":
            at = int(p[3]["time"], 16)
            asked.append(at)
            if at < opens:
                raise RuntimeError("execution reverted 0x930bb771")
            return hex(profit)
        if m == "eth_getBlockByNumber":
            return {"number": "0x64", "timestamp": hex(998), "baseFeePerGas": hex(int(base))}
        raise AssertionError(m)
    b.rpc = rpc
    out = []
    ch.send = lambda best, ev, mf, tip_, n, cur=None, limits=None: out.append((best, ev, mf, tip_, cur)) or NS()
    return it, out, asked


def test_next_block_times():
    assert I.next_times([0, 1, 3, 4, 6, 7, 9]) == (10, 12, 11.0 - 0.5 + 0.0)      # 9 の次は 1 秒後、その次は 2 秒後
    assert I.next_times([0, 2, 3, 5, 6, 8, 9]) == (11, 12, 11.0)
    assert I.next_times([0, 12, 24, 36]) == (48, 60, 48.0)


def test_waits_until_it_opens_then_sends_exactly_one(b):
    it, out, asked = _it(b)
    due = [{"user": U, "due_at": 1000}]
    assert it.try_all(due, 999) == [] and not out            # まだ割れていない時刻：送らない
    it.try_all(due, 1000)
    it.try_all(due, 1002)
    assert len(out) == 1
    best, ev, mf, tip, cur = out[0]
    assert best["amount"] == 1_001_000_001 and ev["interest"] and cur == {"before": None, "sent": False}
    assert ev["early_loss_usd"] <= I.EARLY_USD + 1e-6 and mf >= 250e9 * 1.125 + 30e9 and tip >= 30e9


@pytest.mark.parametrize("kw,why", [({"base": 1e14}, "early_loss|cost"), ({"profit": 20_000}, "cost"), ({"limits": {"n_daily_loss_usd": 0}}, "cost|daily")])
def test_does_not_send_when_it_could_lose_too_much(b, kw, why):
    it, out, _ = _it(b, **kw)
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out and U not in it.ch.inflight and any(k.startswith(tuple(why.split("|"))) for k in it.s["skipped"])


def test_bids_up_to_two_dollars_but_never_more(b):
    """12-23 オーナー許可「2ドルに上げてください」：早すぎた・負けた時の損は 1 回 2 ドルまで。Polygon はガス価格の上限も別。"""
    lim = {"max_gas_gwei": {"polygon": 500, "arbitrum": 3}, "interest_max_gwei": {"polygon": 60000}}
    it, out, _ = _it(b, limits=lim)
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    best, ev, mf, tip, _ = out[0]
    assert ev["cap_gas"] == 700_000 and tip > 20_000e9 and 0.5 < ev["early_loss_usd"] <= 2 and ev["gas_cost_cap_usd"] <= 2
    assert it.ch.limits["max_gas_gwei"]["polygon"] == 500            # ふつうの清算の上限は変えない
    it.ch.limits["max_gas_gwei"]["polygon"] = 0
    assert it.limits()["max_gas_gwei"]["polygon"] == 0               # 出さないと決めたチェーンには出さない
    ar, sent, _ = _it(b, chain="arbitrum", profit=8_300_000, native=1476, base=0.02e9, tip=0, limits=lim)
    ar.try_all([{"user": U, "due_at": 1000}], 1000)
    assert sent[0][1]["cap_gas"] == 2_500_000                        # L1 の分が聞けないときは前と同じ上限
    fake = b.rpc
    b.rpc = lambda c, m, p, *a, **k: "0x" + f"{1302:064x}" * 3 if m == "eth_call" and p[0]["to"].endswith("C8") else fake(c, m, p, *a, **k)
    ar.l1 = (0.0, 0)
    assert ar.gas_limit() == 702_604


def test_interest_cap_is_one_number_in_limits(b):
    """12-23 11:00：利息の清算の 1 回の上限は limits.yaml の interest_max_usd だけで決まる。ふつうの清算の 1 回の上限は動かない。"""
    got = {}
    for usd in (None, 2, 10):
        lim = {"max_gas_gwei": {"polygon": 500}, "interest_max_gwei": {"polygon": 400000}, **({"interest_max_usd": usd} if usd else {})}
        it, out, _ = _it(b, limits=lim)
        it.ch.balance_quote = lambda: 10 ** 21
        it.try_all([{"user": U, "due_at": 1000}], 1000)
        ev = out[0][1]
        assert ev["gas_cost_cap_usd"] <= (usd or 2) and ev["early_loss_usd"] <= (usd or 2) and it.ch.limits["x_per_tx_usd"] == 2
        got[usd] = out[0][3]
    assert got[None] == got[2] and got[10] > 4 * got[2] and got[10] > 220_000e9      # 12-05〜09 の勝者は 22 万 gwei
    assert b.load_limits()["interest_max_usd"] == 10 and b.load_limits()["x_per_tx_usd"] == 5      # 10：12-23 オーナー許可。これより上げるのはオーナーが金額を確認してから


def test_kill_switch_and_scanner_are_respected(b):
    it, out, _ = _it(b)
    b.KILL.write_text("")
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out and it.s["skipped"] == {"kill_switch": 1}
    b.KILL.unlink()
    it.ch.inflight[U] = None              # 見張りがもう出している
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out


def test_failed_send_gives_the_user_back(b):
    it, _, _ = _it(b)
    it.ch.send = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nonce too low"))
    with pytest.raises(RuntimeError):
        it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert U not in it.ch.inflight and time.time() - it.fired[U] > I.FIRE_GAP_SEC - 11


def test_mixed_position_is_left_alone(b):
    it, out, asked = _it(b)
    it.ch.positions = lambda u: ([(A, 1, 6, 10 ** 8, 1.0)], [(A, 1, 6, 10 ** 8, 1.0), ("0x" + "bb" * 20, 1, 6, 10 ** 8, 1.0)])
    it.try_all([{"user": U, "due_at": 1000}], 1000)
    assert not out and not asked


def test_block_after_next_waits_for_the_build_start(b, monkeypatch):
    it, out, _ = _it(b, opens=1001)
    slept, now = [], [998.2]
    monkeypatch.setattr(I.time, "time", lambda: now[0])
    monkeypatch.setattr(I.time, "sleep", lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)))
    it.last, it.stamps = 99, [987, 989, 990, 992, 993, 995, 996]
    it.step([{"user": U, "due_at": 1001}])        # 998 の次は 999（まだ）、その次は 1001（割れる）
    assert len(out) == 1 and out[0][1]["at"] == 1001
    assert now[0] == pytest.approx(1001.0 - 1.5 + 0.0 + 0.3 - I.SIGN_SEC, abs=0.6)


def test_probe_reports_without_sending(b):
    it, out, asked = _it(b)
    it._rows = (time.time(), [{"user": U, "due_at": 5000, "debt_usd": 1000}])
    it.probe()
    assert it.s["probe"][0]["ok"] and it.s["probe"][0]["profit_usd"] == 50.0 and asked == [5000 + 86400] and not out


# ---- 分けて売る ----
def test_best_split_and_path():
    q = [{1: 520, 2: 1000}, {1: 515, 2: 990}, {1: 400}]
    p, ks = F.best_split(q, 4, 500)
    assert ks == [1, 1, 0] and p == 1035 - 1000 * 10005 // 10000
    assert F.best_split(q, 1, 500)[1] == [1, 0, 0]
    assert F.split_path([b"x" * 43, b"y" * 66], [2, 0]) == b"x" * 43
    bps, legs = F.decode(["uint16[]", "bytes[]"], F.split_path([b"x" * 43, b"y" * 66], [1, 3]))
    assert bps == (2500, 7500) and legs == (b"x" * 43, b"y" * 66)


@pytest.mark.parametrize("split", [True, False])
def test_plan_uses_the_split_only_with_the_new_contract(b, split):
    c, d, usdc = "0x" + "c0" * 20, A, "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359"
    ch = NS(n="polygon", s={}, split=split, c=b.CHAINS["polygon"], positions=lambda u: ([(d, 20_000 * 10 ** 6, 6, 10 ** 8, 20_000.0)], [(c, 30_000 * 10 ** 6, 6, 10 ** 8, 30_000.0)]))
    f = F.Follow(ch, b)
    f.quote = lambda part: [o[2] - o[2] ** 2 // (400_000 * 10 ** 6) for o in part]      # どの道も、量が増えるほど滑る
    plan = f.make_plan(U)
    assert plan[0]["fee"].startswith("split:") is split
    if split:
        bps, legs = F.decode(["uint16[]", "bytes[]"], plan[0]["path"])
        assert len(legs) >= 2 and len({p[23:43] if len(p) > 43 else b"" for p in legs}) == len(legs)
        assert plan[0]["amount"] <= 10_000 * 10 ** 6 and plan[0]["est_usd"] > plan[1]["est_usd"] and not plan[1]["fee"].startswith("split")


# ---- 入れ替え ----
def _ar(tmp_path, monkeypatch, new_code=None):
    m = _mod("ar_1223", ROOT / "live" / "auto_release.py")
    m.SWITCH, m.KILL, m.ENV, m.STATE, m.OUT = (tmp_path / x for x in ("S", "K", "env", "st", "out"))
    m.SWITCH.write_text("")
    runs = []
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: runs.append(a[0]))
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    m.markets = lambda: ["polygon"]
    assert re.match(r"$|\d\d-\d\d \S", m.SPLIT_OK)      # 許可が無ければ空、あれば日時から始まる
    m.SPLIT_OK, m.owner_ok, m.is_stopped = "12-30 00:00 テスト", lambda: "", lambda service: False      # 止めてある bot の読み方は test_owner_start_1230.py で確かめる
    old, new = "0x" + "1" * 40, "0x" + "2" * 40
    m.ENV.write_text(f"KMS_KEY_ID=abc\nCONTRACT_POLYGON={old}\nCONTRACT_BASE=0x{'3' * 40}\n")
    want = json.loads((BOT / m.SPLIT_ART).read_text())["deployedBytecode"]
    codes, sent = {old: "0xaaaa", new: new_code or want}, []
    m.answer = 0, f"送信: 0x{'a' * 64}\nstatus 0x1 契約のアドレス: {new}\n"      # デプロイの道具の返事（テストで差し替える）

    def deploy(market, key, send):
        if send:
            sent.append(market)
            return m.answer
        return 0, "残高 $1.0000 / ガス 1 / maxFee 1 gwei / 上限の費用 $0.0200\n"
    import functools
    m.receipts = {}
    sp = functools.partial(m.split_redeploy, code=lambda c, a: codes[a], made=lambda c, t: m.receipts.get(t))
    go = lambda now: m.main(deploy=deploy, morpho=lambda *a: None, split=sp, now=now)  # noqa: E731
    return m, go, sent, runs, old, new


def test_swap_waits_for_rain_then_happens_once(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    assert time.gmtime(m.SPLIT_NOT_BEFORE)[:5] == (2026, 12, 23, 0, 10)
    go(m.SPLIT_NOT_BEFORE - 60)
    assert not sent and f"CONTRACT_POLYGON={old}" in m.ENV.read_text()
    go(m.SPLIT_NOT_BEFORE + 60)
    r = go(m.SPLIT_NOT_BEFORE + 300)
    env = m.ENV.read_text()
    assert sent == ["polygon"] and env.count("\nCONTRACT_POLYGON=") == 1 and f"CONTRACT_POLYGON={new}" in env and old in env
    assert "KMS_KEY_ID=abc" in env and "CONTRACT_BASE=" in env and r["split_polygon"].startswith("latest") and len(runs) == 1


def test_swap_needs_the_owners_ok_and_the_reviewed_code(tmp_path, monkeypatch):
    """12-30：前の 2 回の許可は、それぞれ 1 回分。許可の無い版・審査で通した中身と違う版・ガスが高い時は置かない。止めてある bot は起動しない。"""
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    at, ok, sha = m.SPLIT_NOT_BEFORE + 60, m.SPLIT_OK, m.SPLIT_SHA256
    m.SPLIT_OK = ""
    assert "owner_ok_needed" in go(at)["split_polygon"]
    m.owner_ok, m.SPLIT_SHA256 = lambda: ok, "0" * 64      # オーナーのスイッチ（live/owner_start.json）に書かれた許可でも同じ
    assert "審査で通した版と違う" in go(at)["split"]
    m.SPLIT_SHA256, m.SPLIT_MAX_SHARE = sha, 0.01      # 見積もりは残高の 2%
    assert "wait_cheaper_gas" in go(at)["split_polygon"] and not sent and not runs and f"CONTRACT_POLYGON={old}" in m.ENV.read_text()
    m.SPLIT_MAX_SHARE = 0.2
    go(at)
    assert sent == ["polygon"] and runs == [["systemctl", "try-restart", m.SERVICE]] and "12-30 00:00 テスト" in m.ENV.read_text() and m.SPLIT_ART in m.ENV.read_text()


def test_swap_puts_the_same_contract_the_bot_expects():
    """12-30 の審査で見つけた形：片方だけ新しい版にすると、置いた契約と中身が合わず、毎日デプロイ代だけを捨て続ける。"""
    m = _mod("ar_1230", ROOT / "live" / "auto_release.py")
    b = _mod("bot_1230_swap", BOT / "bot.py")
    assert json.loads((BOT / m.SPLIT_ART).read_text(encoding="utf-8")) == b.art_of(b.CHAINS["polygon"])


def test_swap_keeps_the_old_contract_when_the_new_code_is_wrong(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch, new_code="0xbbbb")
    for k in (60, 300, 90_000, 200_000):      # 日が変わっても、もう 1 本は置かない
        r = go(m.SPLIT_NOT_BEFORE + k)
    assert sent == ["polygon"] and not runs and f"CONTRACT_POLYGON={old}" in m.ENV.read_text() and "code_mismatch" in r["split_polygon"]


def test_one_permission_puts_one_contract(tmp_path, monkeypatch):
    """12-30 の審査で見つけた形：置けたのに番地を読めなかった日の翌日に、もう 1 本置いていた。手で前の契約へ戻しても、また置いていた。"""
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    at, h = m.SPLIT_NOT_BEFORE + 60, "0x" + "a" * 64
    m.answer = 1, f"送信: {h}\nRuntimeError: no capacity for lane\n"
    for k in (0, 300, 90_000):
        r = go(at + k)
        assert "この許可ではもう置かない" in r["split_polygon"] and h in r["split_polygon"] and f"CONTRACT_POLYGON={old}" in m.ENV.read_text()
    m.receipts[h] = new                       # 受領書が読めた：置いてあるものを確かめて、切り替えるだけ
    r = go(at + 180_000)
    assert r["split_polygon"].startswith("deployed") and sent == ["polygon"] and f"CONTRACT_POLYGON={new}" in m.ENV.read_text() and len(runs) == 1
    m.ENV.write_text(m.ENV.read_text().replace(f"CONTRACT_POLYGON={new}", f"CONTRACT_POLYGON={old}"))      # オーナーが前の契約に戻した
    for k in (200_000, 300_000):
        assert "ok_used" in go(at + k)["split_polygon"]
    assert sent == ["polygon"] and f"CONTRACT_POLYGON={old}" in m.ENV.read_text() and len(runs) == 1
    m.SPLIT_OK = "12-31 00:00 次の許可"          # 新しい許可が入れば、もう 1 本だけ（1 文字でも直すと新しい許可になる）
    m.answer = 0, f"送信: 0x{'b' * 64}\nstatus 0x1 契約のアドレス: {new}\n"
    go(at + 400_000)
    assert sent == ["polygon"] * 2


@pytest.mark.parametrize("stopped", [True, False])
def test_a_stopped_morpho_bot_gets_no_contract(tmp_path, monkeypatch, stopped):
    """止めてある bot のために、契約を置き直したり起こしたりしない。動かしてよい時だけ、今までどおり確かめに行く。"""
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    asked, called = [], []
    m.is_stopped = lambda service: asked.append(service) or stopped
    r = m.main(deploy=None, morpho=lambda *a: called.append(1), split=lambda *a, **k: False, now=m.SPLIT_NOT_BEFORE + 60)
    assert asked == ["qd-live-liq-morpho-base"] and len(called) == (0 if stopped else 1) and not runs
    assert str(r.get("morpho")).startswith("stopped") is stopped


def test_restart_timeout_never_undoes_the_owner(tmp_path, monkeypatch):
    """12-30 の審査で見つけた形：切り替えた直後の再起動が時間切れになると印が残らず、手で前の契約に戻しても、次の同期が書き戻していた。"""
    import subprocess as sp
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)

    def late(cmd, **k):
        raise sp.TimeoutExpired(cmd, 60)
    monkeypatch.setattr(m.subprocess, "run", late)
    r = go(m.SPLIT_NOT_BEFORE + 60)
    assert r["split_polygon"].startswith("deployed") and "TimeoutExpired" in r["restart_error"] and f"CONTRACT_POLYGON={new}" in m.ENV.read_text()
    m.ENV.write_text(m.ENV.read_text().replace(f"CONTRACT_POLYGON={new}", f"CONTRACT_POLYGON={old}"))
    assert "ok_used" in go(m.SPLIT_NOT_BEFORE + 300)["split_polygon"] and f"CONTRACT_POLYGON={old}" in m.ENV.read_text() and sent == ["polygon"]


def test_switch_mark_is_added_when_the_save_failed(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    real, n = m.save_state, []

    def save(st):
        n.append(1)
        if len(n) > 1:                    # 送る前の 1 回だけ残せて、その後は全部失敗
            raise OSError("disk full")
        real(st)
    monkeypatch.setattr(m, "save_state", save)
    go(m.SPLIT_NOT_BEFORE + 60)
    assert f"CONTRACT_POLYGON={new}" in m.ENV.read_text() and sent == ["polygon"]
    monkeypatch.setattr(m, "save_state", real)
    st = json.loads(m.STATE.read_text())
    assert [x["contract"] for x in st["split_once"].values()] == [None]      # 番地も切り替えの印も残っていない
    go(m.SPLIT_NOT_BEFORE + 300)          # いまの契約は新しい版：もう 1 本は置かない
    assert sent == ["polygon"]


@pytest.mark.parametrize("how", ["save", "before", "refused"])
def test_permission_is_not_used_up_when_nothing_was_placed(tmp_path, monkeypatch, how):
    """送る前に印を残せない・送る前に道具が落ちる・はっきり断られる：何も置いていないので、許可は残る。断られた日は、もう試さない。"""
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    good, real, at = m.answer, m.save_state, m.SPLIT_NOT_BEFORE + 60
    if how == "save":
        monkeypatch.setattr(m, "save_state", lambda st: (_ for _ in ()).throw(OSError("disk full")))
    m.answer = 1, "RuntimeError: no capacity for lane\n" if how == "before" else f"送信: 0x{'c' * 64}\n{m.REFUSED}: insufficient funds\n"
    r = go(at)
    monkeypatch.setattr(m, "save_state", real)
    if how == "save":
        assert not sent and "disk full" in r["split_error"]
    else:
        assert "何も置けていない" in r["split_polygon"] and "今日はもう試さない" in go(at + 300)["split_polygon"] and sent == ["polygon"]
    m.answer = good
    assert go(at + 90_000)["split_polygon"].startswith("deployed") and f"CONTRACT_POLYGON={new}" in m.ENV.read_text()


def test_late_deploy_tool_keeps_the_permission_used(tmp_path, monkeypatch):
    """時間切れは、番号が出ていなくても、後から送られるかもしれない：もう 1 本は置かない。"""
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    m.answer = 1, "\n" + m.LATE
    for k in (60, 90_000):
        assert "この許可ではもう置かない" in go(m.SPLIT_NOT_BEFORE + k)["split_polygon"]
    assert sent == ["polygon"]


@pytest.mark.parametrize("reply, there, ends", [("ok", True, "status 0x1"), (RuntimeError('{"message": "insufficient funds for gas"}'), False, "断られた（出ていない）"),
                                                (RuntimeError("nonce too low"), True, "status 0x1"), (TimeoutError("read timed out"), True, "status 0x1"), (RuntimeError("already known"), True, "status 0x1")])
def test_deploy_tool_prints_the_hash_before_it_sends(b, monkeypatch, capsys, reply, there, ends):
    """返事が来なくても、取引の番号は残る。断られて、受領書も無いときだけ「出ていない」（「nonce too low」は、もう載った後にも返る）。受領書待ちは、口が断っても時間切れでも続ける。"""
    monkeypatch.setitem(sys.modules, "bot", b)
    D = _mod("deploy_1230", BOT / "deploy_contract.py")
    raw, new, n = "0x" + "ab" * 40, "0x" + "2" * 40, []
    h = "0x" + b.kec(bytes.fromhex(raw[2:])).hex()

    def rpc(chain, method, params, *a, **k):
        if method == "eth_sendRawTransaction":
            assert h in capsys.readouterr().out and params == [raw]
            print("送信:", h)
            if isinstance(reply, Exception):
                raise reply
            return h
        if method == "eth_getTransactionReceipt":
            n.append(params)
            if len(n) < 3:
                raise (RuntimeError("no capacity"), ValueError("not json"))[len(n) - 1]
            return {"status": "0x1", "contractAddress": new} if there else None
        return {"eth_getBlockByNumber": {"baseFeePerGas": "0x1"}, "eth_getTransactionCount": "0x7"}.get(method, "0x5208")
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b, "call", lambda *a, **k: bytes(12) + bytes.fromhex("44" * 20))
    monkeypatch.setattr(b, "KmsSigner", lambda *a: None)
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: raw)
    monkeypatch.setattr(b.Chain, "native_usd", lambda self: 0.05)
    monkeypatch.setattr(D.time, "sleep", lambda s: None)
    monkeypatch.setattr(D.sys, "argv", ["deploy_contract.py", "polygon", "--send"])
    monkeypatch.setenv("KMS_KEY_ID", "k")
    try:
        D.main()
    except SystemExit as e:
        assert ends in str(e) and not there and len(n) == 5
        return
    out = capsys.readouterr().out
    assert h in out and ends in out and new in out and all(p == [h] for p in n)


def test_no_contract_line_is_not_a_permission(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    m.ENV.write_text("KMS_KEY_ID=abc\n")
    assert "no_contract" in go(m.SPLIT_NOT_BEFORE + 60)["markets"]["polygon"] and not sent


def test_timeout_keeps_the_hash_of_the_sent_deploy(tmp_path, monkeypatch):
    import subprocess as sp
    m = _ar(tmp_path, monkeypatch)[0]

    def late(cmd, **k):
        raise sp.TimeoutExpired(cmd, 400, output="送信: 0xabc\n".encode(), stderr=None)
    monkeypatch.setattr(m.subprocess, "run", late)
    assert m.run_deploy("polygon", "k", True) == (1, "送信: 0xabc\n\n時間切れ")


@pytest.mark.parametrize("bad", ["empty", "error"])
def test_unreadable_code_never_deploys_a_second_copy(tmp_path, monkeypatch, bad):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)

    def code(c, a):
        if bad == "error":
            raise RuntimeError("no capacity for lane")
        return "0x"
    rep, today = {"deployed": []}, {"deploys": 0, "spent_est_usd": 0.0}
    try:
        assert not m.split_redeploy(rep, today, {}, deploy=lambda *a: sent.append(a), code=code, now=m.SPLIT_NOT_BEFORE + 60)
    except RuntimeError:
        assert bad == "error"
    assert not sent


def test_relay_error_is_not_read_as_empty_code(tmp_path, monkeypatch):
    import requests
    m = _ar(tmp_path, monkeypatch)[0]
    monkeypatch.setattr(requests, "post", lambda *a, **k: NS(json=lambda: {"error": {"message": "no capacity"}}))
    with pytest.raises(RuntimeError):
        m.code_at("polygon", "0x" + "1" * 40)


def test_mark_stays_when_the_env_cannot_be_written(tmp_path, monkeypatch):
    m, go, sent, runs, old, new = _ar(tmp_path, monkeypatch)
    real = m.os.replace

    def rep(a, b):
        if str(b) == str(m.ENV):
            raise PermissionError("read only")
        return real(a, b)
    monkeypatch.setattr(m.os, "replace", rep)
    for k in (60, 300, 90_000):
        go(m.SPLIT_NOT_BEFORE + k)
    assert sent == ["polygon"] and f"CONTRACT_POLYGON={old}" in m.ENV.read_text()
    monkeypatch.setattr(m.os, "replace", real)      # 書けるようになったら、置いてあるものに切り替えるだけ
    assert go(m.SPLIT_NOT_BEFORE + 90_300)["split_polygon"].startswith("deployed") and sent == ["polygon"] and f"CONTRACT_POLYGON={new}" in m.ENV.read_text()


def test_split_gets_enough_gas_but_the_batch_stays_bounded():
    s, o = {"fee": "split:7000/3000/1500"}, {"fee": "hop:weth:500/500"}
    assert F.gas_cap(s) >= 3_856_571 * 1.3 and F.gas_cap(o) == 3_000_000
    assert len(F.within_gas([(i, o) for i in range(8)])) == 8
    got = F.within_gas([(i, s) for i in range(3)] + [(i, o) for i in range(3, 8)])
    assert [u for u, _ in got] == [0, 1, 2, 3, 4] and sum(F.gas_cap(p) for _, p in got) <= F.GAS_SPEC
