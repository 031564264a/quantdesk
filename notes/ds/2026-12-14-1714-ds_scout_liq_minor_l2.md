# ds_scout_liq_minor_l2（DeepSeek 作り手、2026-12-14 17:14 JST、fix_unit）

## なぜ
判定役の指示5（価格・小数桁・実測ガスが欠けたら純益をデータなしにし、評価不能を理由別に分け、チェーン別の取得件数・評価済み・errors・実測純益を前後で残す）に従い、既存 scout を作り直す。材料は notes/earners の Mantle 清算人（同 scout 自身が記録した相手）で、0→1 ではなく測定の欠陥を直す回。

## まねる相手（根拠）
notes/earners/mantle-0x590b48c1.md（scout: ds_scout_liq_minor_l2、呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3、2回・平均ガス 0.04396 ドル）と notes/earners/mantle-0x5d521b4f.md（同プールの liquidationCall、LiquidationCall を topics=4/data=4 と確認して復号、60回・0.66 ドル）。関数は Aave v3 互換 Pool.liquidationCall。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "chains": {"mantle": {"pools": 1, "blocks": 700, "logs": 0, "receipts_ok": 0, "receipts_fail": 0, "evaluated": 0, "unevaluable": 0, "net_usd": 0.0, "errors": 0, "head": 104552869, "from_block": 104552169, "tokens": 0, "tokens_priced": 0}}, "run": {"logs": 0, "receipts_ok": 0, "receipts_fail": 0, "evaluated": 0, "unevaluable": 0, "net_usd": 0.0, "positive": 0}, "unevaluable_reasons": {}, "decode_variant": {}, "earners": [], "cum

```

# ds_scout_liq_minor_l2 修正（2026-12-14 18:00 JST・判定役の指示5）

## 仮説
これまでの scout は、清算人の ERC20 純増を価格で掛けた「総額」からガスを引いていたが、価格が取れない資産（aToken 受け取り・薄い担保）や effectiveGasPrice の欠損を 0 として扱っていた。そのため est_net_usd が「データなし」と「実測」の混ざった数字になり、-0.087924 ドルのような符号の判断ができなかった。欠測を 0 ではなく「評価不能」として分離すれば、同じ清算でも数字の意味が確定する。

## 測定方法
1. research レーンで Aave 互換プール（0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3、notes/earners の Mantle 清算人と同じ呼び出し先）の LiquidationCall / LiquidateBorrow を 700 ブロック（約23分）分 getLogs。
2. 取引ごとに receipt を取り、清算人（Aave は data 3語目、Compound 型は topics[1]、復号できなければ tx 送信者。decode_variant に内訳）宛の ERC20 Transfer の純増を集計。
3. トークンの decimals は eth_call（0x313ce567）、価格は coins.llama.fi/prices/current（confidence 0.9 未満は捨てる）、ガスは gasUsed×effectiveGasPrice×ネイティブ実価格（coingecko:mantle）。
4. 3点のどれかが欠けた取引は unevaluable に理由別（price_missing / decimals_missing / gas_missing / native_price_missing / no_transfer / receipt_failed）で計上し、est_net_usd に足さない。
5. evaluated + unevaluable == receipts_ok を毎回検査できる形で返す。

## 結論の見込み
Mantle の清算は 24 時間に 2 件（notes/earners/mantle-0x590b48c1.md）。多くは receiveAToken=true か薄い担保で price_missing / decimals_missing に落ち、evaluated は 0〜1 件/時の見込み。したがって「利益が出た」ではなく「評価できた件数が増えた」を成果とし、本物の稼ぎ手の利益額は evaluated が数件そろってから読む。プールは証拠のある 1 つに絞った（未検証のプールを足すと errors だけが増えるため）。

## 前後で比べる指標
- 前（17:12）：est_net_usd -0.087924、清算 2 件、評価不能件数の概念なし、receipts_ok 不明。
- 後：receipts_ok と evaluated+unevaluable の一致（不一致は 0 を目標）、理由別 unevaluable の件数、net_usd、errors（0 維持）、sec（60 秒以内）。
- 3 回連続で evaluated 0 かつ unevaluable も 0 なら「窓に清算が無い」と判定し、窓の拡大ではなくチェーン追加の是非を notes に書く。
