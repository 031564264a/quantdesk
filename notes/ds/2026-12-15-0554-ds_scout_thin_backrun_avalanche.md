# ds_scout_thin_backrun_avalanche（DeepSeek 作り手、2026-12-15 05:54 JST、new_scout）

## なぜ
avalanche の DEX プールで同一ブロック内に逆方向の Swap を打つバックラン稼ぎ手を探す。既存の thin_backrun scout は bsc・gnosis・l2・newchains・polygon・sonic・unichain にあり、avalanche は稼ぎ手の記録がまだ無いので先に調べる。

## まねる相手（根拠）
notes/sources/nomipoyo.md（thin-pool-backrun の型、試験中）＋ notes/earners/bsc-0x306cd1b6.md（同一ブロック・同一 PancakeSwap V2 プールで反対方向の Swap、0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc、confirmed）。scout なので調べるイベントは why に記載。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": -0.019175, "positive": 1, "errors": 0, "earners": [{"chain": "avalanche", "address": "0x6acaf7b412a2bbd85964cecd2f39ba8f7c995901", "contract": "0x5b9faf0fea95df4d4cb894ef920704daff656f3e", "method": "thin-pool backrun: \u540c\u4e00\u30d6\u30ed\u30c3\u30af\u5185\u3067\u540c\u30d7\u30fc\u30eb\u306b\u53cd\u5bfe\u65b9\u5411\u306e Swap\uff082 \u672c\u76ee\u306e\u9001\u4fe1\u8005\uff09", "count_24h": 702, "est_profit_usd_24h": 2.1685, "gas_usd_avg": 0.011422, "speed

```

# ds_scout_thin_backrun_avalanche（thin-pool-backrun 型、試験中）

## 仮説
Avalanche の DEX プール（Uniswap V2/V3 フォーク）で、大口の売買で価格が歪んだ直後に同じブロック・同じプールへ逆方向の Swap を打つ送信者がいる（thin-pool-backrun）。2 本目の Swap の送信者を稼ぎ手候補として記録できる。

## 測定方法
- research レーン（http://127.0.0.1:8545/research/avalanche）で 5 分ごとに直近 120 ブロック（約 4 分）の Swap ログ（V2 topic 0xd78ad95f…、V3 topic 0xc42079f9…）を取得（50 ブロックずつ分割）。
- (block, pool) でグルーピングし、logIndex 順に並べて方向（token0 を払ったか token1 を払ったか）が反転した隣接ペアを候補とする。別トランザクションであること（prev_tx != cur_tx）を条件。
- 2 本目の tx の from を送信者として集計。金額は token0()/token1() と decimals() を eth_call で取り、DefiLlama の avax 価格で USD 評価。利益 = out_usd − in_usd、ガス = gasUsed×effectiveGasPrice×AVAX 価格、純益 = 利益 − ガス。
- 観測ブロック範囲の timestamp 差から 24 時間換算の count_24h・est_profit_usd_24h を出す。

## 結論の見込み
Avalanche は Trader Joe など V2 フォークが中心で、バックラン実施者がいれば同一ブロック内の逆方向 Swap として観測できるはず。earners に出れば u_earner_verify が receipt で確かめ、confirmed になれば作り手がまねる根拠になる。

## 前後で比べる指標
- earners 件数（前 0 → 後 1 以上）
- candidates / swap_logs / errors
- est_profit_usd_24h の合計と speed_race=yes の割合
- notes/earners の avalanche 記録数（0→1+）と confirmed 数
