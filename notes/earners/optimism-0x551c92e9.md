# optimism 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d（scout: ds_scout_dex_swap_optimism、2026-12-14 08:13 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0 ドル、平均ガス代 8e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf5c0e3d98b3b635cf8494e3c7251cb1229d3f51ee815d0d431fd9a2ede3161a6
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
