"""2026-12-14 03:10 の改善ループ：liq_paper_euler のイベント名の誤り（ControllerStatusChanged → ControllerStatus）と
遡りの失敗の切り分け、liq_paper_morpho_hilif の Morpho API をチェーン別に聞く修正（ネットワークに出ない）。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    pytest.importorskip("requests")
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    spec = importlib.util.spec_from_file_location(f"t_d_{name}", ROOT / "bots" / name / "unit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_euler_controller_topic_is_evc_controllerstatus():
    e = load("liq_paper_euler")
    from Crypto.Hash import keccak
    k = keccak.new(digest_bits=256)
    k.update(b"ControllerStatus(address,address,bool)")
    assert e.T_CONTROLLER == "0x" + k.hexdigest()
    k2 = keccak.new(digest_bits=256)
    k2.update(b"ControllerStatusChanged(address,address,bool)")
    assert e.T_CONTROLLER != "0x" + k2.hexdigest()


def test_euler_old_state_is_reset_and_backfill_error_does_not_stop(monkeypatch, tmp_path):
    e = load("liq_paper_euler")
    monkeypatch.setattr(e, "HERE", tmp_path)
    monkeypatch.setattr(e, "CHAINS", {"base": (8453, "0x" + "ec" * 20, None, 0.10, 2.0, 2000, "base")})
    head = 100_000
    fwd_calls = []

    def fake_rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(head)
        if method == "eth_getLogs":
            q = params[0]
            if int(q["toBlock"], 16) < head - 5000:   # 古いブロック：keyless の提供元が断る
                raise RuntimeError("{'code': -32002, 'message': 'keyless requests are served for the most recent "
                                   "10000 blocks only; block 1 is older than that'}")
            fwd_calls.append((int(q["fromBlock"], 16), int(q["toBlock"], 16)))
            return []
        raise AssertionError(method)

    monkeypatch.setattr(e, "rpc", fake_rpc)
    monkeypatch.setattr(e, "multicall", lambda chain, calls, batch=80: [])
    # 旧版（v なし）の状態：誤ったイベント名で head まで進んだ走査位置 → 捨てて最初から
    st = {"stats": {"base": {"fwd": head, "back": head - 10, "back_floor": 0, "accounts": {}}}}
    for _ in range(3):
        r = e.step(st)
    cs = st["stats"]["base"]
    assert cs["v"] == e.STATE_V
    assert r["errors"] == 0 and cs["last_error"] is None          # 遡りの失敗は周回のエラーにしない
    assert "older than" in cs["backfill_error"]
    assert cs["backfill_stopped"] and cs["back_floor"] == cs["back"]   # 3 回続いたら遡りを打ち切る
    assert fwd_calls                                               # 新しい区間は読めている


def test_hilif_queries_each_chain_and_skips_unsupported(monkeypatch, tmp_path):
    m = load("liq_paper_morpho_hilif")
    monkeypatch.setattr(m, "HERE", tmp_path)
    asked = []

    def fake_gql(q, variables):
        cid = variables["chains"][0]
        assert len(variables["chains"]) == 1
        asked.append((q is m.Q_POS, cid))
        if cid == 14:
            raise RuntimeError("[{'message': 'unsupported chainId \"14\"', 'status': 'BAD_USER_INPUT'}]")
        if q is m.Q_POS:
            return {"marketPositions": {"items": []}}
        return {"morphoBlues": {"items": [{"address": "0x" + f"{cid:040x}", "chain": {"id": cid}}]}}

    monkeypatch.setattr(m, "gql", fake_gql)
    monkeypatch.setattr(m, "rpc", lambda chain, method, params: "0x100" if method == "eth_blockNumber" else [])
    st = {}
    r = m.step(st)
    stats = st["stats"]
    assert r["errors"] == 0 and stats.get("last_error") is None
    assert stats["chains"]["flare"]["api"] == "unsupported"
    assert stats["chains"]["flare"]["liq_source"] == "api_unsupported"
    assert stats["chains"]["robinhood"]["api"] == "ok"
    assert stats["chains"]["robinhood"]["liq_source"] == "onchain"   # 本体のアドレスを API から取れた
    assert st["u"]["baseline_done"] is True                          # 対応外のチェーンがあっても一覧は取れた扱い
    n = len(asked)
    m.step(st)
    assert (True, 14) not in asked[n:]                                # 対応外は 1 日聞き直さない
