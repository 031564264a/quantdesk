#!/usr/bin/env python3
"""持っている担保（ERC4626 の金庫の持ち分）を払い戻して、元の資産に戻す。オーナーが実行する（AI は実行しない）。

なぜ：2026-12-17 15:51 オーナー指示「3.13 ドルを戻して」。15:15 の清算で受け取った sUSDX（StratEdge Institutional Credit Vault、
  0xeb6d2c72422e17517d483097a2df29b753a5856c）は Uniswap に売り先が無い。金庫の redeem(shares, receiver, owner) で払い戻す。

守り：
  - ledger.json の held に載っている担保だけ（勝手なトークンは扱わない）。受取人は KMS のアドレス自身。
  - maxRedeem（今すぐ払い戻せる量）が 0 なら送らない（待ち行列型・許可制の金庫など）。
  - previewRedeem で受け取る額を見て、元値（cost_usd）の MIN_BACK_RATIO 未満なら送らない（--force で外せる）。
  - 送る前に同じ取引を eth_call で確かめる。gasLimit 30 万、maxFeePerGas ≤ limits.yaml の max_gas_gwei.base、停止スイッチを確認。
使い方（サーバーで）：
  cd /home/ubuntu/quantdesk/live/bots/morpho_hold_base
  sudo bash -c 'set -a; . /etc/quantdesk/liq_flash_l2.env; set +a; /home/ubuntu/qd/bin/python redeem_held.py'          # 見積もりだけ
  sudo bash -c 'set -a; . /etc/quantdesk/liq_flash_l2.env; set +a; /home/ubuntu/qd/bin/python redeem_held.py --send'   # 払い戻す
"""
import json
import sys
import time
from pathlib import Path

import bot

MIN_BACK_RATIO = 0.95
GAS = 300_000
S_REDEEM = bot.sel("redeem(uint256,address,address)")
S_ASSET, S_MAXR, S_PREV = bot.sel("asset()"), bot.sel("maxRedeem(address)"), bot.sel("previewRedeem(uint256)")
S_SYMBOL, S_DEC = bot.sel("symbol()"), bot.sel("decimals()")


def main():
    send, force = "--send" in sys.argv, "--force" in sys.argv
    if bot.KILL.exists():
        raise SystemExit("停止スイッチ /etc/quantdesk/KILL がある")
    bot.RELAY = "http://127.0.0.1:8545/live/base"
    owner = bot.OWNER
    held = json.loads((bot.HERE / "ledger.json").read_text()).get("held") or []
    tokens = sorted({h["collateral_token"].lower() for h in held})
    if not tokens:
        raise SystemExit("持っている担保が無い")
    limits = bot.load_limits()
    signer = bot.KmsSigner(__import__("os").environ["KMS_KEY_ID"], owner) if send else None
    for tok in tokens:
        cost = sum(h.get("cost_usd", 0) for h in held if h["collateral_token"].lower() == tok)
        bal = bot.word_int(bot.call(tok, bot.S_BALANCE + bot.addr_word(owner)))
        if bal == 0:
            print(tok, "残高 0（もう払い戻し済み）")
            continue
        try:
            asset = "0x" + bot.call(tok, S_ASSET).hex()[-40:]
            maxr = bot.word_int(bot.call(tok, S_MAXR + bot.addr_word(owner)))
            prev = bot.word_int(bot.call(tok, S_PREV + bot.encode(["uint256"], [bal])))
            dec = bot.word_int(bot.call(asset, S_DEC))
        except Exception as e:  # noqa: BLE001
            print(tok, "ERC4626 の金庫として読めない：", str(e)[:120])
            continue
        print(f"{tok}：持ち分 {bal}、すぐ払い戻せる量 {maxr}、払い戻すと資産 {asset} を {prev / 10 ** dec:.6f}（元値 {cost} ドル）")
        if maxr < bal:
            print("  すぐには全部払い戻せない（待ち行列・許可制・金庫の現金不足）。今回は送らない")
            continue
        if prev / 10 ** dec < cost * MIN_BACK_RATIO and not force:
            print(f"  受け取りが元値の {MIN_BACK_RATIO:.0%} 未満（ドル建ての資産でない場合は --force で外す）。今回は送らない")
            continue
        data = S_REDEEM + bot.encode(["uint256", "address", "address"], [bal, owner, owner])
        bot.call(tok, data, frm=owner)        # 同じ取引を試算（リバートなら例外）
        if not send:
            print("  見積もりだけ（払い戻すには --send）")
            continue
        b = bot.Bot.__new__(bot.Bot)
        b.signer = signer
        base, max_fee, _ = b.fees()
        cap = limits.get("max_gas_gwei", {}).get("base", 0)
        if max_fee > cap * 1e9:
            raise SystemExit("ガス代が上限を超えている")
        h, ok, used = b.send(tok, data, GAS)
        print("  送信:", h, "成功" if ok else "失敗", f"（https://basescan.org/tx/{h}）")
        if ok:
            led = json.loads((bot.HERE / "ledger.json").read_text())
            led["held"] = [x for x in led.get("held", []) if x["collateral_token"].lower() != tok]
            led.setdefault("redeemed", []).append({"token": tok, "tx": h, "at": int(time.time()), "asset": asset,
                                                   "asset_amount": str(prev), "cost_usd": cost})
            (bot.HERE / "ledger.json").write_text(json.dumps(led, indent=1))


if __name__ == "__main__":
    main()
