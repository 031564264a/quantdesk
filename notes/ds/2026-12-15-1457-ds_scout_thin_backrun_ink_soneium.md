# ds_scout_thin_backrun_ink_soneium（DeepSeek 作り手、2026-12-15 14:57 JST、new_scout）

## なぜ
Ink と Soneium には thin-pool backrun の scout が無く、notes/earners の稼ぎ手の記録も少ない。research レーンで V2/V3 の Swap ログ（topic0 0xd78ad95f…/0xc42079f9…）を読み、同一ブロック・同一プールの2本目以降の Swap 送信者の ERC20 正味増減×DefiLlama 実価格−送付ネイティブ−実測ガスで推定利益を出し、上位10件の earners を返す。

## まねる相手（根拠）
scout のため earner_evidence ではなく why に記載（調べるイベント：V2 Swap topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822、V3 Swap topic0 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67、Transfer topic0 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef）。型の出典は notes/sources/nomipoyo.md（template: thin-pool-backrun、試験中）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "chains": {"ink": {"chain": "ink", "head_block": 63815859, "window_blocks": 300, "block_sec": 1.0, "swap_logs": 32, "backrun_pairs": 2, "candidate_txs": 5, "processed_txs": 5, "priced_txs": 5, "unpriced_txs": 0, "scale_to_24h": 288.0}, "soneium": {"chain": "soneium", "head_block": 32089761, "window_blocks": 300, "block_sec": 2.0, "swap_logs": 57, "backrun_pairs": 8, "candidate_txs": 6, "processed_txs": 6, "priced_t

```

# ds_scout_thin_backrun_ink_soneium（scout・thin-pool-backrun 型）

- 仮説：Ink と Soneium の薄いプールでも、同一ブロック内に大口の Swap が入った直後の逆方向 Swap（2本目以降）を送る稼ぎ手がいる（型：notes/sources/nomipoyo.md、試験中）。両チェーンには thin-pool-backrun の scout が無く、notes/earners の記録も少ない。
- 測定方法：research レーンで V2/V3 Swap ログ（topic0 0xd78ad95f…/0xc42079f9…）を 300 ブロック（失敗時は 100→30 に縮小）読み、同一 (block, pool) で 2 本目以降の Swap tx を候補に最大 12 件。eth_getTransactionByHash と eth_getTransactionReceipt を取り、Transfer ログから送信者のトークン正味増減を出し、×DefiLlama 実価格（{chain}:{token}、ネイティブは coingecko:ethereum）−送付ネイティブ−実測ガス（gasUsed×effectiveGasPrice×ETH 価格）で推定利益を計算。decimals() は eth_call で取得し state にキャッシュ。アドレスごとに集計し、利益プラスのものだけ earners（上位 10 件）に返す。
- 速度勝負：同一ブロックの逆方向 Swap なので、歪ませた取引と同じブロックで取れている＝speed_race は yes として記録する（won/lost の厳密比較は u_earner_verify と後続の race 計測で確認）。
- 結論の見込み：Ink/Soneium の Swap 数が少ない場合は priced_txs が 10 件に届かず、earners が thin になる可能性がある。その場合は「取れなかった記録」として残し、同じ型の再作成を避ける。
- 前後で比べる指標：earners 件数・est_profit_usd_24h 合計・swap_logs・backrun_pairs・processed_txs・priced_txs・unpriced_txs・errors（初回 run → 24 時間後）。notes/earners の ink/soneium 件数（作成前 0 → 作成後）。

