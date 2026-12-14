# ds_scout_liquidation_leftovers_gnosis（DeepSeek 作り手、2026-12-15 08:11 JST、new_scout）

## なぜ
Gnosis は Aave v3 の清算市場としては大手の清算業者が少ないマイナーなチェーンで、liquidation-leftovers 型（notes/sources/nomipoyo.md）の取りこぼし候補を調べる余地がある。Aave v3 Pool の LiquidationCall ログを約24時間分読み、清算者ごとの担保評価額−返済負債額−実測ガスを集計して、実際に利益を出しているアドレスを notes/earners に残す。

## まねる相手（根拠）
scout のため earner_evidence なし（型の出典 notes/sources/nomipoyo.md）。調べるイベント: Aave v3 Pool gnosis 0xb50201558B00496A145fE76f7424749556E000e8 の LiquidationCall(address,address,address,uint256,uint256,address,bool) ログと各 tx の receipt（ガス）。

## 試運転の結果
```
{"errors": 2, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chain": "gnosis", "pool": "0xb50201558B00496A145fE76f7424749556E000e8", "pool_has_code": false, "latest_block": 49792136}

```

# ds_scout_liquidation_leftovers_gnosis（liquidation-leftovers 型・1本目）

## 仮説
- 急落時に清算が一斉に起きても、大手の清算業者は大口・主要チェーンに集中し、Gnosis のようなマイナーなチェーンの Aave v3 には取りこぼしが残る（notes/sources/nomipoyo.md の型）。
- Gnosis の Aave v3 の清算者を約24時間分の LiquidationCall ログから抽出し、担保評価額 − 返済負債額 − 実測ガス で純益を推定すれば、notes/earners に記録できる「繰り返し利益を出しているアドレス」が見つかる。

## 測定方法
- 中継 research/gnosis で Aave v3 Pool 0xb50201558B00496A145fE76f7424749556E000e8 の LiquidationCall(address,address,address,uint256,uint256,address,bool) ログを過去 17,000 ブロック（Gnosis 約5秒/ブロックで約23.6時間）取得。1,000 ブロックずつ、エラー時は半分に分割。
- ログの collateralAsset / debtAsset / user（indexed）と debtToCover / liquidatedCollateralAmount / liquidator（data）を eth_abi で復号。
- トークン価格は DefiLlama coins（xdai:...、無ければ gnosis:...）、小数は decimals()、ガスは各 tx の receipt の gasUsed × effectiveGasPrice × WXDAI 実価格。receipt が取れない tx は取得済みの中央値または eth_gasPrice × 250,000 で補完。
- 純益 = 担保数量×担保価格 − 負債数量×負債価格 − ガス。担保を売る際の価格影響・フラッシュローン手数料は未計上（scout の上限見積もり）。

## 期待される結論（見込み）
- 平常時は清算が 0〜数件。急落時は複数の清算者が出る。大口が取れない担保（希少担保）や少額清算で、少数の清算者が繰り返しプラスを出していれば、notes/earners に残る。
- 初回は「イベント件数・清算者数・実測純益・エラー」を基準値として残す。

## 前後で比べる指標
- 変更前：liquidation-leftovers 型の scout 0 本、Gnosis の清算者記録 0 件。
- 変更後：events / priced_events / unpriced_events / liquidators / earners の人数 / est_net_usd / errors / blocks_scanned。
- 良し：earners に net>0 が 1 人以上、かつ errors が 0〜2。悪し：events=0 が続く、または errors が 5 以上、または priced_events=0 のまま。
- 清算 bot の新規作成はせず、scout（調査）のみ。

