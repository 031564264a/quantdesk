import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live/bots/liq_flash_l2"))
pytest.importorskip("eth_abi")
import relay_bridge as rb  # noqa: E402

OWN = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"
AMT = 8 * 10 ** 14


def q(**kw):
    d = {"chainId": 8453, "from": OWN, "to": "0x" + "ab" * 20, "value": str(AMT), "data": "0x1234"}
    d.update(kw.pop("data", {}))
    base = {"steps": [{"kind": "transaction", "items": [{"data": d}]}],
            "details": {"recipient": OWN, "currencyOut": {"amount": str(AMT * 99 // 100)}}}
    base["details"].update(kw)
    return base


def test_ok():
    tx, why = rb.check_quote(q(), OWN, AMT)
    assert why is None and tx["value"] == AMT and tx["data"] == "0x1234"


@pytest.mark.parametrize("bad", [
    q(recipient="0x" + "11" * 20), q(currencyOut={"amount": str(AMT // 2)}),
    q(data={"chainId": 1}), q(data={"from": "0x" + "22" * 20}), q(data={"value": str(AMT * 2)}),
])
def test_rejects(bad):
    tx, why = rb.check_quote(bad, OWN, AMT)
    assert tx is None and why


def test_two_txs_rejected():
    x = q(); x["steps"].append(x["steps"][0])
    assert rb.check_quote(x, OWN, AMT)[0] is None


def test_pol_by_usd():
    x = q(currencyIn={"amountUsd": "1.07"}, currencyOut={"amount": str(10 ** 19), "amountUsd": "1.02"})
    assert rb.check_quote(x, OWN, AMT, same_currency=False)[1] is None
    y = q(currencyIn={"amountUsd": "1.07"}, currencyOut={"amount": str(10 ** 19), "amountUsd": "0.5"})
    assert rb.check_quote(y, OWN, AMT, same_currency=False)[0] is None
    z = q(currencyOut={"amount": str(10 ** 19)})
    assert rb.check_quote(z, OWN, AMT, same_currency=False)[0] is None


def test_small_amount_passes_when_fee_is_small_in_absolute_terms():
    """12-20：0.0001 ETH で受け取り 61〜87%（手数料 0.000013〜0.000039 ETH）は送ってよい。手数料が大きければ駄目。"""
    amt = 10 ** 14
    for out in (87 * 10 ** 12, 61 * 10 ** 12):
        d = q(data={"value": str(amt)}, currencyOut={"amount": str(out)})
        assert rb.check_quote(d, OWN, amt)[1] is None
    d = q(data={"value": str(amt)}, currencyOut={"amount": str(4 * 10 ** 13)})     # 手数料 0.00006 ETH
    assert "少なすぎる" in rb.check_quote(d, OWN, amt)[1]
    d = q(data={"value": str(amt)}, currencyOut={"amount": "0"})
    assert "少なすぎる" in rb.check_quote(d, OWN, amt)[1]
    big = 2 * 10 ** 15                                                              # 大きい額は今までどおり割合で見る
    d = q(data={"value": str(big)}, currencyOut={"amount": str(big * 85 // 100)})
    assert "少なすぎる" in rb.check_quote(d, OWN, big)[1]


# ---------- 12-23 オーナー許可：Arbitrum の ETH からも配る ----------

class Resp:
    def __init__(self, code, j):
        self.status_code, self.j, self.text = code, j, "limit"

    def json(self):
        return self.j


def run(monkeypatch, tmp_path, args, bal=6_150_000 * 10 ** 9, codes=(200,), origin=42161, usd=("4.67", "4.58"), **kw):
    amt = int(float(args[args.index("--amount-pol" if "--amount-pol" in args else "--amount-eth") + 1]) * 10 ** 18)
    asked, sent, codes = [], [], list(codes)
    monkeypatch.setattr(rb.bot, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(rb.time, "sleep", lambda s: None)
    monkeypatch.setenv("KMS_KEY_ID", "test")
    quote = q(data={"chainId": origin, "value": str(amt), **kw}, currencyIn={"amountUsd": usd[0]}, currencyOut={"amount": str(amt * 98 // 100), "amountUsd": usd[1]})

    def post(url, json, timeout):
        asked.append(json)
        return Resp(codes.pop(0), quote)

    def rpc(chain, method, params, **k):
        sent.append((chain, method))
        return {"eth_getBalance": hex(bal), "eth_call": "0x", "eth_estimateGas": hex(100_000), "eth_getBlockByNumber": {"baseFeePerGas": hex(2 * 10 ** 7)},
                "eth_getTransactionCount": "0x1", "eth_sendRawTransaction": "0xh", "eth_getTransactionReceipt": {"status": "0x1"}}[method]
    signed = []
    monkeypatch.setattr(rb.requests, "post", post)
    monkeypatch.setattr(rb.bot, "rpc", rpc)
    monkeypatch.setattr(rb.bot, "KmsSigner", lambda *a: None)
    monkeypatch.setattr(rb.bot, "sign_tx", lambda full, s: signed.append(full) or "0x")
    monkeypatch.setattr(sys, "argv", ["relay_bridge.py", *args])
    rb.main()
    return asked, sent, signed


@pytest.mark.parametrize("dest,cid", [("ethereum", 1), ("linea", 59144), ("berachain", 80094), ("gnosis", 100), ("celo", 42220)])
def test_from_arbitrum(monkeypatch, tmp_path, dest, cid):
    asked, sent, signed = run(monkeypatch, tmp_path, [dest, "--from", "arbitrum", "--amount-eth", "0.003", "--send"], codes=(429, 200))
    assert len(asked) == 2 and (asked[0]["originChainId"], asked[0]["destinationChainId"]) == (42161, cid)
    assert asked[0]["user"] == asked[0]["recipient"] == rb.bot.OWNER
    assert {c for c, _ in sent} == {"arbitrum"} and len(signed) == 1 and signed[0]["chainId"] == 42161 and signed[0]["value"] == 3 * 10 ** 15


def test_default_origin_is_still_base(monkeypatch, tmp_path):
    asked, sent, signed = run(monkeypatch, tmp_path, ["arbitrum", "--amount-eth", "0.001", "--send"], origin=8453)
    assert asked[0]["originChainId"] == 8453 and {c for c, _ in sent} == {"base"} and signed[0]["chainId"] == 8453


@pytest.mark.parametrize("args,kw", [
    (["ethereum", "--from", "arbitrum", "--amount-eth", "0.003", "--send"], {"bal": 4_400_000 * 10 ** 9}),      # 残りが 0.0015 を割る
    (["ethereum", "--from", "arbitrum", "--amount-eth", "0.0031", "--send"], {}),                              # 1 回の上限
    (["arbitrum", "--from", "arbitrum", "--amount-eth", "0.001", "--send"], {}),
    (["ethereum", "--from", "polygon", "--amount-eth", "0.001", "--send"], {}),                                # 送り元は 2 つだけ
    (["ethereum", "--from", "arbitrum", "--amount-eth", "0.001", "--send"], {"origin": 8453}),                 # 見積もりのチェーンが違う
    (["ethereum", "--from", "arbitrum", "--amount-eth", "0.001", "--send"], {"codes": (429, 429, 429)}),
])
def test_from_arbitrum_refuses(monkeypatch, tmp_path, args, kw):
    signed = []
    with pytest.raises(SystemExit):
        signed = run(monkeypatch, tmp_path, args, **kw)[2]
    assert signed == []


def test_kill_switch_stops_it(monkeypatch, tmp_path):
    (tmp_path / "KILL").write_text("")
    with pytest.raises(SystemExit, match="停止スイッチ"):
        run(monkeypatch, tmp_path, ["ethereum", "--from", "arbitrum", "--amount-eth", "0.001", "--send"])


# ---------- 12-26 オーナー許可：Polygon の POL を Base の ETH へ ----------

POL = 167 * 10 ** 18


def test_polygon_to_base(monkeypatch, tmp_path):
    asked, sent, signed = run(monkeypatch, tmp_path, ["base", "--from", "polygon", "--amount-pol", "80", "--send"], bal=POL, origin=137)
    assert (asked[0]["originChainId"], asked[0]["destinationChainId"], asked[0]["amount"]) == (137, 8453, str(80 * 10 ** 18))
    assert asked[0]["user"] == asked[0]["recipient"] == rb.bot.OWNER and {c for c, _ in sent} == {"polygon"}
    assert len(signed) == 1 and signed[0]["chainId"] == 137 and signed[0]["value"] == 80 * 10 ** 18 and signed[0]["maxPriorityFeePerGas"] == 30 * 10 ** 9


def test_polygon_without_send_only_quotes(monkeypatch, tmp_path):
    assert run(monkeypatch, tmp_path, ["base", "--from", "polygon", "--amount-pol", "80"], bal=POL, origin=137)[2] == []


@pytest.mark.parametrize("args,kw", [
    (["base", "--from", "polygon", "--amount-eth", "0.001"], {}),               # qd-sync の依頼の書き方では動かない
    (["base", "--from", "polygon", "--amount-pol", "80", "--amount-eth", "0.001"], {}),
    (["base", "--from", "arbitrum", "--amount-eth", "0.001"], {"origin": 42161}),
    (["arbitrum", "--from", "polygon", "--amount-pol", "80"], {}),
    (["arbitrum", "--amount-pol", "80"], {"origin": 8453}),
    (["base", "--from", "polygon", "--amount-pol", "86"], {}),                  # 1 回の上限
    (["base", "--from", "polygon", "--amount-pol", "nan"], {}),
    (["base", "--from", "polygon", "--amount-pol", "80"], {"bal": 82 * 10 ** 18}),   # 3 POL を残せない
    (["base", "--from", "polygon", "--amount-pol", "80"], {"usd": ("6.5", "6.4")}),  # ドルの上限
    (["base", "--from", "polygon", "--amount-pol", "80"], {"usd": ("4.6", "3.9")}),  # 受け取りが少ない
    (["base", "--from", "polygon", "--amount-pol", "80"], {"origin": 8453}),
])
def test_polygon_refuses(monkeypatch, tmp_path, args, kw):
    signed = []
    with pytest.raises((SystemExit, ValueError)):
        signed = run(monkeypatch, tmp_path, [*args, "--send"], **{"bal": POL, "origin": 137, **kw})[2]
    assert signed == []
