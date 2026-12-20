# polygon 0xc184816cdaa4a9cf8fe51ae697619166a6caed4f（scout: ds_scout_dex_swap_polygon、2026-12-21 08:30 JST 更新）

- 手口：Uniswap v3 型のスワップ循環。同一 tx で 2 回以上スワップし、tx 前後の WMATIC/WETH/USDC/USDT 純増（実 Transfer 集計）− 実測ガスがプラスの送信者（アトミック裁定/MEV）（呼び出し先 None）
- 直近24時間：1 回、推定利益 656.4013 ドル、平均ガス代 0.6365 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf1a87ec8bc47f165ab0673c75b012e62e01ddd9900ba2aa59e5f688a1ea9ac29
- 出典：scout 単位 ds_scout_dex_swap_polygon の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
