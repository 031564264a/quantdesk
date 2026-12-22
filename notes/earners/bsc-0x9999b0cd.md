# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-22 20:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：8 回、推定利益 1479.6692 ドル、平均ガス代 0.0 ドル
- 速さ勝負：unknown
- 証拠の取引：0x993a57befda4879308944d134d613ce9db54bf7cb8d787f20f05fed564eeeb88, 0xc0d1ef09b707a1047081beaf7ddee005ff623732ad2bc9e66c40d9160f583bae, 0xdb497939fd1ee77242a50471b6ef68c2757ac649c0f56ec60cb90456d7f6103e
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
