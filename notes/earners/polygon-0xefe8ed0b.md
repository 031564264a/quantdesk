# polygon 0xefe8ed0bbe1c313f1264c9a6a82645c666292c4a（scout: ds_scout_dex_swap_polygon、2026-12-22 04:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 28.505 ドル、平均ガス代 0.0204 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4d96433d19a339dd8b8f226ed9eb59a4324f8534633bf9fc1055ae42cef69df9
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
