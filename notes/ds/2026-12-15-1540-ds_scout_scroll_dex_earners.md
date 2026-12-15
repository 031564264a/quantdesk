# ds_scout_scroll_dex_earners（DeepSeek 作り手、2026-12-15 15:40 JST、new_scout）

## なぜ
Scroll は notes/earners の記録がほとんど無く、DEX の反復取引で稼ぐ送信者を調べる scout も未作成。GeckoTerminal の出来高上位プールの Swap ログ（topic0 0xd78ad95f… / 0xc42079f9…）と各 tx の receipt を research レーンで読み、送信者の ERC20 純増×DefiLlama 実価格−送付ネイティブ−実測ガスを集計して、同じアドレスが繰り返しプラスになる相手を探す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに調査対象を記す：Scroll の DEX Swap ログ（Uniswap V2 Swap topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 / V3 Swap topic0 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67）と receipt の ERC20 Transfer ログ（topic0 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef）。参考手法は既存 scout ds_scout_sonic_dex_earners（Swap 送信者の実際のトークン純増−ガス集計）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 1, "earners": [], "chains": {"scroll": {"pools": 8, "head_block": 36745271, "from_block": 36745152, "swap_logs": 0, "tx_unique": 0, "tx_processed": 0, "priced_txs": 0, "unpriced_txs": 0, "scale_to_24h": 240.0}}, "elapsed_sec": 1.26}

```

# ds_scout_scroll_dex_earners（2026-12-15）

## 仮説
- Scroll は notes/earners の表示範囲に記録がほとんど無く、DEX の反復取引で稼ぐ送信者を調べる scout も無い。
- 出来高上位プールの Swap ログ（V2 `0xd78ad95f…` / V3 `0xc42079f9…`）の tx を receipt の ERC20 Transfer ログで送信者（tx.from）の純増減に直し、DefiLlama 実価格と実測ガス・送付ネイティブで採算を見れば、同じアドレスが繰り返しプラスになっている相手が見つかるはず。

## 測定方法
- research レーン（Scroll）で GeckoTerminal の出来高上位 8 プールを取得し、直近 120 ブロック（Scroll 3 秒ブロックで約 6 分）の Swap ログを読む。
- ユニーク tx から最大 15 件を等間隔に抽出し、receipt の Transfer ログで送信者（tx.from）の ERC20 純増減を計算（価格が取れないトークン、decimals が取れないトークン、tx.value が取れない tx は除外）。
- DefiLlama（coins.llama.fi、トークンは `scroll:<addr>`、ネイティブは `coingecko:ethereum`）の実価格で USD 化し、送付ネイティブ（tx.value）と実測ガス（gasUsed×effectiveGasPrice + l1Fee）を引く。
- 送信者ごとに集計し、窓を 24 時間に換算（×86400/(120×3)=240）して上位 10 件を earners に出す。
- 制限：ERC20 の Transfer ログに出ない内部 ETH 送付は拾えない。サンプルは最大 15 tx。

## 前後で比べる指標
- 前：Scroll の DEX 反復取引 scout なし、notes/earners の Scroll 記録は表示範囲で 0 件。
- 後：`chains.scroll.swap_logs`、`tx_unique`、`tx_processed`、`priced_txs`、`positive`、earners の件数と `est_net_usd`、u_earner_verify の判定。

## 結論の見込み
- 最初の数回は価格欠損や tx 数不足で priced_txs が少ない可能性がある。3 回連続で positive 0 なら、プールの選び方（出来高上位→回転の速い中規模プール）と窓・サンプル数を調整する。
