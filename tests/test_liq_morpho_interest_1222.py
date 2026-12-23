"""Base の Morpho の本番 bot：前の更新からの利息を足して健全度を見る（12-22 稼ぎ手）。
数字は実際の清算の 1 つ前のブロックの状態（公開 RPC で読んだ。notes/fb/2026-12-22-2345-morpho-interest.md）。"""
import importlib.util
from pathlib import Path

import pytest
from eth_abi import encode

spec = importlib.util.spec_from_file_location("liq_morpho_interest_bot", Path(__file__).resolve().parents[1] / "live/bots/liq_morpho_base/bot.py")
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)

# (名前, 清算の時刻, 前の更新, 利率, 借入の合計, 持分の合計, 借り手の持分, 担保, 値段, lltv)
CASES = [
    ("base 73530622", 1797896500, 1797896476, 1950968044, 38283832801289, 36079170441177462321, 68290607631045, 153934240, 753190130000000000000000000000000000, 625 * 10 ** 15),
    ("kaia 235707674", 1797913628, 1797827992, 56387079156, 15147061863229914499987, 14242293562702172786341272180, 14240403582503516158976927205,
     15693374144012681338562, 1127594830000000000000000000000000000, 86 * 10 ** 16),
    ("arbitrum 534680472", 1797657187, 1797234848, 21910488986, 244109637, 202277567498416, 158261797313005, 210674031789558218095, 10 ** 24, 915 * 10 ** 15),
    ("arbitrum 534574708", 1797626923, 1797626909, 4287103698, 390437364, 281343526864684, 25055798334975, 37184242953265350233, 1214431560000000000000000, 77 * 10 ** 16),
]


@pytest.mark.parametrize("c", CASES, ids=[c[0] for c in CASES])
def test_real_liquidations_are_visible_only_with_interest(c):
    _, at, last, rate, tba, tbs, bs, coll, price, lltv = c
    see = lambda t: bot.liquidatable(bot.to_assets(bs, bot.with_interest(tba, rate, t - last), tbs), coll, price, lltv)  # noqa: E731
    assert not see(last)      # 前の見方（利息なし）では見えない
    assert see(at)            # 清算されたブロックの時刻では見える
    assert not see(at - 10)   # 10 秒前はまだ健全（早すぎる試算をしない）


def test_with_interest_edges():
    assert bot.with_interest(1000, 0, 100) == 1000 and bot.with_interest(1000, 5, 0) == 1000 and bot.with_interest(1000, 5, -3) == 1000
    assert bot.with_interest(10 ** 18, 10 ** 9, 31_536_000) == pytest.approx(10 ** 18 * 2.718281828 ** 0.031536, rel=1e-6)


def make(monkeypatch, tag="pending", rate_ok=True):
    _, at, last, rate, tba, tbs, bs, coll, price, lltv = CASES[0]
    monkeypatch.setattr(bot.Bot, "save", lambda self: None)
    b = bot.Bot({}, None, None)
    b.s, b.tried, b.fails = {"errors": 0}, {}, {}
    m, u = "0x" + "11" * 32, "0x" + "22" * 20
    A = ["0x" + f"{i:040x}" for i in range(1, 5)]
    b.params = {m: (A[0], A[1], A[2], A[3], lltv)}
    b.watch = {f"{u}:{m}": {"market": m, "user": u, "lltv": lltv, "loan": A[0], "coll": A[1], "ldec": 6, "lpx": 1.0, "debt_usd": 72.0, "coll_usd_api": 116.0}}
    monkeypatch.setattr(bot, "BLOCK_TAG", [tag])
    w32 = lambda *v: b"".join(int(x).to_bytes(32, "big") for x in v)  # noqa: E731

    def fake(calls, chunk=None, workers=1):
        out = []
        for to, data in calls:
            s = data[:4]
            if s == bot.S_MKT:
                out.append((True, encode(["uint128"] * 6, [tba, tbs, tba, tbs, last, 0])))
            elif s == bot.S_POS:
                out.append((True, encode(["uint256", "uint128", "uint128"], [0, bs, coll])))
            elif s == bot.S_MC_BN:
                out.append((True, w32(1000)))
            elif s == bot.S_MC_TS:
                out.append((True, w32(at - 10)))
            elif s == bot.S_RATE:
                assert to == A[3] and len(data) == 4 + 32 * 11
                out.append((rate_ok, w32(rate) if rate_ok else b""))
            else:
                raise AssertionError(s.hex())
        return out
    monkeypatch.setattr(bot, "multicall", fake)
    seen = []
    monkeypatch.setattr(b, "handle", lambda w, bs_, c_, head, dl=None: seen.append(head) or True)
    b.snapshot()
    return b, {A[2]: price}, seen


def test_on_block_finds_borrower_at_the_right_block(monkeypatch):
    b, px, seen = make(monkeypatch)
    # pending の 1000 番が at-10 秒。1 ブロック 0.2 秒なので、head+1 の時刻が at になるのは head = 1049（12-23 に直した。前は 2 秒と置いて 1004 で試していた）
    for head in range(999, 1056):
        b.on_block(head, px)
    assert seen and 1044 <= seen[0] <= 1049
    assert b.s["interest_only"] == 1 and b.s["interest_only_last"]["head"] == seen[0]


def test_latest_tag_does_not_look_one_block_ahead(monkeypatch):
    b, px, seen = make(monkeypatch, tag="latest")
    for head in range(1000, 1057):
        b.on_block(head, px)
    assert seen and 1045 <= seen[0] <= 1050      # 1 ブロック 0.2 秒（12-23 に直した）


def test_without_rate_it_works_like_before(monkeypatch):
    b, px, seen = make(monkeypatch, rate_ok=False)
    for head in range(999, 1010):
        b.on_block(head, px)
    assert not seen and b.s["errors"] == 0


def test_rate_read_failure_keeps_the_bot_running(monkeypatch):
    b, px, seen = make(monkeypatch)
    monkeypatch.setattr(b, "read_rates", lambda full: (_ for _ in ()).throw(RuntimeError("x")))
    b.snapshot()
    b.on_block(1010, px)
    assert b.acc == {} and b.s["rate_errors"] == 1 and not seen
