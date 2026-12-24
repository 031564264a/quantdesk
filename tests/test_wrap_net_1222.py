"""12-22：ほどいた WETH（Withdrawal）を出金に数える。受領書の形は 0x0a999afe…（TAC の発行、ブロック 26,655,089）から。"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import rpc_requests as rr  # noqa: E402

spec = importlib.util.spec_from_file_location("verify_wrap_t", ROOT / "bots" / "u_earner_verify" / "unit.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
WETH, BOT, POOL, EOA = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0x" + "9f" * 20, "0x" + "52" * 20, "0x" + "77" * 20
WD, DEP = list(rr.WRAPS)
STAKE = "0x" + "5a" * 20


def t(a):
    return "0x" + a[2:].rjust(64, "0")


def log(topics, amt, tok=WETH):
    return {"address": tok, "topics": topics, "data": "0x" + hex(amt)[2:].rjust(64, "0")}


OUT, IN = 70291000000000000, 70541305618899033
LOGS = [log([WD, t(BOT)], OUT), log([rr.TRANSFER, t(POOL), t(BOT)], IN), log([WD, t(BOT)], 217600000000000)]


def test_wrap_flows_and_no_double_count():
    assert rr.wrap_flows(LOGS) == {BOT: {WETH: str(-OUT - 217600000000000)}}
    assert rr.wrap_flows([log([DEP, t(BOT)], 5)]) == {BOT: {WETH: "5"}}
    # 発行の Transfer も出すトークンは erc20_net に入っているので数えない
    both = [log([DEP, t(BOT)], 5), log([rr.TRANSFER, t("0x" + "0" * 40), t(BOT)], 5)]
    assert rr.wrap_flows(both) == {} and v.wrap_net(both, {BOT}) == {}


def run(monkeypatch, logs):
    def rpc(chain, method, params):
        if method == "eth_getTransactionByHash":
            return {"to": BOT, "value": "0x0"}
        return {"from": EOA, "logs": logs, "gasUsed": hex(300000), "effectiveGasPrice": hex(50000000), "status": "0x1"}
    monkeypatch.setattr(v, "rpc", rpc)
    monkeypatch.setattr(v, "prices", lambda keys, c: {k: (1470.0, 18) for k in keys})
    return v.tx_net("ethereum", "0x1", EOA, {})


def test_unwrapped_payment_is_not_profit(monkeypatch):
    r = run(monkeypatch, LOGS)
    assert r["net_usd"] > 100                      # 前の数え方（参考に残す）
    assert r["native_unseen"] is False             # 0.0000323 WETH − ガス 0.000015：ほんの少しだけ本当にプラス
    r = run(monkeypatch, [log([WD, t(BOT)], IN), LOGS[1]])
    assert r["native_unseen"] is True and r["net_usd"] > 100
    r = run(monkeypatch, [LOGS[1]])
    assert r["native_unseen"] is False and r["unwrapped_usd"] == 0


def test_only_old_plausible_is_read_again(monkeypatch):
    notes = {n: {"note": n, "claim_24h": 1.0} for n in ("a", "b", "c", "d")}
    monkeypatch.setattr(v, "EARNERS", type("E", (), {"glob": staticmethod(lambda _p: list(notes))}))
    monkeypatch.setattr(v, "_note", lambda f: notes[f])
    done = {"a": {"claim": 1.0, "m": 5, "verdict": "plausible"}, "b": {"claim": 1.0, "m": 5, "verdict": "no_profit"},
            "c": {"claim": 1.0, "m": 6, "verdict": "plausible"}}
    assert sorted(x["note"] for x in v.read_notes(done)) == ["a", "d"]


def _mod(path, name):
    sp = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _tx():
    return {"hash": "0x1", "from": EOA, "to": BOT, "input": "0x88c1e895", "value": "0x1"}


def _receipt(logs):
    return {"transactionHash": "0x1", "logs": logs, "gasUsed": hex(300000), "effectiveGasPrice": hex(50000000), "status": "0x1"}


def test_scout_hit_keeps_both_numbers(monkeypatch):
    m = _mod("bots/u_scout_tx_earners/unit.py", "scout_wrap_t")
    monkeypatch.setattr(m, "prices", lambda keys, c: c.update({k: (1470.0, 18, 0) for k in keys if STAKE not in k}))
    stake = [log([WD, t(BOT)], 9 * 10 ** 18, STAKE), LOGS[1]]          # 同じ名前のイベントを出すステーキング契約は数えない
    for logs, low in ((LOGS, 0.03), ([LOGS[1]], None), (stake, None)):
        ans = {"eth_getBlockByNumber": {"transactions": [_tx()]}, "eth_getBlockReceipts": [_receipt(logs)]}
        monkeypatch.setattr(m, "_rpc_nonnull", lambda chain, method, params, *a: ans[method])
        h = m.tx_profits("ethereum", 1, "ethereum", "coingecko:ethereum", {})[0]
        assert h["net_usd"] > 100 and (h["net_low_usd"] < 0.1 if low else "net_low_usd" not in h)


def test_skim_counts_the_lower_number(monkeypatch):
    m = _mod("tools/tx_skim.py", "skim_wrap_t")
    monkeypatch.setattr(m, "CHAINS", {"ethereum": ("ethereum", "coingecko:ethereum")})
    monkeypatch.setattr(m, "rpc", lambda *a: hex(12))
    monkeypatch.setattr(m, "prices", lambda keys, c: c.update({k: (1470.0, 18, 0) for k in keys}))
    for logs, n, unseen in (([log([WD, t(BOT)], IN), LOGS[1]], 0, 1), ([LOGS[1]], 1, 0)):
        monkeypatch.setattr(m, "read_block", lambda chain, b, meta: (86400, [("0x1", EOA, BOT, "0x88c1e895", 1, _receipt(logs))]))
        meta = {}
        r = m.scan_chain("ethereum", {"ethereum": 9}, {}, 1e12, meta)
        assert r["err"] is None and len(r["profits"]) == n and meta.get("native_unseen", 0) == unseen


def test_arc_native_mirror_is_not_counted_twice_and_gas_is_usdc(monkeypatch):
    """12-24：Arc の受領書 0xa6094d43…（+64.029948 USDC、ガス 0.985 USDC）の形。0xffff…fffe の写しは数えず、ガスは USDC の値段で数える。"""
    usdc, mirror, sink = "0x3600000000000000000000000000000000000000", "0xfffffffffffffffffffffffffffffffffffffffe", "0x" + "27" * 20
    logs = [log([rr.TRANSFER, t(POOL), t(BOT)], 4736401229 * 10 ** 12, mirror), log([rr.TRANSFER, t(POOL), t(BOT)], 4736401229, usdc),
            log([rr.TRANSFER, t(BOT), t(STAKE)], 4672371281 * 10 ** 12, mirror), log([rr.TRANSFER, t(BOT), t(STAKE)], 4672371281, usdc)]
    seen = {}

    def rpc(chain, method, params):
        if method == "eth_getTransactionByHash":
            return {"to": BOT, "value": "0x0"}
        return {"from": EOA, "logs": logs, "gasUsed": hex(711198), "effectiveGasPrice": hex(1385076631646), "status": "0x1"}

    def prices(keys, c):
        seen["keys"] = list(keys)
        return {k: ((1.0, 6) if k.endswith(usdc) else (1.0, 18) if k == "coingecko:usd-coin" else (None, None)) for k in keys}
    monkeypatch.setattr(v, "rpc", rpc)
    monkeypatch.setattr(v, "prices", prices)
    r = v.tx_net("arc", "0x1", EOA, {})
    assert "coingecko:usd-coin" in seen["keys"] and not any(mirror in k for k in seen["keys"])
    assert r["unpriced"] == 0 and r["tokens"] == 1 and abs(r["gas_usd"] - 0.9851) < 1e-3
    assert abs(r["net_usd"] - (64.029948 - 0.985064)) < 1e-3
    assert v.NATIVE["hyperevm"] == "coingecko:hyperliquid" and "ethereum" not in v.NATIVE      # 表に無いチェーンは今までどおり ETH
