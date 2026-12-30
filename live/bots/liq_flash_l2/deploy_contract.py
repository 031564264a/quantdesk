#!/usr/bin/env python3
"""FlashLiquidator を 1 つのチェーンにデプロイする（オーナーだけが実行する。AI は実行しない：CLAUDE.md の 1）。

使い方（サーバーで、オーナーが）：
  cd /home/ubuntu/quantdesk/live/bots/liq_flash_l2
  KMS_KEY_ID=<キー ID> /home/ubuntu/qd/bin/python deploy_contract.py polygon          # 見積もりだけ（送らない）
  KMS_KEY_ID=<キー ID> /home/ubuntu/qd/bin/python deploy_contract.py polygon --send   # KMS で署名して送る
送ったあと、表示された契約のアドレスを /etc/quantdesk/liq_flash_l2.env に CONTRACT_POLYGON=0x… と書く。
owner は KMS のアドレス（live/README.md）。owner 以外は liquidate も rescue も呼べない。
"""
import os
import sys
import time

from eth_abi import encode

import bot



def main():
    chains = {**bot.CHAINS, **bot.load_targets()}   # 12-16：targets.json で足した市場（Scroll・Optimism など）にも出せる
    if len(sys.argv) < 2 or sys.argv[1] not in chains:
        raise SystemExit(f"使い方: deploy_contract.py <{'|'.join(chains)}> [--send]")
    chain, send = sys.argv[1], "--send" in sys.argv
    bot.RELAY = "http://127.0.0.1:8545/live/"
    c = chains[chain]
    if bot.KILL.exists():
        raise SystemExit("停止スイッチ /etc/quantdesk/KILL がある")
    code = bot.art_of(c)["bytecode"] + encode(["address", "address", "address"], [bot.OWNER, c["pool"], c["router"]]).hex()
    if not code.startswith("0x"):
        code = "0x" + code
    gas = int(int(bot.rpc(chain, "eth_estimateGas", [{"from": bot.OWNER, "data": code}]), 16) * 1.2)
    blk = bot.rpc(chain, "eth_getBlockByNumber", ["latest", False])
    base = int(blk["baseFeePerGas"], 16)
    try:
        tip = int(bot.rpc(chain, "eth_maxPriorityFeePerGas", []), 16)
    except RuntimeError:
        tip = 0
    max_fee = base * 2 + tip
    chain_ok = bot.Chain.__new__(bot.Chain)
    chain_ok.n, chain_ok.c = chain, c
    chain_ok.reserves = None
    prov = bot.decode(["address"], bot.call(chain, c["pool"], bot.S_PROVIDER))[0]
    chain_ok.oracle = bot.decode(["address"], bot.call(chain, prov, bot.S_ORACLE))[0]
    native = chain_ok.native_usd()
    cost = gas * max_fee / 1e18 * native + c["l1_fee_usd"]
    bal = int(bot.rpc(chain, "eth_getBalance", [bot.OWNER, "latest"]), 16) / 1e18 * native
    print(f"{chain}: owner {bot.OWNER} 残高 ${bal:.4f} / ガス {gas} / maxFee {max_fee / 1e9:.4f} gwei / 上限の費用 ${cost:.4f}")
    # 12-22 オーナー指示：デプロイ費の上限は無し（残高の確認は auto_release.py、停止スイッチは上）
    if not send:
        print("見積もりだけ（送るには --send）")
        return
    signer = bot.KmsSigner(os.environ["KMS_KEY_ID"], bot.OWNER)
    nonce = int(bot.rpc(chain, "eth_getTransactionCount", [bot.OWNER, "pending"]), 16)
    tx = {"chainId": c["chain_id"], "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee,
          "gas": gas, "to": None, "value": 0, "data": code}
    raw = bot.sign_tx(tx, signer)
    h = "0x" + bot.kec(bytes.fromhex(raw.removeprefix("0x"))).hex()
    print("送信:", h, flush=True)      # 送る前に出す：返事が来なくても、置けたかを後から確かめられる
    no = None
    try:
        bot.rpc(chain, "eth_sendRawTransaction", [raw])
    except Exception as e:  # noqa: BLE001
        if bot.maybe_sent(e):
            print("返事が無い。受領書を待つ:", str(e)[:160], flush=True)
        else:
            no = str(e)[:160]      # 「nonce too low」は、この取引がもう載った後にも返る：受領書を 10 秒だけ見てから決める
    for _ in range(5 if no else 90):
        time.sleep(2)
        try:
            rec = bot.rpc(chain, "eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001  12-30：もう送った後なので、口が 1 回断っただけで終わらない（番地が分からないまま終わると、置いた契約を使えない）
            continue
        if rec:
            print("status", rec["status"], "契約のアドレス:", rec.get("contractAddress"))
            print(f"→ /etc/quantdesk/liq_flash_l2.env に CONTRACT_{chain.upper()}={rec.get('contractAddress')} を書く")
            return
    if no:
        raise SystemExit(f"断られた（出ていない）: {no}")      # この文は live/auto_release.py が見る
    print("受領書がまだ無い。少し待って tx を確かめる:", h)


if __name__ == "__main__":
    main()
