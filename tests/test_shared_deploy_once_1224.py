"""12-24 meta（P211）：共有の実行契約のデプロイが失敗したら、同じチェーンのほかの共有の単位から、同じ契約をその日もう一度出さない。
（CLAUDE.md「失敗した同じデプロイは、その日は繰り返さない」。直す前は単位の名前で覚えていて、共有の単位の数だけ出し直していた）"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def mod():
    s = importlib.util.spec_from_file_location("ail_shared_once", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def run(m, tmp, monkeypatch, units, shared, receipt, times=1):
    for u in units:
        d = tmp / "bots" / u / "live"
        d.mkdir(parents=True)
        (d / "live.yaml").write_text("x: y\n", encoding="utf-8")
        (d.parent / "unit.py").write_text("# u\n", encoding="utf-8")
    sent = []
    cfg = {"chains": ["base"], "src": "", **({"shared": "executor"} if shared else {})}
    plus = {"totals": {"positive_verified": 1}}
    for k, v in {"ROOT": tmp, "LEDGER": tmp / "led.json", "REG": tmp / "reg.json", "SHARED_REG": tmp / "shared.json",
                 "ready": lambda r: "k", "load_limits": lambda: {}, "finish": lambda r: r, "native_usd": lambda c: 1000.0,
                 "board": lambda: {u: plus for u in units}, "_reviewed": lambda: {u: "ok" for u in units},
                 "gate": lambda u, b: (True, [], dict(cfg)), "fees": lambda c, lim: (10 ** 9, 0, 10 ** 9),
                 "rpc": lambda c, meth, p: hex(10 ** 5) if meth == "eth_estimateGas" else hex(10 ** 18),
                 "send_tx": lambda c, *a: sent.append(c) or "0xh", "wait_receipt": lambda c, h: receipt}.items():
        monkeypatch.setattr(m, k, v)
    monkeypatch.setattr(m, "jload", lambda p, d: json.loads(Path(p).read_text()) if Path(p).exists() else d)
    for _ in range(times):
        rep = m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")["units"]
    return sent, rep


@pytest.mark.parametrize("receipt", [{"status": "0x0"}, None])      # 取り消し・受領書が時間内に来ない
def test_failed_shared_deploy_is_not_repeated_by_other_units(tmp_path, monkeypatch, receipt):
    sent, rep = run(mod(), tmp_path, monkeypatch, ["fb_a", "fb_b", "fb_c"], True, receipt, times=2)
    assert sent == ["base"]
    assert all("今日はもう出さない" in rep[u]["base"] for u in ("fb_a", "fb_b", "fb_c"))
    assert not (tmp_path / "shared.json").exists()


def test_own_contracts_are_still_remembered_per_unit(tmp_path, monkeypatch):
    sent, _ = run(mod(), tmp_path, monkeypatch, ["fb_a", "fb_b"], False, {"status": "0x0"}, times=2)
    assert sent == ["base", "base"]      # 自分の契約を持つ単位は、今までどおり単位ごとに 1 回
