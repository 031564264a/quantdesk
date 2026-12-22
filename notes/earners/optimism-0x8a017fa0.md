# optimism 0x8a017fa09887e59140db7aa29e2a362881cb0d61（scout: ds_scout_dex_swap_optimism、2026-12-23 03:15 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 636.5203 ドル、平均ガス代 0.001903 ドル
- 速さ勝負：unknown
- 証拠の取引：0x59d351cc3758db1d775989fc6161b559c18fa6c86e362a7075de96ebd110967d
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
