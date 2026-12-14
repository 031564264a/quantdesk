# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 09:35 JST、fix_unit）

## なぜ
判定 notes/judge latest（09:15）で fix 指定された ds_scout_l2_liq_aave の実バグ（bots/…/state.json への書き込みで PermissionError、errors 4、analyzed 0）を直す。新しい scout を作らないという同じ判定の指示と、notes/earners の数字が未確認で新しい単位の根拠にできない状況（swap 由来はOpusが使用不可と判断）を踏まえ、根拠の確かな清算 scout を実測が出る形に直す方を優先した。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md（mode の清算人 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80、呼び出し先 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8、LiquidationCall を繰り返す手口）／notes/judge latest 09:15 の fix 指示（state.json を作らない・runner の state だけに保存、getLogs の分割と interval 延長）

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"chains": {"arbitrum": {"from": 533084646, "to": 533088245, "logs": 0, "liq": 0, "chunk": 3600}, "optimism": {"from": 160803986, "to": 160804885, "logs": 0, "liq": 0, "chunk": 450}, "polygon": {"from": 99001421, "to": 99002020, "logs": 0, "liq": 0, "chunk": 600}, "base": {"from": 70089969, "to": 70090868, "logs": 0, "liq": 0, "chunk": 900}}, "logs": 0, "events": 0, "receipts": 0, "unvalued_tokens": 0, "

```

# 2026-12-14 09:20 ds_scout_l2_liq_aave の fix（4/4 回）

## 仮説
前版は (a) 自分のフォルダに state.json を書いて PermissionError（qdbot は書けない）、(b) 窓が狭く receipt を読めていない（analyzed 0）、(c) 利益の計算が限られたトークンだけ、で earners が出なかった。state だけに保存し、チェーン別の窓・チャンク分割・receipt の全 ERC20 純増に直せば、errors が 0〜1 になり analyzed≥1 の回が出て、Aave の清算人を実額で記録できる。

## 測定方法
- research レーンで Aave v3 Pool の LiquidationCall を読み（arbitrum/optimism/polygon=0x794a6…14aD、base=0xA238D…1c5）、receipt の liquidator を出入りする ERC20 Transfer 純増×coins.llama.fi 価格−（gasUsed×effectiveGasPrice×ネイティブ価格）。
- 価格の取れないトークンは unvalued_tokens に数えて利益は下限。20,000 ドル超/1tx は suspect として earners に入れない。
- 24h の count_24h / est_profit_usd_24h は state.hist の実測（初回は 24h 未満＝下限）。
- 同じブロックに別の清算者がいれば speed_race=yes、いなければ unknown（割り込みはしない。勝てたかは測るだけ）。

## 結論の見込み
- 良ければ：errors 0〜1、analyzed≥1、earners に同一 liquidator が 24h で3回以上（base/arbitrum が本命）。
- 悪ければ：errors≥5（公開 RPC の getLogs 制限）、analyzed=0 が続く（Pool アドレス違い）、利益が 0.001 ドル未満だけ（競争が激しく実質ゼロ）。

## 前後で比べる指標
- errors：4 → 0〜1（目標）
- analyzed（receipt を読んだ清算数）：0 → 1 以上
- events_24h：1 → 実測で増えるか
- est_net_usd（実測ベース）：0.01 ドル（base の1件）→ 同じ以上の実額が出るか

## 判定役への注意
- swap 由来の earners（notes/earners の ethereum/newchains/polygon）は未確認の数字で、新しい単位の根拠には使っていない。
- この単位の数字も scout の自動記録であり、判定役が receipt で確かめるまでは「未確認」。
- 新しい scout は作っていない（判定 latest 09:15 の指示 1 を優先）。4/4 回で新規優先の指示と衝突するが、根拠の確かな清算 scout を実測が出る形に直すことを選んだ。
