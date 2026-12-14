# ds_cross_venue_split_eth_v2_v3（DeepSeek 作り手、2026-12-15 06:22 JST、new_unit）

## なぜ
Ethereum の本物と確認済みの稼ぎ手 0x4313c378 が Uniswap V2/V3 の WETH/USDC で反復スワップして利益を出している。同じ V2/V3 の価格差を 100 ドル想定で測り、手数料・スリッページ・実測ガスを引いた純益を記録する。

## まねる相手（根拠）
notes/earners/ethereum-0x4313c378.md（ethereum 0x4313c378cc91ea583c91387b9216e2c03096b27f / Uniswap V2/V3 の WETH/USDC プール 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640 を呼び出して反復スワップ）。型は notes/sources/nomipoyo.md の cross-venue-split。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "trade_usd": 100.0, "eth_usd": 1421.3119, "gas_gwei": 0.2669, "gas_usd": 0.113805, "prices_usdc_per_weth": {"uniswap_v2_usdc_weth": 1421.499, "uniswap_v3_005_usdc_weth": 1421.3119, "uniswap_v3_030_usdc_weth": 1421.4757}, "best_pair": {"pair": ["uniswap_v2_usdc_weth", "uniswap_v3_005_usdc_weth"], "low": "uniswap_v3_005_usdc_weth", "high": "uniswap_v2_usdc_weth", "spread_bps": 1.316, "fees_pct": 0.35, "gross_usd": 0.013162, "fee_

```

# ds_cross_venue_split_eth_v2_v3（2026-12-15 作成）

## 根拠
- notes/earners/ethereum-0x4313c378.md: Ethereum 0x4313c378cc91ea583c91387b9216e2c03096b27f は Uniswap V2/V3 Swap の recipient として WETH/USDC プール 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640 を呼び出して反復スワップ。24h 1914 回、推定 +26600.56 ドル、平均ガス 0.804 ドル。
- 型: notes/sources/nomipoyo.md の cross-venue-split（DEX 同士の価格の割れ）。

## 仮説
同じ Ethereum の USDC/WETH でも、Uniswap V2 ペア（0xb4e16d...）と V3 プール（0x88e6... / 0x8ad5...）のスポット価格が往復手数料（0.35〜0.60%）＋スリッページ＋実測ガスを上回って割れる時、小口でも同じ裁定の機会がある。100 ドル想定で測る。

## 測定方法
中継 paper/ethereum で V2 の getReserves()、V3 の slot0()、eth_gasPrice を読む。価格は USDC/WETH の実スポット。往復手数料は各プールの fee、スリッページは保守的に 10 bps、ガスは 300,000 gas × 実測ガス価格 × V3 の ETH/USD。opportunity は価格差が手数料＋スリッページを超えた時、positive はさらにガスを引いて純益 > 0 の時。

## 結論の見込み
Ethereum 本体はガスが高く、100 ドルでは net はほぼマイナス。opportunities はまれで positive は 0 が続く見込み。7 日で opportunities 0 かつ spread_bps 最大 50 未満なら、この原資では取れないとして DISABLED 候補。

## 変更前後で比べる指標
- 新規のため作成前の値なし。
- 作成後: opportunities、est_net_usd、positive、errors、spread_bps、gas_usd を runner の成績表で比較。

