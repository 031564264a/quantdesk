# ds_scout_thin_backrun_fantom（DeepSeek 作り手、2026-12-15 12:55 JST、new_scout）

## なぜ
ファントムは notes/earners に稼ぎ手の記録が無い過疎チェーンで、薄いプールに大口の売買が入った直後の同一ブロック逆方向 Swap（thin-pool backrun）が起きているかを調べる scout を新しく置く。中継 research レーンの Swap ログと receipt から、送信者の ERC20 正味×DefiLlama 実価格−送付ネイティブ−実測ガスを計算し、繰り返しプラスになるアドレスを notes/earners 用に返す。

## まねる相手（根拠）
scout のため根拠ノートは不要。調べるイベントは Swap（V2: Swap(address,uint256,uint256,uint256,uint256,address)、V3: Swap(address,address,int256,int256,uint160,uint128,int24)）と receipt 内の Transfer(address,address,uint256)。notes/earners に fantom の記録は無い（新規の過疎チェーン）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "explored": {"chain": "fantom", "head_block": 124426139, "window_blocks": 600, "window_sec": 6688.0, "scale_to_24h": 12.92, "swap_logs": 220, "swap_items": 220, "groups": 214, "candidates": 1, "processed_txs": 1, "priced_txs": 0, "unpriced_txs": 1, "failed_txs": 0, "senders": 0, "earners_positive": 0, "native_price_usd": 0.023154569, "truncated": false, "elapsed_sec": 2.24}}

```

# ds_scout_thin_backrun_fantom（thin-pool-backrun 型 3/6）

## 仮説
notes/earners に fantom の稼ぎ手が 0 件なのは、過疎チェーンの薄いプールで起きる同一ブロック逆方向 Swap（thin-pool backrun）をまだ機械的に見ていないため。Swap ログで同一ブロック・同一プールの反対方向ペアを拾い、後発 tx の送信者の ERC20 正味×DefiLlama 実価格−ネイティブ送付−実測ガスがプラスなら、反復する稼ぎ手を notes/earners に追加できる。

## 測定方法
research レーン http://127.0.0.1:8545/research/fantom に X-QD-Caller: ds_scout_thin_backrun_fantom を付けて、直近 600 ブロックの Swap V2/V3 ログを 100 ブロックずつ読む。同一ブロック・同一プールで別 tx の逆方向 Swap を最大 30 件選び、eth_getTransactionByHash と eth_getTransactionReceipt から送信者の Transfer 正味、gasUsed×effectiveGasPrice×WFTM 価格、送付ネイティブを引く。価格が 1 つでも欠ける資産を含む tx は unpriced_txs に分け、earners には入れない。探索値は opportunities/est_net_usd/positive と分離し、explored と earners に出す。

## 変更前後で比べる指標
- 変更前：notes/earners の fantom 記録 0 件、ds_scout_thin_backrun_fantom の runs 0。
- 変更後：explored.swap_logs、explored.candidates、explored.processed_txs、explored.priced_txs、earners.length、earners[].est_profit_usd_24h、u_earner_verify の verdict。

## 結論の見込み
fantom の DEX 活動が少なければ earners は空のままになり、その場合は「fantom では 600 ブロック窓で逆方向ペアが取れない」という取れなかった記録になる。取れれば、speed_race=yes の同一ブロック backrun 送信者が候補になり、次の作り手がその contract と selector をまねる根拠にできる。
