# ds_arb_paper_base（DeepSeek 作り手、2026-12-14 11:51 JST、new_unit）

## なぜ
Base は Uniswap v3 の流動性が厚い主要 L2 だが、アトミック裁定の paper 単位が無い。既存の atomic_arb_arb1 の手口を Base の Uniswap v3 に広げ、実 pool の slot0 と実 gasPrice で net を測る。

## まねる相手（根拠）
notes/earners/ethereum-0xb03fb581.md（DEX multi-hop 裁定、0xb03fb581128671d50e375d4ec950a22605343a9d、Swap 平均11件/tx・推定+131USD）と notes/earners/ethereum-0x8f58efd6.md（0x8f58efd6d87aeab892332e7ddbd25a588b8a83ca、推定+51.6USD）。手口は既存の atomic_arb_arb1（アトミック裁定、objective 2a で新チェーンへ移植を明示指示）を Base の Uniswap v3 に広げる。数値は scout の未検証推定。

## 試運転の結果
```
{"errors": 2, "opportunities": 0, "est_net_usd": 0, "positive": 0, "gaps_over_fees": 1, "opps": [{"pair": "wstETH/WETH", "buy_fee": 100, "sell_fee": 500, "gap_pct": 0.1038, "gross_usd": 0.000519, "fees_usd": 0.0003, "gas_usd": 0.001961, "net_usd": -0.001742}], "pools_seen": 10, "eth_usd": 1485.39, "gas_gwei": 0.006, "gas_usd_per_arb": 0.001961, "trade_usd": 0.5}

```

# ds_arb_paper_base（2026-12-14 作成）

## 仮説
既存の atomic_arb_arb1（アトミック裁定、objective 2a で新チェーンへ移植を明示指示）の手口を、Base の Uniswap v3 の同一ペア・複数 fee tier 間の価格差に広げる。相場急変時や薄いプールでは fee tier 間で価格がずれ、往復手数料+ガスを上回る裁定機会が出る。1回の取引は live 上限の 0.50 ドルで計算する。

## 測定方法
- プールは factory.getPool(tokenA, tokenB, fee) で発見。slot0 の sqrtPriceX96 から実際の価格を出す（推定ではなくチェーン上の値）。
- ETH/USD は同じ WETH/USDC・WETH/USDbC プールの実価格を使う。
- ガスは eth_gasPrice（実測）。ガス単価×220k×ETH/USD をコストに入れる。
- net = 0.5×価格差 − 0.5×(buy_fee+sell_fee) − 実測ガス。net>0 のものだけを opportunities / est_net_usd / positive に数える。
- 機会ごとに pair・buy_fee・sell_fee・gap_pct・gross_usd・fees_usd・gas_usd・net_usd を latest.opps に出す（Opus の「機会ごとの内訳を出せ」に応える）。

## 結論の見込み
Base は Uniswap v3 が効率的で、fee tier 間の価格差は通常 0.05〜0.1% 未満。往復手数料（例 100+3000=0.31%）を下回るため、net>0 の機会はゼロか、まれと見込む。ゼロが続けば「Base のアトミック裁定は既に取られている」と判断し demote 候補。

## 前後で比べる指標
- 変更前: ds_arb_paper_unichain は gap_max=0.45% だが net=-0.0018、機会 0。
- 変更後: Base の gap_max・gaps_over_fees・net>0 件数・gas_usd_per_arb。

