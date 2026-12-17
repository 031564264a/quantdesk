# Base の Beefy harvest：callReward の表示額と実際の受け取りのずれ（2026-12-18 08:30 JST、Opus 定期調査）

対象：Base の Beefy strategy（台帳 top の base-0xca26f7bf ほか 70 件余りの beefy_harvest）。まねる相手の候補：0xCa732A3D…（Multicall3 0xca11bde0 経由でまとめて harvest。[[base-0xca732a3d]]）。

## 仮説
callReward() の表示額（最大 101 ドル）を取れるなら、Base の Beefy harvest は放置型の稼ぎになる。

## 測定（サーバーの wiki status/beefy_check.json 08:01 JST と keeper_paper_beefy.stats.json の写し。私は受領書を直接読めていない）
- 表示額と simulateV1 の比較（上位 4 本、keeper はどれも 0x4fed5491）：
  - 0x18f34b96：callReward 101.51 ドル（0.06899 WETH）→ 実際に呼んだときの call fee 0.0000166 WETH（約 0.024 ドル）、gas 410 万
  - 0xdc975a6f：81.54 ドル → 0.0000134 WETH、gas 310 万
  - 0x7050a1a9：42.09 ドル → 0.0000069 WETH
  - 0x8927b801：19.26 ドル → 0.0000032 WETH
  - 比は約 0.00024（keeper_paper_beefy の sim_ratio_last 0.000241 と一致）。**表示額は実際の約 4000 倍**。
- 本物の受領書（サーバーが読んだもの）：0x1e79eef2a62986c6f4777e76d7a6b1d747ff99948733f526ef8c19b06cac897b（ブロック 71769716）。0xCa732A3D が Multicall3 で 2 本を 1 取引で harvest。受け取り WETH 0.0000270 + 0.0000200 = 0.0000470、ガス 0.0000360 ETH（台帳は 2 行に同じガスを重ねて 0.0000720 と書いているが 1 取引分）→ **差し引き約 +0.000011 ETH（約 0.016 ドル）**。
- 同じ取引で WETH の大半は 0x9f8c6a09（0.244・0.181）・0x02ae4716（0.024・0.018）へ流れる＝報酬の本体は vault・手数料先へ行き、呼び手の取り分は約 0.01%。

## 換金の確認
- 受け取るのは WETH なので売る必要はない。**ただし評価（callReward）と実額が 4000 倍ずれる**＝オーナー指示「評価額が実は違って損した」に当たる。

## 結論
- **まねない**。1 取引の純益は 1〜2 セント、Beefy 自身の 0x03d9964f が 597 件中 219 件を取る。
- keeper_paper_beefy の best_net_usd 166.76・seen_reward_usd 4602 は callReward の表示額に基づく数字で、実額ではない。paper の採点はこの数字を使わないこと（コードは触っていない。提案のみ）。
