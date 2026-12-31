"""12-24：依頼型の送信の道（notes/2026-12-24-0500-send-path.md）。
受領書を別のスレッドで待っても、守りと数え方は前と同じ：結果待ちの最悪の額は 1 日の上限に入る／同じチェーンは結果が出るまで次を送らない／
帳簿と記録は同期の回と同じ中身／再起動をまたいで押さえと送り済みの印を引き継ぐ。"""
import importlib.util
import json
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("t_ai_live_base", ROOT / "tests" / "test_ai_live.py")
B = importlib.util.module_from_spec(_s)
_s.loader.exec_module(B)

CTR, CTR2 = "0x" + "22" * 20, "0x" + "33" * 20


def _setup(tmp_path, monkeypatch, units=(("cx_a", "base", CTR),), over=None, hold_receipt=None):
    """units の数だけ単位を登録し、にせの中継を置く。hold_receipt（Event）を渡すと、それが立つまで受領書の待ちが終わらない。"""
    m = B._load(tmp_path, monkeypatch)
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 0.5\nn_daily_loss_usd: 2\nmax_gas_gwei: {base: 0.5, arbitrum: 0.5}\n")
    m.SWITCH.write_text("")
    sel = m.selector_of(B.GOOD, "liquidate")
    now = m.time.time()
    reg, board = {}, {}
    for unit, chain, ctr in units:
        u = tmp_path / "bots" / unit / "live"
        u.mkdir(parents=True, exist_ok=True)
        (u / "Contract.sol").write_text(B.GOOD)
        (u / "live.yaml").write_text(f"guarantor: flashloan_revert\nentry: liquidate\nchains: [{chain}]\nargs_{chain}: [0x" + "11" * 20 + "]\n")
        reg[unit] = {chain: ctr}
        board[unit] = {"last_ok": now - 1, "totals": {"positive_verified": 1},
                       "latest": {"intents": [{"chain": chain, "data": sel + "00" * 31 + f"{len(reg):02x}" + "00" * 64, "why": "純益 0.5 ドル"}]}}
    m.REG.write_text(json.dumps(reg))
    monkeypatch.setattr(m, "board", lambda: json.loads(json.dumps(board)))
    monkeypatch.setattr(m, "native_usd", lambda c: 3000.0)
    ctr_of = {chain: ctr for _, chain, ctr in units}
    calls = []

    def rpc(chain, method, params, timeout=15):
        calls.append((chain, method))
        usdc = next(k for k, v in m.CASH[chain].items() if v == "usd")      # そのチェーンのドルのお金（1 番目＝USDC、6 桁）
        lg = {"address": usdc, "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + ctr_of[chain][2:]], "data": hex(10 ** 6)}
        ans = {"eth_estimateGas": "0x5208", "eth_getBlockByNumber": {"baseFeePerGas": "0x1"}, "eth_maxPriorityFeePerGas": "0x0", "eth_getTransactionCount": "0x5",
               "eth_getBalance": hex(10 ** 18), "eth_chainId": "0x2105", "eth_simulateV1": [{"calls": [{"status": "0x1", "logs": [lg]}]}],
               "eth_getTransactionReceipt": {"status": "0x1", "blockNumber": "0x10", "gasUsed": "0x5208", "effectiveGasPrice": "0x1", "logs": [lg]}, **(over or {})}
        v = ans.get("eth_call", hex(6) if params[0].get("data") == "0x313ce567" else "0x") if method == "eth_call" else ans[method]
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(m, "rpc", rpc)
    if hold_receipt is not None:
        real_wait = m.wait_receipt
        monkeypatch.setattr(m, "wait_receipt", lambda chain, h, tries=60: (hold_receipt.wait(20), real_wait(chain, h, tries))[1])
    sent = []
    monkeypatch.setattr(m, "send_tx", lambda *a: sent.append(a) or f"0xh{len(sent)}")
    return m, now, sent, calls


def _wait(cond, sec=5.0):
    end = time.time() + sec
    while time.time() < end and not cond():
        time.sleep(0.01)
    assert cond()


def _today(m):
    return m.ledger()[1]


def _run(m, now):
    return m.execute(signer_cls=lambda k: object(), now=now)


def test_async_gives_the_same_ledger_and_rows_as_sync(tmp_path, monkeypatch):
    """同じ 1 件を、同期（今まで）と、別スレッドで待つ形で送る：帳簿の数と記録の行の中身が同じ。"""
    out = {}
    for mode in ("sync", "async"):
        d = tmp_path / mode
        d.mkdir()
        m, now, sent, _ = _setup(d, monkeypatch)
        monkeypatch.setattr(m, "ASYNC_RECEIPT", mode == "async")
        r = _run(m, now)
        assert len(sent) == 1
        if mode == "async":
            assert r["sent"] == [] and r["pending"][0]["tx"] == "0xh1"       # この回は「送った・結果待ち」だけ
            _wait(lambda: m._DONE)
            r = _run(m, now)                                                    # 次の回の頭で帳簿に入る
            assert m.held_usd() == 0 and not m._DONE and not m.chain_busy("base")
            assert (m.jload_strict(m.pending_path()).get("jobs") or {}) == {}
        t = _today(m)
        row = dict(r["sent"][0])
        hist = json.loads(m.OUT.with_name("ai_live_sent.json").read_text(encoding="utf-8"))["sent"]
        assert len(hist) == 1 and hist[0]["tx"] == row["tx"]
        for k in ("intent_age_ms", "age_at_send_ms", "check_ms", "stage_ms", "sent_at"):      # 時間の計測だけは回ごとに違う
            assert k in row
            row.pop(k)
        out[mode] = ({k: t.get(k) for k in ("loss_usd", "sent", "landed", "reverted", "profit_usd")}, row, len(m.ledger()[0]["_sent_hashes"]), len(sent))
    assert out["sync"] == out["async"]
    assert out["sync"][0]["sent"] == 1 and out["sync"][0]["landed"] == 1 and out["sync"][0]["profit_usd"] == 1.0 and out["sync"][1]["block"] == 16


def test_other_chain_goes_out_while_first_receipt_is_pending_and_same_chain_waits(tmp_path, monkeypatch):
    gate = threading.Event()
    m, now, sent, _ = _setup(tmp_path, monkeypatch, units=(("cx_a", "base", CTR), ("cx_b", "base", CTR), ("cx_c", "arbitrum", CTR)), hold_receipt=gate)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    try:
        t0 = time.time()
        r = _run(m, now)
        assert time.time() - t0 < 3                                         # 受領書を待たずに戻る
        assert [(a[0], a[2]) for a in sent] == [("base", CTR), ("arbitrum", CTR)], r["skipped"]      # 別のチェーンは出る。同じチェーンの 2 件目は出ない
        assert "結果を待っている" in r["skipped"]["cx_b@base"]
        cost = sum(x["worst_usd"] for x in r["pending"])
        assert m.held_usd() > 0 and abs(m.held_usd() - sum(j["cost"] for j in m.jload_strict(m.pending_path())["jobs"].values())) < 1e-12
        assert round(m.held_usd(), 4) == round(cost, 4)
        assert _today(m)["loss_usd"] == 0 and _today(m)["sent"] == 0       # 帳簿は結果が出るまで動かない（通知が誤って鳴らない）
        assert m.others_loss() == m.held_usd()                             # でも 1 日の上限の計算には入っている
        r2 = _run(m, now)
        assert len(sent) == 2 and not r2["sent"]                            # 結果待ちの間、同じ依頼をもう一度は送らない
    finally:
        gate.set()
    _wait(lambda: len(m._DONE) == 2)
    assert m.held_usd() > 0                                                 # 帳簿に入るまで、押さえは外さない
    r3 = _run(m, now + 61)
    assert sorted(x["unit"] for x in r3["sent"]) == ["cx_a", "cx_c"] and _today(m)["sent"] == 2 and _today(m)["landed"] == 2
    assert [a[0] for a in sent][2:] == ["base"] and sent[2][3] != sent[0][3]      # 結果が出たので、同じチェーンの次（cx_b）が出る
    assert [x["unit"] for x in r3["pending"]] == ["cx_b"] and m.held_usd() > 0
    _wait(lambda: m._DONE)


def test_held_amount_counts_against_the_daily_limit(tmp_path, monkeypatch):
    m, now, sent, _ = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    with m._SETTLE_LOCK:
        m._HELD["x"] = 2.0                # ほかのチェーンの結果待ち（1 日の上限 2 ドルの全部）
    r = _run(m, now)
    assert not sent and "1 日" in json.dumps(r["skipped"], ensure_ascii=False)
    with m._SETTLE_LOCK:
        m._HELD.clear()
    _run(m, now)
    assert len(sent) == 1


def test_no_send_when_the_hold_cannot_be_written(tmp_path, monkeypatch):
    m, now, sent, _ = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    real = m.jsave_atomic
    monkeypatch.setattr(m, "jsave_atomic", lambda p, d: (_ for _ in ()).throw(OSError("disk")) if Path(p).name == "ai_pending.json" else real(p, d))
    r = _run(m, now)
    assert not sent and r["skipped"] and m.held_usd() == 0 and not m.chain_busy("base")


def test_failed_send_releases_the_hold(tmp_path, monkeypatch):
    m, now, sent, _ = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    monkeypatch.setattr(m, "send_tx", lambda *a: (_ for _ in ()).throw(RuntimeError("nonce too low")))
    r = _run(m, now)
    assert r["skipped"] and m.held_usd() == 0 and not m.chain_busy("base") and m.jload_strict(m.pending_path()).get("jobs") == {}
    assert _today(m)["loss_usd"] == 0 and _today(m)["sent"] == 0


def test_missing_receipt_counts_the_worst_case(tmp_path, monkeypatch):
    m, now, sent, _ = _setup(tmp_path, monkeypatch, over={"eth_getTransactionReceipt": None})
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    r = _run(m, now)
    worst = m._HELD[next(iter(m._HELD))] if m._HELD else None
    _wait(lambda: m._DONE)
    worst = worst or m._DONE[0]["used"]
    r = _run(m, now)
    t = _today(m)
    assert t["unknown"] == 1 and t["sent"] == 1 and abs(t["loss_usd"] - round(worst, 6)) < 1e-9 and r["sent"][0]["status"] is None
    assert m.ledger()[0]["_last_send"]["cx_a"] == now                      # 受領書なしの後は、普通の間隔（60 秒）休む


def test_restart_carries_holds_and_fingerprints(tmp_path, monkeypatch):
    gate = threading.Event()
    m, now, sent, _ = _setup(tmp_path, monkeypatch, hold_receipt=gate)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    _run(m, now)
    held = m.held_usd()
    saved = m.pending_path().read_text(encoding="utf-8")
    hk = m.ledger()[0]["_sent_hashes"][-1]
    gate.set()
    _wait(lambda: m._DONE)
    # ---- 再起動：メモリは空、ファイルだけ残っている。帳簿も「送った回の書き込みの前」に戻す（その前に止まった最悪の形）----
    with m._SETTLE_LOCK:
        m._HELD.clear(), m._INFLIGHT.clear(), m._DONE.clear()
    m.pending_path().write_text(saved, encoding="utf-8")
    m.LEDGER.unlink()
    gate.clear()
    assert m.recover_pending() == 1
    assert m.held_usd() == held and m.chain_busy("base")                   # 押さえとチェーンの結果待ちが戻る
    assert hk in m.ledger()[0]["_sent_hashes"] and m.ledger()[0]["_last_send"]["cx_a"] == now      # 送り済みの印も戻る
    r = _run(m, now)
    assert len(sent) == 1 and not r["sent"]                                # 同じ依頼は 2 度送らない
    gate.set()
    _wait(lambda: m._DONE)
    r = _run(m, now)
    assert r["sent"][0]["tx"] == "0xh1" and _today(m)["sent"] == 1 and m.held_usd() == 0
    # ---- ハッシュを書く前に止まった行：最悪の額を損に数える ----
    j = json.loads(saved)
    k = next(iter(j["jobs"]))
    j["jobs"] = {"other": {**j["jobs"][k], "h": None}}                      # 別の送信（押さえの番号が違う）
    m.pending_path().write_text(json.dumps(j), encoding="utf-8")
    before = _today(m)["loss_usd"]
    assert m.recover_pending() == 1 and m.held_usd() == held and not m.chain_busy("base")
    r = _run(m, now)
    assert abs(_today(m)["loss_usd"] - before - round(held, 6)) < 2e-6 and _today(m)["unknown"] == 1 and "再起動" in r["sent"][-1]["settle_error"]
    assert m.held_usd() == 0 and m.jload_strict(m.pending_path())["jobs"] == {}
    # ---- 帳簿には入ったが、ファイルから消す前に止まった行：2 度数えない ----
    m.pending_path().write_text(saved, encoding="utf-8")
    assert k in m.ledger()[0]["_settled"]
    snap = dict(_today(m))
    assert m.recover_pending() == 0 and m.held_usd() == 0 and m.jload_strict(m.pending_path())["jobs"] == {}
    _run(m, now)
    assert dict(_today(m)) == snap
    # ---- 読めないファイル：引き継げない間は例外（常駐は execute を始めない）----
    m.pending_path().write_text("{broken", encoding="utf-8")
    with pytest.raises(Exception):
        m.recover_pending()


def test_results_are_booked_even_when_the_switch_is_gone(tmp_path, monkeypatch):
    m, now, sent, _ = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    _run(m, now)
    _wait(lambda: m._DONE)
    m.KILL.write_text("")
    r = _run(m, now)
    assert len(sent) == 1 and _today(m)["sent"] == 1 and r["sent"][0]["tx"] == "0xh1" and m.held_usd() == 0


def test_other_processes_read_the_holds_from_the_file(tmp_path, monkeypatch):
    m, now, sent, _ = _setup(tmp_path, monkeypatch)
    assert m.ASYNC_RECEIPT is False and m.held_usd() == 0
    m.jsave_atomic(m.pending_path(), {"jobs": {"a": {"cost": 0.25}, "b": {"cost": 0.5}}})
    assert m.held_usd() == 0.75 and m.others_loss() == 0.75               # deploy（別のプロセス）の上限の計算にも入る
    m.pending_path().write_text("{broken", encoding="utf-8")
    with pytest.raises(Exception):
        m.others_loss()


def test_units_with_intents_go_first_and_idle_units_skip_the_selector(tmp_path, monkeypatch):
    m, now, sent, _ = _setup(tmp_path, monkeypatch, units=(("cx_a", "base", CTR), ("cx_b", "arbitrum", CTR2)))
    b = m.board()
    b["cx_a"]["latest"]["intents"] = []
    monkeypatch.setattr(m, "board", lambda: json.loads(json.dumps(b)))
    assert m._hot(b, "cx_b", now) and not m._hot(b, "cx_a", now) and not m._hot(b, "nope", now)
    assert not m._hot({"cx_b": {**b["cx_b"], "last_ok": now - m.INTENT_MAX_AGE - 1}}, "cx_b", now)
    seen, real = [], m.selector_of
    monkeypatch.setattr(m, "selector_of", lambda src, entry: seen.append(1) or real(src, entry))
    order, real_gate = [], m.gate
    monkeypatch.setattr(m, "gate", lambda unit, bb: order.append(unit) or real_gate(unit, bb))
    _run(m, now)
    assert order == ["cx_b", "cx_a"] and len(seen) == 1 and [a[0] for a in sent] == ["arbitrum"]


def test_moonwell_goes_before_other_units_with_orders(tmp_path, monkeypatch):
    """12-30：ほかの bot を本番に戻した。依頼が重なったら、Moonwell をいちばん先に確かめる。依頼が無いときは、順番を取らない。"""
    m, now, sent, _ = _setup(tmp_path, monkeypatch, units=(("cx_a", "base", CTR), ("cx_b", "arbitrum", CTR2)))
    monkeypatch.setattr(m, "EV_UNITS", frozenset({"cx_b"}))
    b = m.board()
    assert m._hot(b, "cx_a", now) and m._hot(b, "cx_b", now)
    order, real_gate = [], m.gate
    monkeypatch.setattr(m, "gate", lambda unit, bb: order.append(unit) or real_gate(unit, bb))
    _run(m, now)
    assert order == ["cx_b", "cx_a"]
    b["cx_b"]["latest"]["intents"] = []
    monkeypatch.setattr(m, "board", lambda: json.loads(json.dumps(b)))
    order.clear()
    _run(m, now + 1)
    assert order == ["cx_a", "cx_b"]


def test_base_discount_goes_before_a_bigger_order_on_a_slower_chain(tmp_path, monkeypatch):
    """01-01：Base の割引買いは、入るまで 1.0 秒と 1.2 秒の間で取れる額が崖のように落ちる。ほかのチェーンの、見込みがもっと大きい依頼の確認（0.1〜0.3 秒）を待たせない。"""
    m, now, sent, _ = _setup(tmp_path, monkeypatch, units=(("cx_a", "arbitrum", CTR), ("cx_b", "base", CTR2)))
    assert m.FIRST == {"fb_sweep_comet"} and not m.FIRST & m.EV_UNITS
    b = m.board()
    b["cx_a"]["latest"]["intents"][0]["why"] = "純益 900.0 ドル"
    b["cx_b"]["latest"]["intents"][0]["why"] = "純益 5.0 ドル"
    monkeypatch.setattr(m, "board", lambda: json.loads(json.dumps(b)))
    order, real_gate = [], m.gate
    monkeypatch.setattr(m, "gate", lambda unit, bb: order.append(unit) or real_gate(unit, bb))
    _run(m, now)
    assert order == ["cx_a", "cx_b"]                                      # 印が無ければ、見込みの大きい順
    order.clear()
    monkeypatch.setattr(m, "FIRST", frozenset({"cx_b"}))
    _run(m, now + 1)
    assert order == ["cx_b", "cx_a"]
    order.clear()                                                          # Moonwell は、見込みの字が無い依頼でも、割引買いより先（前と同じ）
    monkeypatch.setattr(m, "EV_UNITS", frozenset({"cx_a"}))
    b["cx_a"]["latest"]["intents"][0]["why"] = "次の更新を待つ大口"
    _run(m, now + 2)
    assert order == ["cx_a", "cx_b"]


def test_intent_files_are_read_once_until_they_change(tmp_path, monkeypatch):
    m = B._load(tmp_path, monkeypatch)
    d = tmp_path / "intents"
    d.mkdir()
    f = d / "u.json"
    f.write_text(json.dumps({"t": 1, "intents": [{"chain": "base", "data": "0x1"}]}))
    reads, real = [], m.jload
    monkeypatch.setattr(m, "jload", lambda p, dflt=None: reads.append(1) or real(p, dflt))
    a = m._intent_file(f)
    a["intents"][0]["data"] = "0xchanged"                                 # 呼ぶ側が書き換えても、覚えた中身は変わらない
    assert m._intent_file(f)["intents"][0]["data"] == "0x1" and len(reads) == 1
    tmp = d / "u.json.tmp"
    tmp.write_text(json.dumps({"t": 2, "intents": []}))
    tmp.replace(f)
    assert m._intent_file(f) == {"t": 2, "intents": []} and len(reads) == 2
    f.write_text("{bro")
    assert m._intent_file(f) is None and m._intent_file(f) is None       # 読めないものは覚えない
    assert m._intent_file(d / "none.json") is None


def test_nonce_never_goes_back_within_the_process(tmp_path, monkeypatch):
    m = B._load(tmp_path, monkeypatch)
    assert m.nonce_pick("base", 7) == 7
    m.nonce_note("base", 7)
    assert m.nonce_pick("base", 7) == 8 and m.nonce_pick("base", 12) == 12 and m.nonce_pick("arbitrum", 3) == 3
    m.nonce_note("base", 6)                                                # 古い番号では戻さない
    assert m.nonce_pick("base", 7) == 8
    monkeypatch.setattr(m, "NONCE_KEEP_SEC", 0)                           # 時間が過ぎたら、読んだ番号をそのまま使う（出した取引が消えたとき、詰まり続けない）
    assert m.nonce_pick("base", 7) == 7


def test_waiter_falls_back_to_sleep_and_wakes_on_results(tmp_path, monkeypatch):
    m = B._load(tmp_path, monkeypatch)
    w = m.Waiter(tmp_path / "no_such_dir")
    t0 = time.time()
    assert w.wait(0.05) is False and 0.03 < time.time() - t0 < 1.0
    monkeypatch.setattr(m, "_WAITER", [w])
    threading.Timer(0.05, m._wake).start()
    t0 = time.time()
    w.wait(3)
    assert time.time() - t0 < 2
    if m.sys.platform.startswith("linux"):
        d = tmp_path / "intents"
        d.mkdir()
        w = m.Waiter(d)
        assert w.wait(0.01) is False and w.wd is not None

        def put():
            (d / "a.tmp").write_text("{}")
            (d / "a.tmp").replace(d / "a.json")
        threading.Timer(0.05, put).start()
        t0 = time.time()
        assert w.wait(3) is True and time.time() - t0 < 2
