"""bots/fb_auction_folio_bsc のテスト。契約の動きは tests/test_fb_auction_folio_base.py が anvil で確かめている（同じ契約）。
ここでは、BSC の設定・値段の向き・契約が同じこと・まだ本番用を付けていないことを確かめる。ネットワークなし。"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_auction_folio_bsc"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_unit", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u, base = load(UNIT), load("fb_auction_folio_base")


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (ROOT / "bots" / UNIT / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT and u.CHAIN == "bsc"
    assert u.RELAY == "http://127.0.0.1:8545/paper/bsc" and "8545/live" not in src and "from bots" not in src
    man = (ROOT / "bots" / UNIT / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: bsc", "未確認"):
        assert key in man
    assert not (ROOT / "bots" / UNIT / "live").exists()            # 純益を確かめるまで本番用は付けない
    assert u.WNATIVE in ai_live.CASH["bsc"]


def test_same_contract_as_base():
    assert u.RUNTIME == base.RUNTIME and u.S_TAKE == base.S_TAKE and u.TAKE_TYPES == base.TAKE_TYPES


def test_price_direction_and_reading(monkeypatch):
    """値段のプールは token0 が USDT なので、Base とは逆数。12-23 の値段（1 WBNB＝443.66 ドル）で確かめる。"""
    sq = int((1 / 443.66) ** 0.5 * 2 ** 96)
    w = lambda *x: b"".join(int(i).to_bytes(32, "big") for i in x)  # noqa: E731

    def rpc(m, p, timeout=20):
        calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(p[0]["data"][10:]))[1]
        ans = {u.S_TIME: w(1000), u.S_SLOT0: w(sq, 0), u.S_NEXT: w(37), u.S_AUCTION: w(15, 900, 2700)}
        return "0x" + encode(["(bool,bytes)[]"], [[(True, ans[bytes(d)[:4]]) for _, d in calls]]).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    now, usd, au = u.read_auctions(u.FOLIOS)
    assert now == 1000 and usd == pytest.approx(443.66, rel=1e-6) and au == {"CMC20": (36, 900, 2700)}


def test_no_log_scan_and_rpc_down(monkeypatch):
    asked = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: asked.append(m))
    u.discover({}, {"fail_kind": {}, "errors": 0}, 10 ** 6)
    assert asked == []

    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)
