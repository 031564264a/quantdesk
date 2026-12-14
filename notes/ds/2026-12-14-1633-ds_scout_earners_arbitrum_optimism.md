# ds_scout_earners_arbitrum_optimism（DeepSeek 作り手、2026-12-14 16:33 JST、new_scout）

## なぜ
notes/earners の稼ぎ手は polygon・mantle・ethereum・avalanche に偏り、Arbitrum と Optimism は 0 件で、清算以外のエッジを探す漏斗（notes/problems.md P14）の穴になっている。research レーンで直近ブロックの ERC20 Transfer（topic0 0xddf252ad…）と receipt を読み、送信者視点の two-sided な純増×llama 実価格−実測ガスがプラスの (送信者, 呼び出し先, 関数) を繰り返し出している相手を notes/earners に残す。

## まねる相手（根拠）
調べるイベント：ERC20 Transfer（topic0 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef）を receipt から集計（two-sided のみ、片側入金は除外）。この scout の前例は notes/earners/polygon-0xafd2e429.md（本物と確認済み、呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07・selector 0xd9f0f7f5）と notes/earners/ethereum-0xaa8931c0.md（本物と確認済み。こちらは清算なので新規単位は作らない）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "chains": {"arbitrum": {"head": 533170802, "from_block": 533170795, "blocks_ok": 8, "blocks_fail": 0, "txs_seen": 31, "subjects": 18, "evaluated": 0, "factor_24h": 60.0, "extrapolated": true}, "optimism": {"head": 160817422, "from_block": 160817415, "blocks_ok": 8, "blocks_fail": 0, "txs_seen": 283, "subjects": 26, "evaluated": 0, "factor_24h": 60.0, "extrapolated": true}}, "sec": 12.2, "note": "Arbitrum\u30fbOpt

```

# ds_scout_earners_arbitrum_optimism（scout）2026-12-14 16:45 JST

## 仮説
notes/earners の稼ぎ手は polygon・mantle・ethereum・avalanche に偏り、Arbitrum と Optimism は 0 件。
清算以外のエッジを探す漏斗（notes/problems.md P14）でこの 2 チェーンが穴になっている。
同じ (送信者, 呼び出し先, 関数) が two-sided で繰り返し利益を出しているなら、それはまねできる手口。
（清算の LiquidationCall は新しい単位を作らない方針なので、ここでは selector を問わず two-sided の実額で見る）

## 測り方
- research レーンの Arbitrum・Optimism。10 分ごとに直近 8 ブロックの tx を (from, to, selector) で数える（累積・上位 1500 件に剪定）。
- 上位 5 主体 × 最大 12 receipt。ERC20 Transfer の出入りを送信者視点で合計し、coins.llama.fi の price/decimals（confidence < 0.9 は捨てる）で USD 化。
- 実測ガス＝gasUsed×effectiveGasPrice×ETH 実価格（coingecko:ethereum）を引く。
- two-sided（出した Token と受け取った Token の両方がある）だけを利益として数える。片側だけの入金（one_sided）は捨てる（u_earner_verify と同じ基準）。
- 1 取引の受取 2,000 ドル超は除く（大口は小口のエッジではない、P14）。
- 24h は観測窓からの外挿（factor 上限 60 倍、extrapolated=true）。est_net_usd は実測分だけを積む。

## 期待・悪化の印
- 良い：earners に est_profit_usd_24h > 0 が 1 人以上出て、u_earner_verify が plausible にする（次の作り手の根拠になる）。
- 悪い：errors が 1 時間で 30 超（research レーン容量切れ）／unpriced_txs が評価の 5 割超。

## 前後で比べる数字
| 指標 | 前（16:20） | 後 |
|---|---|---|
| notes/earners の Arbitrum・Optimism の件数 | 0 | ? |
| plausible のうち清算以外の数 | 0 | ? |
| 1 step の所要秒 | - | ?（60 秒以内） |
| errors（1 時間） | - | ? |

## 注意
- 既存の ds_scout_earners_avalanche・ds_scout_polygon_earners と同じ「receipt 実額」方式だが、対象チェーンが重ならない（avalanche・polygon は既存、arbitrum・optimism は今回が初）。
- 止めた単位（ds_scout_dex_swap_*）の WETH/USDC だけを足す数え方は使わない（全トークン・confidence 0.9 以上）。

