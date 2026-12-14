# ds_scout_bridge_ce_swaps（DeepSeek 作り手、2026-12-15 07:54 JST、new_scout）

## なぜ
ブリッジ資産（USDC.e など）の薄いプールで反復スワップする稼ぎ手を research レーンの Swap ログから探す scout。今回の型 bridged-asset-lag の「実際に稼いでいる相手」を漏斗に足すため、sonic-0x63b7028a の USDC.e スワップを他チェーンの ce 系ペアに広げて調べる。

## まねる相手（根拠）
型の出典 notes/sources/nomipoyo.md（bridged-asset-lag、試験中）。参考: sonic-0x63b7028a（u_earner_follow で plausible・copyable、USDC.e 0x29219dd4 を Swap）。u_earner_verify 未検証のため「確認済み」とは書かない。

## 試運転の結果
```
{"errors": 0, "opportunities": 1, "est_net_usd": 0.2005, "positive": 1, "earners": [{"chain": "optimism", "address": "0xfa58972cc6ab446847d43daaeedc433cfca1f525", "contract": "0xf1f199342687a7d78bcc16fce79fa2665ef870e1", "method": "bridged-asset thin-pool swap\uff08V2/V3 Swap \u30ed\u30b0\u30011 \u30d7\u30fc\u30eb\u3001sender=0x54e6a5ef\uff09", "count_24h": 24, "est_profit_usd_24h": 0.2005, "gas_usd_avg": 0.0005, "speed_race": "unknown", "evidence_tx": ["0xe9c46ec95988922e971acdfa802bcc6bfb1c03f

```

# ds_scout_bridge_ce_swaps（bridged-asset-lag 型の scout、2026-12-15）

## 仮説
- ブリッジで 1:1 に作られる ce 系資産（USDC.e・USDT.e・USDbC など）の薄いプールでは、本拠地の価格から遅れた・ずれた状態が放置される（bridged-asset-lag、notes/sources/nomipoyo.md）。
- このずれを反復して取るアドレスが存在する。実例の候補：sonic-0x63b7028a（sonic の USDC.e/wS ペアで Swap、u_earner_follow で plausible・copyable。未検証のため「確認済み」とはしない）。

## 測定方法
- DexScreener の /latest/dex/tokens で、対象 4 チェーン（sonic・avalanche・optimism・base）のブリッジ資産を含むペアを取得。liquidity.usd が $2,000〜$300,000 の薄いペアを、薄い順に 1 チェーン最大 3 件。
- 各ペアの token0/token1 と decimals を research レーンの eth_call で取得。USD 価格は DexScreener の priceUsd/priceNative から token0・token1 それぞれを算出。
- 直近 1 時間相当のブロック範囲で Swap ログ（V2 topic0・V3 topic0）を eth_getLogs で取得（address をペアに限定、最大 400 件に間引き）。
- ログごとに tx from を eth_getTransactionByHash で取得（最大 60 tx、超えた分はログの sender=topics[1] で代用）。
- 同一アドレス・同一チェーンごとに「受け取り USD − 支払い USD − ガス概算」を集計し、1 時間窓から 24 時間にスケール（×24×間引き係数）。プラスのものを earners として返す。

## 結論の見込み
- earners が 1 件以上出れば u_earner_verify の検証対象になる。既存の ds_scout_xvenue_gap_earners は全 Swap を対象にするのに対し、本 scout は ce 系ブリッジ資産の薄いペアに限定する点が新しい。
- sonic-0x63b7028a の手口（USDC.e/wS）を他のチェーンのブリッジ資産ペアへ広げる候補になる可能性。

## 前後で比べる指標
- earners の件数（作成前 0 → 後）
- est_profit_usd_24h がプラスのアドレス数
- research レーンの errors 数（中継の負荷）
- u_earner_verify で plausible 以上になった件数

## リスク・制限
- 価格は現在の DexScreener 価格で過去の Swap を評価するため、推定値。手数料（0.3% 往復）や価格影響は別途 u_earner_verify が receipt で確かめる。
- getLogs と eth_call で 1 回あたり最大 ~110 リクエスト。INTERVAL_SEC 1800（30 分）で間隔を空ける。
- 固定ガス概算（sonic 0.0003 / avalanche 0.01 / optimism・base 0.0005 ドル）。

