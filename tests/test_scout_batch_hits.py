import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import scout_batch_hits as H  # noqa: E402


def test_ledger_text_skips_waiting_rows_of_candcheck(tmp_path, monkeypatch):
    d = tmp_path / "notes" / "ledger"
    d.mkdir(parents=True)
    (d / "batch-x-candcheck.md").write_text(
        "| 答え待ち | base | 0xaaaaaaaaaa11 | 0xbbbbbbbbbb22 | 3 |\n"
        "| まねない（両側の売買） | base | 0xcccccccccc33 | 0xdddddddddd44 | 3 |\n", encoding="utf-8")
    (d / "batch-x-plausible.md").write_text("| 答え待ち | base | 0xeeeeeeeeee55 |\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    led = H.ledger_text()
    assert "0xaaaaaaaaaa" not in led and "0xbbbbbbbbbb" not in led
    assert "0xcccccccccc" in led
    assert "0xeeeeeeeeee" in led  # ほかの表の扱いは変えない
