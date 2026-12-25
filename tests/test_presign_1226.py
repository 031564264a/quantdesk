"""12-26 オーナー指示「1秒から0.6秒への短縮をしてください」：署名を、最後の確認（閉じ込めの確認）の答えを待つ間に進める。
守りは変えない：全部の確認が通るまで送らない／通らなければ署名は捨てる／値段は確認の後に決まった額を超えない／停止スイッチは署名の前と送る直前の両方で見る。"""
import importlib.util
import json
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("t_send_path", ROOT / "tests" / "test_send_path_1224.py")
P = importlib.util.module_from_spec(_s)
_s.loader.exec_module(P)
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"


class Sig:
    def __init__(self, sec=0.0):
        self.n, self.sec, self.at = 0, sec, []

    def sign_digest(self, d):
        self.n += 1
        self.at.append(time.time())
        time.sleep(self.sec)
        return 0, 1, 2


def _set(tmp_path, monkeypatch, over=None, ptoken=USDC, sig=None, trap_sec=0.3):
    base = {"eth_call": "0x" + f"{10 ** 6:064x}", "eth_sendRawTransaction": "0xabc"}
    m, now, _, calls = P._setup(tmp_path, monkeypatch, over={**base, **(over or {})})
    ask = m.rpc
    monkeypatch.setattr(m, "rpc", lambda c, me, p, timeout=15: hex(6) if me == "eth_call" and p[0].get("data") == "0x313ce567" else ask(c, me, p, timeout))
    if hasattr(m, "_real_send_tx"):
        monkeypatch.setattr(m, "send_tx", m._real_send_tx)
    monkeypatch.setattr(m, "EV_UNITS", frozenset({"cx_a"}))
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    b = m.board()
    b["cx_a"]["latest"]["intents"][0]["ptoken"] = ptoken
    monkeypatch.setattr(m, "board", lambda: json.loads(json.dumps(b)))
    old = m._sim_logs

    def slow(*a, **k):
        time.sleep(trap_sec)
        return old(*a, **k)
    monkeypatch.setattr(m, "_sim_logs", slow)
    sig = sig or Sig(0.2)
    monkeypatch.setattr(m, "cached_signer", lambda *a: sig)
    return m, now, calls, sig


@pytest.fixture
def real_send(monkeypatch):
    """_setup は send_tx をにせものに替える。ここでは本物を使う（署名と送信の口だけがにせもの）。"""
    keep = P.B._load

    def load(tmp_path, mp):
        m = keep(tmp_path, mp)
        m._real_send_tx = m.send_tx
        return m
    monkeypatch.setattr(P.B, "_load", load)


def _sent(calls):
    return [c for c in calls if c[1] == "eth_sendRawTransaction"]


def test_signature_overlaps_the_last_check_and_is_used(tmp_path, monkeypatch, real_send):
    m, now, calls, sig = _set(tmp_path, monkeypatch)
    rep = P._run(m, now)
    assert len(_sent(calls)) == 1 and sig.n == 1, rep                     # 署名は 1 回だけ（先に進めた 1 本を使った）
    P._wait(lambda: m._DONE)
    st = m._DONE[0]["row"]["stage_ms"] if "stage_ms" in m._DONE[0].get("row", {}) else m._SEND_MS
    assert st.get("presigned") is True and st["sign_ms"] < 150


@pytest.mark.parametrize("bad", ["trap", "less", "zero"])
def test_never_sends_when_a_check_fails_even_if_already_signed(tmp_path, monkeypatch, real_send, bad):
    m, now, calls, sig = _set(tmp_path, monkeypatch)
    why = {"trap": (False, "閉じ込めの恐れ", None), "less": (True, "", -5.0), "zero": (False, "純益がガス代以下", -1.0)}[bad]
    monkeypatch.setattr(m, "no_trap_check", lambda *a: (time.sleep(0.3), why)[1])
    rep = P._run(m, now)
    assert sig.n <= 1 and not _sent(calls) and "cx_a@base" in rep["skipped"]
    assert not m._PRESIGN and P._today(m)["loss_usd"] == 0                 # 残さない・損に数えない


def test_kill_after_signing_stops_the_send(tmp_path, monkeypatch, real_send):
    m, now, calls, sig = _set(tmp_path, monkeypatch)
    real = m.fee_plan

    def plan(*a):
        r = real(*a)
        if sig.n:                      # 署名が進んだ後、値段が決まった直後に停止スイッチが置かれた
            m.KILL.write_text("")
        return r
    monkeypatch.setattr(m, "fee_plan", plan)
    P._run(m, now)
    assert not _sent(calls)


