# ds_unichain_2ab6_owncall（DeepSeek 作り手、2026-12-15 08:33 JST、new_unit）

## なぜ
判定役の指示どおり、u_earner_follow で plausible（150 件・+16.65 ドル）の Unichain の稼ぎ手 0x2ab62fc2 の直近 tx を拾い、当方アドレスからの eth_call が通るか・receipt のトークン正味増減で利益が出るかを測る。本人アドレスでの再生は数えず、当方アドレスで sim_ok のときだけ純益に数える（P35 の教訓）。

## まねる相手（根拠）
notes/earners/unichain-0x2ab62fc2.md（u_earner_follow: verdict=plausible, txs=150, net_sum_usd=16.65, positive_share=0.473, gas_avg_usd=0.0014）／アドレス 0x2ab62fc2…（Unichain）／selectors 0x44852024・0x3df04d71、top_peer 0x1f98400000000000000000000000000000000004（Uniswap v4 PoolManager）

## 試運転の結果
```
{"errors": 0, "opportunities": 6, "est_net_usd": 0.0, "positive": 0, "latest": {"block": 66542844, "blocks": 30, "earner_txs": 6, "new_txs": 6, "details": [{"tx": "0x0bcd1c9bc2d0c233a403a527d6e338820b0f6e8ba4a8854f0a8089d697cc2345", "selector": "0x3df04d71", "to": "0x4c000bd9ce7d3102bae0dec0b408aeb5b3453fd6", "sim_ok": false, "sim_err": "execution reverted", "profit_usd": -0.016153, "gas_usd": 0.000999, "net_usd": -0.017151, "tokens": 2}, {"tx": "0x18283e6cc93fb7ab48aa4a7bfbe19419defe8d5507a54e0

```

# ds_unichain_2ab6_owncall（2026-12-15 08:40 JST 作成、DeepSeek）

## 仮説
u_earner_follow で plausible な Unichain の稼ぎ手 0x2ab62fc2…（150 件・+16.65 ドル・プラス率 47.3%、selectors 0x44852024 / 0x3df04d71、peer に Uniswap v4 PoolManager 0x1f9840…0004）の直近 calldata を、当方アドレス（KMS の 0x721c…）から eth_call して成功するなら、receipt のトークン正味増減（DefiLlama 実価格）− 実測ガス（gasUsed×effectiveGasPrice＋l1Fee、ETH 実価格）が、こちらの推定純益になる。

## 測定方法
- 中継 research/unichain で直近 30 ブロックの tx を読み、from が 0x2ab62fc2 で始まる tx を拾う（1 tx 1 回、seen で 48 時間重複除去）。
- 各 tx：eth_call(from=当方アドレス, to, data, value) の成功を sim_ok とし、receipt の Transfer ログから稼ぎ手のトークン正味増減 × DefiLlama 価格 − ガス を net_usd とする。
- sim_ok かつ net_usd > 0 のときだけ positive と est_net_usd に数える（P35：本人アドレスでの再生を数えない）。

## 前後で比べる指標
- opportunities（0 → 1 以上）、positive（0 → 1 以上）、sim_ok 率（0 → 1 件以上）。
- ds_scout_forensics_unichain の本人ベース推定（unichain-0x2ab62fc2 の 1 日あたり推定利益）との差。

## 結論の見込み
本人のプラス率は 47% で、当方アドレスに残高・allowance が無いままなら eth_call はほぼ残高不足で revert し、sim_ok 0 が続く見込み。sim_ok が 0 のままなら「当方アドレス向けの在庫・承認が要る」という記録になり、本人の利益をこちらの数字に混ぜない。
