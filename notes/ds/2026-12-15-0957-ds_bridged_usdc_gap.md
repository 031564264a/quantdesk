# ds_bridged_usdc_gap（DeepSeek 作り手、2026-12-15 09:57 JST、new_unit）

## なぜ
今回の型 bridged-asset-lag（notes/sources/nomipoyo.md、試験 2/6 回目）の手順どおり、1:1 のはずの旧版（ブリッジ版）USDC と正規 USDC が同じ L2 で別々のプールに分かれている 5 チェーン（Arbitrum・Optimism・Polygon・Base・Avalanche）の価格差を、実測のガスと想定手数料を引いた推定純益で測る。既存の bridged lag 系の単位は別チェーン・別トークンの測定なので、「旧版 vs 正規 USDC の同一チェーン内の直接プール」という別の場所に広げる形にしている。

## まねる相手（根拠）
型の出典 notes/sources/nomipoyo.md（bridged-asset-lag、2026-12-14 19:53 オーナー共有。記事の実在の稼ぎ手の手口）。支持する稼ぎ手ノート: notes/earners/sonic-0x63b7028a.md（ブリッジ版 USDC 0x29219dd4 を含む薄いプールで反復 swap、verdict=copyable）、notes/earners/sonic-0x0c56d614.md（0x039e2fb6/0x29219dd4 の swap、plausible）。個別の相手の関数は型の出典に依拠し、当単位は取引を送らず価格差と実測ガスだけを測る。

## 試運転の結果
```
{"errors": 2, "opportunities": 3, "est_net_usd": 1.613898, "positive": 3, "evaluated": 3, "best_gap_bps": 26.0, "rows": [{"chain": "arbitrum", "error": "no_pool"}, {"chain": "optimism", "legacy_usd": 1.00032, "canonical_usd": 1.002, "gap_bps": -16.766, "pool_liquidity_usd": 18478.8, "size_usd": 36.96, "gross_usd": 0.06196, "fees_usd": 0.00739, "gas_usd": 0.00036, "net_usd": 0.03421, "cheap": "legacy", "dex_legacy": "uniswap", "dex_canonical": "uniswap", "direct_pool": false, "direct_pool_liquidi

```

# ds_bridged_usdc_gap（bridged-asset-lag 型、2026-12-15 新規）

## 仮説
- 型の出典：notes/sources/nomipoyo.md（bridged-asset-lag、2026-12-14 19:53 オーナー共有）。1:1 で交換できるはずの資産が、チェーンごと・プールごとに違う値段で放置されることがある。
- 本単位はその「旧版トークン」の枝：Arbitrum・Optimism・Polygon・Base・Avalanche には、ブリッジ版の旧 USDC（USDC.e）と正規 USDC が同じチェーンに同居している。両者は 1:1 のはずなので、別々のプールの USD 価格（または直接ペアの priceUsd）のずれが往復コストを上回れば取れる。
- 支持する稼ぎ手の記録：notes/earners/sonic-0x63b7028a（ブリッジ版 USDC 0x29219dd4 を含む薄いプールで反復 swap、verdict=copyable）／sonic-0x0c56d614（plausible）。型の出典が主の根拠で、個別の関数までは主張しない。

## 測り方（実際の値だけを使う）
- 価格：api.dexscreener.com のトークン別ペア一覧から、各チェーン・各トークンの流動性がいちばん大きいプール（流動性 5,000 USD 以上）の priceUsd（トークンが quote の時は priceUsd / priceNative）を使う。
- ガス：中継の paper レーンで eth_gasPrice を実測し、swap 2 回の 260,000 gas を掛け、ネイティブの USD 価格は coins.llama.fi の実価格（ETH / AVAX / POL）で換算。L2 の L1 データ代は実測できないので 0.02 USD を固定で引く（保守側）。
- 手数料：安定ペアの V3 0.01% ティア相当で片道 1bp、往復 2bp。
- 取れる額：浅い方のプール流動性の 0.2%（上限 500 USD、10 USD 未満は取らない）。
- 推定純益 net = |価格差| × 取れる額 − 往復手数料 − 実測ガス − L1 データ代。
- ずれは 24 時間に拡大しない（ds_scout_xvenue_l2_stables の 288 倍換算のような過大値を作らない）。1 回の観測の net だけを数える。

## 見込み（結論の予想）
- USDC.e と正規 USDC の差は通常数 bp 以内。直接ペア（USDC.e/USDC）が深ければ、そこの価格差は 1bp 未満で終わる可能性が高い → その場合 opportunities は 0 に近く、best_gap_bps が 1 未満（＝ノイズ以下）で「この 5 チェーンでは取れない」の記録になる。
- 逆に、直接ペアが無い／薄いチェーンでは、別プール（WETH ペア等）経由の USD 価格差が 2〜10bp 出ることがあり、net>0 が出る余地がある。
- 限界：DexScreener の priceUsd 自体がプール由来なので、独立オラクルではなく「プール間の相対価格」の測定である。ずれが 0 に近いのは同一個別プール由来の可能性がある。next step は、direct_pool=true かつ best_gap_bps が 2 を超える市場が出た場合に、その直接ペアの Quoter/slot0 をチェーンから読んで実見積もりに置き換えること。

## 前後で比べる指標（runner の成績表 latest を前後で並べる）
- 変更前（新規なので記録なし）→ 変更後の初回：evaluated（5 のうち両方価格が取れた数）、best_gap_bps、opportunities、positive、est_net_usd、errors、各市場の direct_pool と direct_pool_liquidity_usd。
- 良し：evaluated ≥ 4、best_gap_bps ≥ 2、または positive ≥ 1。
- 悪し：errors ≥ 3 が続く、または best_gap_bps < 1 が続く（コストに負ける）。

## 次にやること
- 初回の rows（各市場の legacy_usd / canonical_usd / gap_bps / direct_pool）を notes に転記し、direct_pool が無い市場を分ける。
- 直接ペアがある市場だけ、そのプールの slot0 と Quoter の見積もりを中継から読み、2bp 手数料の仮定を実測の fee ティアに置き換える（その時点で前後の positive・est_net_usd を比べる）。

