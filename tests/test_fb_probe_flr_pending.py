"""bots/fb_probe_flr_pending：確定した後に読んだ回を「先に読めた」に混ぜないこと。"""
import importlib.util
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "bots/fb_probe_flr_pending"
s = importlib.util.spec_from_file_location("flr_probe", D / "unit.py")
u = importlib.util.module_from_spec(s)
s.loader.exec_module(u)


def test_gate():
    from agents_ds.builder import check_code
    src = (D / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.NAME == D.name and "intents" not in src and not (D / "live").exists()


def test_only_reads_before_confirmation_count():
    L, P = "latest", "pending"
    seq = [(L, 10, 1, 0, .1), (P, 11, 2, .2, .3), (L, 11, 2, .5, .6),      # 先に読めて当たり（0.3 秒前）
           (P, 11, 2, .7, .8), (L, 11, 2, .8, .9),                         # 確定した後：数えない
           (P, 12, 5, 1.0, 1.1), (L, 12, 4, 1.5, 1.6), (P, 13, 4, 1.7, 1.8)]    # 外れ・確定をまだ見ていない
    r = u.score(seq)
    assert (r["pairs"], r["ahead"], r["right"], r["moved"], r["moved_right"]) == (4, 2, 1, 2, 1)
    assert r["lead"] == [[0.3, 0.0]]                                # 12-27：外れ（ブロック 12）は、先行の秒数に入れない


def test_step_never_claims_profit_and_survives_errors(monkeypatch):
    monkeypatch.setattr(u, "GAP_SEC", 0)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no capacity")))
    st = {}
    r = u.step(st)
    assert r["errors"] == 1 and r["positive"] == 0 and r["lead_sec"] is None
    n = iter(range(1000))

    def ok(method, params):
        i = next(n)
        b = 100 + (i + 1) // 2                                      # pending はいつも latest の 1 つ先
        return "0x" + u.encode(["(bool,bytes)[]"], [[(True, b.to_bytes(32, "big")), (True, (b * 7).to_bytes(32, "big"))]]).hex()
    monkeypatch.setattr(u, "rpc", ok)
    r = u.step(st)
    assert r["errors"] == 0 and r["positive"] == 0 and r["cum"]["runs"] == 2 and r["cum"]["pairs"] == 20 and r["cum"]["right"] == r["cum"]["ahead"]
