# bsc 0xb6ff6531094d36c0f5b79d85836f2805993c1653（scout: ds_scout_dex_swap_bnb、2026-12-25 10:05 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xeba924781c18e46b2a7dc14c41c18a9ce9f32512）
- 直近24時間：1 回、推定利益 30.0854 ドル、平均ガス代 0.022939 ドル
- 速さ勝負：unknown
- 証拠の取引：0x057594ed3d9081424f1712e1f6df79ff6b471c20d942ad1af724c41c62e394d4
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
