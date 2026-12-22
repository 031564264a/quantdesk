# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-23 04:45 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：12 回、推定利益 573.6253 ドル、平均ガス代 0.0 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0a203be6399b8ff9797230797a0db85af9128917ab67d9377ac194ee3643ed49, 0x237e6a0f1b677d1f0ebf26e77a96a9dbf4e76dbc8fb81c4d32d51235e703ad5a, 0x37d64bf9da93e0af4d45f46ff651a06da17a8c62f6d0cd4574445ed1a4b09f73
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
