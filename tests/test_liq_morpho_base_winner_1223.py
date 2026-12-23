"""12-23（監査 b）：他人の清算の「位置・ガスの単価・払った額」を記録に残す（負けた理由を後から 1 件ずつ見るため）。"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("liq_morpho_base_winner", Path(__file__).resolve().parents[1] / "live/bots/liq_morpho_base/bot.py")
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)


def run(monkeypatch, rc):
    b = bot.Bot.__new__(bot.Bot)
    b.s, b.routes, ev = {}, {}, []
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: rc)
    monkeypatch.setattr(bot, "log_event", ev.append)
    b.copy_route({"transactionHash": "0x01", "blockNumber": "0x10", "data": "0x"}, "0xaa")
    return [e for e in ev if e["event"] == "winner"]


def test_winner_position_and_cost(monkeypatch):
    # 0x87acdd8f の形：先頭の枠（2 番）・ガス 16 万
    w, = run(monkeypatch, {"logs": [], "to": "0xbb", "transactionIndex": "0x2", "gasUsed": hex(160_000), "effectiveGasPrice": hex(10 * 10 ** 9), "l1Fee": hex(10 ** 12)})
    assert (w["idx"], w["gas_used"], w["gas_gwei"], w["block"]) == (2, 160_000, 10.0, 16)
    assert abs(w["cost_eth"] - 0.001601) < 1e-12


def test_missing_fields_do_not_stop_the_bot(monkeypatch):
    w, = run(monkeypatch, {"logs": [], "l1Fee": None})
    assert w["cost_eth"] == 0 and w["idx"] == 0
