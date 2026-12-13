# ds_scout_l2_liq_morpho（DeepSeek 作り手、2026-12-14 07:31 JST、new_scout）

## なぜ
既存の scout（ds_scout_l2_liq_aave）は Aave の LiquidationCall しか見ておらず、Morpho Blue の liquidate を繰り返す主体の記録が notes/earners/ に 1 件も無い。Morpho は清算の関数も報酬の形（担保の割引受け取り）も Aave と違うので、別プロトコルの scout として Liquidate イベントから caller を集め、dexscreener の実価格で profit を推定して繰り返し稼ぐアドレスを拾う。

## まねる相手（根拠）
scout のため why に集約（earner_evidence の代わり）。関連する既存ノート: base-0xb125e668（Compound absorb、Morpho ではない）、hyperevm-0x7a0ea1f7（HyperLend）、polygon-0x705dfa3a（Aave v3）。読む対象は Morpho Blue Pool 0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb の Liquidate(bytes32,address,address,uint256×6)（caller=topics[2]）を research レーンで読む。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "events_24h": 0, "events_new": 0, "price_coverage": 0.0, "logs_errors": {}, "scanned": {"base": {"from": 70052769, "to": 70053569, "advanced": 70053570}, "arbitrum": {"from": 533063709, "to": 533064509, "advanced": 533064510}, "optimism": {"from": 160800356, "to": 160801156, "advanced": 160801157}}, "elapsed_sec": 0.8, "note": "est_profit_usd_24h \u306f seized_usd - loan_usd\uff08dexscreener \u306e\u6700\u65b0\u4fa

```

# ds_scout_l2_liq_morpho（Morpho Blue の清算実行者を探す）

## 仮説
- 既存 scout（ds_scout_l2_liq_aave）は Aave の LiquidationCall しか見ておらず、Morpho Blue は清算の関数も、呼んだ人への報酬の形（担保を割引で受け取る）も違う。
- notes/earners/ には Compound absorb（base-0xb125e668）・HyperLend（hyperevm-0x7a0ea1f7）の記録はあるが、**Morpho Blue の liquidate を繰り返す主体の記録はまだ無い**。ここが空白。

## 測定方法
- 中継 research レーンの base・arbitrum・optimism で Morpho Blue 0xBBBB…FFCb の `Liquidate(bytes32,address,address,uint256×6)` ログを読み、topics[2]（caller）ごとに件数を数える。
- 各 market の `idToMarketParams(bytes32)` で loanToken / collateralToken を引き、dexscreener の最新価格と `decimals()` で repaid_usd と seized_usd を出す。profit ≈ seized_usd − repaid_usd（担保売却の滑り・ガスは未控除）。
- 価格が取れない分は None（price_coverage が下がる）。24h 集計は state に積んだイベントを 86400 秒で切り捨て。同じ caller が 24h に 2 回以上出たものだけ earners に載せる。

## 結論の見込み
- 平常時は 24h で数件しか出ない見込み（急落時にまとまる）。0 件が正常。
- earners に count_24h と est_profit が乗れば、DeepSeek の次の単位（Morpho の清算をまねる paper）の根拠になる。

## 前後で比べる指標
- 前：Morpho の earner 記録は 0 件、events は未計測。
- 後：events_24h、price_coverage、earners の count_24h 上位、dominant_caller の出現。
- arbitrum は archive エラー（qd-relay 修正後に logs_errors.arbitrum が空になるか）を確認。

