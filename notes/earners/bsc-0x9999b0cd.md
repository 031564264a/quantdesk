# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-23 15:34 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：12 回、推定利益 8.3569 ドル、平均ガス代 0.0 ドル
- 速さ勝負：unknown
- 証拠の取引：0x695180e688f3448c7f91879f5f6ae10a7003b2a199fd4d0013b00884bdd35a0f, 0x9e951cfe3a9aa165e26eb27d74122967a48e7360313666850c20de0198a7e13f, 0x9de63a766e2c9734bd5cbea135ba262f7c16aadec05de395214ec438d6eeab22
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
