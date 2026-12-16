# polygon 0x443373fc75968b070511f8e800552e7b082a3496（scout: ds_scout_dex_swap_polygon、2026-12-16 14:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 13.0857 ドル、平均ガス代 0.0217 ドル
- 速さ勝負：unknown
- 証拠の取引：0xbe046323f16150f9b052c9f7611639f4edb9aa3efde7a2200b588f0786d2a7ad
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
