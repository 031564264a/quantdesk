# optimism 0xf62b10b2a9c717f4a1e8a327d4494cf972aaa156（scout: ds_scout_dex_swap_optimism、2026-12-14 08:32 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.0003 ドル、平均ガス代 0.000282 ドル
- 速さ勝負：unknown
- 証拠の取引：0x17dd07f26be4984cc011ccf10e5329dd7fb1b4d4c05faf022cd5f4b43a5107b9
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
