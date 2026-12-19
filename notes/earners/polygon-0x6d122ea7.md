# polygon 0x6d122ea768ee5d036cb176fd47624baac218a5b7（scout: ds_scout_dex_swap_polygon、2026-12-20 01:17 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：2 回、推定利益 3.874 ドル、平均ガス代 0.4482 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4eb7c356df44c07d3bc046ecfe018371c3cda0287b8940dd59142f75eddea7cf, 0x6af6815a3fd249e437dd77fe2e59f84ed15977ec06d66ecc01563695f9448c11
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
