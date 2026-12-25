"""焼却のログから払い戻しの相手を探す道具（tools/scout_batch_burners.py・scout_batch_burncheck.py）の集計だけを確かめる。RPC は呼ばない。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import scout_batch_burncheck as bc  # noqa: E402
import scout_batch_burners as bb  # noqa: E402

A, B = "0x" + "a" * 40, "0x" + "b" * 40


def log(tx, frm, amount, topics=3):
    t = [bb.T, "0x" + frm[2:].zfill(64), bb.Z, bb.Z][:topics]
    return {"address": A, "topics": t, "data": "0x" + format(amount, "064x"), "transactionHash": tx}


def test_group_counts_each_tx_once_and_skips_nft_and_mint():
    g = bb.group([log("0x1", B, 5), log("0x1", B, 7), log("0x2", B, 1), log("0x3", B, 1, topics=4), log("0x4", "0x0", 9)])
    assert list(g) == [(A, B)]
    assert g[(A, B)]["n"] == 2 and g[(A, B)]["sum"] == 13


def test_skip_drops_lp_and_debt_receipts_only():
    assert all(bb.SKIP.search(s) for s in ("UNI-V2", "Cake-LP", "variableDebtEthWETH", "aEthUSDC"))
    assert not any(bb.SKIP.search(s) for s in ("rETH", "NECT", "iVOL", "ENZF", "frxUSD"))


def test_net_adds_unwraps_and_only_the_bots_side():
    t = {"from": A, "to": B, "erc20_net": {B: {"weth": "5000", "usdc": "9000"}, "0xpool": {"weth": "-5000"}}, "wrap_net": {B: {"weth": "-5000"}}}
    assert bc.net(t, B) == {"usdc": 9000}


def test_kind():
    assert bc.kind({}) == "flat" and bc.kind({"x": 3}) == "flat"
    assert bc.kind({"x": 5000, "y": -2}) == "gain"
    assert bc.kind({"x": 5000, "y": -5000}) == "swap" and bc.kind({"x": -5000}) == "cost"
