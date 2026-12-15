# ds_scout_thin_backrun_plasma（DeepSeek 作り手、2026-12-15 14:51 JST、new_scout）

## なぜ
Plasma には thin-pool-backrun の scout がまだ無く、1 秒ブロックで Swap が多い（ds_scout_bridged_lag_plasma が window 600 で swap_logs 149）。既存の thin-backrun scout を別チェーンへ広げ、同一ブロック内で逆方向 Swap を出す稼ぎ手を探す。

## まねる相手（根拠）
型の出典：notes/sources/nomipoyo.md（thin-pool-backrun）。調べるイベント：Uniswap V2 系 Swap topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 / Uniswap V3 Swap topic0 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67。対象：同一ブロック・同一プールに逆方向の Swap を送る tx 送信者（tx.from）。scout のため earner_evidence は型の出典とイベント指定で代用。根拠の既存記録：bsc-0x29969301・sonic-0x63b7028a 等が thin-pool backrun で speed_race yes。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 0.00098, "positive": 2, "errors": 0, "earners": [{"chain": "plasma", "address": "0xe41d20cc961379ea02fb649b5b9922de0ce7df1d", "contract": "0x2a4a9a6c89f2de942c8e2938c1d8495495720a17", "method": "thin-pool backrun: \u540c\u4e00\u30d6\u30ed\u30c3\u30af\u5185\u3067\u540c\u3058\u30d7\u30fc\u30eb\u306b\u9006\u65b9\u5411\u306e Swap\uff082\u672c\u76ee\uff09\u3092\u9001\u308b\u3002Swap \u30ed\u30b0\u306e in/out \u00d7 DefiLlama \u5b9f\u4fa1\u683c \u2212 \u5b9f\u6e2c\u

```

# ds_scout_thin_backrun_plasma（2026-12-15）

## 仮説
thin-pool-backrun 型（notes/sources/nomipoyo.md）は、流動性の薄いプールに大口の売買が入って価格が歪んだ直後、同じブロック〜数ブロック以内に逆方向の Swap を出す。Plasma は 1 秒ブロックで Swap が多く（ds_scout_bridged_lag_plasma が window 600 で swap_logs 149）、まだ thin-backrun の scout が無い。

## 測定方法
- 中継 research/plasma で直近 300 ブロック（約 300 秒）の Swap ログ（Uniswap V2 系 topic0・V3 系 topic0）を取得。
- (block, pool) でグループ化し、logIndex 順で隣り合う Swap の方向が逆なら、後発 tx を「バックラン」候補にする。
- 1 本目と 2 本目の tx.from が同一なら自己売買として除外。
- 2 本目の Swap の in/out × DefiLlama 実価格 − 実測ガス（receipt.gasUsed × effectiveGasPrice、native 価格は DefiLlama の WXPL 候補）で純益を推定。native 価格が取れない場合は gas_usd 0 として native_price_found false を記録。
- 窓 300 秒の値を 24 時間に換算（×288）し、送信者ごとに集計して上位 10 人を earners に返す。
- speed_race は「同一ブロックで逆方向の取引が成立している」ことをもって yes とする（先着の判定ではない）。

## 前の値（変更前）
- plasma の thin-backrun scout：0 本。
- 参考：cx_plasma_thin_reversal は historical_scout で pools 1、shocks 0、reversals 0（12-15 の成績表）。

## 見込み
- 2〜3 回目で backrun_pairs が安定して出るか。出ない場合は Plasma の主要 DEX が V2/V3 以外（Slipstream 等）か、ログ提供が限定的。
- earners が出た場合、u_earner_verify / u_earner_follow の対象になり、thin-pool-backrun の測定単位（ds_thin_backrun_plasma）を作る根拠になる。

## 比べる指標（変更後）
- v2_logs + v3_logs、backrun_pairs、processed_txs、priced 比率、earners 数、est_profit_usd_24h、errors。
- 既存 thin_backrun scout（bsc・gnosis 等）の backrun_pairs と earners 数との比較。
