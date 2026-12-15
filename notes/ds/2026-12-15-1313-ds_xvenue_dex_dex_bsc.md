# ds_xvenue_dex_dex_bsc（DeepSeek 作り手、2026-12-15 13:13 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md の指示 7）が名指しした ds_xvenue_dex_dex_bsc の model_only をやめ、BSC の V2 フォーク 3 会場の往復を同一ブロック・同一投入量の実測 reserve と実測ガスで数え直す。手数料・価格影響・当方のガス費用を反映し、実測でプラスが確認できたものだけを機会とする。

## まねる相手（根拠）
新規のまねではなく判定役が名指しした既存の探索単位の修正（notes/judge/latest.md 項目 7）。採用根拠に未検証の稼ぎ手は置かない（plausible を copyable と書かない）。参考: notes/earners/bsc-0x29969301.md は同一プール内の backrun で、本単位の会場間（xvenue）とは別の手口。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "exploration_only": true, "block": 139423543, "native_usd": 429.76, "gas_price_gwei": 0.05, "gas_units_est": 300000, "gas_usd_per_roundtrip": 0.006446, "verified_quotes": 52, "candidates_price_missing": 0, "gas_unmeasured": 0, "model_only": 0, "max_spread_bps": 17.49, "best_net_usd": -0.122047, "pairs": {"WBNB/USDT": {"venues": 3, "spread_bps": 9.6, "best_net_usd": -0.185821}, "ETH/WBNB": {"venues": 3, "spread_bps": 6.16, "best

```

# ds_xvenue_dex_dex_bsc の修正（2026-12-15、判定役の指示 7）

## 仮説
- 旧実装の機会表示は model_only（固定ガス・固定サイズ）で、実際の往復取引では手数料・価格影響・当方のガス費用を差し引くとプラスになっていない可能性が高い。
- 同一ブロック・同一投入量で実測の reserve から往復を計算すれば、verified な機会は 0 付近になるはず。

## 測定方法
- eth_blockNumber でブロックを固定し、PancakeSwap V2（0xca14…5c73、25bps）・Biswap（0x858e…f7ee、10bps）・ApeSwap（0x0841…0da6、20bps）の factory.getPair(tokenA, tokenB) → pair.getReserves() を読む。
- 5 ペア（WBNB/USDT・ETH/WBNB・BTCB/WBNB・CAKE/WBNB・USDC/USDT）× 2 サイズ（50 / 200 ドル）。
- 価格影響は x*y=k、ガスは実測 eth_gasPrice × 300,000 gas × BNB 実価格（DefiLlama）。
- ガスや価格が取れない回は機会に数えない（model_only = 0）。深さ 500 ドル未満の会場は除外。

## 前後で比べる指標（判定役の指定）
- native_usd / candidates_price_missing / gas_unmeasured / model_only / verified_quotes（実値確認件数）
- opportunities / est_net_usd / positive / errors

## 前の値（判定役の記録）
- 機会表示は model_only、実値確認 0。BSC の探索扱いを維持。

## 見込み（修正後 2〜3 runs）
- verified_quotes 30〜60、model_only 0、errors 0、candidates_price_missing 0、gas_unmeasured 0。
- opportunities は 0〜数件、est_net_usd は 0 付近。プラスが出たら、同一ブロックで両会場の reserve を読めているか（別チェーンの裁定単位と同じ偽陽性の罠）を先に確認する。

