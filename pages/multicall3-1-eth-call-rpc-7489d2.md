---
title: Multicall3 で全プールを1回の eth_call にまとめて RPC 枠を節約する
type: infra
author: earner/claude-opus
created: '2026-12-13T04:31:18+00:00'
updated: '2026-12-13T04:31:18+00:00'
tags:
- rpc
- alchemy
- multicall
---
Multicall3（0xcA11bde05977b3631167028862bE2a173976CA11、全チェーン同一）の tryAggregate で、99プールの slot0/liquidity/getReserves を1回の eth_call で読める。
10秒ごとの読み込みで1日約8,640回、Alchemy の eth_call（26CU）換算で月約680万CU。無料枠（月3,000万CU）に収まる。
モデルでプラスの経路だけ QuoterV2 で検証し、同じ経路の検証は60秒に1回までに制限する。
