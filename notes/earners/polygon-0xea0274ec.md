# polygon 0xea0274ec76ce1470474573d02d6e1d7f3410a56d（scout: ds_scout_dex_swap_polygon、2026-12-22 04:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 19.4727 ドル、平均ガス代 0.0123 ドル
- 速さ勝負：unknown
- 証拠の取引：0x266c6ee8870dd6a54942fd9b2fbe87f8412db6f93e6295ee643c297e3d047ec2
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
