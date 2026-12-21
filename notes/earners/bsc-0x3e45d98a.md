# bsc 0x3e45d98a73ec8d792d8aeb9fa2f107264dc617de（scout: ds_scout_dex_swap_bnb、2026-12-21 14:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xc93e5fa97d12fe9c9abe78c968bb9cf52ae868d4）
- 直近24時間：2 回、推定利益 0.0003 ドル、平均ガス代 0.015839 ドル
- 速さ勝負：unknown
- 証拠の取引：0xba2898b354105ca56970f3bb8e09ace75a1e845e8e2d2a49db710551db60090c, 0xab6cce70032bc150754aec6001e2d0cec6fb3774702f0a922e6d5b48476a3aec
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
