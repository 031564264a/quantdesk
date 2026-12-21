# polygon 0x4fa0f575d25729d3e9903198929bb80651d4658f（scout: ds_scout_dex_swap_polygon、2026-12-21 10:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 23.9355 ドル、平均ガス代 0.0121 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc0f2edd05aa9e65f0c1a789fe172ef8ac59ffabc278cd909e093e8740c0e97a5
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
