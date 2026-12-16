# optimism 0x2f85b148dd7ad84534bf3ccc8187b66dfc50d1e3（scout: ds_scout_dex_swap_optimism、2026-12-16 14:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.2928 ドル、平均ガス代 0.001538 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0f029fde51b1cda5c15e89773b39f999eac434655b3fef2f4368ae0927d93b6d, 0x0900708ece2ae77d03b226b5aaef75e2c283635202e340139358be1c053b53fb, 0xbacfe6ddb16f8d75a9b528ded96fcd4f9bea809383b00e2d93930ef8d11d235c
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
