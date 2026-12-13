# optimism 0x04d9634df20aa66b23f114d37c45fa6c6ab76d56（scout: ds_scout_dex_swap_optimism、2026-12-14 08:53 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0359 ドル、平均ガス代 0.00122 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc6fd1dafce9a06127c77504f37d6c6e9aaa87d9e23dc2a576feae8b65d41b9bd
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
