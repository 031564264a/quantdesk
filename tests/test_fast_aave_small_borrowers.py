"""12-18 18:20（オーナー指示「Mantle を毎ブロック見る」）：速い paper bot の借り手集めを直す。
Borrow・Repay・LiquidationCall の相手を集める／遡りの失敗で諦めない／再起動で続きから／大口も見張る。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    s = importlib.util.spec_from_file_location("fast_aave_small_t", ROOT / "bots" / "fast_aave_small" / "bot.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_collects_three_kinds_keeps_position_on_error_and_resumes(monkeypatch, tmp_path):
    b = load()
    monkeypatch.setattr(b, "HERE", tmp_path)
    cfg = {"pool": "0x" + "45" * 20, "block_sec": 2.0, "log_chunk": 2000, "gas_usd": 0.03}
    pad = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    u_b, u_r, u_l = "0x" + "b1" * 20, "0x" + "c2" * 20, "0x" + "d3" * 20
    st = {"fail_below": 980_000}

    def get_logs(chain, addr, topic, lo, hi, *a):
        if lo < st["fail_below"]:
            raise RuntimeError("eth_getLogs requires an API key")
        if topic == b.T_BORROW and lo <= 999_000 <= hi:
            return [{"topics": [topic, pad("0x" + "11" * 20), pad(u_b)]}]
        if topic == b.T_REPAY and lo <= 995_000 <= hi:
            return [{"topics": [topic, pad("0x" + "11" * 20), pad(u_r), pad("0x" + "99" * 20)]}]
        if topic == b.T_LIQ and lo <= 990_000 <= hi:
            return [{"topics": [topic, pad("0x" + "11" * 20), pad("0x" + "22" * 20), pad(u_l)]}]
        return []
    monkeypatch.setattr(b, "get_logs", get_logs)
    c = b.Chain("mantle", cfg, {})
    c.collect_borrowers(1_000_000)
    assert c.users == {u_b, u_r, u_l}
    assert c.back == 980_000 and c.s["backfill_fails"] == 1 and "backfill_stopped" not in c.s     # 失敗した所で止まり、位置は残る
    st["fail_below"] = 0                                    # 提供元が直った
    c2 = b.Chain("mantle", cfg, {})                         # 再起動
    c2.collect_borrowers(1_000_000)
    assert c2.users == {u_b, u_r, u_l} and c2.back == 940_000      # 続きから 20 区間


def test_large_debt_is_watched():
    b = load()
    assert b.DEBT_MAX >= 1_000_000 and "mantle" in b.CHAINS
