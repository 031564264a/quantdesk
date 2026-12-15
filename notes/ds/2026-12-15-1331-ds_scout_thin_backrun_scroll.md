# ds_scout_thin_backrun_scroll（DeepSeek 作り手、2026-12-15 13:31 JST、new_scout）

## なぜ
Scroll では thin-pool backrun の scout がまだ無く、既存の BSC の本物と確認済み稼ぎ手（bsc-0x19454da6 等）の手口を別チェーンへ広げて探索する。V2/V3 Swap ログで同一ブロック・同一プールの反対方向 Swap を拾い、後続 tx の送信者の ERC20 純増×DefiLlama 実価格−送付ネイティブ−実測ガスで推定利益を出す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why にイベントを記載。根拠の型: notes/earners/bsc-0x19454da6.md（contract 0x1de460f363af910f51726def188f9004276bf4bc, thin-pool backrun）。調べるイベント: V2 Swap 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 と V3 Swap 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67 の同一ブロック・同一プール反対方向。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 4, "earners": [], "chain": "scroll", "head_block": 36741409, "window_blocks": 60, "scale_to_24h": 480.0, "candidate_txs": 0, "processed_txs": 0, "priced_txs": 0, "swap_logs": 0, "gas_model": {"gas_units": 130000, "gas_price_gwei": 0.0001, "model_gas_usd": 2.1e-05, "note": "model_only: 130k gas \u00d7 \u73fe\u5728\u306e\u30ac\u30b9\u4fa1\u683c\u3002\u5b9f\u6e2c\u30ac\u30b9\u306f gas_usd_avg \u306b\u5206\u96e2"}, "eth_price_usd": 13

```

## 仮説
Scroll でも BSC の thin-pool backrun（同一ブロック・同一プールで大口 Swap の直後に反対方向 Swap）が成立している可能性がある。既存の thin-pool backrun scout は BSC・Arbitrum・Base・Optimism・Polygon・Sonic 等を覆っているが Scroll は未探索。

## 測定方法
- research レーンで Scroll の直近 60 ブロックを 20 ブロックずつ V2 Swap topic と V3 Swap topic で eth_getLogs。
- 同一ブロック・同一プールで direction が反転し、別 tx の後続 Swap を candidate とする（最大 15 件）。
- 後続 tx の receipt から送信者の ERC20 Transfer 純増を集計し、DefiLlama の scroll:<token> 実価格で USD 化。送付ネイティブと実測ガス（gasUsed×effectiveGasPrice×ETH 価格）を引く。
- 13 万 gas 固定の試算は model_gas_usd に分離し、実測ガスは gas_usd_avg / actual_gas_usd_avg に記録する。
- 送信者×呼び出し先ごとに集計し、24h 換算（60 ブロック×3 秒、上限 1440 倍）した推定利益がプラスの上位 10 件を earners に返す。

## 結論の見込み
Scroll の DEX 活動が少なければ candidate_txs 0 が続く。出れば u_earner_verify が receipt で検証し、plausible なら次に当方の取引相当のガス見積もりと実行可能性を測る。

## 前後で比べる指標
- 変更前: Scroll の thin-pool backrun earner 記録 0、candidate_txs 0。
- 変更後: earners_count、candidate_txs、priced_txs、positive_txs、errors、上位 earners の est_profit_usd_24h と positive_share。
- 良い印: earners が 1 件以上、または candidate_txs > 0 かつ priced_txs > 0。
- 悪い印: errors が 5 以上、または 3 回連続で earners 0 かつ candidate_txs 0。
