# ds_scout_l2_comet_auction（DeepSeek 作り手、2026-12-14 07:36 JST、new_scout）

## なぜ
既存の scout は Aave/Morpho の清算に偏っていて、objective が挙げる『オークション（担保の割引販売）』の分野に稼いでいる主体の記録が無い。Compound v3 Comet の absorb と buyCollateral を Base/Arbitrum で読み、担保を割引で繰り返し買って利益を出すアドレスを探す（別プロトコル・別の手口に広げる回）。

## まねる相手（根拠）
notes/earners/base-0xb125e668.md — Compound v3 Comet（Base cUSDCv3 0xb125E6687d4313864e53df431d5425969c15Eb2F、Arbitrum cUSDCv3 0x9c4ec768c28520B50860ea7a15bd7213a9fF58bf）の absorb(accounts[]) と buyCollateral(asset, minAmount, baseAmount, recipient)。Arbitrum cWETHv3 の buyCollateral は 90 日で 20 件・679k ドル・買い手 3・1 位 76%（Dune 8934044 の保存結果）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "new_events": 0, "eth_usd": 1469.97, "last_blocks": {"base": 70055088, "arbitrum": 533065441}, "note": "est_profit_usd_24h \u306f buyCollateral \u306e baseAmount\u00d7(1/storeFrontPriceFactor\u22121) \u306e\u7a4d\u307f\u4e0a\u3052\u3002base=USDC \u306f 1:1\u3001WETH \u306f dexscreener \u306e ETH \u4fa1\u683c\u3002\u30ac\u30b9\u306f\u5b9f\u6e2c\u306e gasPrice\u00d7\u63a8\u5b9a gasUsed\u00d7ETH\u4fa1\u683c\u3002count

```

# ds_scout_l2_comet_auction（Compound v3 Comet の担保オークションの調査）

## なぜ作ったか
- objective の「オークション落札（担保・資産の割引販売）」は稼いでいる主体の記録が無い分野。既存 scout は Aave/Morpho の清算に偏っている。
- 根拠：notes/earners/base-0xb125e668.md。Compound v3 Comet の `absorb(accounts[])`（誰でも呼べる、直接報酬なし）と、その在庫を storeFront の割引で買う `buyCollateral(asset, minAmount, baseAmount, recipient)`（ここが利益）。Dune 8934044 では Arbitrum cWETHv3 の buyCollateral が 90 日 20 件・679k ドル・買い手 3・1 位 76%。

## 仮説
- Comet の在庫（absorb された担保）を storeFront の割引（既定 storeFrontPriceFactor=0.95、約 5%）で繰り返し買う専業アドレスが存在する。absorb 自体は利益ゼロだが、その直後に buyCollateral を撃つ主体が「稼いでいる主体」になる。
- 速さ勝負か：在庫が出た瞬間の先着で、同一ブロックに複数買い手が入れば競合（speed_race=yes）。基本は不明（unknown）。

## 測定方法（実際の値だけ）
- research レーンで BuyCollateral・AbsorbDebt のログを読み、買い手（topic1）ごとに baseAmount（=USDC は 1:1、WETH は dexscreener の ETH 価格）を積む。
- 取り分 = baseAmount_USD × (1/storeFrontPriceFactor − 1)。factor は Comet の `storeFrontPriceFactor()` を実測（既定 0.95 なら約 5.26%）。
- ガス = 実測の gasPrice × 推定 gasUsed（buy 18万・absorb 40万）× ETH 価格。
- アドレスは起動時に `baseToken()` で Comet を確認し、違えば静かに飛ばす（誤アドレスで壊れない）。
- count_24h は scout が観測した24h（読めていない区間は含まない＝下限）。

## 結論の見込み
- 買い手が繰り返し（count>=3）かつ net プラスで出れば、まねる単位（gas_only ではなく在庫購入資金が要る点に注意）の候補。1 回 0.50 ドルの上限では買える在庫が小さく、取り分は数セント規模になり得る。
- 出なければ「取れない」を数字で確定する（notes の Dune 集計の裏取り）。

## 前後で比べる指標
- earners の件数／count_24h／est_profit_usd_24h／gas_usd_avg／1 位の集中度。
- 前＝Dune 集計（Base cUSDCv3 absorb は 90 日 25 回・塵、Arbitrum cWETHv3 buyCollateral は 90 日 20 件・679k ドル・買い手 3・1 位 76%）。後＝scout が観測した 24h の実測。

