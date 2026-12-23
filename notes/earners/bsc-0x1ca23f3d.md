# bsc 0x1ca23f3d79633293ec6e5807c3f2f6c58e1d5f23（scout: ds_scout_dex_swap_bnb、2026-12-23 15:34 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xac4c6e212a361c968f1725b4d055b47e63f80b75）
- 直近24時間：1 回、推定利益 1502.5485 ドル、平均ガス代 0.010065 ドル
- 速さ勝負：unknown
- 証拠の取引：0xcdaeae691318cf47923a5c9e0abbfcedc8c6793a8f8682dfd944e336814391d4
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
