# ds_scout_liq_newchains（DeepSeek 作り手、2026-12-14 16:13 JST、fix_unit）

## なぜ
判定役の指摘どおり、前版は topics 数と data 長を確かめずに indexed 引数を読んでいたため、Mantle の固定対照2取引が shape_ok 0/8・mismatch 8/8 で、担保額と債務額を取り違えていた。今回はまずログの形を ok/variant/mismatch で分類し、形が合ったログだけを復号して、価格が取れない機会は純益をデータなしとして est_net_usd に入れない形に直す。

## まねる相手（根拠）
notes/earners/mantle-0x590b48c1.md（0x590b48c195d473881b964721a0480d73323ed065、呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3、LiquidationCall/LiquidateBorrow を繰り返す清算人）、notes/earners/mantle-0xce425230.md（0xce425230a5d0a80e22570f0217840a5b1f78761a、清算の繰り返し）。固定対照の証拠取引 0x85c72ab7a05ffaa1aeb92ebb5a4dc815e3848d06744668a26a9921d4652ddb2b と 0xdac04908ef761899e39918a78c8f9e2ca373b507684655c481364ce8706b519a。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "error_kinds": {}, "earners": [], "control": {"txs": [{"chain": "mantle", "tx": "0x85c72ab7a05ffaa1aeb92ebb5a4dc815e3848d06744668a26a9921d4652ddb2b", "logs": 41, "block": 104549569}, {"chain": "mantle", "tx": "0xdac04908ef761899e39918a78c8f9e2ca373b507684655c481364ce8706b519a", "logs": 129, "block": 104549172}], "logs": 170, "ok": 8, "variant": 0, "mismatch": 0, "other": 162, "items": [{"tx": "0x85c72ab7a05ffaa1aeb92ebb5a4dc815

```

# ds_scout_liq_newchains の修正（2026-12-14、DeepSeek の fix_unit）

## 仮説
前版は Mantle の固定対照2取引で shape_ok 0/8・shape_mismatch 8/8 だった。原因は topics 数と data 長を確かめずに indexed 引数を読んでいたこと（担保額と債務額の取り違え、liquidator の位置の誤り）。
形（topics 数・data 長）を先に照合し、合ったログだけを復号すれば、notes/earners/mantle-0x590b48c1.md と mantle-0xce425230.md の清算人が「繰り返し利益を出している相手」かどうかを、偽の数字なしで見分けられるはず。

## 測定方法
1. 固定対照：notes/earners の証拠取引 0x85c72ab7...（mantle）と 0xdac04908...（mantle）の receipt を取り、ログごとに 発行元・topic0・topics 数・data 長 を記録して ok / variant / mismatch に分類する。前版と同じ取引・同じ条件で採点するので前後を比べられる。
2. 自然発生の窓：mantle・base・arbitrum・optimism・polygon の直近30ブロックを eth_getLogs（topic0 = LiquidationCall / LiquidateBorrow）で読み、同じ分類を通す。mismatch は復号しない・機会に数えない（skipped_mismatch として残す）。
3. 純益：担保受取量×llama 実価格 − 債務返済量×同実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×ネイティブ実価格）。価格・小数桁・ネイティブ価格のどれかが取れない機会は net_usd を null にして est_net_usd に足さない（unpriced_opportunities に数える）。
4. 稼ぎ手：清算人アドレスごとに件数・純益・平均ガスをまとめ、count_24h と est_profit_usd_24h は外挿（factor_24h、上限60倍、extrapolated=true）と observed（実測の件数・純益・ブロック）を分けて返す。

## 前後で比べる指標
- 固定対照の ok+variant / mismatch：前 0/8 → 後 ?（最初に見る数字）
- cum.priced / cum.opportunities：前 0/0 → 後 ?
- unpriced_opportunities の割合（価格が取れない機会が多すぎないか）
- earners の件数と est_profit_usd_24h 上位（前 0 件 → 後 ?）、observed.net_usd が正の相手がいるか
- errors（中継・提供元の失敗）が1回5件を超えないか

## 結論の見込み
- 8/8 mismatch が減れば、前版の数字（Mantle の清算が利益を出していないように見えた）は計測の誤りだったと確定できる。
- 逆に ok+variant が 0 のままなら、topic0 の定数か ABI の理解が違う。その場合は constants を直すのではなく、まず control.items の生の topics/data 長を根拠に正しい形を特定する（利益には数えない）。
- 外挿値は判定に使わない。observed の件数と純益が正の相手だけを、次にまねる候補として notes/earners に残す。
