# optimism 0xf8f14c427485d26d2ec1b36edaeb171e36bd7ec3（scout: ds_scout_dex_swap_optimism、2026-12-14 08:34 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：5 回、推定利益 0.0002 ドル、平均ガス代 2.4e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xab7275bddcd15edba2da70801fb6b5726ed3b0a9658ce1cd478dda9ec4d6b9cf, 0xb116f7a5dd7b6341ebfbd6369c78475be2e7d7fb0451daddea0bbdce622b61ad, 0xf311d85710cabb1712f1e454c85ac283855e5b00e3dba5ab03743e78dbca8c55
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
