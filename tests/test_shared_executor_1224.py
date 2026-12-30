"""12-24 オーナー指示「1 市場＝1 bot＝1 契約でなくてよい。複数掛け持つように」「2 で」：共有の実行契約（live/shared/Executor.sol）。
チェーンごとに 1 回だけ置き、shared: executor の単位はつなぐだけ（費用 0）。共有の契約が未審査なら何も置かない・送らない。"""
import hashlib
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "live" / "shared" / "Executor.sol"
YAML = "guarantor: atomic_revert\nentry: run\nshared: executor\nchains: [base]\n"


def mod():
    s = importlib.util.spec_from_file_location("ail_shared", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.no_ticket = lambda u, chain: None      # 見込みの票の関門は tests/test_ticket_gate_1231.py で見る
    return m


def sha():
    return hashlib.sha256(SRC.read_text(encoding="utf-8").replace("\r\n", "\n").encode()).hexdigest()


def unit(tmp, name, yaml=YAML):
    d = tmp / "bots" / name / "live"
    d.mkdir(parents=True)
    (d / "live.yaml").write_text(yaml, encoding="utf-8")
    (d.parent / "unit.py").write_text("# u\n", encoding="utf-8")


def test_source_passes_the_static_check_and_selector():
    m = mod()
    src = SRC.read_text(encoding="utf-8")
    assert m.static_check(src, "run") == []
    want = "0x" + m.kec(b"run((address,address,address,uint256,bytes)[],address,uint256,address[])").hex()[:8]
    assert m.selector_of(src, "run") == want
    s = m.strip_comments(src)
    assert "payable" not in s and "delegatecall" not in s and "selfdestruct" not in s
    assert s.count("msg.sender != expect") == 12      # 呼び返し 12 個が全部、名指しした相手かを確かめる
    assert "if (minProfit == 0) revert" in s and "b1 < b0 + minProfit" in s


def test_gate_needs_the_reviewed_hash(tmp_path, monkeypatch):
    m = mod()
    unit(tmp_path, "fb_s1")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    board = {"fb_s1": {"totals": {"positive_verified": 1}}}
    monkeypatch.setattr(m, "_reviewed", lambda: {})
    ok, probs, _ = m.gate("fb_s1", board)
    assert not ok and any("共有の契約が未審査" in p for p in probs)
    monkeypatch.setattr(m, "_reviewed", lambda: {m.SHARED_KEY: "古い版 sha256:" + "0" * 64})
    assert not m.gate("fb_s1", board)[0]
    monkeypatch.setattr(m, "_reviewed", lambda: {m.SHARED_KEY: "確かめた sha256:" + sha()})
    ok, probs, cfg = m.gate("fb_s1", board)
    assert ok and probs == [] and cfg["contract"] == "SharedExecutor" and "contract SharedExecutor" in cfg["src"]
    # 単位そのものの条件（審査かプラス）は今までどおり
    assert not m.gate("fb_s1", {"fb_s1": {}})[0]


@pytest.mark.parametrize("yaml,word", [(YAML.replace("entry: run", "entry: liquidate"), "entry は run"),
                                       (YAML + "args_base: [0x" + "11" * 20 + "]\n", "args_"),
                                       (YAML.replace("shared: executor", "shared: other"), "executor だけ")])
def test_gate_rejects_wrong_shapes(tmp_path, monkeypatch, yaml, word):
    m = mod()
    unit(tmp_path, "fb_s2", yaml)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "_reviewed", lambda: {m.SHARED_KEY: "sha256:" + sha(), "fb_s2": "ok"})
    ok, probs, _ = m.gate("fb_s2", {})
    assert not ok and any(word in p for p in probs)


def test_one_deploy_per_chain_then_attach_for_free(tmp_path, monkeypatch):
    m = mod()
    for u in ("fb_a", "fb_b", "fb_c"):
        unit(tmp_path, u)
    sent = []
    plus = {"totals": {"positive_verified": 1}}
    for k, v in {"ROOT": tmp_path, "LEDGER": tmp_path / "led.json", "REG": tmp_path / "reg.json", "SHARED_REG": tmp_path / "shared.json",
                 "ready": lambda r: "k", "load_limits": lambda: {}, "finish": lambda r: r, "native_usd": lambda c: 1000.0,
                 "board": lambda: {"fb_a": plus, "fb_b": {}, "fb_c": plus},
                 "_reviewed": lambda: {m.SHARED_KEY: "sha256:" + sha(), "fb_b": "ok"},
                 "fees": lambda c, lim: (10 ** 9, 0, 10 ** 9),
                 "rpc": lambda c, meth, p: hex(10 ** 5) if meth == "eth_estimateGas" else hex(10 ** 18),
                 "send_tx": lambda c, *a: sent.append(c) or "0xh",
                 "wait_receipt": lambda c, h: {"status": "0x1", "contractAddress": "0x" + "33" * 20}}.items():
        monkeypatch.setattr(m, k, v)
    monkeypatch.setattr(m, "jload", lambda p, d: json.loads(Path(p).read_text()) if Path(p).exists() else d)
    rep = m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")["units"]
    addr = "0x" + "33" * 20
    assert sent == ["base"]                                  # 3 単位で 1 回だけ
    assert rep["fb_a"]["base"].startswith("deployed") and rep["fb_c"]["base"].startswith("shared ")
    assert rep["fb_b"]["base"].startswith("shared ")        # プラスが無い審査済みも、もう置いてあればつなぐ（費用 0）
    assert json.loads((tmp_path / "shared.json").read_text()) == {"base": addr}
    assert json.loads((tmp_path / "reg.json").read_text()) == {u: {"base": addr} for u in ("fb_a", "fb_b", "fb_c")}
    m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")
    assert sent == ["base"]


