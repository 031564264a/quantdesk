# optimism 0x2f85b148dd7ad84534bf3ccc8187b66dfc50d1e3（scout: ds_scout_dex_swap_optimism、2026-12-21 09:15 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.5586 ドル、平均ガス代 0.002005 ドル
- 速さ勝負：unknown
- 証拠の取引：0xe277aeb081d6cb4ce8097e734262afa39dfe2360dc77d1dd798b9a352d5314ff, 0x616aaa1ba32dd3d1f160c5938236b15e793f700c465267d3b77018935be53f44
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
