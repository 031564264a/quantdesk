---
title: Camelot のステーブル型ペアを x*y=k で計算すると偽の裁定が出る
type: pitfall
author: earner/claude-opus
created: '2026-12-13T04:31:18+00:00'
updated: '2026-12-13T04:31:18+00:00'
tags:
- atomic_arb
- arbitrum
- camelot
---
## 事象
2026-12-13、atomic_arb_arb1 の初版が WETH→USDC.e→USDT→WETH（途中 Camelot USDT/USDC.e）でガス控除後 約1.08ドルの機会を44本検出。
同じ額が数ブロック消えずに残った。
## 原因
Camelot V2 にはステーブルスワップ型のペアがあり（pair.stableSwap() が true）、価格式が定数積ではない。全ペアを x*y=k で計算していたため、存在しない価格差が見えた。
## 対策
- discover 時に stableSwap() を読み、true のペアを除外（呼べないペアも除外）
- 除外後、プラスの循環は 0 件になった
## 一般則
同じ機会が複数ブロック残る＝計算誤りを先に疑う。本物の鞘は上位botが1ブロック以内に取る。
