# ds_bridged_lag_thin_l2（DeepSeek 作り手、2026-12-15 07:52 JST、new_unit）

## なぜ
型（bridged-asset-lag、期限 12-15 20:00）の手順で、1:1 ブリッジ資産（WETH・USDC.e）の最厚プール価格と Ethereum 本拠地価格のずれを、実際の価格・流動性・ガスで毎 15 分測る単位を作る。判定役の『清算の新規は作らない・copyable の sonic-0x63b7028a を優先』に従い清算は作らず、新チェーン（Unichain・Soneium・Ink）の薄いプールを対象にして、型が原資 300 ドル規模で成立するかを数字で判定できるようにする。

## まねる相手（根拠）
notes/sources/nomipoyo.md（型の出典）／notes/earners/sonic-0x63b7028a.md（本物と確認済み・copyable: 呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695 の swap selector 0xa026383e、USDC.e 0x29219dd4 → wS 0x039e2fb6 を 2.9% 相当の有利な価格で受け取り 24h 12 回・推定 +22.13 USD）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "assets_ok": 11, "assets_skipped": 1, "max_abs_gap_pct": 0.1481, "min_breakeven_pct": 0.8036, "size_usd": 300.0, "ref_usd": {"eth": 1377.12, "usdc": 1.00076}, "gas_gwei": {"arbitrum": 0.0201, "base": 0.0102, "ethereum": 1.4743, "gnosis": 0.0964, "ink": 0.0013, "linea": 0.05, "optimism": 0.001, "scroll": 0.0001, "soneium": 0.013, "unichain": 0.0015, "zksync": 0.0452}, "gaps": {"optimism-weth": {"gap_pct": 0.1053, "liq_usd": 2975

```

# ds_bridged_lag_thin_l2（型: bridged-asset-lag、2026-12-15 作成）

## 仮説
1:1 でブリッジされる資産（WETH・USDC.e）は本拠地（Ethereum）と同じ価値のはずだが、新チェーン（Unichain・Soneium・Ink）や過疎チェーンの薄いプールは価格が遅れ・ずれる（notes/sources/nomipoyo.md の型）。ずれが往復費用を超える回数を実測すれば、その型が quantdesk の原資規模（1体あたり 300 ドル）で成立するかを数字で決められる。

## 測定方法（INTERVAL_SEC = 900）
- ローカル価格: Dexscreener の token-pairs（そのチェーンの最厚プール＝liquidity 最大）の priceUsd。WETH が quote のプールは priceUsd / priceNative で token の USD 価格に直す。
- 基準価格: 同じ取り方で Ethereum の WETH（0xC02aaA…56Cc2）と USDC（0xA0b869…6eB48）の最厚プール価格。
- 費用: swap 0.30% × 2 ＋ ブリッジ 0.10% ＋ 価格影響（200 × 300 / 流動性 %）＋ 実測ガス（中継 paper レーンの eth_gasPrice。L2 250k ガス＋Ethereum 150k ガス × 実測 ETH 価格。Gnosis は xDAI=1 USD）。
- 取引額 300 ドル、流動性 2 万ドル未満は数えない。|乖離| > 50% はデータ異常として機会に数えない。
- 送金・署名・割り込みはしない。数えるだけ。

## 結論の見込み（測る前）
- Base・Optimism・Arbitrum の WETH/USDC.e は裁定で厚く、乖離は数 bp → 機会 0 の見込み。
- 新チェーンの薄いプールは 0.3〜2% ずれる余地があるが、300 ドルでは Ethereum のガスだけで数百 bp に相当し、往復費用を超える機会はほぼ出ない見込み。
- つまり「型は 300 ドル規模では費用負け」という結論が先に出る可能性が高い。出た場合、この型を本番化せず、より大きな原資か、L1 ガスを払わない同チェーン内の売り先が要る、と記録する。

## 前後で比べる指標
- 前: この型の実測値なし（0 件）
- 後: opportunities、est_net_usd、positive、max_abs_gap_pct、min_breakeven_pct、errors（run ごと・日次集計）
- 良い印: 24 時間で opportunities >= 1、または max_abs_gap_pct > min_breakeven_pct
- 悪い印: 24 時間 opportunities 0 かつ max_abs_gap_pct < min_breakeven_pct の半分、または errors >= 3/run
