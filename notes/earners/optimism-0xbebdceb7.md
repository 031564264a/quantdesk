# optimism 0xbebdceb7a9f4a5233815a441e1d0fc5dc3540987（scout: ds_scout_dex_swap_optimism、2026-12-14 08:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0002 ドル、平均ガス代 9e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xe1cf98d637a517ef659cff58ce779f13f180ed53e11da0d618a656cc18e1dd99
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
