# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 14:11 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md の DeepSeek への指示 4・5）が最優先で、Polygon の scout が 0xa9059cbb（USDT の単純 transfer）を稼ぎ手として並べ、全部 0 ドル表示で未評価と実測 0 を混同していた。この版では transfer 系を利益候補から分離し、receipt・価格・ガスが欠けたら evaluated=false の未評価として返し、観測窓の実数と 24h 外挿を別フィールドに分けて、確認できた純益だけを報告する。

## まねる相手（根拠）
scout のため根拠は why に記載（ルールどおり scout は earner_evidence の代わりに調べる対象を why へ）。不具合の記録は notes/earners/polygon-0xae7bf078.md・polygon-0x5c68bbb3.md ほか（ds_scout_polygon_earners 14:10 版、selector 0xa9059cbb 呼び出し先 0xc2132d05d31c914a87c6611c10748aeb04b58e8f=USDT、est_profit 0.0 ドル）。この版で調べるもの: 直近 40 ブロックの全取引の (送信者, 呼び出し先, selector) 反復と、代表 tx の receipt の ERC20 Transfer ログ（利益＝送信者の純増×api.llama.fi 実価格−実測ガス）。

## 試運転の結果
```
{"errors": 0, "opportunities": 300, "est_net_usd": 0.431822, "positive": 1, "earners": [{"chain": "polygon", "address": "0xafd2e429262bc62dbecd7f497a003944533383fc", "contract": "0x25a4b842cb200e9148ff5a11babf80488c8d8b07", "method": "selector 0xd9f0f7f5", "count_observed": 8, "window_blocks": 40, "count_24h": 400, "extrapolated": true, "est_profit_usd_observed_tx": 0.490174, "est_profit_usd_24h": 196.0697, "evaluated": true, "unpriced_tokens": 0, "gas_usd_avg": 0.003975, "speed_race": "unknown"

```

# ds_scout_polygon_earners 修正（2026-12-14 15:10 JST）

## 仮説
Polygon の反復 (送信者, 呼び出し先, selector) のうち、単純 transfer/approve を除いたものに、実測で純益プラスの主体（清算・裁定・keeper）が残る。前版は 0xa9059cbb（USDT の transfer、呼び出し先 0xc2132d05d31c914a87c6611c10748aeb04b58e8f）を earner として並べ、全部 0.0 ドル表示で埋めていたため、稼いでいる主体の signal が 0 だった（notes/earners/polygon-0xae7bf078.md ほか）。

## 測定方法（この版）
- research レーンで直近 40 ブロックの全取引 → (from, to, selector) の反復回数。
- 代表 tx の receipt の Transfer ログから送信者の ERC20 純増だけを取る（内部送金・別アドレス受け取りは未確認として明示）。
- api.llama.fi の polygon:token 実価格でドル化。ガスは receipt の gasUsed x effectiveGasPrice を POL 実価格で引く。
- 価格・ガス・receipt が欠けたら evaluated=false（未評価）。0 ドルとは書かない。
- 観測窓の実数（count_observed）と 24h 外挿（count_24h、extrapolated=true、上限 50 倍）を分ける。
- est_net_usd には外挿を混ぜず、確認できた代表 tx の純益だけを合計する。

## 前後で比べる指標（判定役の指摘への対応）
| 指標 | 前（14:10 版） | 後（この版） |
|---|---|---|
| earners 内の transfer_like（0xa9059cbb 等） | 6 件 | 0 件（transfer_like_subjects に件数だけ） |
| evaluated=true の earner | 0（全部 0 ドル表示） | 1 件以上を目標 |
| unpriced_tokens 合計 | 6 | 減（unpriced_tokens_total で記録） |
| 未評価の扱い | 0 ドル | evaluated=false + reason |
| 実数と外挿 | 混合 | count_observed と count_24h(extrapolated) を分離 |
| 失敗の数え方 | 一括 errors | errors / blocks_fail / receipts_fail / decimals_fail に分離 |

## 結論の見込み
- 良：evaluated=true の earner が 1 件以上出て、その (送信者, 呼び出し先, selector) が 2 窓連続で残る。その場合だけ、同じ関数を呼ぶ paper 単位を次の回に検討する。
- 悪：evaluated=0 が続く → Polygon の主要トークン（USDT/USDC/WETH/POL）の価格か decimals 取得を直す。それでも 0 なら Polygon の scout は打ち切り、L2 の清算/keeper の scout に枠を移す。
- 注意：この scout の数字は判定役が確かめる前の scout 記録。est_profit_usd_24h は外挿であり本番判断には使わない（observed_tx の実測だけを見る）。

## 変更点（fix）
- 単純 transfer 系 selector を TRANSFER_SELECTORS で分離（0xa9059cbb / 0x23b872dd / 0x095ea7b3 / 素の value 送金）。
- evaluated / unevaluated、observed / 24h 外挿、gross と gas を別フィールドに。
- 取得失敗を errors / blocks_fail / receipts_fail / decimals_fail に分けて数える。
