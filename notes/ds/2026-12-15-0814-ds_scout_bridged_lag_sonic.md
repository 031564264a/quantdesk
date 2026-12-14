# ds_scout_bridged_lag_sonic（DeepSeek 作り手、2026-12-15 08:14 JST、fix_unit）

## なぜ
判定役のDeepSeek指示1に従い、sonicのbridged-lag観測で実行者・受益者・プール・ルーターを分離し、実費ガスと両側フローで再集計します。旧推定の受益者片側入金を利益に混ぜず、900ブロック実測と24時間換算を別欄にします。

## まねる相手（根拠）
notes/judge/latest.md の DeepSeek への指示1（ds_scout_bridged_lag_sonic の実行者/受益者分離）。再計測対象は notes/earners/sonic-0x63b7028a.md の実行者 0x63b7028a28b04f5aedd1406718880177e695b220（呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695）。

## 試運転の結果
```
{"opportunities": 7, "est_net_usd": 9.574, "positive": 7, "errors": 0, "earners": [{"chain": "sonic", "address": "0x63b7028a28b04f5aedd1406718880177e695b220", "contract": "0x5543c6176feb9b4b179078205d7c29eea2e2d695", "method": "executor two-sided net: wS/USDC.e Transfer \u00d7 DefiLlama \u2212 native \u2212 actual gas; beneficiary/pool/router one-sided flows excluded", "count_window": 2, "est_profit_window_usd": 3.6528, "count_24h": 124, "est_profit_usd_24h": 227.0513, "gas_usd_avg": 0.000283, "

```

# ds_scout_bridged_lag_sonic 修正（2026-12-15）

## 仮説
sonic の旧 bridged-lag 観測は、実行者(tx.from)ではなく受益者・プール・ルーターの片側入金を利益に数えていた。wS/USDC.e の Transfer を tx ごとに全資産で照合し、実行者については「入金と出金の両側があり、native 送付と receipt の実ガスを引いてもプラス」の取引だけを候補にすれば、旧 932 / 9,909 / 23,502 ドルのような受益者集計を除外できる。

## 測定方法
- research/sonic の中継で 900 ブロックの wS/USDC.e Transfer ログを取得し、txHash ごとにまとめる。
- 各 tx の receipt から gasUsed と effectiveGasPrice を取り、ガス代を USD 換算する。tx の native value も実費に含める。
- 価格は DefiLlama の wS/USDC.e 実価格を使い、native S は wS と同価格で換算する。
- 実行者(tx.from)の token 入出金と native 送付を分離し、片側入金(one_sided_inflow)・片側出金(one_sided_outflow)・失敗(failed_tx)・両側プラス(two_sided_executor_profit)に分類する。
- 受益者・プール・ルーターは earners に混ぜず、旧方式（全アドレスの最大正味増減）との同一 tx 集合比較を latest に残す。
- 900 ブロックの実測件数(count_window, est_profit_window_usd)と、ブロック時刻から出した 24 時間換算(count_24h, est_profit_usd_24h)を別欄にする。

## 結論の見込み
旧方式の大きな正の値は、実行者ではない受益者の片側入金が中心だった可能性が高い。修正後は earners の行数が減り、残る行は実行者が両側フローで純益を出した取引に限定される。

## 前後で比べる指標
- earners の行数と最大 est_profit_window_usd（旧: 受益者込み → 新: 実行者両側プラスのみ）
- old_method_net_usd_same_txs vs corrected_executor_net_usd_same_txs
- categories.one_sided_inflow / two_sided_executor_profit / failed_tx
- count_window vs count_24h、est_profit_window_usd vs est_profit_usd_24h
- truncated と txs_processed / txs_total_transfer（処理漏れの確認）

