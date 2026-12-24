"""12-24 オーナー決定「Arc のお金の数え方の提案を送る係に入れますか → はい」（notes/proposals/2026-12-24-arc-cash-counting.md）。
Arc は USDC がガスの通貨で、USDC の動きは 0xffff…fffe の Transfer（18 桁）に 1 回ずつ写り、ERC20 のときは 0x3600… の Transfer（6 桁）も出る。
送る係は写しだけを native 1 本として数える。下のログは本物の受領書 0xa6094d43…（ブロック 34681023、相手の残り +64.029948 USDC）の Transfer 全部。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from live import ai_live  # noqa: E402

MIRROR, USDC = ai_live.NATIVE_MIRROR["arc"]
CIRBTC = "0x171a4217b86a807a64eb94757db6849fb4bdbaa0"
BOT, SINK, POOL = "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x2777545149f023c257f6f096f0f94f175c3c4cd1", "0x82916bee18fcef517b26c72d7cb5f13694e1db41"
ROWS = [      # (ログを出した番地, から, へ, 量)
    ("0xfffffffffffffffffffffffffffffffffffffffe", "0x34cd04070dd72b14e241112f6d83812df5af7fcd", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", 4677043650000000000000),
    ("0x3600000000000000000000000000000000000000", "0x34cd04070dd72b14e241112f6d83812df5af7fcd", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", 4677043650),
    ("0x171a4217b86a807a64eb94757db6849fb4bdbaa0", "0x17288dfc86205301064577b98b02b81017e6f79c", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", 11371096),
    ("0xfffffffffffffffffffffffffffffffffffffffe", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x17288dfc86205301064577b98b02b81017e6f79c", 4672371281000000000000),
    ("0x3600000000000000000000000000000000000000", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x17288dfc86205301064577b98b02b81017e6f79c", 4672371281),
    ("0xfffffffffffffffffffffffffffffffffffffffe", "0x82916bee18fcef517b26c72d7cb5f13694e1db41", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", 4736401229000000000000),
    ("0x3600000000000000000000000000000000000000", "0x82916bee18fcef517b26c72d7cb5f13694e1db41", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", 4736401229),
    ("0x171a4217b86a807a64eb94757db6849fb4bdbaa0", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x82916bee18fcef517b26c72d7cb5f13694e1db41", 11371096),
    ("0xfffffffffffffffffffffffffffffffffffffffe", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x34cd04070dd72b14e241112f6d83812df5af7fcd", 4677043650000000000000),
    ("0x3600000000000000000000000000000000000000", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x34cd04070dd72b14e241112f6d83812df5af7fcd", 4677043650),
    ("0xfffffffffffffffffffffffffffffffffffffffe", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x2777545149f023c257f6f096f0f94f175c3c4cd1", 64029948000000000000),
    ("0x3600000000000000000000000000000000000000", "0x554550794ac35aa5675e71cf4e2b78e3578fa4d2", "0x2777545149f023c257f6f096f0f94f175c3c4cd1", 64029948),
]


def log(tok, frm, to, n):
    return {"address": tok, "topics": [ai_live.T_TRANSFER, "0x" + frm[2:].rjust(64, "0"), "0x" + to[2:].rjust(64, "0")], "data": hex(n)}


LOGS = [log(*r) for r in ROWS]


@pytest.fixture(autouse=True)
def _me(monkeypatch):
    """相手の受け取り口を OWNER、相手の契約を自分の契約とみなす。値段は外に聞かない。"""
    monkeypatch.setattr(ai_live, "OWNER", SINK)
    monkeypatch.setattr(ai_live, "native_usd", lambda chain: 1.0 if chain == "arc" else 1500.0)
    monkeypatch.setattr(ai_live, "rpc", lambda *a, **k: (_ for _ in ()).throw(AssertionError("RPC を呼ばない")))


def delta(logs):
    return ai_live.cash_delta("arc", BOT, logs, ai_live.CASH["arc"])


def test_table():
    assert ai_live.CASH["arc"] == {USDC: "usd"} and ai_live.NATIVE_CG["arc"] == "usd-coin" and "arc" not in ai_live.PROBE_FIRST
    assert MIRROR == "0xfffffffffffffffffffffffffffffffffffffffe" and USDC == "0x3600000000000000000000000000000000000000"
    assert len(ROWS) == 12 and sum(r[0] == MIRROR for r in ROWS) == sum(r[0] == USDC for r in ROWS) == 5


def test_real_receipt_counts_once():
    ok, why, usd = delta(LOGS)
    assert ok and why == "" and usd == pytest.approx(64.029948, abs=1e-9)       # 2 倍（128.06）でも「閉じ込め」でもない
    # 送ってよいかの判断：ガス 0.985 ドルを引いてプラス
    assert ai_live.no_trap_check("arc", BOT, "0x", 0.985, logs=type("F", (), {"result": lambda self: LOGS})()) == (True, "", pytest.approx(63.044948, abs=1e-6))


def test_value_only_move_is_counted():
    # ERC20 を通さない受け取り（value）は写しの 1 本だけが出る
    ok, _, usd = delta([log(MIRROR, POOL, BOT, 3 * 10 ** 18)])
    assert ok and usd == pytest.approx(3.0)
    ok, _, usd = delta([log(MIRROR, BOT, POOL, 2 * 10 ** 18)])
    assert ok and usd == pytest.approx(-2.0)


def test_erc20_logs_alone_count_nothing_so_nothing_is_sent():
    only = [lg for lg in LOGS if lg["address"] != MIRROR]
    ok, _, usd = delta(only)
    assert ok and usd == 0                                                        # 写しが無ければ利益 0 と数える＝送らない側
    good, why, _ = ai_live.no_trap_check("arc", BOT, "0x", 0.03, logs=type("F", (), {"result": lambda self: only})())
    assert good is False and "ガス代以下" in why


def test_collateral_left_behind_is_a_trap():
    ok, why, usd = delta(LOGS + [log(CIRBTC, POOL, BOT, 5)])
    assert ok is False and "閉じ込め" in why and CIRBTC in why and usd is None
    # 写しの番地が別のチェーンに出たら、知らないトークンとして断る（Arc だけの特別扱い）
    ok, why, _ = ai_live.cash_delta("base", BOT, [log(MIRROR, POOL, BOT, 10 ** 18)], ai_live.CASH["base"])
    assert ok is False and "閉じ込め" in why


def test_mirror_and_native_together_are_refused():
    both = LOGS + [log(ai_live.NATIVE_PSEUDO, POOL, BOT, 10 ** 18)]
    ok, why, usd = delta(both)
    assert ok is False and "数えられない" in why and usd is None


def test_balance_way_counts_native_once():
    # 残高で見る方法（_probe_net の形）：ERC20 の残高と native の残高は同じお金。native だけを数える
    ok, _, usd = ai_live._net_usd("arc", {USDC: 64029948, ai_live.NATIVE_PSEUDO: 64029948 * 10 ** 12, POOL: 0}, ai_live.CASH["arc"])
    assert ok and usd == pytest.approx(64.029948)
    ok, why, _ = ai_live._net_usd("arc", {ai_live.NATIVE_PSEUDO: 10 ** 18, CIRBTC: 1}, ai_live.CASH["arc"])
    assert ok is False and "閉じ込め" in why


def test_price_missing_means_no_send(monkeypatch):
    monkeypatch.setattr(ai_live, "native_usd", lambda chain: None)
    ok, why, _ = delta(LOGS)
    assert ok is False and "値段" in why


def test_other_chains_unchanged():
    usdc_base = next(t for t, k in ai_live.CASH["base"].items() if k == "usd")
    ai_live._DEC[("base", usdc_base)] = 6
    ok, _, usd = ai_live.cash_delta("base", BOT, [log(usdc_base, POOL, BOT, 5_000_000)], ai_live.CASH["base"])
    assert ok and usd == pytest.approx(5.0)
