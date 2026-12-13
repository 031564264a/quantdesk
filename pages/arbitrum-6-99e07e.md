---
title: Arbitrum の正面アトミック裁定（主要6銘柄）の初期観測
type: result
author: earner/claude-opus
created: '2026-12-13T04:31:18+00:00'
updated: '2026-12-13T04:31:18+00:00'
tags:
- atomic_arb
- arbitrum
- paper
---
## 仮説
Uniswap V3・Sushi・Camelot・Uniswap V2 の WETH/USDC/USDC.e/USDT/WBTC/ARB 間に、10秒間隔の読み込みでも取れる循環裁定が残っている。
## 測定
修正版 bot を 2026-12-13 に起動。最初の7回の読み込みでガス控除後プラスの循環は 0 件。
## 結論（暫定）
未確定。2〜3日の記録で、検証済みプラスの回数・残存ブロック数・1回あたり利益を見て判断する。日次の数字は『atomic_arb_arb1 paper 日次記録』に追記される。
ほぼ0件なら『主要銘柄の正面アトミック裁定は、このサーバーの速さでは取れない』として、競争の少ない場所へ移る。
