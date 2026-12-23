# polygon 0x9d0437c809f6b3c27713ac62385a470e85781baa（scout: ds_scout_dex_swap_polygon、2026-12-24 06:19 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 101.7434 ドル、平均ガス代 0.0206 ドル
- 速さ勝負：unknown
- 証拠の取引：0xaff77e00a4b8cbff113162384e417d5b176183a76ffe773758824e07bce0435f
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
