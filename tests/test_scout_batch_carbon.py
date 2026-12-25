import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("scout_batch_carbon", pathlib.Path(__file__).resolve().parents[1] / "tools" / "scout_batch_carbon.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def _log(trader, src, dst, tx):
    pad = lambda a: "0x" + "0" * 24 + a[2:]
    return {"topics": [m.TOPIC, pad(trader), pad(src), pad(dst)], "transactionHash": tx}


def test_summarize_counts_traders_and_txs():
    a, b = "0x" + "aa" * 20, "0x" + "bb" * 20
    t1, t2 = "0x" + "11" * 20, "0x" + "22" * 20
    logs = [_log(a, t1, t2, "0x01"), _log(a, t1, t2, "0x01"), _log(a, t2, t1, "0x02"), _log(b, t1, t2, "0x03"),
            {"topics": ["0xdead"], "transactionHash": "0x04"}]
    by, txs, pairs = m.summarize(logs)
    assert by[a] == 3 and by[b] == 1
    assert len(txs[a]) == 2 and len(txs[b]) == 1
    assert pairs[(t1, t2)] == 3 and pairs[(t2, t1)] == 1
