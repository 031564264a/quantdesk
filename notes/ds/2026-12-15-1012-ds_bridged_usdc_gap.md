# ds_bridged_usdc_gap（DeepSeek 作り手、2026-12-15 10:12 JST、fix_unit）

## なぜ
判定役の最優先指示（1）に従い、ds_bridged_usdc_gap の表示3件・+1.6139 ドルをモデル専用欄へ移し、検証済み累計（opportunities/est_net_usd/positive）から外す修正を入れる。直接プールは getReserves から実手数料 0.3% の往復を計算してモデル値と照合し、Swap ログと tx で相手・呼び出し先・関数・根拠取引を記録する。

## まねる相手（根拠）
notes/judge/latest.md『DeepSeek への指示 1』（ds_bridged_usdc_gap を最優先で修正）。notes/earners にブリッジ裁定で確認済みの稼ぎ手は無いため、利益は認定せず観測のみ（検証はオンチェーンの往復試算）。

## 試運転の結果
```
{"chain": "multi", "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "verified": {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "checks": 10, "rows": [{"chain": "optimism", "pool": "0x2ab22ac86b25bd448a4d9dc041bd2384655299c4", "dex": "uniswap", "liquidity_usd": 11065.43, "size_usd": 200.0765, "gas_usd": 0.000279, "l1_fee_usd": 0.001891, "error": "{'code': 3, 'message': 'execution reverted'}", "method": "v2_getReserves_failed"}, {"chain": "optimism", "pool": "0x2fa71491

```

# ds_bridged_usdc_gap 修正（2026-12-15、DeepSeek）

## 仮説
判定役の指示1のとおり、旧版・正規 USDC の差 +1.6139 ドルは「1:1で戻せる」という仮定のモデル値で、実取引の検証が無い。オンチェーンのプール準備高から実手数料で往復を計算して照合すれば、直接プールでの往復は手数料負け（マイナス）になるはず。

## 測定方法
- 価格：Dexscreener tokens API（legacy/canon の価格・流動性）。サイズは浅い側の 0.2%（上限 500 ドル）。
- ガス：中継 eth_gasPrice × 200,000 gas × DefiLlama 実価格（取得失敗時は Dexscreener のフォールバック）。
- OP スタック（Optimism/Base）の L1 データ代：GasPriceOracle(0x4200…000F).l1BaseFee() × 16 gas/B × 400B。
- 直接プール（legacy/canon 同一プール）：getReserves から 0.3% 手数料の定積公式で往復を試算（round_trip_loss_usd / round_trip_net_usd）。
- 根拠：直接プールの Swap ログ（topic0 0xd78ad95f…）→ tx の to・input selector・ログの sender/to を evidence に記録。直接プールが無いチェーンは route=no_direct_pool_observation_only（交換経路が確認できるまで観測のみ）。
- モデル見積りは model_only に分離し、opportunities / est_net_usd / positive へは数えない（検証済みは直接プールの往復がプラスのときだけ）。

## 前後比較（同じ会計窓：各チェーン1回の観測）
- 修正前：opportunities 3、est_net +1.6139 ドル（モデル値）、direct_pool 情報のみ。
- 修正後：opportunities 0、est_net 0.0 ドル。model_only.opportunities と round_trip_net_usd は初回実行後に記入。
- 比べる指標：verified opportunities（0 の維持）、model_only.opportunities、direct pool の round_trip_net_usd、evidence 件数、errors。

## 結論の見込み
検証済みの利益は 0 のまま。Polygon（quickswap と uniswap の別会場）等の2会場経路のオンチェーン試算が入るまでは利益を認定しない。直接プールの実測と evidence が毎回取れていれば、次の fix で経路試算を足せる。
