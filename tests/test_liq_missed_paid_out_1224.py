"""12-24 meta（P198）：清算の最後に、利益を受け取り専用の番地へ渡した分も「残った額」に数える。
見本は Sei の 0x64982256eb8128bb54fbe0c765f6647f861c9203c0030e61c123923ce58f84fd（受領書の送金をそのまま縮めたもの）。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT, EOA, SINK = "0x6e8f0ac28124665b62fcc62b171c20e4b7c3848e", "0x59633878c25ad6bb2637f5744508166acfb054ff", "0xe24529a5c2f6aeb3f3ba5f1d5358745acc69df8c"
WSEI, USDT0, USDC = "0xe30fedd158a2e3b13e9badaeabafc5516e95e8c7", "0x9151434b16b9763660705744891fa906f660ecc5", "0xe15fc38f6d8c56af07bbcbe3baf5708a2bf42392"
CDEBT, CCOLL = "0xa26b9bfe606d29f16b5aecf30f9233934452c4e2", "0xa82a40324dbf7b57e87bd07c9e1d722e9754be9b"
P1, P2 = "0xcca2352200a63eb0aaba2d40ba69b1d32174f285", "0xf62bd525e82577a162de88bd70de032a62675237"


def unit():
    pytest.importorskip("eth_abi")
    sp = importlib.util.spec_from_file_location("u_liq_missed_1224", ROOT / "bots/u_liq_missed/unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def receipt(m, tail):
    pad = lambda a: "0x" + "0" * 24 + a[2:]
    v3 = next(k for k, v in m.T_SWAPS.items() if v == "v3")
    rows = [("t", WSEI, P1, BOT, 327643187454540383020788), ("t", WSEI, BOT, CDEBT, 308591480039427364435300), ("e", CDEBT),
            ("t", USDT0, CCOLL, BOT, 9999592225), ("e", CCOLL), ("t", USDC, P2, BOT, 9987478873), ("t", USDT0, BOT, P2, 9999248043),
            ("s", P2), ("t", USDC, BOT, P1, 9987478873), ("s", P1)] + tail
    logs = []
    for i, r in enumerate(rows):
        lg = {"logIndex": hex(i), "address": r[1], "data": "0x" + "0" * 64, "topics": ["0x" + "11" * 32]}
        if r[0] == "t":
            lg.update(topics=[m.T_TRANSFER, pad(r[2]), pad(r[3])], data="0x" + hex(r[4])[2:].rjust(64, "0"))
        elif r[0] == "s":
            lg["topics"] = [v3, pad(BOT), pad(BOT)]
        logs.append(lg)
    return {"from": EOA, "logs": logs}


def test_profit_sent_to_a_sink_is_counted(monkeypatch):
    m = unit()
    r = m.cashout(receipt(m, [("t", WSEI, BOT, SINK, 19051707415113018585488)]), BOT)
    assert r["paid"] == {WSEI: "19051707415113018585488"} and list(r["kept"]) == [USDT0]
    monkeypatch.setattr(m, "llama_usd", lambda c, t, cache: {WSEI: 0.0305}.get(t, 1.0))
    monkeypatch.setattr(m, "decimals", lambda c, t, cache: 18 if t == WSEI else 6)
    k = m.kept_usd("sei", r, {})
    assert 581 < k < 582
    assert not m.unrealized({"net_usd": 937.55, "kept_usd": k}) and m.unrealized({"net_usd": 937.55, "kept_usd": 0.3438})


def test_lenders_pools_and_burns_are_not_profit():
    m = unit()
    assert m.cashout(receipt(m, []), BOT)["paid"] == {}
    for to in (P1, CDEBT, WSEI, "0x" + "0" * 40, "0x" + "0" * 36 + "dead", EOA):       # プール・返済先・トークン・燃やす番地・送信者
        assert m.cashout(receipt(m, [("t", WSEI, BOT, to, 5)]), BOT)["paid"] == {}, to
    # 貸し手への返済の後に清算の記録が続くなら、最後の口ではない
    assert m.cashout(receipt(m, [("t", WSEI, BOT, SINK, 5), ("e", CDEBT)]), BOT)["paid"] == {}


def test_old_rows_are_read_again_once():
    s = (ROOT / "bots/u_liq_missed/unit.py").read_text(encoding="utf-8")
    assert '"paid" not in e["route"] and unrealized(e)][:5]' in s and 'e["route"].setdefault("paid", {})' in s
