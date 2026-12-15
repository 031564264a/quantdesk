#!/usr/bin/env python3
"""CycleArb を Polygon にデプロイする（オーナーだけが実行する。AI は実行しない：CLAUDE.md の 1）。

使い方（サーバーで、オーナーが）：
  cd /home/ubuntu/quantdesk/live/bots/arb_cycle_polygon
  KMS_KEY_ID=<キー ID> /home/ubuntu/qd/bin/python deploy_contract.py          # 見積もりだけ（送らない）
  KMS_KEY_ID=<キー ID> /home/ubuntu/qd/bin/python deploy_contract.py --send   # KMS で署名して送る
送ったあと、表示された契約のアドレスを /etc/quantdesk/arb_cycle_polygon.env に CONTRACT_POLYGON=0x… と書く。
"""
import os
import sys
import time

import requests
from eth_abi import encode

os.environ["MODE"] = "send"
import bot  # noqa: E402

GAS_CAP_USD = 0.5


def main():
    send = "--send" in sys.argv
    if bot.KILL.exists():
        raise SystemExit("停止スイッチ /etc/quantdesk/KILL がある")
    code = bot.ART["bytecode"] + encode(["address", "address"], [bot.OWNER, bot.AAVE_POOL]).hex()
    code = code if code.startswith("0x") else "0x" + code
    gas = int(int(bot.rpc("eth_estimateGas", [{"from": bot.OWNER, "data": code}]), 16) * 1.2)
    base = int(bot.rpc("eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    try:
        tip = int(bot.rpc("eth_maxPriorityFeePerGas", []), 16)
    except RuntimeError:
        tip = 30 * 10 ** 9
    max_fee = base * 2 + tip
    eth = float(requests.get("https://coins.llama.fi/prices/current/coingecko:polygon-ecosystem-token", timeout=10)
                .json()["coins"]["coingecko:polygon-ecosystem-token"]["price"])   # Polygon のガスは POL
    cost = gas * max_fee / 1e18 * eth + bot.L1_FEE_USD
    bal = int(bot.rpc("eth_getBalance", [bot.OWNER, "latest"]), 16) / 1e18 * eth
    print(f"base: owner {bot.OWNER} 残高 ${bal:.4f} / ガス {gas} / maxFee {max_fee / 1e9:.4f} gwei / 上限の費用 ${cost:.4f}")
    if cost > GAS_CAP_USD:
        raise SystemExit(f"費用の上限 ${GAS_CAP_USD} を超えるので送らない")
    if not send:
        print("見積もりだけ（送るには --send）")
        return
    signer = bot.KmsSigner(os.environ["KMS_KEY_ID"], bot.OWNER)
    nonce = int(bot.rpc("eth_getTransactionCount", [bot.OWNER, "pending"]), 16)
    tx = {"chainId": bot.CHAIN_ID, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee,
          "gas": gas, "to": None, "value": 0, "data": code}
    h = bot.rpc("eth_sendRawTransaction", [bot.sign_tx(tx, signer)])
    print("送信:", h)
    for _ in range(90):
        time.sleep(2)
        rec = bot.rpc("eth_getTransactionReceipt", [h])
        if rec:
            print("status", rec["status"], "契約のアドレス:", rec.get("contractAddress"))
            return
    print("受領書がまだ無い。少し待って tx を確かめる:", h)


if __name__ == "__main__":
    main()
