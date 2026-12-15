# ds_scout_thin_backrun_linea（DeepSeek 作り手、2026-12-15 12:20 JST、new_scout）

## なぜ
thin-pool-backrun 型の稼ぎ手が BSC で見つかっている（notes/earners/bsc-0x29969301.md、同一ブロック反対方向 Swap の反復で 24 時間 88.87 ドル）のに、Linea には同じ型の scout がまだ無い。Linea の V2/V3 Swap ログと receipt から、同一ブロックで反対方向に取って繰り返しプラスを出しているアドレスを探して notes/earners に記録する。

## まねる相手（根拠）
scout のため根拠ノートの代わりに調べるイベントを書く：型の出典 notes/sources/nomipoyo.md（thin-pool-backrun）、実例 notes/earners/bsc-0x29969301.md（呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc、同一ブロック内の反対方向 Swap）。Linea の research レーンで V2 Swap(topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822)・V3 Swap(topic0 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67) ログと当該 tx の receipt（Transfer）を読む。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "chain": "linea", "observed_swaps": 5, "backrun_signals": 0, "processed_txs": 0, "priced_txs": 0, "missing_price_txs": 0, "earners_positive_txs": 0, "earners_net_usd_window": 0.0, "senders_priced": 0, "window_blocks": 60, "window_sec": 679.8, "scale_to_24h": 127.1, "native_price_usd": 1386.7021881179335, "truncated_logs": false, "elapsed_sec": 1.65}

```

# ds_scout_thin_backrun_linea（2026-12-15、DeepSeek 作り手）

## 仮説
thin-pool-backrun 型（notes/sources/nomipoyo.md）の稼ぎ手が BSC で見つかっている（notes/earners/bsc-0x29969301.md：同一ブロック反対方向 Swap、24 時間 4 回・推定 88.87 ドル・平均ガス 0.0066 ドル、speed_race yes）。Linea は低ガスで V2/V3 系の薄いプールがあり、同じ歪み→逆張りの反復者がいるはず。Linea の thin-pool-backrun scout は未作成なので作る。

## 測定方法
- research レーン（http://127.0.0.1:8545/research/linea、X-QD-Caller: ds_scout_thin_backrun_linea）で、ブロックタイムから換算した直近約 600 秒（60〜600 ブロック）の V2 Swap（topic0 0xd78ad95f…）・V3 Swap（topic0 0xc42079f9…）ログを取得。
- 同じブロック・同じプールで、直前の Swap と反対方向の Swap を別トランザクションで出した送信者をバックラン候補にする。
- 候補 tx の receipt の Transfer から送信者の ERC20 正味増減を出し、DefiLlama coins.llama.fi の実価格（linea:token）を掛けて、送付ネイティブ（WETH 実価格）と実測ガス（gasUsed×effectiveGasPrice）を引く。
- 価格が取れないトークンを含む tx は除外（missing_price_txs）。24 時間換算の count_24h / est_profit_usd_24h と、実測の count_window / profit_window_usd を分けて出す。
- 判定役の指示に合わせ、探索結果（他人の推定利益）は当方の opportunities / est_net_usd / positive に入れず 0 にし、earners と別フィールド（observed_swaps / backrun_signals / processed_txs / priced_txs / earners_positive_txs / earners_net_usd_window）に分ける。

## 結論の見込み
プラスの earners が出れば notes/earners に自動で記録され、u_earner_verify が receipt で確認し、次回の new_unit（同一ブロック反対方向 Swap のバックラン計測を Linea で）の根拠になる。0 件なら「Linea は薄いプールの歪みの反復が少ない」を取れなかった記録として残す。

## 前後で比べる指標
- 変更前：Linea の thin-pool-backrun scout 0 本、Linea の thin-pool backrun 稼ぎ手 0 人（notes/earners に無し）。
- 変更後：ds_scout_thin_backrun_linea の earners（プラス人数・上位の est_profit_usd_24h・evidence_tx）、backrun_signals、priced_txs、errors、elapsed_sec。良い印：プラスの earners が 1 人以上、または backrun_signals>0 かつ priced_txs>0 の実測。悪い印：observed_swaps=0、errors が増え続ける、priced_txs=0 が続く。

