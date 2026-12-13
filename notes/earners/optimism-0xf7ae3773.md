# optimism 0xf7ae37734b9d5848b285f5308675ef00508aba61（scout: ds_scout_dex_swap_optimism、2026-12-14 08:31 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0001 ドル、平均ガス代 0.00019 ドル
- 速さ勝負：unknown
- 証拠の取引：0x160680b919c8a16887f975a6fc05cb47dc460ef51ee90069168d8181d1c42911
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
