# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 06:01 JST、new_scout）

## なぜ
Aave v3 の清算（LiquidationCall）を Arbitrum・Base・Optimism の research レーンで読み、担保評価額−返済額（llama.fi の価格）と実 receipt のガスから利益を出している liquidator（利益の受け取り手＝msg.sender）を洗い出す。L2 の清算は notes/earners/ の記録が最も薄く、ガスが数セントで速さ勝負になりにくい部分清算の稼ぎ手を見つけられれば 1 回 0.50 ドル上限の次の paper 単位の根拠になるため、まずここを調べる。

## まねる相手（根拠）
scout のためなし（調査対象イベント: Aave v3 Pool の LiquidationCall(address,address,address,uint256,uint256,address,bool)、topic0=0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286。Pool: Arbitrum/OP 0x794a61358D6845594F94dc1DB02A252b5b4814aD、Base 0xA238Dd80C259a72e81d7e4664a9801593F98d1c5）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "eth_usd": 1477.49, "scanned": {"arbitrum": 0, "base": 0, "optimism": 0}, "price_coverage": 0.0, "elapsed_sec": 6.3, "earners": []}

```

# ds_scout_l2_liq_aave（scout）

## 仮説（なぜ作ったか）
- notes/earners/ は BNB Euler・Base Beefy harvest・Polygon Aave 清算が中心で、L2（Arbitrum/Base/Optimism）の Aave v3 清算の実行者（利益の受け取り手）の記録が無い。
- 清算は急落時にまとまり、L2 はガスが数セント。部分清算なら 1 回 0.50 ドルの上限でも届く余地がある。まず稼いでいる相手を見る。

## 調べるイベント
- Aave v3 Pool の LiquidationCall(address,address,address,uint256,uint256,address,bool)。
- Pool: Arbitrum/OP 0x794a61358D6845594F94dc1DB02A252b5b4814aD、Base 0xA238Dd80C259a72e81d7e4664a9801593F98d1c5。
- liquidator（data 3 番目）= msg.sender = 担保を受け取り利益を得る主体。

## 測定方法（実際の値で出す）
- 粗利 = 担保評価額(liquidatedCollateralAmount × price) - 返済額(debtToCover × price)。price/decimals は llama.fi（coins.llama.fi）。取れない資産の清算は数えず coverage に出す。
- ガス = 実 receipt の gasUsed × effectiveGasPrice × ETH 価格（coingecko:ethereum）。
- 純益 = 粗利 - ガス。1 日換算は窓（SCAN_BLOCKS × block_time 秒）から 86400 へ外挿。外挿値であることを明記。
- 速さ勝負: 同一 user を 2 人以上が清算していれば yes の手がかり、無ければ unknown。

## 結論の見込み
- 期待: 上位 liquidator が 1 日 1 ドル以上の純益。仮に全部ガス数セントでも、部分清算 × 複数回で回るなら次の paper 単位の候補にする。
- 取れない場合の切り分け: opportunities 0 = アドレス/トピック違い、price_coverage 低い = 価格が取れない、count_24h 1-2 ばかり = 繰り返す主体がいない。

## 前後で比べる指標
- 前: notes/earners/ に L2 の Aave 清算の実行者記録が無い。
- 後: arbitrum/base/optimism の liquidator アドレス、count_24h、est_profit_usd_24h、gas_usd_avg、price_coverage が数値で出る。
- 良し: earners 3 件以上・est>1ドル・coverage 0.8 以上。悪し: decoded 0・coverage<0.3。
