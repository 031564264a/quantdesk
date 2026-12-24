# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-25 01:22 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：10 回、推定利益 432.8262 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x5bc1ef9730280b6e1c9a9c1a3732caf30ed03ee0aab3483c4796d0ff2fe5ea6d, 0x20ab781a7ecf6a024430a2f2001ca06722a9de2fb9a6703e120448a564b4c2bf, 0x547ce82126878d7957213c75ae5bca1a5da27f12f8650669c095868c77b5d838
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
