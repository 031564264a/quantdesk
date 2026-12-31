"""12-26：送る直前の確認で、裏で読んだばかりのチップの相場を使う（基本料金は必ず読み直す・上限は同じ）。"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _m(monkeypatch, ans):
    spec = importlib.util.spec_from_file_location("ai_live_tip", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    calls = []

    def rpc(chain, method, params, timeout=15):
        calls.append(method)
        if isinstance(ans[method], Exception):
            raise ans[method]
        return ans[method]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "chain_cap", lambda limits, chain: None)
    return m, calls


def test_recent_tip_is_reused_but_base_fee_is_always_read(monkeypatch):
    ans = {"eth_getBlockByNumber": {"baseFeePerGas": hex(100)}, "eth_maxPriorityFeePerGas": hex(7)}
    m, calls = _m(monkeypatch, ans)
    assert m.fees("base", {}, True) == (207, 7, 207)
    calls.clear()
    ans["eth_getBlockByNumber"] = {"baseFeePerGas": hex(500)}
    # 12-31：Base の基本料金は、先に中継の知らせ（qd_newHead）に聞く。答えが無ければ、今までどおりブロックを読む
    assert m.fees("base", {}) == (1007, 7, 1007) and calls == ["qd_newHead", "eth_getBlockByNumber"]
    calls.clear()
    assert m.fees("polygon", {}, True) == (1007, 7, 1007) and "qd_newHead" not in calls      # ほかのチェーンは前のまま
    monkeypatch.setattr(m, "chain_cap", lambda limits, chain: 1e-7)      # 上限 100 wei は今までどおり効く
    assert m.fees("base", {}) == (100, 7, 100)


def test_old_or_missing_tip_is_read_again(monkeypatch):
    ans = {"eth_getBlockByNumber": {"baseFeePerGas": hex(100)}, "eth_maxPriorityFeePerGas": hex(9)}
    m, calls = _m(monkeypatch, ans)
    assert m.fees("base", {}) == (209, 9, 209) and not m._TIP              # 裏の読み取りだけが値を残す
    m._TIP["base"] = (m.time.time() - m.TIP_KEEP - 1, 7)
    assert m.fees("base", {}) == (209, 9, 209)
    m._TIP["base"] = (m.time.time(), 7)
    assert m.fees("arbitrum", {}) == (209, 9, 209)                         # 別のチェーンの値は使わない


def test_failed_background_read_is_not_kept(monkeypatch):
    ans = {"eth_getBlockByNumber": {"baseFeePerGas": hex(100)}, "eth_maxPriorityFeePerGas": RuntimeError("x")}
    m, _ = _m(monkeypatch, ans)
    assert m.fees("base", {}, True) == (200, 0, 200) and not m._TIP
