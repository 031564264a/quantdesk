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


def _run(tmp_path, monkeypatch, capsys, hits, argv, main_claims=None):
    """wiki と main の読み取りを差し替えて main() を動かし、出した文を返す。"""
    import json
    (tmp_path / "notes" / "ledger").mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(tmp_path)
    claims = main_claims or {}

    def git(*a):
        if a[0] == "ls-tree":
            return "\n".join(claims) if H.CLAIMS in a else "status/scout_tx_hits/2026-12-24.jsonl"
        if a[1].startswith("origin/main:"):
            return claims[a[1].split(":", 1)[1]]
        return "\n".join(json.dumps(h) for h in hits) if a[1].endswith(".jsonl") else ""
    monkeypatch.setattr(H, "git", git)
    monkeypatch.setattr(H, "PC_CLAIMS", str(tmp_path / "no-pc-claims"))   # 本物の PC の名札のフォルダに触らない
    monkeypatch.setattr(sys, "argv", ["x", *argv])
    H.main()
    return capsys.readouterr().out


def _hit(fr, t, n):
    return {"chain": "base", "from": "0x" + fr * 40, "to": "0x" + "9" * 40, "tx": "0x%064x" % n, "t": t, "net_usd": 5, "gas_usd": 0.1, "block": n}


def test_claim_continues_after_the_other_scout(tmp_path, monkeypatch, capsys):
    """12-24 P192：ほかの調査役が終えた所の続きだけを出す。繰り返しの判定には前の 24 時間も使う。"""
    import time
    now = int(time.time())
    done = now - 3600
    hits = [_hit("a", now - 9000, 1), _hit("a", now - 8000, 2),                             # 終わった分だけの相手
            _hit("b", now - 9000, 3), _hit("b", now - 8000, 4), _hit("b", now - 60, 5)]     # 続きにも出た相手：合わせて 3 回・2 時間以上
    mine = {"notes/claims/hits--scout-pc.txt": f"0 {done} scout-pc x\n"}
    out = _run(tmp_path, monkeypatch, capsys, hits, ["--claim", "scout-fable-api"], mine)
    assert "0x" + "a" * 40 not in out
    row = [x for x in out.splitlines() if "0x" + "b" * 40 in x][0]
    assert "深掘り候補" in row and "| 3 |" in row
    w = (tmp_path / "notes/claims/hits--scout-fable-api.txt").read_text().split()
    assert int(w[0]) == done - H.OVERLAP_SEC and int(w[1]) == now - 60


def test_without_claim_nothing_changes(tmp_path, monkeypatch, capsys):
    import time
    now = int(time.time())
    out = _run(tmp_path, monkeypatch, capsys, [_hit("a", now - 9000, 1)], [], {"notes/claims/hits--scout-pc.txt": f"0 {now} scout-pc x\n"})
    assert "0x" + "a" * 40 in out and not (tmp_path / "notes/claims").exists()


def test_first_claim_reads_everything_and_bad_claims_are_ignored(tmp_path, monkeypatch, capsys):
    import time
    now = int(time.time())
    bad = {"notes/claims/hits--x.txt": f"0 {now + 999999} x\n", "notes/claims/hits--y.txt": "こわれた\n"}
    out = _run(tmp_path, monkeypatch, capsys, [_hit("a", now - 90000, 1)], ["--claim", "scout-pc"], bad)
    assert "0x" + "a" * 40 in out


def test_unwrapped_weth_is_not_profit():
    import importlib.util
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "tools" / "scout_batch_hits.py"
    spec = importlib.util.spec_from_file_location("hits_low", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.usd_of({"net_usd": 264.2187, "net_low_usd": -0.174}) == -0.174      # ethereum 0x39b64c24…（本当は +0.0000032 ETH）
    assert m.usd_of({"net_usd": 1.5}) == 1.5 and m.usd_of({}) == 0


def test_past_only_candidate_is_labelled(tmp_path, monkeypatch, capsys):
    """12-25：昔の取引（past）だけの組は、額が今の値段で付いている。候補の行に印を付ける。"""
    import time
    now = int(time.time())
    old = [dict(_hit("a", now - 9000 + 4000 * i, i + 1), past=True) for i in range(3)]
    new = [dict(_hit("b", now - 9000 + 4000 * i, i + 11), past=i < 2) for i in range(3)]
    out = _run(tmp_path, monkeypatch, capsys, old + new, [])
    rows = {k: [x for x in out.splitlines() if "0x" + k * 40 in x][0] for k in "ab"}
    assert "深掘り候補（昔の取引" in rows["a"] and "昔の取引" not in rows["b"] and "深掘り候補" in rows["b"]
