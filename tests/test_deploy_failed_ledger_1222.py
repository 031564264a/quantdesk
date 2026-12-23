"""12-22 meta（P137）：デプロイの失敗の印（リスト）を帳簿に残せる。失敗した同じ契約はその日は出し直さない。"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def m(tmp_path, monkeypatch):
    s = importlib.util.spec_from_file_location("ail_dep", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    unit = tmp_path / "bots" / "fb_x" / "live"
    unit.mkdir(parents=True)
    (unit / "live.yaml").write_text("x")
    for k, v in {"ROOT": tmp_path, "LEDGER": tmp_path / "led.json", "REG": tmp_path / "reg.json", "ready": lambda r: "k",
                 "load_limits": lambda: {}, "board": lambda: {"fb_x": {"totals": {"positive_verified": 1}}}, "finish": lambda r: r, "native_usd": lambda c: 1000.0,
                 "gate": lambda u, b: (True, [], {"chains": ["base"], "src": ""}), "fees": lambda c, lim: (10 ** 9, 0, 10 ** 9),
                 "rpc": lambda c, meth, p: hex(10 ** 5) if meth == "eth_estimateGas" else hex(10 ** 18)}.items():
        monkeypatch.setattr(m, k, v)
    return m


def run(m):
    return m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")["units"]["fb_x"]["base"]


def day(m):
    return [v for k, v in json.loads(m.LEDGER.read_text()).items() if not k.startswith("_")][0]


def test_failed_deploy_is_recorded_and_not_repeated(m, monkeypatch):
    sent = []
    monkeypatch.setattr(m, "send_tx", lambda *a: sent.append(day(m)["deploy_failed"]) or "0xh")   # 送る前に印が残っている
    monkeypatch.setattr(m, "wait_receipt", lambda c, h: {"status": "0x0"})
    assert run(m).startswith("deploy_failed 0xh")
    assert "今日はもう出さない" in run(m)
    d = day(m)
    assert len(sent) == 1 and len(sent[0]) == 1 and d["deploy_failed"] == sent[0]
    assert d["deploys"] == 1 and d["loss_usd"] == d["deploy_usd"] == 0.12


def test_successful_deploy_clears_the_mark(m, monkeypatch):
    monkeypatch.setattr(m, "send_tx", lambda *a: "0xh")
    monkeypatch.setattr(m, "wait_receipt", lambda c, h: {"status": "0x1", "contractAddress": "0xabc"})
    assert run(m) == "deployed 0xabc"
    d = day(m)
    assert d["deploy_failed"] == [] and d["deploys"] == 1 and d["loss_usd"] == 0.12
    assert json.loads(m.REG.read_text()) == {"fb_x": {"base": "0xabc"}}


def test_unreadable_ledger_before_send_sends_nothing(m, monkeypatch):
    monkeypatch.setattr(m, "send_tx", lambda *a: pytest.fail("送ってはいけない"))
    real = m.save_ledger
    monkeypatch.setattr(m, "save_ledger", lambda led, b: (_ for _ in ()).throw(RuntimeError("読めない")))
    with pytest.raises(RuntimeError):
        run(m)
    monkeypatch.setattr(m, "save_ledger", real)


def test_two_writers_keep_both_lists(m):
    m.LEDGER.write_text(json.dumps({"d": {"deploy_failed": ["a", "b"], "sent": 1}}))
    m.save_ledger({"d": {"deploy_failed": ["b", "c"], "sent": 1}}, {"d": {"deploy_failed": ["b"], "sent": 1}})   # c を足した
    m.save_ledger({"d": {"deploy_failed": [], "sent": 2}}, {"d": {"deploy_failed": ["b"], "sent": 1}})            # b を外した
    assert json.loads(m.LEDGER.read_text()) == {"d": {"deploy_failed": ["a", "c"], "sent": 2}}
