# optimism 0x6dd356c7d90a17f26798d4b3219286c76156cd93（scout: ds_scout_dex_swap_optimism、2026-12-14 08:34 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0002 ドル、平均ガス代 9.3e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xcc5744494efaab8a21590c9e33c0c7c06ac665decf5417689c5c0b36407be3d7
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