def test_wrong_guess_is_signed_again_at_the_checked_price(tmp_path, monkeypatch, real_send):
    """見込みが外れたら（契約の答えが実際に残る額と違う）、先の署名は使わず、確認で決まった値段で署名し直す。"""
    m, now, calls, sig = _set(tmp_path, monkeypatch, over={"eth_call": "0x" + f"{3 * 10 ** 6:064x}", "eth_getBlockByNumber": {"baseFeePerGas": hex(10 ** 10)}})
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {base: 100}\n")
    asked = []
    real = m.tx_fields
    monkeypatch.setattr(m, "tx_fields", lambda *a: asked.append(a) or real(*a))
    P._run(m, now)
    assert len(_sent(calls)) == 1
    gas, fee = asked[-1][4], asked[-1][5]
    assert gas * fee / 1e18 * 3000 <= 1.0                              # 払う上限は、確かめた受け取り（1 ドル）を超えない


def test_adopt_only_equal_or_slightly_cheaper():
    s = importlib.util.spec_from_file_location("ai_live_x", ROOT / "live" / "ai_live.py")
    a = importlib.util.module_from_spec(s)
    s.loader.exec_module(a)
    pre = {"gas": 100, "max_fee": 1000, "tip": 100}
    assert a.adopt_fee(pre, 100, 1005, 100, 500)
    assert not a.adopt_fee(pre, 100, 999, 100, 500)       # 決まった値段より高い
    assert not a.adopt_fee(pre, 100, 1100, 100, 500)      # 安すぎる
    assert not a.adopt_fee(pre, 101, 1005, 100, 500)      # ガスの量が違う
    assert not a.adopt_fee(pre, 100, 1005, 100, 1001)     # 次のブロックに入れない
    assert not a.adopt_fee(None, 100, 1005, 100, 500)


def test_presign_guess_needs_a_known_cash_token(tmp_path, monkeypatch, real_send):
    m, now, calls, sig = _set(tmp_path, monkeypatch, ptoken="0x" + "77" * 20)
    P._run(m, now)
    assert len(_sent(calls)) == 1 and m._SEND_MS.get("presigned") is False      # 見込めなければ、今までどおり確認の後に署名


def test_prices_are_refreshed_before_they_expire(tmp_path, monkeypatch):
    m = P.B._load(tmp_path, monkeypatch)
    asked = []

    class R:
        def json(self):
            return {"coins": {"coingecko:ethereum": {"price": 2000.0 + len(asked)}}}
    monkeypatch.setattr(m.requests, "get", lambda url, timeout=0: asked.append(url) or R())
    m._PRICES.clear()
    m.warm_prices()
    m.warm_prices()
    assert len(asked) == 1 and m._llama_usd("coingecko:ethereum") == 2001.0 and len(asked) == 1
    t, px = m._PRICES["coingecko:ethereum"]
    m._PRICES["coingecko:ethereum"] = (t - m.PRICE_TTL / 2 - 1, px)
    m.warm_prices()
    assert len(asked) == 2 and m.WARM_SEC + 10 < m.PRICE_TTL / 2 + 1
    monkeypatch.setattr(m.requests, "get", lambda url, timeout=0: (_ for _ in ()).throw(OSError()))
    m._PRICES["coingecko:ethereum"] = (t - 100, px)
    m.warm_prices()
    assert m._llama_usd("coingecko:ethereum") is None      # 読めなければ古い値段は使わない（送らない）


def test_practice_reads_the_newer_scoreboard(tmp_path, monkeypatch):
    """サーバーには成績表が 2 つあり、止まった古いほうにも同じ単位の行が残っていて、練習が 1 回も動かなかった。"""
    m = P.B._load(tmp_path, monkeypatch)
    new, old = tmp_path / "a.json", tmp_path / "b.json"
    new.write_text(json.dumps({"board": {"u": {"last_ok": 20, "latest": {"practice": {"chain": "base"}}}}}))
    old.write_text(json.dumps({"board": {"u": {"last_ok": 10, "latest": {}}}}))
    monkeypatch.setattr(m, "SB", [new, old])
    assert m.practice_input_of("u") == {"chain": "base"} and m.practice_input_of("none") == {}
