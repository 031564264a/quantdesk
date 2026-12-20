# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-20 21:00 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：7 回、推定利益 1.7159 ドル、平均ガス代 0.0 ドル
- 速さ勝負：unknown
- 証拠の取引：0xa61226cd3b4e9d20769db088c5d4e41ca2d60f13bdef42505316ce894d4ff9f6, 0xda24d8cb8affc35f74de4cc49627a407ad6f68410488aa86b84954468558f363, 0x55f54080c8d458c5846e579e51a292d9c0e5c05cebed917678cd601e1708dc74
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
