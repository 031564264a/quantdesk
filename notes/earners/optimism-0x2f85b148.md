# optimism 0x2f85b148dd7ad84534bf3ccc8187b66dfc50d1e3（scout: ds_scout_dex_swap_optimism、2026-12-22 09:15 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.589 ドル、平均ガス代 0.001836 ドル
- 速さ勝負：unknown
- 証拠の取引：0x866095a5a40aa43a67c8953bb392fa203f382f2cf2a048159536a84f0c294199, 0x3c9d5b67bf6da10fe060bd1c614a61ac0882be1e74bba3fcf660c46e7d72bf8c, 0xe6e241083aac4474213e1f7c9ff63bf5f6b25d10843b47d4b60c781a69d7caf5
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
