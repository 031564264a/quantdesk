# bsc 0x7ce1db7aaf6dc447a8bbcc97593f424333615499（scout: ds_scout_dex_swap_bnb、2026-12-26 00:08 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x5994814f2c4040b863a0125a45de152a8c2a4dec）
- 直近24時間：1 回、推定利益 10.0056 ドル、平均ガス代 0.018534 ドル
- 速さ勝負：unknown
- 証拠の取引：0x04f031a475ca50ccba4eebf834afd5e05c1ec0a7b536dfbd91fbc783f2caa255
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
