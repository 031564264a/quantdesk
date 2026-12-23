# optimism 0x0aa1bc58cbeb58e326927235e6bebd3372b88dcd（scout: ds_scout_dex_swap_optimism、2026-12-24 06:19 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 47.4589 ドル、平均ガス代 8.6e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xa51f83e8d12474ed655ceb2260d179234313dce873f639354ff3e2e796b5544d
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