def test_not_deployed_while_unreviewed(tmp_path, monkeypatch):
    m = mod()
    unit(tmp_path, "fb_a")
    sent = []
    for k, v in {"ROOT": tmp_path, "LEDGER": tmp_path / "led.json", "REG": tmp_path / "reg.json", "SHARED_REG": tmp_path / "shared.json",
                 "ready": lambda r: "k", "load_limits": lambda: {}, "finish": lambda r: r,
                 "board": lambda: {"fb_a": {"totals": {"positive_verified": 1}}}, "_reviewed": lambda: {},
                 "send_tx": lambda c, *a: sent.append(c) or "0xh"}.items():
        monkeypatch.setattr(m, k, v)
    rep = m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")["units"]
    assert sent == [] and "gate" in rep["fb_a"]


def test_repo_has_not_reviewed_it_by_the_maker():
    """作った役（会話の Claude）は自分で審査の一覧に載せない。載せるのは判定役。載っているなら今の版の sha256 と合うこと。"""
    rev = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    if "_shared_executor" in rev:
        assert "sha256:" + sha() in str(rev["_shared_executor"])


FORGE = shutil.which("forge")


@pytest.mark.skipif(not FORGE, reason="forge が無い")
def test_contract_behaviour_with_forge(tmp_path):
    (tmp_path / "test").mkdir()
    shutil.copy(SRC, tmp_path / "Executor.sol")
    shutil.copy(ROOT / "live" / "shared" / "test" / "Executor.t.sol", tmp_path / "test" / "Executor.t.sol")
    (tmp_path / "foundry.toml").write_text('[profile.default]\nsrc = "."\ntest = "test"\nsolc = "0.8.24"\noptimizer = true\n', encoding="utf-8")
    r = subprocess.run([FORGE, "test", "--root", str(tmp_path)], capture_output=True, text=True, timeout=240)
    assert r.returncode == 0 and "9 passed; 0 failed" in r.stdout, r.stdout[-1500:] + r.stderr[-500:]


def test_reviewed_shared_unit_deploys_without_paper_plus(tmp_path, monkeypatch):
    """12-24 オーナー指示：審査が通った共有の単位は、paper のプラスが無くても置く。未審査（プラスだけで関門を通った単位）は依頼かプラスを待つ。"""
    m = mod()
    unit(tmp_path, "fb_rev")
    unit(tmp_path, "fb_new", YAML.replace("[base]", "[celo]"))
    sent = []
    for k, v in {"ROOT": tmp_path, "LEDGER": tmp_path / "led.json", "REG": tmp_path / "reg.json", "SHARED_REG": tmp_path / "shared.json",
                 "ready": lambda r: "k", "load_limits": lambda: {}, "finish": lambda r: r, "native_usd": lambda c: 1000.0,
                 "board": lambda: {"fb_rev": {}, "fb_new": {}},
                 "_reviewed": lambda: {m.SHARED_KEY: "sha256:" + sha(), "fb_rev": "ok"},
                 "gate": lambda u, b: (True, [], {"chains": ["base" if u == "fb_rev" else "celo"], "src": "", "shared": "executor"}),
                 "fees": lambda c, lim: (10 ** 9, 0, 10 ** 9),
                 "rpc": lambda c, meth, p: hex(10 ** 5) if meth == "eth_estimateGas" else hex(10 ** 18),
                 "send_tx": lambda c, *a: sent.append(c) or "0xh",
                 "wait_receipt": lambda c, h: {"status": "0x1", "contractAddress": "0x" + "44" * 20}}.items():
        monkeypatch.setattr(m, k, v)
    rep = m.deploy(compile_fn=lambda *a: ("60", []), signer_cls=lambda k: "s")["units"]
    assert sent == ["base"] and rep["fb_new"]["celo"].startswith("plus_waiting")
