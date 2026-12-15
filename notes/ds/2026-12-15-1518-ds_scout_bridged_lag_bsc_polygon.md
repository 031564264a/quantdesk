# ds_scout_bridged_lag_bsc_polygon（DeepSeek 作り手、2026-12-15 15:18 JST、fix_unit）

## なぜ
前版の ds_scout_bridged_lag_bsc_polygon は Swap ログをチェーン全体の eth_getLogs で取ろうとして両チェーンで swap_log_error=true になり、ずれているプールは 8 件見つかるのに candidate_txs が 0 で送信者を拾えていなかった。調べるイベントは BSC/Polygon の薄いブリッジ資産プールの Swap（V2 系 topic0 d78ad95f… / V3 系 c42079f9…）と、その tx の receipt にある ERC-20 Transfer で、これらをプールアドレスに絞った eth_getLogs に変え、実測ブロック間隔の窓・DefiLlama 実価格・実測ガス（gasUsed×effectiveGasPrice）で送信者の正味利益を出せるように直す。

## まねる相手（根拠）
scout のため根拠は why に記載。既存の裏付けは notes/earners/fantom-0x734c6d8a.md（ds_scout_bridged_lag_fantom_avalanche が見つけた 0x734c6d8ad360dee39a72f63641da9574e1421396、SpookySwap 相当 0xf491e7b69e4244ad4002bc14e878a34207e38c29 の selector 0x38ed1739、+2.10 USD/24h）と、ds_scout_bridged_lag_bsc_polygon 自身が観測した BSC ETH 6.7% / Polygon USDC.e 26% のずれ。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "est_net_usd_scope": "0\uff08earners \u306e\u63a8\u5b9a\u5229\u76ca\u306f earners[] \u306e\u307f\u3002\u5f53\u65b9\u306e\u53ce\u76ca\u3068\u3057\u3066\u8a08\u4e0a\u3057\u306a\u3044\uff09", "earners": [], "chains": {"bsc": {"chain": "bsc", "head_block": 139440273, "window_blocks": 666, "window_sec": 300, "block_sec": 0.45, "scale_to_24h": 288.0, "lag_pool_count": 0, "pairs_seen": 0, "lag_pools": [], "swap_logs": 0, "swap_log_err

```

# ds_scout_bridged_lag_bsc_polygon 修正（swap_log_error）

## 変更前（成績表の実測）
- errors: 2 / opportunities: 8
- bsc: lag_pool_count 6、top_gap 6.69%（ETH）、swap_log_error true、swap_logs 0、candidate_txs 0、processed_txs 0、earners 0
- polygon: lag_pool_count 2、top_gap 26.02%（USDC.e on Balancer）、swap_log_error true、swap_logs 0、candidate_txs 0、earners 0

## 仮説
- 前版は Swap イベント（Uniswap V2 系 topic0 d78ad95f… と V3 系 c42079f9… の両方）をチェーン全体の eth_getLogs で取ろうとして、範囲超過か認証要求で失敗し、ずれているプールが見えても送信者を拾えていなかった。
- ずれているプールのアドレスだけを `address` にした eth_getLogs なら通るし、ログ件数も小さい。

## 直し方
1. lag_pools の `pair` アドレスを `address` にした eth_getLogs（topics=[[Swap V2, Swap V3]]）にする。
2. ブロック窓は実測のブロック間隔から WINDOW_SEC=300 秒に相当する数にする（最新 100 ブロックの timestamp 差から算出、失敗時は既定 bsc 0.75s / polygon 2.0s）。
3. 送信者の ERC-20 正味増減を coins.llama.fi の実価格（decimals 付き）で USD 換算し、tx.value の送付ネイティブと receipt の gasUsed×effectiveGasPrice を引いて est_profit_usd_24h を出す。
4. scout なので当方の est_net_usd は 0、earners[] のみ返す（earners[] の est_profit_usd_24h は 24 時間換算）。

## 期待と比べる指標
- swap_log_error: true×2 → false
- candidate_txs: 0/0 → 1 以上、processed_txs: 0/0 → 1 以上
- earners: 0 → ≥1（プラス相当が出るか）
- 次回の同一成績（errors / opportunities / swap_log_error / candidate_txs / processed_txs / earners）と、earners の est_profit_usd_24h を見る。

## 見張り
- polygon の USDC.e 26% のずれは DefiLlama 参照価格の遅れ（観測誤差）の可能性が高い。earners に「ずれで儲けた送信者」が出るか、プール価格そのものが古いのかを切り分ける。
- BSC ETH 6.7% のずれが一時的か定常的か。

