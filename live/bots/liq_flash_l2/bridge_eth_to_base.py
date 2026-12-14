#!/usr/bin/env python3
"""KMS のアドレスにある Ethereum 本体の ETH を、Base の公式ブリッジで Base の同じアドレスへ移す（オーナーだけが実行する。AI は実行しない）。

なぜ：本番の上限（live/limits.yaml）で Ethereum は max_gas_gwei 0（ガス代が高すぎて清算に使えない）。
      オーナーが 2026-12-14 20:07 に Ethereum 本体へ約 1,800 円分の ETH を送った → Base のガス代に回す。
経路：Base の L1StandardBridge（0x3154Cf16ccdb4C6d922629664174b904d80F2C35、docs.base.org の公式アドレス）の
      depositETH(uint32 minGasLimit, bytes extraData)。受け取りは Base 上の同じアドレス（送り主）。数分で着く。

使い方（サーバーで、オーナーが）：
  cd /home/ubuntu/quantdesk/live/bots/liq_flash_l2
  KMS_KEY_ID=<キー ID> /home/ubuntu/qd/bin/python bridge_eth_to_base.py          # 見積もりだけ（送らない）
  KMS_KEY_ID=<キー ID> /home/ubuntu/qd/bin/python bridge_eth_to_base.py --send   # KMS で署名して送る
  金額を決めるとき：--amount-eth 0.003（省略すると、ガス代の上限の 1.5 倍を残して全部）
"""
import os
import sys
import time

import requests
from eth_abi import encode

import bot

L1_STANDARD_BRIDGE = "0x3154Cf16ccdb4C6d922629664174b904d80F2C35"
S_DEPOSIT_ETH = bot.sel("depositETH(uint32,bytes)")  # 0xb1a1a882
MIN_GAS_LIMIT = 200_000          # Base 側で着金を実行するガス
GAS_FLOOR = 300_000              # 20:13 オーナーの 1 回目が status 0x0（ガス上限 15 万で足りなかったとみられる）。見積もり×1.5 と 30 万の大きい方
MAX_FEE_GWEI = 30                # これより高いときは送らない（混雑時は待つ）
MAX_COST_USD = 2.0               # ブリッジ 1 回のガス代の上限


def build_tx(nonce, balance_wei, base_fee, tip, amount_wei=None, gas=GAS_FLOOR):
    """送る取引を組み立てる。送れない理由があれば (None, 理由)。"""
    max_fee = base_fee * 2 + tip
    if max_fee > MAX_FEE_GWEI * 10 ** 9:
        return None, f"ガス価格が高い（maxFee {max_fee / 1e9:.1f} gwei > {MAX_FEE_GWEI}）。空いている時間に"
    fee_cap = gas * max_fee
    if amount_wei is None:
        amount_wei = balance_wei - fee_cap * 3 // 2
    if amount_wei <= 0 or amount_wei + fee_cap > balance_wei:
        return None, "残高がガス代に足りない"
    data = S_DEPOSIT_ETH + encode(["uint32", "bytes"], [MIN_GAS_LIMIT, b""])
    return {"chainId": 1, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee, "gas": gas,
            "to": L1_STANDARD_BRIDGE, "value": amount_wei, "data": "0x" + data.hex()}, None


def eth_usd():
    j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=10).json()
    return float(j["coins"]["coingecko:ethereum"]["price"])


def main():
    send = "--send" in sys.argv
    amount = None
    if "--amount-eth" in sys.argv:
        amount = int(float(sys.argv[sys.argv.index("--amount-eth") + 1]) * 10 ** 18)
    if bot.KILL.exists():
        raise SystemExit("停止スイッチ /etc/quantdesk/KILL がある")
    bot.RELAY = "http://127.0.0.1:8545/live/"
    chain = "ethereum"
    bal = int(bot.rpc(chain, "eth_getBalance", [bot.OWNER, "latest"]), 16)
    base = int(bot.rpc(chain, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    try:
        tip = min(int(bot.rpc(chain, "eth_maxPriorityFeePerGas", []), 16), 2 * 10 ** 9)
    except RuntimeError:
        tip = 10 ** 9
    nonce = int(bot.rpc(chain, "eth_getTransactionCount", [bot.OWNER, "pending"]), 16)
    px = eth_usd()
    data = "0x" + (S_DEPOSIT_ETH + encode(["uint32", "bytes"], [MIN_GAS_LIMIT, b""])).hex()
    est = int(bot.rpc(chain, "eth_estimateGas", [{"from": bot.OWNER, "to": L1_STANDARD_BRIDGE, "value": hex(10 ** 12), "data": data}]), 16)
    gas = max(GAS_FLOOR, est * 3 // 2)
    print(f"ガスの見積もり {est}、ガス上限 {gas}")
    tx, why = build_tx(nonce, bal, base, tip, amount, gas)
    print(f"Ethereum の残高 {bal / 1e18:.6f} ETH（${bal / 1e18 * px:.2f}）、base fee {base / 1e9:.2f} gwei")
    if why:
        raise SystemExit(why)
    cost = tx["gas"] * tx["maxFeePerGas"] / 1e18 * px
    print(f"Base へ送る額 {tx['value'] / 1e18:.6f} ETH（${tx['value'] / 1e18 * px:.2f}）、ガス代の上限 ${cost:.2f}")
    if cost > MAX_COST_USD:
        raise SystemExit(f"ガス代の上限 ${MAX_COST_USD} を超えるので送らない")
    # 送る前に同じ取引を試算する（失敗するなら送らない）
    bot.rpc(chain, "eth_call", [{"from": bot.OWNER, "to": tx["to"], "value": hex(tx["value"]), "data": tx["data"]}, "latest"])
    if not send:
        print("見積もりだけ（送るには --send）")
        return
    signer = bot.KmsSigner(os.environ["KMS_KEY_ID"], bot.OWNER)
    h = bot.rpc(chain, "eth_sendRawTransaction", [bot.sign_tx(tx, signer)])
    print("送信:", h)
    for _ in range(120):
        time.sleep(5)
        rec = bot.rpc(chain, "eth_getTransactionReceipt", [h])
        if rec:
            print("status", rec["status"], "gasUsed", int(rec["gasUsed"], 16), "/ 上限", tx["gas"],
                  "（0x1 なら成功。Base には数分で着く。0x0 なら失敗：送った額は戻り、ガス代だけ減る）")
            return
    print("受領書がまだ無い。少し待って tx を確かめる:", h)


if __name__ == "__main__":
    main()
