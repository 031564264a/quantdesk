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
