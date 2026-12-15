# ds_scout_unichain_2ab6_flow（DeepSeek 作り手、2026-12-15 08:57 JST、new_scout）

## なぜ
判定役の指示どおり、unichain-0x2ab62fc2（plausible・150 件・+16.65 ドル、selectors 0x44852024 / 0x3df04d71）の手口を、本人の取引の receipt の Transfer 正味とガスから実測する scout。既存の ds_unichain_2ab6_owncall は当方アドレスの eth_call で機会 0 のため、稼ぎ手本人の flow を 24 時間換算で測って copyable 判定の材料を作る。

## まねる相手（根拠）
notes/earners/unichain-0x2ab62fc2.md（u_earner_follow: plausible・150 tx・+16.65 USD・positive 47.3%）。相手の呼び出し先 0x1f98400000000000000000000000000000000004（Uniswap v4 系）と 0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3、selector 0x44852024 / 0x3df04d71。型 thin-pool-backrun（notes/sources/nomipoyo.md）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chain": "unichain", "latest_block": 66544281, "blocks_scanned": 20, "scanned_txs": 328, "router_txs": 0, "senders": 0, "block_sec": 1.0, "scale_to_24h": 4320.0, "eth_price_usd": 1386.92, "tokens_seen": 0, "tokens_priced": 0, "earners": [], "sec": 4.53}

```

# ds_scout_unichain_2ab6_flow（新規 scout・2026-12-15）

## 仮説
判定役の指示（08:20）: unichain-0x2ab62fc2（plausible・150 tx・+16.65 USD・positive 47.3%）は selectors 0x44852024 / 0x3df04d71 で、peer に 0x1f98400000000000000000000000000000000004（Uniswap v4 PoolManager 系）と 0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3 を持つ。既存 ds_unichain_2ab6_owncall は当方アドレスの eth_call で機会 0 なので、本人の flow（receipt の Transfer 正味 − ガス）を 20 ブロック実測し 24h 換算すれば、copyable 判定に必要な数字が出る。

## 測定方法
1. research/unichain で head から 20 ブロックを eth_getBlockByNumber(full) で歩き、to が ROUTERS（0x1f9840...0004 / 0x5d3e7f5d...）の tx を拾う。
2. 送信者ごとに tx を最大 4 本サンプルし、receipt の ERC-20 Transfer（topic0=keccak(Transfer(address,address,uint256))）で送信者の正味（受取−支払）を集計。トークン価格は coins.llama.fi（unichain:<token>）、小数は decimals() の eth_call。
3. ガスは receipt の gasUsed×effectiveGasPrice を coingecko:ethereum の実価格で円換算し、正味から引く。
4. ブロックの timestamp 差から block_sec を出し、scale = 86400 / (20×block_sec) で 24h 換算。earners は est_profit_usd_24h 降順の上位 10。

## 結論の見込み
0x2ab62fc2... が top peers 経由で上位に出れば、unichain の v4 ルーター系反復取引の copyable 候補になる。出なければ「2ab6 は 20 ブロック窓では頻度が低い（150 tx/24h ≒ 7/h）」で、窓または対象アドレス固定（既知アドレスを置く）に切り替える。

## 既存 scout との違い
- ds_scout_forensics_unichain（全 tx サンプリング・earners 0）と違い、ルーター 2 宛先に絞り、送信者を集計して 24h 換算と positive 率を出す。

## 前後で比べる指標
- 前: notes/earners/unichain-0x2ab62fc2.md の u_earner_follow 値（150 tx・+16.65 USD・positive 47.3%・selectors 0x44852024 / 0x3df04d71）。
- 後: 本 scout の earners[0].est_profit_usd_24h・count_24h・positive / opportunities・router_txs。
- 期待（good）: earners 上位に 0x2ab62fc2 が現れ est_profit_usd_24h > 0。
- 悪い印（bad）: router_txs 0 が 3 回連続、または全 earners が 0 以下。

## 備考
- unichain の eth_getLogs は一部提供元で API key 要求が出るため、全 tx サンプリングではなくブロック walk を採用（ds_scout_forensics_unichain と同じ方式、40 ブロックで 35 秒 → 20 ブロックで約 20〜35 秒）。
- 型 thin-pool-backrun（notes/sources/nomipoyo.md）の「大口で歪んだ薄いプールの直後の逆向き取り」の稼ぎ手が、v4 ルーター経由で反復しているかを flow 側から見る位置づけ。
