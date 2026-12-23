"""tools/scout_batch_unseen.py：番地がノートに無い台帳の行・借り手だけを残す（RPC は呼ばない）。"""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("scout_batch_unseen", os.path.join(HERE, "..", "tools", "scout_batch_unseen.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

A = "0x" + "a1" * 20
B = "0x" + "b2" * 20
C = "0x" + "c3" * 20
LEDGER = {
    "top": [
        {"chain": "base", "addr": A, "kind": "liquidation", "n": 5, "n_7d": 2, "top": [{"tx": "0x" + "1" * 64}]},
        {"chain": "bsc", "addr": B.upper().replace("0X", "0x"), "kind": "harvest", "n": 9, "n_7d": 9, "top": []},
        {"chain": "bsc", "addr": C, "kind": "liquidation", "n": 1, "n_7d": 1, "top": [{"tx": "0x" + "2" * 64}]},
    ],
    "flash_borrowers": [
        {"chain": "base", "borrower": A, "n": 3, "tx": "0x" + "3" * 64},
        {"chain": "base", "borrower": C, "n": 30, "tx": "0x" + "4" * 64},
    ],
}


def test_seen_prefixes_reads_notes(tmp_path):
    d = tmp_path / "notes" / "ledger"
    d.mkdir(parents=True)
    (d / "x.md").write_text("相手 " + A.upper().replace("0X", "0x") + " を見た", encoding="utf8")
    (tmp_path / "bots").mkdir()
    assert m.seen_prefixes(str(tmp_path)) == {A[:10]}


def test_unseen_rows_and_borrowers():
    seen = {A[:10]}
    rows = m.unseen_rows(LEDGER, seen)
    assert [r["addr"].lower() for r in rows] == [B, C]
    assert [r["addr"] for r in m.unseen_rows(LEDGER, seen, {"liquidation"})] == [C]
    assert [b["borrower"] for b in m.unseen_borrowers(LEDGER, seen)] == [C]


def test_txs_by_chain_caps_and_dedups():
    rows = m.unseen_rows(LEDGER, set())
    by = m.txs_by_chain(rows, LEDGER["flash_borrowers"], per_chain=2)
    assert by["base"] == ["0x" + "1" * 64, "0x" + "3" * 64]
    assert by["bsc"] == ["0x" + "2" * 64]
