"""12-22 オーナー許可：清算の本番 bot のチップを、今の上限の中で利益に応じて上げる。"""
import threading
import importlib.util
import random
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
G = 10 ** 9


def load(name):
    s = importlib.util.spec_from_file_location(f"tip_{name}", ROOT / f"live/bots/{name}/bot.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


BOTS = [load("liq_flash_l2"), load("liq_morpho_base")]
LIM = {"x_per_tx_usd": 1, "n_daily_loss_usd": 2, "max_gas_gwei": {"base": 0.5, "polygon": 500, "ethereum": 0.7, "arbitrum": 0.5, "celo": 250}}


@pytest.mark.parametrize("b", BOTS)
def test_tip_grows_with_profit_and_stops_at_limits(b):
    f = lambda p, loss=0.0: b.bid("base", p, int(.006 * G), int(.001 * G), 1_200_000, 1475.0, 0.02, LIM, loss, 10 ** 18)  # noqa: E731
    small, mid, big = f(0.03), f(0.5), f(60)
    assert small[1] == int(.001 * G) and small[1] < mid[1] < big[1]
    assert big[0] <= 0.5 * G and big[1] > 0.4 * G                     # ガス価格の上限の中で上がる
    assert f(60, loss=1.7)[1] < big[1]                                # その日の損が増えたら控える
    assert f(60, loss=2.0) == (2 * int(.006 * G) + int(.001 * G), int(.001 * G))   # 残りが無ければ標準（preflight が見送る）


@pytest.mark.parametrize("b", BOTS)
def test_double_base_no_longer_blocks_when_it_fits_the_cap(b):
    mf, tip = b.bid("polygon", 560, 250 * G, 30 * G, 1_200_000, 0.1, 0, LIM, 0, 10 ** 20)      # 前は 2×250+30=530 > 500 で必ず見送り
    assert mf <= 500 * G and tip > 78 * G                              # 勝者のチップは 78 gwei
    assert b.bid("polygon", 560, 480 * G, 30 * G, 1_200_000, 0.1, 0, LIM, 0, 10 ** 20)[0] > 500 * G   # 余裕が残せなければ今までどおり見送り
    assert b.bid("scroll", 560, G, 1, 1_200_000, 1475, 0, LIM, 0, 10 ** 20) == (2 * G + 1, 1)          # 表に無いチェーン
    m, t = b.bid("arbitrum", 560, int(.01 * G), 0, 2_500_000, 1475, 0, LIM, 0, 10 ** 20)      # 12-23：Arbitrum も今はチップの高い順。上げるが、1 回の上限は超えない
    assert t > 0 and 2_500_000 * m / 1e18 * 1475 <= LIM["x_per_tx_usd"]
    assert b.bid("base@x", 60, int(.006 * G), 0, 1_200_000, 1475, .02, LIM, 0, 10 ** 20)[1] > .4 * G


@pytest.mark.parametrize("b", BOTS)
def test_never_passes_more_than_the_limits(b, tmp_path, monkeypatch):
    monkeypatch.setattr(b, "KILL", tmp_path / "KILL")
    led, r = b.Ledger(tmp_path / "l.json"), random.Random(1)
    passed = 0
    for _ in range(20000):
        ch = r.choice(list(LIM["max_gas_gwei"]))
        cap = LIM["max_gas_gwei"][ch] * G
        base, tip, gas = int(cap * r.random() ** 3), int(cap * r.random() ** 4), r.randint(300_000, 3_000_000)
        native, profit, loss = r.choice([0.1, 7, 1475]), 10 ** r.uniform(-2, 3), r.choice([0, 1.2, 1.99])
        bal = r.choice([None, 10 ** 15, 10 ** 20])
        led.d = {led.today(): {"loss_usd": loss}}
        mf, t = b.bid(ch, profit, base, tip, gas, native, 0.02, LIM, loss, bal)
        assert t >= tip and mf >= t
        cost = gas * mf / 1e18 * native + 0.02
        if b.preflight(cost, LIM, led, ch, mf, base) is None:
            passed += 1
            assert mf <= cap and cost <= 1.000001 and loss + cost <= 2.000001 and mf >= base + t
            if t > tip:
                assert bal and gas * mf <= bal
                assert cost <= profit * 0.8 - b.SAFETY_USD + 1e-6     # チップを上げたせいで赤字にならない
    assert passed > 1000


def test_flash_bot_sends_with_the_raised_tip(tmp_path, monkeypatch):
    b = BOTS[0]
    sent = []
    monkeypatch.setattr(b, "MODE", "send")
    monkeypatch.setattr(b, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(b, "log_event", lambda e: sent.append(e))
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: sent.append(tx) or "0xraw")
    rec = {"status": "0x1", "gasUsed": hex(1_000_000), "effectiveGasPrice": hex(G // 2)}
    monkeypatch.setattr(b, "rpc", lambda n, m, p: {"eth_getTransactionCount": "0x1", "eth_sendRawTransaction": "0xh", "eth_getTransactionReceipt": rec}[m])
    monkeypatch.setattr(b.time, "sleep", lambda s: None)
    c = b.Chain("base", {"pool": "0x" + "8f" * 20, "block_sec": 2, "log_chunk": 1000, "chain_id": 8453, "router": "0x" + "26" * 20,
                         "wnative": "0x4200000000000000000000000000000000000006", "l1_fee_usd": 0.02}, {}, LIM, b.Ledger(tmp_path / "l.json"), None)
    c.contract = "0x" + "cc" * 20
    c._quotes = {"bal": b.submit(lambda: 10 ** 18)}
    c.reserves = {}
    base = int(.006 * G)
    monkeypatch.setattr(c, "ask_quotes", lambda h: None)
    monkeypatch.setattr(c, "quotes", lambda h: (1475.0, (base, base * 2 + 1000, 1000)))
    monkeypatch.setattr(c, "simulate", lambda u: {"collateral": "0x" + "aa" * 20, "debt": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "amount": 1,
                                                  "path": "00", "profit": 60_000_000, "profit_usd": 60.0, "debt_price": 10 ** 8, "debt_dec": 6})
    c.handle("0x" + "bb" * 20, 1)
    for _ in range(500):                 # 受領書は裏で待つ（12-23）
        if not c.inflight:
            break
        threading.Event().wait(0.01)
    tx = next(e for e in sent if "maxPriorityFeePerGas" in e)
    assert tx["maxPriorityFeePerGas"] > 0.4 * G and tx["maxFeePerGas"] <= 0.5 * G and c.s["landed"] == 1
    assert any(e.get("tip_gwei", 0) > 0.4 and e["event"] == "sent" for e in sent)


@pytest.mark.parametrize("b", BOTS)
def test_small_or_unread_balance_never_makes_a_working_send_fail(b):
    a = ("base", 60, int(.006 * G), int(.001 * G), 1_200_000, 1475.0, 0.02, LIM, 0)
    mf, tip = b.bid(*a, 3 * 10 ** 14)
    assert mf * 1_200_000 < 3 * 10 ** 14 and tip > .1 * G
    assert b.bid(*a, None) == (int(.013 * G), int(.001 * G))
