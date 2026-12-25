import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("scout_batch_newcomers", Path(__file__).resolve().parents[1] / "tools" / "scout_batch_newcomers.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_newcomer_only_when_chain_has_history():
    now = 1_000_000
    old = [{"chain": "a", "tx": f"0xo{i}", "t": now - 200 * 3600 + i, "from": "0xOLD", "to": "0xc", "net_usd": 3, "gas_usd": 0.1} for i in range(6)]
    old += [{"chain": "a", "tx": f"0xp{i}", "t": now - 3600 + i, "from": "0xOLD", "to": "0xc", "net_usd": 3, "gas_usd": 0.1} for i in range(6)]
    new = [{"chain": "a", "tx": f"0xn{i}", "t": now - 7200 + i, "from": "0xNEW", "to": "0xc", "net_usd": 2, "gas_usd": 0.1} for i in range(6)]
    dup = [dict(new[0])]
    young_chain = [{"chain": "b", "tx": f"0xy{i}", "t": now - 7200 + i, "from": "0xNEW2", "to": "0xc", "net_usd": 9, "gas_usd": 0} for i in range(6)]
    rows = m.summarize(old + new + dup + young_chain, now)
    assert [(r["chain"], r["from"], r["n"]) for r in rows] == [("a", "0xnew", 6)]
    assert rows[0]["pure"] == round(6 * 2 - 6 * 0.1, 2)


def test_small_or_few_are_dropped():
    now = 1_000_000
    base = [{"chain": "a", "tx": "0xb", "t": now - 300 * 3600, "from": "0xbase", "to": "0xc", "net_usd": 0, "gas_usd": 0}]
    few = [{"chain": "a", "tx": f"0xf{i}", "t": now - 100 + i, "from": "0xfew", "to": "0xc", "net_usd": 50, "gas_usd": 0} for i in range(2)]
    small = [{"chain": "a", "tx": f"0xs{i}", "t": now - 100 + i, "from": "0xsmall", "to": "0xc", "net_usd": 0.1, "gas_usd": 0} for i in range(9)]
    assert m.summarize(base + few + small, now) == []
