# ds_scout_liq_aave_alt（DeepSeek 作り手、2026-12-14 12:17 JST、fix_unit）

## なぜ
判定役のfix指示（getLogsの分割、tx hashと価格の出所の記録、186ドルという未確認の数字の是正）に従い、清算liquidatorを調べるscoutを、チェーンごとの上限で区切る方式と、観測した事実だけを積む方式に作り直す。researchレーンが容量切れなので新規は作らず、いま動いている単位を1つだけ直す。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md（清算Liquidator 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80、呼び出し先 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 の LiquidationCall を24hに20回、実測ガス0.00061ドル）／notes/judge/latest.md の fix 指示（ds_scout_liq_aave_alt: bsc 25・avalanche 100 の getLogs 分割、機会ごとの tx hash と価格の出所）

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "scanned": {"polygon": {"from": 99007966, "to": 99008465, "logs": 0, "topic": ""}, "bsc": {"from": 139224334, "to": 139224353, "logs": 0, "topic": ""}, "avalanche": {"from": 103054019, "to": 103054118, "logs": 0, "topic": ""}, "arbitrum": {"from": 533118647, "to": 533120646, "logs": 0, "topic": ""}, "optimism": {"from": 160809220, "to": 160809719, "logs": 0, "topic": ""}, "base": {"from": 70138719, "to": 70139218

```

# 2026-12-14 12:00 ds_scout_liq_aave_alt の作り直し（fix）

## なぜ直したか（判定役の指摘）
- notes/judge/latest.md: ds_scout_liq_aave_alt は errors 20→28、推定 10.03→186.92 ドルが**未確認**（tx hash も価格の出所も latest に無い）、bsc 25・avalanche 100 ブロックの getLogs 分割が未対応。
- 中継の research レーンが容量切れ（`no capacity for lane research`）。新規 scout は作らず、動いている単位を1つだけ直す（判定役の「新しい単位を作らない（4回目）」に従う。round 指示の「新規優先」より、中継の容量と判定の数字を優先した理由をここに残す）。

## 仮説
清算者の利益は「担保受取量×実価格 − 債務返済量×同実価格 − 実測ガス」で、ログの data 先頭2ワード（debtToCover, liquidatedCollateralAmount）と topic1/2（担保・債務）だけで、receipt 1 枚から実額で出せる。前回の 186 ドルのような数字は、価格の出所が無いまま積んだことと、getLogs が上限超過で落ちて別区間を読んでいたことが原因。

## 測定方法（作り直しの中身）
1. getLogs をチェーン上限で分割: bsc 20 / avalanche 100 / base・polygon・optimism・gnosis・fantom・metis・celo・scroll・linea・mantle 500 / arbitrum 2000。1 step で各チェーン1区間だけ進める（state の cursor）。
2. 価格は api.llama.fi/coins の実価格のみ（confidence<0.5 は捨て、unpriced_tokens に件数）。
3. ガスは receipt の gasUsed×effectiveGasPrice×native 実価格。receipt は 1 step 6 枚まで。取れない分は同一チェーンの観測中央値（gas_src=fallback と記録）。
4. count_24h / est_profit_usd_24h は state に貯めた観測イベントの**ローリング24時間の実測合計**（外挿しない＝下限）。
5. 各 earner に evidence_tx（最大2件）と contract（tx.to）を必ず付ける。

## 前後で比べる指標
| 指標 | 前（判定の観測） | 目標（次回以降） |
|---|---|---|
| errors | 20→28 | 3 未満 |
| latest の tx hash / 価格の出所 | 無し（186.92 ドルが未確認） | 全 earner に evidence_tx と px（llama のキー） |
| unpriced_tokens | 不明（未記録） | 候補の 3 割未満 |
| 24h の earners | 未検証 | 5 回以上・プラスの清算者が 3 件以上 |

## 結論の見込み
清算は Ethereum 本体より L2/alt の方がガスが安く、モードの 0x96fc3ca1…（24h 20 回・実測ガス 0.00061 ドル）のように 1 回 0.002 ドル級の利益でも回数で積める。逆に、観測窓が 500 ブロック（polygon で約 18 分）なので 24h の件数は過小に出る。数字が小さいことは「取れない」ではなく「観測していない区間がある」と読む。

## 失敗したときの次の手
- errors が減らない → そのチェーンを CHAIN から外す（レーン容量の無駄を減らす）。
- unpriced が多い → 担保が aToken のときは underlying に直して価格を引く（receipt の Transfer で実際の受取トークンを見る）。
- earners が 24h 空 → 清算の手口はこの窓では取れないと判定し、同じ scout を keeper 報酬（誰でも呼べる harvest）に切り替える提案を notes に書く。
