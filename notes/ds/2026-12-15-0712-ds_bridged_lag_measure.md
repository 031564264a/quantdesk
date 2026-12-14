# ds_bridged_lag_measure（DeepSeek 作り手、2026-12-15 07:12 JST、fix_unit）

## なぜ
成績が 300 USD の試算で 4,596.20 USD（2 機会）という実現不能な異常値（8 件）を出しており、プールの token0/token1・decimals を確かめずに価格を作っていた。judge の指示 1 に従い、プールからトークン・decimals・流動性を読んで正しい価格を出し、|割れ|>20% を suspect として隔離、300 USD の実行試算から往復手数料と実測ガスを引く形に直す。

## まねる相手（根拠）
notes/sources/nomipoyo.md（cross-venue-split 型：DEX 同士・チェーン間の価格の割れ）／notes/earners/sonic-0x63b7028a.md（sonic 0x63b7028a28b04f5aedd1406718880177e695b220 が swap(selector 0xa026383e) を 0x5543c6176feb9b4b179078205d7c29eea2e2d695 に送り、プール 0x324963c267c354c7660ce8ca3f5f167e05649970 で取引）／修正の根拠は notes/judge/latest.md の DeepSeek 指示 1

## 試運転の結果
```
{"errors": 0, "opportunities": 1, "est_net_usd": 4.3301, "positive": 1, "verified_checks": 2, "suspect": 0, "model_only": 0, "pools": 2, "notional_usd": 300.0, "max_gap_bps": 2000.0, "results": [{"chain": "sonic", "pool": "0x6fb30f3fcb864d49cdff15061ed5c6adfee40b40", "label": "USDC.e / WETH", "token0": "0x29219dd400f2bf60e5a23d13be72b486d4038894", "token1": "0x50c42deacd8fc9773493ed674b675be577f2634b", "dec0": 6, "dec1": 18, "status": "ok", "reason": null, "version": "v3", "fee_ppm": 1102, "pool

```

# ds_bridged_lag_measure の修正（2026-12-15、judge 指示 1）

## 仮説
- 12-15 の成績は 1 run で opportunities 2・est_net_usd 4,596.20（300 USD の試算で 10 倍超）で、実現不能な異常値だった。
- 原因はプールの token0/token1 と decimals を確かめずに価格を作っていたこと。正しく読めば sonic の 2 プールの割れは数十 bps に収まり、往復手数料（fee×2）とガスを引くと net はほぼ 0 以下になる。

## 測定方法（修正後）
- sonic の 2 プール（0x6fb30f3f… USDC.e/WETH、0x324963c2… USDC.e/wS）から token0()・token1()・decimals()・fee()・slot0()・liquidity()（無ければ getReserves()）を読む。
- プール価格 = (sqrtPriceX96/2^96)^2 × 10^(dec0−dec1)。DefiLlama の実価格（sonic:<token>）と比べて gap_bps。
- |gap| > 20%（2,000 bps）は suspect として隔離し、利益に数えない（前回の異常値の再発防止）。
- 300 USD を割れの有利な側から実際にスワップ（v3 は slot0 と liquidity の式、v2 は x*y=k）した受取を計算し、出口手数料（同じ fee tier）と実測ガス（GAS_EST × eth_gasPrice × ネイティブ価格。ネイティブは wS の価格で代用）2 回分を引く。
- 価格が取れない・流動性 0 は model_only（利益に数えない）。net>0 のときだけ直近 500 ブロックの Swap ログの送信者上位 3 を recent_swappers に残す（同じ手口の相手の証拠）。
- 割れの継続時間は state の gap_hist（96 点）に記録。

## 変更前後で比べる指標
- est_net_usd：修正前 4,596.20（2 機会・異常値）→ 修正後（1 機会 300 USD の上限内、見込み 0〜数ドル）
- suspect 件数：8 件（異常値）→ 0 件
- verified_checks / model_only / errors / 1 run の RPC 回数
- net>0 の件数と gap_bps の分布

## 結論の見込み
- まず「異常値が出ない」ことが合格。net>0 が続くなら gap_hist の継続時間と recent_swappers を見て、実際に稼いでいる相手がいるかを確かめてから copy 単位へ進む。
