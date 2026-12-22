# bsc 0xa513db90420d6b12500fc67d7f9e9a30949d584a（scout: ds_scout_dex_swap_bnb、2026-12-22 20:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc）
- 直近24時間：1 回、推定利益 2.9782 ドル、平均ガス代 0.028305 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc2771f2ff48416ba4097031623cf0e1f793026c8bc59ec1e553262b38bff1510
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
