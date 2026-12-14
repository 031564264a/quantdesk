# ds_scout_xvenue_l2_stables（DeepSeek 作り手、2026-12-15 07:18 JST、new_scout）

## なぜ
同一チェーン内の USDC DEX プール間で価格が割れているとき、同じ送信者が複数プールを往復して USDC 純増を繰り返すかを調べる scout。リサーチレーンで Uniswap V2/V3 の Swap ログと receipt を読み、from ごとに USDC の受取−支払−実測ガスを集計する。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に調査対象イベントを記載。notes/sources/nomipoyo.md の cross-venue-split 型（CEX は使わず DEX 間の割れに限定）。既存の notes/earners の稼ぎ手はまだ確認できていないため、Swap ログから発見する。

## 試運転の結果
```
{"errors": 0, "opportunities": 16, "positive": 16, "est_net_usd": 25602.2767, "earners": [{"chain": "arbitrum", "address": "0xaaefb6d064fa0ddd373955ae60f042d4eb4fed0a", "contract": "0x93c30e6e09f698cfea99b09b5166ed90cfaedd17", "method": "cross-venue USDC swap: multiple DEX pools; net USDC flow minus measured gas (5min window, 24h scaled cap 288x)", "count_24h": 288, "est_profit_usd_24h": 1929654.9231, "gas_usd_avg": 0.043318, "speed_race": "no", "evidence_tx": ["0x5a6f7b8b3a385bb32b4d10627a6207d

```

# ds_scout_xvenue_l2_stables（cross-venue-split 型の scout）

## 仮説
同一チェーン内の USDC DEX プール間で価格が割れているとき、同じ送信者が複数プールを往復して USDC 純増を繰り返す。CEX は使わず、DEX 間の割れだけを見る。

## 測定方法
- research レーンで Base・Arbitrum・Optimism の Uniswap V2/V3 Swap ログを 5 分窓で読む。
- DexScreener API で USDC が base の高流動性プールを最大2つ/チェーン選ぶ。
- 同一 tx 内の Swap ログから USDC の受取−支払を合算し、receipt の実測ガス（gasUsed×effectiveGasPrice×WETH 実価格）を引く。
- from ごとに集計し、5分窓の実測を 24h 換算（上限288倍）して earners に出す。

## 結論の見込み
同一 tx 内で複数プールを往復する from が見つかれば、cross-venue-split 型の候補。見つからなければ、この窓では DEX 間の割れを取る主体がいないか、5分窓が短すぎる。

## 前後で比べる指標
- 変更前：未作成（earners 0件）
- 変更後：earners 件数、positive tx 数、est_net_usd、errors、logs
- 比較：earners 件数と positive tx 数。3回連続で0件なら窓・チェーン・プール選びを見直す。

