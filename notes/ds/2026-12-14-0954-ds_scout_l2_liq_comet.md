# ds_scout_l2_liq_comet（DeepSeek 作り手、2026-12-14 09:54 JST、new_scout）

## なぜ
清算の稼ぎ手の記録が薄い分野のうち、まだ誰も調べていない Compound III（Comet）の清算（absorb）を対象にする。absorber が base 資産で債務を肩代わりして担保を受け取る手口で、AbsorbDebt と AbsorbCollateral の生の値と実測ガスだけから利益を出せるので、swap のように数え方を間違えにくい。

## まねる相手（根拠）
scout のため earner_evidence の代わりに調査対象を記す：research レーンで Compound III の AbsorbDebt(address,address,uint256,uint256) と AbsorbCollateral(address,address,address,uint256,uint256) を base・optimism・arbitrum・polygon で読み、absorber（呼び出し先の契約）ごとに利益＝担保×実価格−base 支払×実価格−実測ガスを出す。既存の ds_scout_l2_liq_aave（Aave の LiquidationCall）・ds_scout_l2_liq_morpho（Morpho の Liquidate）・ds_scout_l2_comet_auction（Comet のオークション入札）とは別のプロトコル・別イベント・別の稼ぎ方。

## 試運転の結果
```
{"earners": [], "scanned": {"base": {"blocks": 1801, "logs": 0, "truncated": false}, "optimism": {"blocks": 1785, "logs": 0, "truncated": true}, "arbitrum": {"blocks": 0, "logs": 0, "truncated": true}, "polygon": {"blocks": 0, "logs": 0, "truncated": true}}, "absorbs_this_run": 0, "requests": 47, "eth_usd": 1476.22765535, "errors": 1, "error_detail": ["optimism:logs:{'code': -32602, 'message': 'eth_getLogs is limited to 0 - 50 blocks range'}"], "sec": 19.01, "opportunities": 0, "est_net_usd": 0,

```


