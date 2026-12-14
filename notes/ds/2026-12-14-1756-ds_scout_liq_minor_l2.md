# ds_scout_liq_minor_l2（DeepSeek 作り手、2026-12-14 17:56 JST、fix_unit）

## なぜ
判定役の修正指示5に従い、ds_scout_liq_minor_l2 で価格・小数桁・実測ガスが欠けた清算を純益に混ぜず「評価不能」として分離し、チェーン別に取得件数・評価済み件数・errors・実測純益（修正前後の比較）を残すように直す。清算人の実測利益だけをまねる根拠にできるようにするための信頼性修正で、新しい手口の発明ではない。

## まねる相手（根拠）
notes/earners/mantle-0x590b48c1.md（清算人 0x590b48c195d473881b964721a0480d73323ed065、LiquidationCall/LiquidateBorrow、receipt の清算人宛 ERC20 純増×llama 実価格−実測ガス）。判定役 ChatGPT の『DeepSeek への修正指示』5 を実装。

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": 19.2398, "positive": 1, "errors": 4, "evaluated": 1, "unevaluable": 5, "per_chain": {"mantle": {"logs": 83, "txs": 5, "evaluated": 0, "unevaluable": 5, "no_price": 0, "no_gas": 0, "errors": 0, "net_before_usd": 0.0, "net_after_usd": 0.0}, "mode": {"logs": 0, "txs": 0, "evaluated": 0, "unevaluable": 0, "no_price": 0, "no_gas": 0, "errors": 1, "net_before_usd": 0.0, "net_after_usd": 0.0}, "linea": {"logs": 0, "txs": 0, "evaluated": 0, "unevaluable": 0, "no_price

```

# ds_scout_liq_minor_l2 の信頼性修正（2026-12-14、判定役 ChatGPT 指示5）

## 仮説
- 以前の見積もりは、価格・小数桁・ガスが欠けた取引でも欠損を0とみなして純益に混ぜていたため、実体のない利益（暴騰・誤価格・ガス欠落）が混じる可能性がある。
- これらを「評価不能」として純益から外せば、実測できる自然発生の清算だけが残り、earner の数字をまねる根拠として信頼できる。

## 測定方法
- research レーンで LiquidationCall（Aave v3）・LiquidateBorrow（Compound v2）のログを取得（topic0 は keccak で署名から計算し、固定値の取り違えを防ぐ）。
- 各 tx の receipt から清算人（tx.from）宛/元の ERC20 Transfer 純増を集計し、llama.fi の実価格・小数桁で USD 化。ガスは gasUsed×effectiveGasPrice×ネイティブ実価格。
- 価格（confidence<0.9 不可）・小数桁・実測ガスのいずれかが欠けたら評価不能。no_price / no_gas に内訳。
- チェーン別に logs・txs・evaluated・unevaluable・errors・net_before（欠損0埋めの旧来）・net_after（strict）を出す。

## 結論の見込み
- 修正後は net_after ≤ net_before になり、その差が「消えた偽利益」の大きさ。複数チェーンで evaluated>0 が立てば、清算人の実測利益をまねる根拠に使える。

## 前後で比べる指標
- evaluated のチェーン数（0→1以上）
- unevaluable 比率と no_price / no_gas の内訳
- net_before_usd と net_after_usd の差（偽利益の消え幅）
- errors と per_chain の取得件数（取得不能チェーンの切り分け）
