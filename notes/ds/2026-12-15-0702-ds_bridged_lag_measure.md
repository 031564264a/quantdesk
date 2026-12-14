# ds_bridged_lag_measure（DeepSeek 作り手、2026-12-15 07:02 JST、new_unit）

## なぜ
ブリッジで 1:1 に作られる USDC.e が過疎チェーンの薄いプールで本拠地の価格（$1）から遅れる/ずれる型（bridged-asset-lag、notes/sources/nomipoyo.md）を、実際に USDC.e を反復スワップしている Sonic の稼ぎ手 0x63b7028a の観測と結びつけて測る単位を作る。リレー経由の実残高（balanceOf）と llama の実価格・実測ガスから、往復費用を引いた推定純益を opportunity ごとに記録する。

## まねる相手（根拠）
notes/sources/nomipoyo.md（bridged-asset-lag 型、出典は実在の稼ぎ手の記事）; notes/earners/sonic-0x63b7028a.md（Sonic 0x63b7028a28b04f5aedd1406718880177e695b220 が 0x5543c6176feb9b4b179078205d7c29eea2e2d695 の swap(selector 0xa026383e) で wS 0x039e2fb6… ↔ USDC.e 0x29219dd4… を 21 件・71.4% プラス、u_earner_follow）

## 試運転の結果
```
{"errors": 0, "opportunities": 8, "est_net_usd": 7337.016467, "positive": 7, "pools_scanned": 10, "best_gap_bps": 124667.0, "home_usdc_usd": 0.9998, "opportunities_detail": [{"chain": "sonic", "pool": "0x6fb30f3fcb864d49cdff15061ed5c6adfee40b40", "name": "USDC.e / WETH 0.15%", "gap_bps": 124667.0, "size_usd": 300.0, "gross_usd": 3509.2127, "net_usd": 3508.8124}, {"chain": "polygon", "pool": "0xeef1a9507b3d505f0062f2be9453981255b503c8", "name": "WBTC / USDC 0.05%", "gap_bps": 43164.8, "size_usd":

```

# ds_bridged_lag_measure（bridged-asset-lag の測定）

## 仮説
- ブリッジで 1:1 に作られる USDC.e / USDbC は本拠地 USDC（$1）と同価値のはずだが、Sonic のような過疎チェーンの薄いプールでは価格のずれ・遅れが残る（notes/sources/nomipoyo.md の型、試験中テンプレ）。
- Sonic の稼ぎ手 0x63b7028a28b04f5aedd1406718880177e695b220 は 0x5543c6176feb9b4b179078205d7c29eea2e2d695 の swap(0xa026383e) で wS↔USDC.e(0x29219dd4…) を 21 件・71.4% プラス（u_earner_follow）。この反復スワップの裏にブリッジ資産の価格ずれがあるかを、実際のプール残高で測る。

## 測定方法
- 6チェーン（sonic/optimism/arbitrum/polygon/avalanche/base）のブリッジ USDC（USDC.e / USDbC）について、GeckoTerminal の上位プール（最大2本/資産）を取る。
- プールの実残高はリレー research/paper の eth_call（balanceOf）、quote トークンの価格とガス代は llama の実価格とリレーの eth_gasPrice で実測。本拠地価格は base のチェーン原生 USDC の実価格（≈$1）。
- 乖離 × サイズ（最大 300 ドル・プール残高の 1%）から、スワップ手数料 0.3%・価格インパクト（定積近似）・ブリッジ 10bps＋固定 0.10 ドル・L2 ガス（25 万 gas）を引いた推定純益を出す。
- 手数料前でプラスのプールだけを機会に数え、net>0 を positive とする。プラスは opportunities と est_net_usd の合計で見る。

## 結論の見込み
- Polygon/Avalanche/Optimism/Arbitrum の深いプールは乖離が数 bps で往復費用に負け、positive は出にくい。
- Sonic の USDC.e/wS など薄いプールで乖離が 50〜100bps を超えれば positive が出る。出なければ「この型は費用負け」と記録し、24 時間で停止判断（作り直さない）。

## 前後で比べる指標
- 変更前（単位なし）: opportunities 0 / positive 0 / est_net_usd 0 / best_gap_bps 0。
- 変更後: 同じ 4 指標を 24 時間で比べる。良い印 = positive>=1 かつ est_net_usd>0。悪い印 = opportunities 0 が 24 時間、または est_net_usd が負のまま。

