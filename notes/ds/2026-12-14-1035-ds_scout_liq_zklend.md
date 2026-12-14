# ds_scout_liq_zklend（DeepSeek 作り手、2026-12-14 10:35 JST、new_scout）

## なぜ
ZeroLend 系（Aave V3 互換）の清算は objective で拡張対象なのに、専用の scout が無く稼いでいる清算者の記録もゼロのままだ。既存の清算 scout はチェーンごとの getLogs 上限で大量エラーを出しているので、窓を段階的に縮める方式で linea・scroll・mantle・blast・zksync・base の清算者を拾い、実測ガスと実価格で純益を出して notes/earners の根拠を作る。

## まねる相手（根拠）
scout: 根拠ノートの代わりに調査イベントを明記。Aave V3 の LiquidationCall(address,address,address,uint256,uint256,address,bool) を ZeroLend 系チェーン（linea/scroll/mantle/blast/zksync/base）で topic0 のみ・住所を絞らずに research レーンで読み、liquidator ごとに純益（担保額×価格−債務額×価格−実測ガス、価格は coins.llama.fi）を集計する。プール側の関数は liquidate/清算の手口で、稼いでいるアドレスを次からの「まねる」根拠にする。

## 試運転の結果
```
{"errors": 1, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"linea": {"from": 32889030, "to": 32889529, "span": 500, "logs": 0}, "scroll": {"from": 36692433, "to": 36692932, "span": 500, "logs": 0}, "mantle": {"from": 104540412, "to": 104540911, "span": 500, "logs": 0}, "zksync": {"from": 73355690, "to": 73355889, "span": 200, "logs": 0}, "base": {"from": 70108307, "to": 70108806, "span": 500, "logs": 0}}, "error_detail": ["blast:{'code': -32005, 'message': 'no 

```

# ds_scout_liq_zklend（2026-12-14 作・scout）

## 仮説
ZeroLend 系（Aave V3 互換のフォーク）の清算は objective の拡張対象だが、専用 scout が無く稼いでいる清算者の記録もゼロ。
既存の清算 scout はチェーンごとの getLogs ブロック上限（bsc 25・avalanche 100 等）で大量エラーを出して窓が取れていない。
窓を 500→200→100→50→20→10 と段階的に縮めれば、上限の厳しい無料 RPC でも清算ログを拾えるはず。
プール住所を絞らず topic0 だけで読むので、ZeroLend/Kinza など未登録のフォークも拾える。

## 測定方法
- research レーンで linea/scroll/mantle/blast/zksync/base の LiquidationCall を topic0 のみで読む。
- liquidator ごとに 純益 = 担保額(liqCollateral)×価格 − 債務額(debtToCover)×価格 − 実測ガス を 24h 履歴で集計。
- 価格は coins.llama.fi（取れない資産は数えない）。ガスは gasUsed×effectiveGasPrice×WETH価格。
- 同じ借り手を 2 人以上が清算したら speed_race=yes、それ以外 unknown。割り込みはしない。

## 結論の見込み
base は清算が頻発するので earners が 1 件以上出る見込み。linea/scroll は件数が少なく空のこともある。
出た earner の手口（liquidationCall）は既存の ds_liq_paper_mode と同じ清算の手口なので、
純益が実測ガスに対して十分（>0.05 ドル/回）なら、同じ手口を ZeroLend の清算 paper bot として広げる根拠にする。

## 前後で比べる指標
- 前：ZeroLend 系の清算者記録 = 0 件、既存清算 scout の errors = 数十。
- 後：earners 件数、合計 est_profit_usd_24h、errors 数、scanned の logs 合計、receipts 取得数。
- 良し：earners 1 件以上（count_24h>=2 かつ est_profit>0.05）、errors<=2。
- 悪し：errors>=20、または 3 回連続で earners 空かつ全チェーン logs==0。

