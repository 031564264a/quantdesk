# ds_unichain_2ab6_blockscan（DeepSeek 作り手、2026-12-15 08:56 JST、new_unit）

## なぜ
u_earner_follow で plausible の unichain 稼ぎ手 0x2ab62fc2（txs 150・net +16.65 USD・selectors 0x44852024/0x3df04d71）の手口を、既存 ds_unichain_2ab6_owncall の 30 ブロック窓では取りこぼすため 300 ブロック走査に広げ、当方 sim アドレスでの eth_call の成否（sim_ok）を測る単位を作る。判定役 08:20 の指示『unichain-0x2ab62fc2 の手口を根拠ノート・関数付きで測る』に沿う。

## まねる相手（根拠）
notes/earners/unichain-0x2ab62fc2.md（u_earner_follow: plausible・txs 150・priced 150・net_sum +16.65 USD・positive_share 0.473・gas_avg 0.0014・selectors 0x44852024 / 0x3df04d71・top_peers 0x1f98400000000000000000000000000000000004（Uniswap v4 PoolManager）・top_tokens 0x078d782b…（USDC）/0x15d0e0c5…）。稼ぎ手は to=0x2ab62fc2 自身のコントラクトを呼ぶ。

## 試運転の結果
```
{"chain": "unichain", "earner_prefix": "0x2ab62fc2", "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "blocks_scanned": 300, "block_from": 66543872, "block_to": 66544171, "earner_txs": 0, "sim_ok": 0, "sim_fail": 0, "earner_txs_total": 0, "native_price_usd": 1386.4938038999999, "selectors_tracked": ["0x44852024", "0x3df04d71"], "details": [], "sec": 40.66}

```

# ds_unichain_2ab6_blockscan（2026-12-15 09:00 JST）

## 仮説
- u_earner_follow で plausible の unichain 稼ぎ手 0x2ab62fc2（txs 150・net +16.65 USD・positive 47.3%・ガス平均 0.0014 USD・selectors 0x44852024 / 0x3df04d71・top_peers は Uniswap v4 PoolManager 0x1f98400000000000000000000000000000000004）は、当方の sim アドレス（0x…dead）で同じ calldata を eth_call しても通る見込みがある。
- 既存の ds_unichain_2ab6_owncall は 1 回 30 ブロックしか見ておらず（latest: blocks 30・earner_txs 0・new_txs 0）、unichain の約 1 秒/ブロックでは約 10 分に 1 件の稼ぎ手を 95% 取りこぼす。走査窓を 300 ブロック/回（INTERVAL_SEC=300）に広げて測る。
- 判定役 08:20 の指示「unichain-0x2ab62fc2 の手口を根拠ノート・関数付きで測る」に沿う新規 1 本。型は thin-pool-backrun（試験中枠）。

## 測定方法
- 中継 paper/unichain を 300 ブロック/回走査（X-QD-Caller: ds_unichain_2ab6_blockscan）。
- to が 0x2ab62fc2 で始まる tx を候補にし、selector（0x44852024 / 0x3df04d71）を記録。
- 同じ calldata・value・gas を from=0x…dead で eth_call（value>0 は value=0 でも再試行）。result が返れば sim_ok。
- receipt から本人の USDC（0x078d782b…、6 桁）正味増減と実測ガス（effectiveGasPrice×gasUsed×unichain の native 価格）を計算する。これは本人の実 tx の参考値であり、当方の利益とは呼ばない（P35 の教訓）。
- opportunities = 観測した稼ぎ手 tx の数。est_net_usd と positive は sim_ok のときだけ集計（本人 USDC 正味増減 − 実測ガス）。

## 前後で比べる指標
- earner_txs / 走査ブロック：前 0/30（ds_unichain_2ab6_owncall）→ 後（この単位、300 ブロック/回）。
- sim_ok 件数：前 0（記録なし）→ 14 日で 1 以上（1A の条件）。

## 結論の見込み
- sim_ok が 1 件出れば 1A（当方アドレスの eth_call で 1 回でもプラス）の確認に進める。
- sim_ok 0 のままなら details の revert 理由で「当方アドレスの残高不足」か「状態依存（ブロック状態を再現できない）」かを分け、前者なら当方アドレスに小口資金を置く提案を、後者ならこの手口を no_edge として閉じる。

