# ds_scout_bridge_mint_seller（DeepSeek 作り手、2026-12-14 23:40 JST、new_scout）

## なぜ
bridged-asset-lag 型（notes/sources/nomipoyo.md の手順1〜4）の最初の観測として、ブリッジで 0x0 から mint された資産を同じ取引の中で DEX プールに売っている送信者を探す scout。記録の少ない新興チェーン（unichain/sonic/mantle/abstract/anubi/katana/ink/soneium/worldchain/hyperevm）で、mint と Swap が同一 tx にあり、同じ送信者が 2 回以上繰り返しているものだけを証拠 2 件以上で返す（判定役「証拠の取引を2件以上」に合わせる）。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載：調べるイベントは ERC20 Transfer（topic1=0x0＝ブリッジ mint）と同じ tx 内の Uniswap V2 Swap（0xd78ad95f…）または V3 Swap（0xc42079f9…）、およびその tx の receipt（gasUsed×effectiveGasPrice）。型の出典は notes/sources/nomipoyo.md、参考の既存記録は notes/earners/unichain-0x2ab62fc2.md（Swap/LiquidationCall の repeat sender を観測する型）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chains_ok": 7, "skipped_chains": ["unichain", "ink", "worldchain"], "txs_checked": 25, "receipts": 25, "mint_swap_txs": 0, "earners": [], "earners_count": 0, "sec": 34.06}

```

# ds_scout_bridge_mint_seller（bridged-asset-lag 型の scout）

## 仮説
- ブリッジは資産を 1:1 に mint するので、本来は本拠地と同価値。新興チェーンの薄いプールでは mint の直後にその資産を売る取引（同一 tx に mint と Swap）が繰り返され、それを行う送信者・呼び出し先が「ずれ」を取っている候補。
- 型の出典：notes/sources/nomipoyo.md（bridged-asset-lag）。手順 1 の「0x0 からの Transfer を受けているトークン」を直接使う。

## 測定方法
- research レーンで `Transfer(from=0x0)` のログを直近 300 ブロック走査（unichain/sonic/mantle/abstract/anubi/katana/ink/soneium/worldchain/hyperevm、getLogs 不可のチェーンは skipped）。
- 返ってきた tx の receipt に Swap V2（0xd78ad95f…）または V3（0xc42079f9…）があるか確認。
- 同じ (chain, from, to) で 2 回以上あれば earners に。証拠 tx は 2 件以上、回数・平均ガス代（receipt の gasUsed×effectiveGasPrice×native 価格：llama）を付ける。
- 利益はまだ測っていないので est_profit_usd_24h は 0。

## 結論の見込み
- 型の確認だけなら、earners が 0 でも「mint 直後に Swap」の tx 数とチェーン別の分布が残る。earners が出れば u_earner_verify に回る。
- 出ない場合は「新興チェーンのブリッジ mint は Swap と同一 tx になっていない」という事実になり、型の落とし穴（手動 claim・着金待ち）の裏付けになる。

## 前後で比べる指標
- mint_swap_txs（初回 → 2 回目）、earners_count、chains_ok、errors、skipped_chains。
- 既存の ds_scout_bridge_mint_lag（プール価格まで取れず earners 0）と違う点は、同一 tx に Swap を直接観測する点。
