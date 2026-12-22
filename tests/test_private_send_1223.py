"""12-23 オーナー指示（fb_peg_frxusd_eth の改善）：失敗してもガス代がかからない送り先、余裕の取りすぎの直し、本番の契約での試算。"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]
FRX, CTR = "fb_peg_frxusd_eth", "0x" + "22" * 20
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"


def load(path, name):
    s = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
def m(tmp_path, monkeypatch):
    m = load("live/ai_live.py", "ai_live_private")
    monkeypatch.setattr(m, "PRIV", tmp_path / "p.json")
    monkeypatch.setattr(m, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(m, "OUT", tmp_path / "ai_live.json")
    monkeypatch.setattr(m, "native_usd", lambda c: 1480.0)
    monkeypatch.setattr(m, "others_loss", lambda: 0.0)
    monkeypatch.setattr(m, "raw_tx", lambda cid, nonce, s, to, data, gas, mf, tip: json.dumps([nonce, to, gas, mf, tip]))
    return m


def chain(m, monkeypatch, recv=1_314_769, est=1_518_062, bal=10 ** 16, token=USDC, receipt=None, base=454_000_000):
    log = {"address": token, "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + CTR[2:]], "data": hex(recv)}
    sent, methods = [], []

    def rpc(c, method, params, timeout=15):
        methods.append(method)
        if method == "qd_sendPrivate":
            sent.append(json.loads(params[0]))
            return "0x" + "ab" * 32
        a = {"eth_estimateGas": hex(est), "eth_getBalance": hex(bal), "eth_getTransactionCount": "0x7", "eth_call": "0x6", "eth_getTransactionReceipt": receipt,
             "eth_getBlockByNumber": {"number": "0x10", "baseFeePerGas": hex(base), "gasUsed": "0x10", "gasLimit": "0x20"},
             "eth_simulateV1": [{"calls": [{"status": "0x1", "logs": [log]}]}]}[method]
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(m, "rpc", rpc)
    return sent, methods, log


LIM = {"x_per_tx_usd": 2, "n_daily_loss_usd": 20, "max_gas_gwei": {"ethereum": 0.7}}
DAY = {"loss_usd": 0.0, "sent": 0}


def go(m, limits=LIM, waiting=()):
    return m.private_send("ethereum", CTR, "0x1234", lambda: None, limits, dict(DAY), list(waiting))


def test_missed_block_is_now_sent_only_privately(m, monkeypatch):
    """26688527：受け取り 1.3148 ドル・見積もり 152 万ガス・基本料金 0.454 gwei。前は余裕の取りすぎで送れなかった。"""
    sent, methods, _ = chain(m, monkeypatch)
    why, row = go(m)
    assert why is None and len(sent) == 1 and "eth_sendRawTransaction" not in methods
    nonce, to, gas, mf, tip = sent[0]
    assert (nonce, to) == (7, CTR) and 454_000_000 + tip <= mf <= 700_000_000 and tip > 0
    assert 1_518_062 * 0.87 * mf / 1e18 * 1480 < 1.3148 and row["gas_usd"] < 1.3148


@pytest.mark.parametrize("kw,why", [({"bal": 636 * 10 ** 12}, "残高不足"), ({"recv": 700_000}, "ガス代が利益"), ({"token": "0x" + "77" * 20}, "閉じ込め")])
def test_private_refuses(m, monkeypatch, kw, why):
    sent, _, _ = chain(m, monkeypatch, **kw)
    assert why in go(m)[0] and sent == []


def test_private_respects_limits_and_kill(m, monkeypatch):
    sent, _, _ = chain(m, monkeypatch)
    assert go(m, {**LIM, "x_per_tx_usd": 0.5})[0] and go(m, {**LIM, "n_daily_loss_usd": 1}, [{"max_usd": 0.9}])[0]
    assert go(m, {**LIM, "max_gas_gwei": {"ethereum": 0}})[0]
    m.KILL.write_text("")
    assert "停止スイッチ" in go(m)[0] and sent == []


def test_private_read_error_never_sends(m, monkeypatch):
    sent, _, _ = chain(m, monkeypatch, est=1)
    old = m.rpc
    for bad in ("eth_estimateGas", "eth_getBalance", "eth_getBlockByNumber", "eth_simulateV1", "eth_getTransactionCount"):
        def rpc(c, method, params, timeout=15, bad=bad):
            if method in (bad, "debug_traceCall"):
                raise RuntimeError("取り消し")
            return old(c, method, params)
        monkeypatch.setattr(m, "rpc", rpc)
        with pytest.raises(RuntimeError):
            go(m)
    assert sent == []


def test_settle_counts_only_what_landed(m, monkeypatch):
    _, _, log = chain(m, monkeypatch)
    x = {"tx": "0xab", "unit": FRX, "chain": "ethereum", "to": CTR, "at": 1000.0, "head": 16, "recv_usd": 1.3, "max_usd": 1.2, "why": "x", "check_ms": 1}
    m.jsave_atomic(m.PRIV, {"waiting": [x]})
    today, rep = dict(DAY), {"sent": []}
    m.private_settle(today, rep, 1010.0)                       # まだ入っていない：待つ
    assert today == DAY and rep["sent"] == [] and len(m.jload(m.PRIV, {})["waiting"]) == 1
    m.private_settle(today, rep, 1000.0 + m.PRIVATE_KEEP + 1)     # 時間切れ：損 0
    assert today == DAY and m.jload(m.PRIV, {})["waiting"] == [] and m.jload(m.PRIV, {})["total"]["dropped"] == 1
    chain(m, monkeypatch, receipt={"status": "0x1", "gasUsed": hex(1_300_000), "effectiveGasPrice": hex(5 * 10 ** 8), "blockNumber": "0x11", "logs": [log]})
    m.jsave_atomic(m.PRIV, {"waiting": [x]})
    m._PRIV_LOOK[0] = 0.0
    m.private_settle(today, rep, 1020.0)
    assert today["profit_usd"] == 1.314769 and today["loss_usd"] == pytest.approx(0.962) and today["landed"] == 1 and rep["sent"][0]["received_usd"] == 1.314769


def test_relay_private_never_goes_public():
    from quantdesk.agentdesk import rpc_relay as r
    got = []

    class A:
        def __init__(self, j):
            self.j = j

        def json(self):
            return self.j
    post = lambda url, json, timeout: got.append((url, json["method"])) or A({"result": "0x1"})  # noqa: E731
    assert r.send_private("ethereum", ["0x02"], post) == {"result": "0x1"}
    assert got == [("https://rpc.flashbots.net/fast?hint=hash", "eth_sendRawTransaction")]
    assert "error" in r.send_private("polygon", ["0x02"], post) and len(got) == 1
    assert "error" in r.send_private("ethereum", ["0x02"], lambda *a, **k: 1 / 0)
    assert r.send_private("ethereum", ["0x02"], lambda *a, **k: A({"error": {"code": 1, "message": "no"}}))["error"]["message"] == "no"


def test_next_base_matches_eip1559(m):
    u = load(f"bots/{FRX}/unit.py", "frx_unit_nb")
    for used, want in ((30, 100), (60, 112), (0, 88)):
        b = {"baseFeePerGas": hex(100), "gasUsed": hex(used), "gasLimit": hex(60)}
        assert m.next_base(b) == u.next_base(b) == want or used == 0 and m.next_base(b) == u.next_base(b) in (87, 88)


def test_unit_decides_with_the_live_contract(monkeypatch):
    """本番の契約の「足りない（実際の利益, 最低）」を利益として読む。依頼がある回は、競争の記録を待たずに返す。"""
    t = load("tests/test_fb_peg_frxusd_eth.py", "frx_tests")
    u = t.load()
    c = t.Chain(u)
    seen = []

    def rpc(method, params, timeout=20):
        seen.append(method)
        if method == "eth_getBlockByNumber":
            return {"number": hex(c.head), "baseFeePerGas": hex(c.block_gas), "gasUsed": "0x10", "gasLimit": "0x20"}
        if method == "eth_estimateGas":
            return hex(1_500_000)
        if method == "eth_call" and params[0]["to"] == CTR:
            assert params[0]["from"] == u.OWNER
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.S_NOT_ENOUGH.hex() + encode(["uint256", "uint256"], [profit[0], 2 ** 255]).hex()})
        return c.rpc(method, params, timeout)
    profit = [1_500_000]
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "contract", lambda: CTR)
    t.tilt(c, u.P_FR_WF, u.FRXUSD, 1.06)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and 1 <= len(r["intents"]) <= 3 and "eth_getLogs" not in seen and r["best"]["profit_usd"] == 1.5 and "data" not in r["best"]
    assert r["best"]["gas"] == int(1_500_000 * u.USED_OF_EST)
    assert int(r["intents"][0]["data"][10 + 128:10 + 192], 16) == 1_350_000        # 最低利益＝9 割
    c.block_gas = 10 ** 13                                                    # 基本料金が上がった：同じ状態なら試算しない
    c.head += 1
    r = u.step(st)
    assert "intents" not in r and "eth_getLogs" in seen
    c.block_gas = 10 ** 8                                                     # 下がった：プールが動かなくても、待たずに試算し直す
    c.head += 1
    assert u.step(st)["intents"]
