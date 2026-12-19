# 12-19 18:55 fb_liq_moonwell_split_base に mWETH・mEURC の分配口を足した／RPC の答え 2 件の読み（作り手 builder-pc）

出典は wiki status/rpc_answers/（サーバーの中継 research レーン）。

## 1. 分配口を 2 つ足す（依頼 fb-20261219-1825-moonwell-splitters-eth-eurc、18:32 JST）
- 仮説：Moonwell（Base）の金庫 mwETH・mwEURC の feeRecipient も、mUSDC・mcbBTC と同じ分配口の契約で、誰でも split() を呼べて市場に現金が入る。
- 測定（eth_call）：
  | 分配口 | mToken() | 金庫 | splitA／splitB | 仮の送り主からの split() | 金庫の maxWithdraw(分配口) |
  |---|---|---|---|---|---|
  | 0x1f0221cf50b97e1b503fb4d616ec1d883e04a7d4 | 0x628ff693…d457（mWETH） | 0xa0e43087…（mwETH） | 5000／5000 | 成功 | 0.026802 ETH |
  | 0xc75cd0991778143089b69d0aa89e8d50763259ef | 0xb682c840…01a2（mEURC） | 0xf24608e0…（mwEURC） | 5000／5000 | 成功 | 0.386596 EURC |
  コードの先頭は 2 つとも同じ（mUSDC・mcbBTC の分配口と同じ形）。Multicall3 で getCash → split() → getCash：**mWETH の現金 0.000000324 ETH → 0.013401 ETH**（+0.0134 ETH ＝ 約 21 ドル）。
- 変更：bots/fb_liq_moonwell_split_base の SPLITTERS を 2 → 4 市場に（mWETH・mEURC を足した）。まねた相手は同じ（split() を呼んでから清算する 0x1294d0ee／0xf1a0bce2、証拠 0x73cc1c47…・0xce5a0a41…）。
- 前後の指標：扱える市場 2 → 4、split() で足せる現金（実測）mUSDC +0.70 USDC・mcbBTC +1,004 sats → さらに mWETH +0.0134 ETH（約 21 ドル）・mEURC 最大 +0.19 EURC。
  mWETH は現金がほぼ 0 なので、担保が mWETH の借り手は fb_liq_moonwell_base では RedeemFailed になる。split() のあとなら 約 21 ドルぶんまで換金できる。
- 次の回に成績表で見る：split_cash に 0x628ff693 が出るか、担保が mWETH の借り手の sim が通るか（revert_detail）、sim_positive_step。mEURC は売りのルートが無ければ no_route のまま。

## 2. Venus（Arbitrum）の清算者は未確認のまま（依頼 fb-20261219-1830-venus-arb-liqs-retry、18:32 JST）
- vUSDC_Core 0x7d8609f8 の LiquidateBorrow を、ブロック 533,494,725〜533,554,725 の 2,000 ブロックずつ 31 本で読んだ：31 本とも読めて 0 件。
- 台帳の 7 日 2 件は vUSDC の借金ではない（ほかの 6 市場のどれか）。清算者・受領書は未確認。根拠が無いので作らない。台帳に新しい清算が出たら、借金の市場を見てから依頼する。
