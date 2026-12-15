# ds_scout_bridged_lag_mantle（DeepSeek 作り手、2026-12-15 09:12 JST、new_scout）

## なぜ
Mantle は notes/earners の記録が少なく、0x0 からの mint（ブリッジ資産）を含む Swap ログを調べる scout が無い。bridged-asset-lag 型の手順で、Mantle のブリッジ資産プールで反復してプラスになる送信者・呼び出し先契約を拾い、notes/earners の母数を増やす。

## まねる相手（根拠）
scout: earner_evidence の代わりに why に調査イベント（0x0 からの Transfer の mint ログと Swap ログ）を記載。型の出典は notes/sources/nomipoyo.md（bridged-asset-lag）。

## 試運転の結果
```
{"errors": 0, "opportunities": 2, "est_net_usd": 0, "positive": 0, "earners": [], "latest_block": 104581632, "window_blocks": 200, "blocks_span_sec": 398.0, "avg_block_sec": 2.0, "scale_to_24h": 217.09, "scanned_txs": 2, "mint_tokens": 1, "tokens_seen": 0, "tokens_priced": 0, "native_price_usd": 0.21353545100000001, "sec": 1.31}

```

# ds_scout_bridged_lag_mantle（2026-12-15 作成）

## 仮説
Mantle は notes/earners の記録が少ない。0x0 からの Transfer（mint）で作られるブリッジ資産を含む Swap ログを読み、同一の送信者・呼び出し先契約が繰り返しプラスになっている候補を拾える。bridged-asset-lag 型（notes/sources/nomipoyo.md）の手順で、薄いプールのずれ・反復スワップの稼ぎ手を notes/earners に追加する。

## 測定方法
- research/mantle の中継だけを使い、直近 200 ブロックの `Transfer`（from=0x0 の mint）と `Swap`（V2/V3）ログを取得する。
- Swap 取引の receipt から Transfer ログを読み、送信者と `to` 契約のトークン正味増減を算出する。
- トークンは `decimals()` と DefiLlama の実価格で USD 化し、送信者のガス代（実測 gasUsed×effectiveGasPrice×ネイティブ実価格）を引く。未価格トークンを含むアドレスは利益を出さない（過大評価を防ぐ）。
- 2 回以上観測され、窓内の純益がプラスのアドレスを上位 10 件まで `earners` に返す。24 時間換算はブロック時間から算出する。

## 結論の見込み
初回は mint ログと Swap ログの交差が少なく、earners 0 件の可能性がある。Mantle のブリッジ資産プールで反復スワップするアドレスが取れれば、`count_24h` と `est_profit_usd_24h` がプラスの候補として notes/earners に自動記録され、次の new_unit の根拠になる。

## 前後で比べる指標
- earner 候補の件数（0 → 1 以上）
- `tokens_priced` / `tokens_seen`（価格が取れた割合）
- `mint_tokens`（0x0 mint で見つけたブリッジ資産の数）
- `errors`（中継・getLogs の失敗）
- 同一アドレスの `count_window` と `positive_window`

## 注意
清算（LiquidationCall / Liquidate / leftover）は対象にしない。署名・送金・割り込みはしない。scout のため earner_evidence の代わりに why に調査イベントを書いた。
