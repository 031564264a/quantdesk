"""12-23 16:50：できたての「利息だけで割れる」借り手を Ethereum のログから拾い、非公開の口だけに送る（本番の liq_flash_l2）。
根拠：0xea80638d… の 7 回（Ethereum 26687531〜26691088）。割れる約 25 ブロック前に形ができ、10 分おきの一覧では 1 回しか間に合わなかった。"""
import time

import pytest

from test_interest_and_split_1223 import A, I, U, _it, b  # noqa: F401

C2 = "0x" + "bb" * 20
S = 10 ** 18


def _eth(b, monkeypatch, h0=1.00000004, day=0.00022, coll=A, logs=True):
    monkeypatch.setitem(b.CASH_TOKENS, "ethereum", {A})
    b.CHAINS["ethereum"] = {**b.CHAINS["arbitrum"], "chain_id": 1, "block_sec": 12.0, "pool": "0x" + "dd" * 20, "l1_fee_usd": 0.0}
    it, out, _ = _it(b, chain="ethereum", profit=11 * 10 ** 6, opens=0, native=1520, base=0.1e9, tip=0.05e9,
                     limits={"interest_max_usd": 10, "interest_max_gwei": {"ethereum": 10}, "max_gas_gwei": {"ethereum": 2}})
    it.ch.positions = lambda u: ([(A, 280_000_000, 6, 10 ** 8, 280.0)], [(coll, 333_000_000, 6, 10 ** 8, 333.0)])
    it.ch.balance_quote = lambda: int(0.0029 * S)
    sim, asked = b.rpc, []

    def rpc(c, m, p, *a, **k):
        asked.append((m, p))
        if m == "eth_blockNumber":
            return "0x64"
        if m == "eth_getLogs":
            return [{"topics": ["0x1", "0x2", "0x" + U[2:].rjust(64, "0")]}] if logs else []
        if m == "eth_call" and p[0]["to"] == b.MULTICALL3:
            h = h0 - (day if len(p) > 2 else 0)
            return "0x" + b.encode(["(bool,bytes)[]"], [[(True, b.encode(["uint256"] * 6, [1, 1, 0, 0, 0, int(h * S)]))]]).hex()
        return sim(c, m, p, *a, **k)
    b.rpc, b.head_of = rpc, lambda c: 100
    return it, out, asked


def test_fresh_position_is_armed_and_sent_privately_once(b, monkeypatch):
    it, out, asked = _eth(b, monkeypatch)
    seen = {}
    real = it.ch.send
    it.ch.send = lambda *a, private=False, **k: seen.update(private=private) or real(*a, **k)
    it.scan_fresh()
    (row,) = it.rows()
    assert row["user"] == U and 0 < row["due_at"] - time.time() < 30
    it.try_all([row], 1000)
    it.try_all([row], 1012)
    assert len(out) == 1 and seen["private"] is True                     # 1 回の割れに 1 本、非公開の口だけ
    _, ev, mf, tip, _ = out[0]
    assert ev["cap_gas"] == 500_000 and 5e9 < tip and mf * 500_000 <= 0.0029 * S      # 残高の中で払える
    n = len([1 for m, _ in asked if m == "eth_getLogs"])
    it.scan_fresh()
    assert len([1 for m, _ in asked if m == "eth_getLogs"]) == n         # 同じブロックは読み直さない


@pytest.mark.parametrize("kw", [{"h0": 1.05}, {"h0": 0.99}, {"day": 0.0}, {"day": -0.1}, {"logs": False}])
def test_far_broken_or_improving_positions_are_not_armed(b, monkeypatch, kw):
    it, _, _ = _eth(b, monkeypatch, **kw)
    it.scan_fresh()
    assert it.rows() == []


def test_pair_like_wsteth_weth_gets_a_sell_route_and_more_gas(b, monkeypatch):
    it, out, _ = _eth(b, monkeypatch, coll=C2)
    real = it.ch.send
    it.ch.send = lambda *a, private=False, **k: real(*a, **k)
    it.scan_fresh()
    it.try_all(it.rows(), 1000)
    best, ev, *_ = out[0]
    assert (best["collateral"], best["debt"], ev["cap_gas"]) == (C2, A, 800_000) and best["path"].startswith(C2[2:]) and best["path"].endswith(A[2:])


def test_rebuilt_position_can_be_sent_again_but_only_on_the_private_route(b, monkeypatch):
    it, _, _ = _eth(b, monkeypatch)
    it.fired[U] = time.time()
    it.scan_fresh()
    assert U not in it.fired
    monkeypatch.setattr(I, "PRIVATE", set())
    it.seen, it.fired[U] = None, time.time()
    it.scan_fresh()
    assert U in it.fired


def test_private_send_never_touches_the_public_route_and_costs_nothing_when_dropped(b, monkeypatch):
    it, _, _ = _eth(b, monkeypatch)
    ch, used = it.ch, []
    ch.__dict__.pop("send")
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: "0x02")
    monkeypatch.setattr(b, "preflight", lambda *a: None)
    monkeypatch.setattr(b.time, "sleep", lambda s: None)
    base = b.rpc

    def rpc(c, m, p, *a, **k):
        used.append(m)
        return {"qd_sendPrivate": "0xaa", "eth_getTransactionCount": "0x5", "eth_getTransactionReceipt": None}[m] if m in (
            "qd_sendPrivate", "eth_getTransactionCount", "eth_getTransactionReceipt") else base(c, m, p, *a, **k)
    b.rpc = rpc
    it.scan_fresh()
    (u, best), = it.find(it.rows(), 1000)
    t = it.fire(u, best, 1000)
    t.join(10)
    assert "qd_sendPrivate" in used and "eth_sendRawTransaction" not in used
    assert ch.s["private_dropped"] == 1 and ch.ledger.loss_today() == 0 and b.outbox("ethereum").wei == 0 and b.outbox("ethereum").last == -1
    assert U not in ch.inflight


def test_private_bid_beats_the_half_price_winners_when_the_balance_allows(b, monkeypatch):
    """勝者 4 回分（換算 4.5・5.1・7.1・9.1 gwei）を上回る。残高が足りないときは払える所まで。どちらも利益の 8 割を超えない。"""
    tips = {}
    for bal in (0.0029, 0.0065):
        it, out, _ = _eth(b, monkeypatch)
        real = it.ch.send
        it.ch.send = lambda *a, private=False, real=real, **k: real(*a, **k)
        it.ch.balance_quote = lambda bal=bal: int(bal * S)
        it.scan_fresh()
        it.try_all(it.rows(), 1000)
        _, ev, mf, tips[bal], _ = out[0]
        assert ev["gas_cost_cap_usd"] <= 0.8 * 11 and mf * 500_000 <= bal * S
    assert 5.1e9 < tips[0.0029] < 5.6e9 and 9.1e9 < tips[0.0065] < 10e9


def test_other_chains_keep_the_public_route_and_single_asset_rule(b):
    assert I.PRIVATE == I.FRESH == {"ethereum"}
    it, out, _ = _it(b)
    it.ch.positions = lambda u: ([(A, 1, 6, 10 ** 8, 1.0)], [(C2, 1, 6, 10 ** 8, 1.0)])
    assert it.position(U) is None
