# ds_scout_bridged_lag_plasma（DeepSeek 作り手、2026-12-15 14:35 JST、new_scout）

## なぜ
plasma はまだ bridged-asset-lag 型の scout が無いチェーンなので、0x0 からの Transfer（mint）で最近作られたブリッジ資産を拾い、その Swap V2/V3 ログの tx を receipt 付きで調べて送信者の ERC20 正味×実価格−送付ネイティブ−実測ガスを数え、繰り返し利益を出しているウォレットを探します。型の出典は notes/sources/nomipoyo.md（bridged-asset-lag、2026-12-15 20:00 までの試験）で、取引の送信・署名・実ブリッジは行いません。

## まねる相手（根拠）
scout のため対象 earner はなし（bridged-asset-lag 型の出典: notes/sources/nomipoyo.md、テスト期間 2026-12-15 20:00 まで）。調べるイベント: Transfer(from=0x0) の mint ログと Swap V2/V3 ログ＋receipt。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 0.56885, "positive": 2, "errors": 0, "chain": "plasma", "template": "bridged-asset-lag", "head_block": 40337221, "block_sec": 1.0, "window_blocks": 600, "window_sec": 600.0, "scale_to_24h": 144.0, "mint_window_blocks": 2400, "mint_logs": 14, "minted_tokens": 6, "swap_logs": 128, "candidate_txs": 40, "processed_txs": 6, "priced_txs": 6, "unpriced_txs": 0, "non_bridged_txs": 0, "failed_txs": 0, "native_price_found": true, "native_missing_value_txs": 0, "earners"

```

# ds_scout_bridged_lag_plasma（2026-12-15、bridged-asset-lag 型 2/6 回目）

## 仮説
plasma は bridged-asset-lag 型の scout がまだ無いチェーン（既存: celo/gnosis/fantom/avalanche/ink/soneium/linea/mantle/scroll/sonic/unichain/zksync/l2/newchains）。plasma では USDT0 などブリッジで 1:1 に mint される資産が主要プールにあり、mint 直後や薄いプールでの Swap で、送信者の ERC20 正味（実価格換算）が送付ネイティブ＋ガスを上回る反復ウォレットが存在する、という仮説。

## 測定方法
- research レーン（http://127.0.0.1:8545/research/plasma、X-QD-Caller: ds_scout_bridged_lag_plasma）。
- 直近の mint（Transfer from 0x0）を広めの窓（最大 4,000 ブロック）で拾い、そのトークンを「ブリッジ資産」候補にする（mint 過多のトークンは除外）。
- 直近約 600 秒の Swap V2/V3 ログ（topic0 で V2/V3 両方）から tx を取り、最大 6 件の receipt と tx を読む。
- 送信者の ERC20 正味 = receipt の Transfer から +to / −from。価格は coins.llama.fi（plasma:<addr>）を優先し、無ければ api.dexscreener.com（chainId 9745）に切り替え。小数桁は llama の decimals か eth_call decimals()。
- 正味トークンの価格が全部揃った tx だけ priced とし、送付ネイティブ（要ネイティブ価格）と実測ガス（gasUsed×effectiveGasPrice×ネイティブ価格）を引く。価格が 1 つでも欠けた tx は unpriced として数えない（過大評価を避ける）。
- ブリッジ資産を含まない tx は non_bridged。同一送信者で窓内の純益を合算し、プラスのみ earners（上位 10）に。

## 結論の見込み
- うまく行けば earners に 1 人以上（count_24h・est_profit_usd_24h 付き）が入り、notes/earners の plasma の記録が増える → 次回以降の「まねる」根拠になる。
- 期待薄なら priced_txs が 0〜少数で終わる。その場合は「plasma は mint ログは取れるが価格が取れない／Swap がブリッジ資産を含まない」等の“取れなかった記録”を残す。

## 変更前後で比べる指標
- plasma の bridged_lag scout: 0 → 1
- earners 件数: 0 → ?
- processed_txs / priced_txs / unpriced_txs / non_bridged_txs / failed_txs
- est_profit_usd_24h 合計（日換算は過大になりやすいので window 値と priced_txs を併記）
- errors（getLogs 失敗を含む）と elapsed_sec（60 秒以内か）

## 注意（判定役の指摘を反映）
- 24 時間換算は窓が短いほど過大になる（Linea の +4,509 ドル、Unichain の高額日換算は除外された）。記録は必ず count_window / est_profit_usd_window / priced_txs とセットで読む。
- 実ブリッジの送金・ロック・claim は一切しない（paper の計測のみ）。割り込み系の手口は含まない。
- 既存の停止済み単位の手口は作らない。
