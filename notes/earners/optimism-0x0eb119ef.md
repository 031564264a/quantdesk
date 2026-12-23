# optimism 0x0eb119ef72ba0c0d28812f81b3f258eea1df384a（scout: ds_scout_dex_swap_optimism、2026-12-24 06:19 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：3 回、推定利益 30.9206 ドル、平均ガス代 0.001854 ドル
- 速さ勝負：unknown
- 証拠の取引：0x651457812aa1736a9d57b62fb373f8e9579de46c96dfa1beb826d482ce3f29c3, 0x819c5f887e0535cb4d1a2b85f97a3b9c86ce9d01600466c75c41e376f3106a99, 0x1390d3ecf4af61217b2fab723ccf273c60a0e2629f010fbe5f3ac40852a3d701
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
