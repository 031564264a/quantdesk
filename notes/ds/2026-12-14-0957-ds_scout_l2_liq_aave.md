# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 09:57 JST、fix_unit）

## なぜ
判定 latest.md が ds_scout_l2_liq_aave に『state.json へのファイル書き込みをやめ、runner の state(dict) だけを使う』fix を出しており（PermissionError で events 0 が続いていた）、まずそれを直す。新しい scout は判定が止めているため作らず、実在の清算者（notes/earners/mode-0x96fc3ca1.md の liquidator）の手口を正しく測れる scout を動く状態に戻す。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md: liquidator 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80 が LiquidationCall を繰り返す（24hで4回・平均ガス 8.4e-05 ドル）。同じ清算(LiquidationCall)の手口を Aave v3 互換プール（base/optimism/arbitrum/polygon）で測る scout。利益＝担保×実価格−債務×実価格−実測ガス。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "scanned": {"base": {"from": 70096619, "to": 70097218, "logs": 0}, "optimism": {"from": 160804922, "to": 160805521, "logs": 0}, "arbitrum": {"from": 533091591, "to": 533092190, "logs": 0}, "polygon": {"from": 99002271, "to": 99002870, "logs": 0}}, "analyzed": 0, "unvalued_tokens": [], "error_detail": [], "note": "Aave v3 \u4e92\u63db\u306e\u6e05\u7b97(LiquidationCall, topic0)\u3092 research \u30ec\u30fc\u30f3\u3067

```

# ds_scout_l2_liq_aave の修正（2026-12-14 09:xx JST）

## 仮説
Aave v3 互換プールの清算(LiquidationCall)は、実在の liquidator（notes/earners/mode-0x96fc3ca1.md の 0x96fc…ae80、24hで4回）のように繰り返し利益を出す手口。前版は state.json へファイル書き込みをしていて qdbot 権限で PermissionError → events 0 だった。runner の state(dict) だけに保存すれば動き、topic0 で拾えば pool アドレス依存もなく Aave 互換フォークも拾える。

## 測定方法
- research レーンで base/optimism/arbitrum/polygon の直近 600 ブロック（100 ブロック刻みの getLogs、topic0=LiquidationCall）を読む。
- 各イベントの receipt から gasUsed×effectiveGasPrice×ETH価格で実測ガス。
- 利益＝担保(liquidatedCollateralAmount)×実価格 − 債務(debtToCover)×実価格 − 実測ガス。
- decimals は eth_call(0x313ce567) を state にキャッシュ、価格は coins.llama.fi。取れない資産は unvalued に残し利益は下限。
- 24h 窓で liquidator ごとに集計し earners（上位10件）に。

## 結論の見込み
毎回 600 ブロックでは 1 run の events は少ないが、30 分間隔で state.events に貯めて 24h の実測になる。analyzed>0 が出れば『誰が何回・いくら』が本物の数字で並ぶ。

## 前後で比べる指標
- 前：PermissionError で events 0、errors にファイル書き込み失敗。
- 後：errors の中身（chain 別）が error_detail に出る、analyzed（＝opportunities）>0、earners の count_24h と est_profit_usd_24h が実測で並ぶ。
- 合格：analyzed>0 の回が 3 回続き、同じ liquidator が 24h で複数回・利益プラスで記録される。
