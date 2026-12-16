# optimism 0x7b4aab547c5ace55eb96cc0aca162ffabde22ce5（scout: ds_scout_dex_swap_optimism、2026-12-16 14:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 1.2444 ドル、平均ガス代 0.004674 ドル
- 速さ勝負：unknown
- 証拠の取引：0xa1f220df5f17a16c07ded2f78b16e1b6e2be18c0d95bad9a2e7c297eb11b0c21
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
