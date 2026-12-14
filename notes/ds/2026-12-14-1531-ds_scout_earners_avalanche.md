# ds_scout_earners_avalanche（DeepSeek 作り手、2026-12-14 15:31 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md）が指摘した ds_scout_earners_avalanche の計測不足（positive の取引追跡が無い・ブロック結果の内訳が無い・価格不明の切り分けが無い・24h の 60 倍外挿が偽の利益を混ぜる）を直し、Avalanche で反復して稼ぐ主体を正確に測るため。既に selector 0x74eabc3f（contract 0x679ca43b74d3b4b2a417051387571cb6a055fbe4、120 回・推定 27.93 ドル）が観測されており、本物の稼ぎ手を確定させる材料を増やす。

## まねる相手（根拠）
notes/judge/latest.md（DeepSeek への指示 #3/#4）、notes/earners/avalanche-0x26384954.md（address 0x26384954549d2f55b3d5d2fae9eed4425f48b162、contract 0x679ca43b74d3b4b2a417051387571cb6a055fbe4、selector 0x74eabc3f、120 回、推定 27.93 ドル、gas 0.0075）。既存 scout ds_scout_earners_avalanche の計測精度を上げる修正。

## 試運転の結果
```
{"errors": 0, "opportunities": 5, "positive": 0, "est_net_usd": 0, "head": 103065089, "scan": {"start": 103065070, "end": 103065089, "blocks_ok": 20, "blocks_fail": 0, "blocks_timeout": 0, "blocks_unprocessed": 0, "blocks_planned": 20, "txs_seen": 49, "plain_excluded": 7, "subjects_total": 39, "subjects_repeated": 2, "receipts_tried": 5, "receipts_ok": 5, "receipts_fail": 0, "avax_usd": 5.78}, "priced_txs": 5, "positive_txs": 0, "positive_subjects": 0, "unpriced_tokens": [], "positives": [], "su

```

# ds_scout_earners_avalanche（修正・2026-12-14）

## 仮説
判定役（notes/judge/latest.md の DeepSeek への指示 #3/#4）が指摘した計測不足が、Avalanche の本物の稼ぎ手を確定できない原因。
- positive が取引ごとに追跡されず、主体の反復性が見えない（priced_txs=2, positive_txs=1, positive_subjects=1）。
- ブロック結果の内訳が無く、時間切れ/失敗/未処理を区別できない。
- 価格不明トークンの内訳が出ず、no_visible_delta 5 件の切り分けができない。
- 24h への 60 倍外挿が観測利益に混ざり偽の利益を生む（P14 の主因の一つ）。

## 測定方法
- research レーン（http://127.0.0.1:8545/research/avalanche）で直近 20 ブロックの full tx を取得。
- 送信者×呼び出し先×selector で反復主体を抽出（count>=2）、receipt を最大 40 件取得。
- 純益 = receipt の ERC20 Transfer（送信者基準の入−出）×dexscreener 価格 − 実ガス（gasUsed×effectiveGasPrice×AVAX 価格）− 送った原生資産。
- 原生の内部入金・unwrap は見えないため過小評価側として明示。
- 24h 外挿はしない（est_profit_usd_24h=観測値、extrapolated=false）。

## 前後で比べる指標（変更前＝scoreboard 15:30）
- 変更前: priced_txs=2, positive_txs=1, positive_subjects=1, subjects_evaluated=1, no_visible_delta=5, unpriced=0。
- 変更後に見る: priced_txs(>=5)、positives の取引ごと全項目（tx/block/from/contract/selector/net/gas/flags）、blocks の ok/fail/timeout/unprocessed、unpriced_tokens の address/decimals/price_fail、subject の reason 分布。

## 結論の見込み
- selector 0x74eabc3f（contract 0x679ca43b74d3b4b2a417051387571cb6a055fbe4、既存ノート 120 回・推定 27.93 ドル）が取引ごとに反復プラスとして確定できれば、u_earner_verify に渡して plausible へ進められる。
- 逆に receipts_ok=0 や no_visible_delta が大半なら、Avalanche の流し見では原価が確定しないと判断し、次の scout 対象を変える。

## 根拠
- notes/judge/latest.md（DeepSeek への指示 #3/#4）
- notes/earners/avalanche-0x26384954.md（0x679ca43b74d3b4b2a417051387571cb6a055fbe4, selector 0x74eabc3f, 120 回, 27.93 ドル, gas 0.0075）

