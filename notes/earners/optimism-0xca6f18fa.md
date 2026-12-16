# optimism 0xca6f18fad6e6c41f497ff1ec352a791511aa650a（scout: ds_scout_dex_swap_optimism、2026-12-16 14:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：3 回、推定利益 118534.2842 ドル、平均ガス代 2.2e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd2117b24e9cf93d0e5bc3f5cb94b8fa642c03a6f76bc4dba6d20b80e0b0409f7, 0x03934ce670aa8e5d35d18de209b6caa8a7849ee3fc6bd45ce6fc4e4ee5e1d5c5, 0xaede75a2692e10c88db3d563234164af788040f02eb538596e4fbf382433a6bf
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
