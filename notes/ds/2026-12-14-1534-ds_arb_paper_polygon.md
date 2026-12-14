# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 15:34 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md の DeepSeek への指示 2）が ds_arb_paper_polygon の固定 0.45 ドル・固定 30 万/45 万ガスを実 quote・実ガス・実 POL 価格に置き換え、失敗は未評価に、race も残すよう名指しで指示している。裁定の新規発明ではなく、既にある単位の見積もりを実測に直す回とする。

## まねる相手（根拠）
notes/earners/polygon-0x80556d63.md（Polygon 0x80556d63eccd51714c971f667d031f12ab68564e、selector 0x4c6946b8、呼び出し先 0xc735a00d4ece5198852680b25454a65b544d7015、24h 12 回・推定 2726.9 ドル＝scout の未確認値）。同じ「Polygon の DEX 間の価格差を同一 tx で往復する」手口を、実 quote（QuickSwap Router getAmountsOut / Uniswap v3 Quoter quoteExactInputSingle）と実測ガスで測る形に直すだけで、手口は増やさない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "quotes_ok": 12, "quotes_revert": 0, "rows": [], "race": "unknown", "detect_block": null, "winner_block": null, "winner_tx_index": null, "gas_price_gwei": 277.8, "gas_units_observed": null, "gas_usd_roundtrip": null, "pol_usd": 0.062274, "best_gross_usd": -0.000502, "blocks": null}

```

# ds_arb_paper_polygon の修正（2026-12-14、fix_unit）

## 仮説
これまでの ds_arb_paper_polygon は 0.45 ドル・30 万/45 万ガスという固定値で純益を出しており、quote と無関係だった。同じ手口（Polygon の DEX 間価格差の往復）でも、実際の Router/Quoter の返り値・実測 gasUsed・実 POL 価格で計算すれば「機会が本当にあったか」「ガス負けしていないか」が数字で分かるはず。

## 測定方法（この単位が返すもの）
- quote：QuickSwap Router `getAmountsOut(uint256,address[])`（0xa5e0829caced8ffdd4de3c43696c57f7d7a678ff）と Uniswap v3 Quoter `quoteExactInputSingle(address,address,uint24,uint256,uint160)`（0xb27308f9f90d607463bb33ea1bebb41c27ce5ab6、fee 500/3000/10000）を 0.5 USDC で eth_call。USDC/WMATIC と USDC/WETH の 2 ペア。
- 往復：買い会場（quote 最大）で alt を得て、別会場で売った USDC を引き算。gross = usdc_out − 0.5。
- ガス：直近 4 ブロックの QuickSwap Router 宛スワップの実 gasUsed を 1 つ取り、往復 2 回分として ×2、eth_gasPrice（実測）× POL 実価格（coins.llama.fi、だめなら dexscreener の WMATIC/USDC）で USD 化。
- 未評価：POL 価格・gasPrice・gasUsed のどれかが取れない機会は opportunities に数えず、rows に unevaluated と理由を残す。
- 速さ：純益プラスの機会だけ detect_block を取り、買う側プール（QuickSwap は factory.getPair、Uniswap v3 は factory.getPool）の Swap ログを detect_block+1〜head で読み、同方向（alt がプールから出る）のスワップが 2 ブロック以内に出れば lost、出なければ won、読めなければ unknown。

## 変更前後の比較（数字で見る）
| 指標 | 変更前 | 変更後 |
|---|---|---|
| est_net_usd の根拠 | 固定 0.45 ドル | (usdc_out−0.5) − 実測 gas_usd |
| ガス | 30 万/45 万固定 | 実測 gasUsed × 2 × 実 gasPrice × 実 POL 価格 |
| 未評価 | 概念なし | unevaluated を別記録、opportunities に数えない |
| 速さ | 記録なし | race won/lost/unknown、detect_block・winner_block・winner_tx_index |

## 結論の見込み
WMATIC/USDC・WETH/USDC の 0.5 USDC 往復は、QuickSwap 0.30% + Uniswap v3 0.05〜0.30% の手数料で 0.35〜0.60% を超える差が要る。大半の step は opportunities 0 か est_net_usd 負になる見込みで、プラスは稀。それは「固定 0.45 ドルの幻」を消した結果であり、良し悪しは quotes_ok>0・gas_units_observed>0 が続くことと、lost が観測されたときの winner_block との差（1〜2 ブロック）で判断する。

## 取れない場合の扱い
quotes_ok が 0 のままなら会場アドレス（QuickSwap Router/Factory、Uniswap v3 Quoter/Factory）かペアの誤り。そのときは直し続けず DISABLED にして「取れない記録」を残す（同じ手口を作り直さない）。

